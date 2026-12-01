"""Leitura de comprovantes (cupom fiscal / NFC-e) sem modelo de IA, tudo local.

  PDF com texto      -> pdfplumber (texto exato)
  Foto / PDF escaneado -> QR code da NFC-e (zxing-cpp) + OCR (Tesseract, português)

O texto obtido passa por `interpretar_texto`, que conhece o layout do DANFE NFC-e:
estabelecimento, CNPJ, data, total, itens e a chave de acesso (44 dígitos, com dígito
verificador conferido). Nada aqui grava em disco nem registra o conteúdo em log.
"""

from __future__ import annotations

import logging
import re
import shutil
import unicodedata
from dataclasses import dataclass
from datetime import date
from pathlib import Path

log = logging.getLogger(__name__)

EXTENSOES_IMAGEM = {".jpg", ".jpeg", ".png", ".webp", ".heic", ".bmp", ".tif", ".tiff"}
MIN_TEXTO_PDF = 20  # menos que isso: PDF escaneado (só imagem)
MAX_ITENS = 40


@dataclass(frozen=True)
class Extracao:
    origem: str  # 'pdf' ou 'foto'
    texto_lido: bool  # houve texto (PDF ou OCR) para interpretar
    estabelecimento: str | None = None
    cnpj: str | None = None
    data: date | None = None
    total_centavos: int | None = None
    itens: tuple[tuple[str, int], ...] = ()
    chave_acesso: str | None = None
    fontes_total: int = 0  # quantas fontes do cupom concordam com o total
    candidatos_total: tuple[int, ...] = ()  # valores lidos, do mais votado ao menos

    @property
    def confianca_alta(self) -> bool:
        """Total confirmado por pelo menos duas fontes do próprio cupom (ou PDF com texto,
        que não tem erro de OCR) e documento identificado (chave ou data)."""
        if self.total_centavos is None or not (self.chave_acesso or self.data):
            return False
        return self.fontes_total >= 2 or (self.origem == "pdf" and self.texto_lido)


# --- chave de acesso da NFC-e ------------------------------------------------------------


def dv_chave(chave43: str) -> int:
    """Dígito verificador (módulo 11, pesos 2..9 da direita para a esquerda)."""
    soma = sum(int(d) * (2 + i % 8) for i, d in enumerate(reversed(chave43)))
    resto = soma % 11
    return 0 if resto < 2 else 11 - resto


def chave_valida(chave: str) -> bool:
    return len(chave) == 44 and chave.isdigit() and dv_chave(chave[:43]) == int(chave[43])


def achar_chave(texto: str) -> str | None:
    """Primeira sequência de 44 dígitos (com ou sem espaços) cujo DV confere."""
    candidatos = re.findall(r"(?:\d[ .]?){44}", texto)
    candidatos += re.findall(r"\d{44}", texto)
    for c in candidatos:
        digitos = re.sub(r"\D", "", c)[:44]
        if chave_valida(digitos):
            return digitos
    return None


def cnpj_da_chave(chave: str) -> str:
    c = chave[6:20]
    return f"{c[:2]}.{c[2:5]}.{c[5:8]}/{c[8:12]}-{c[12:]}"


# --- interpretação do texto ---------------------------------------------------------------

_DINHEIRO = re.compile(r"(\d{1,3}(?:\.\d{3})+,\d{2}|\d+,\d{2}|\d+\.\d{2})(?!\d)")
# dd/mm/aaaa, dd:mm:aaaa (MG: "Emis:01:12:2026"), dd-mm-aaaa, dd.mm.aaaa e dd/mm/aa
_DATA = re.compile(r"(?<![\d:])(\d{2})[/:.-](\d{2})[/:.-](\d{4}|\d{2})(?![\d/])")
_DATA_ISO = re.compile(r"(?<!\d)(\d{4})-(\d{2})-(\d{2})(?=T|\s|$)")
_EMISSAO = re.compile(r"EMIS\w*\W{0,3}", re.IGNORECASE)
_NOME_APOS_CNPJ = re.compile(r"CNPJ\W*[\d./-]{14,18}\s*[-–]\s*(?P<nome>[^\d].{3,})", re.IGNORECASE)
_ENDERECO = re.compile(
    r"^(AV|RUA|R|ROD|AL|TRAV|PCA|PRACA|ESTRADA|EST)\b\.?|\s-\s[A-Z]{2}$|FONE|TEL\b"
)
_CNPJ = re.compile(r"(?<!\d)(\d{2})\.?(\d{3})\.?(\d{3})/?(\d{4})-?(\d{2})(?!\d)")
_ITEM = re.compile(
    r"^\s*\d{1,3}\s+(?:\d{6,14}\s+)?(?P<desc>.+?)\s+\d+(?:[.,]\d+)?\s*"
    # unidade; o OCR costuma ler "Un" como "n", ")n" ou "0n"
    r"(?:UN|UND|KG|LT|L|PC|PCT|CX|G|ML|M|FD|DZ|[)0O]?N)\b.*?"
    r"(?P<valor>\d+[.,]\d{2})\s*\S{0,2}\s*$",  # tolera um resto de lixo no fim da linha
    re.IGNORECASE,
)
# Ordem de prioridade para achar o total
_ROTULOS_TOTAL = (
    re.compile(r"VALOR\s*A\s*PAGAR"),
    re.compile(r"VALOR\s*TOTAL(?!.*TRIBUT)"),
    re.compile(r"\bTOTAL\b(?!.*(?:ITENS|TRIBUT|QTD|DESCONTO))"),
    # reserva: linhas de pagamento (inclusive o comprovante do cartão: "VALOR: 14,48")
    re.compile(
        r"^\s*VALOR\s*:|\bVALOR\s+PAGO\b|CARTAO\s+DE\s+(DEBITO|CREDITO)|\bDINHEIRO\b|\bPIX\b"
    ),
)
# Rótulos que representam o valor efetivamente pago (os demais podem ser valor bruto)
_ROTULOS_PAGO = {0, 3}
_DESCONTO = re.compile(r"DESCONTO")


def _desconto(normais: list[str]) -> int:
    for linha in normais:
        if _DESCONTO.search(linha):
            achados = _DINHEIRO.findall(linha)
            if achados:
                return _valor(achados[-1])
    return 0


_NAO_E_NOME = re.compile(
    r"CNPJ|CPF|DANFE|NFC|CUPOM|DOCUMENTO|AUXILIAR|NOTA FISCAL|EXTRATO|SAT\b|IE\b|RUA|AV\.|AVENIDA"
)


def _norm(linha: str) -> str:
    sem = unicodedata.normalize("NFKD", linha)
    return "".join(c for c in sem if not unicodedata.combining(c)).upper()


def _valor(token: str) -> int:
    if "," in token:
        token = token.replace(".", "").replace(",", ".")
    reais, _, cent = token.partition(".")
    return int(reais) * 100 + int((cent + "00")[:2])


def _total(
    linhas: list[str], itens: tuple[tuple[str, int], ...]
) -> tuple[int | None, int, tuple[int, ...]]:
    """Votação entre as fontes do total (linha TOTAL, pagamento, VALOR do cartão, soma dos
    itens): o OCR erra um dígito aqui e ali, mas raramente o mesmo erro em vários lugares.
    Retorna (valor, número de fontes que concordam, todos os candidatos em ordem)."""
    normais = [_norm(linha) for linha in linhas]
    votos: list[tuple[int, int]] = []  # (valor, prioridade do rótulo)
    for i, linha in enumerate(normais):
        # cada linha vota uma vez, pelo rótulo de maior prioridade que ela tiver
        prioridade = next((p for p, r in enumerate(_ROTULOS_TOTAL) if r.search(linha)), None)
        if prioridade is None:
            continue
        seguinte = normais[i + 1] if i + 1 < len(normais) else ""
        # valor na mesma linha (o último) ou numa linha seguinte que tenha só o número
        alvos = [linha] + (
            [seguinte] if not re.search(r"[A-Z]", seguinte.replace("R$", "")) else []
        )
        for alvo in alvos:
            achados = _DINHEIRO.findall(alvo)
            if achados:
                v = _valor(achados[-1])
                if v > 0:
                    votos.append((v, prioridade))
                break
    if itens:
        votos.append((sum(v for _, v in itens), len(_ROTULOS_TOTAL)))
    if not votos:
        return None, 0, ()

    # Com desconto, total bruto e soma dos itens confirmam o valor pago (bruto − desconto).
    desconto = _desconto(normais)
    if desconto:
        pagos = {v for v, p in votos if p in _ROTULOS_PAGO}
        votos = [
            (v - desconto, p) if p not in _ROTULOS_PAGO and (v - desconto) in pagos else (v, p)
            for v, p in votos
        ]
    contagem: dict[int, int] = {}
    melhor_prioridade: dict[int, int] = {}
    for v, p in votos:
        contagem[v] = contagem.get(v, 0) + 1
        melhor_prioridade[v] = min(p, melhor_prioridade.get(v, p))
    ordem = sorted(contagem, key=lambda v: (-contagem[v], melhor_prioridade[v]))
    return ordem[0], contagem[ordem[0]], tuple(ordem)


def _datas(texto: str, hoje: date) -> list[date]:
    validas: list[date] = []
    for d, m, a in _DATA.findall(texto):
        ano = int(a) + (2000 if len(a) == 2 else 0)
        validas.append((ano, int(m), int(d)))
    validas += [(int(a), int(m), int(d)) for a, m, d in _DATA_ISO.findall(texto)]
    resultado = []
    for a, m, d in validas:
        try:
            dt = date(a, m, d)
        except ValueError:
            continue
        if dt.year >= 2000 and dt <= hoje:
            resultado.append(dt)
    return resultado


def _data(texto: str, hoje: date) -> date | None:
    """Prefere a data logo após 'Emissão'/'Emis:'; senão a primeira data válida."""
    for m in _EMISSAO.finditer(texto):
        achadas = _datas(texto[m.end() : m.end() + 20], hoje)
        if achadas:
            return achadas[0]
    achadas = _datas(texto, hoje)
    return achadas[0] if achadas else None


def _estabelecimento(linhas: list[str]) -> str | None:
    for linha in linhas[:10]:
        m = _NOME_APOS_CNPJ.search(linha)  # "CNPJ: 035... - NOME DA LOJA" (comum em MG)
        if m:
            nome = re.sub(r"\s{2,}", " ", m.group("nome")).strip(" -.")
            return re.sub(r"\s+\S$", "", nome)[:80]  # tira um caractere solto no fim (ruído)
    for linha in linhas[:8]:
        limpa = linha.strip(" -*=.:")
        norm = _norm(limpa)
        letras = sum(c.isalpha() for c in limpa)
        parece_item = _DINHEIRO.search(limpa) or sum(c.isdigit() for c in limpa) >= 5
        if (
            letras >= 4
            and not parece_item
            and not _NAO_E_NOME.search(norm)
            and not _ENDERECO.search(norm)
        ):
            return re.sub(r"\s{2,}", " ", limpa)[:80]
    return None


def _itens(linhas: list[str]) -> tuple[tuple[str, int], ...]:
    itens = []
    for linha in linhas:
        m = _ITEM.match(linha)
        if m:
            desc = re.sub(r"\s{2,}", " ", m.group("desc")).strip()[:60]
            itens.append((desc, _valor(m.group("valor"))))
        if len(itens) >= MAX_ITENS:
            break
    return tuple(itens)


def interpretar_texto(texto: str, origem: str, hoje: date, chave_qr: str | None = None) -> Extracao:
    linhas = [linha for linha in texto.splitlines() if linha.strip()]
    chave = chave_qr or achar_chave(texto)
    m_cnpj = _CNPJ.search(texto)
    cnpj = (
        "{}.{}.{}/{}-{}".format(*m_cnpj.groups())
        if m_cnpj
        else (cnpj_da_chave(chave) if chave else None)
    )
    itens = _itens(linhas)
    total, fontes, candidatos = _total(linhas, itens)
    return Extracao(
        origem=origem,
        texto_lido=bool(linhas),
        estabelecimento=_estabelecimento(linhas),
        cnpj=cnpj,
        data=_data(texto, hoje),
        total_centavos=total,
        itens=itens,
        chave_acesso=chave,
        fontes_total=fontes,
        candidatos_total=candidatos,
    )


# --- fontes: PDF, imagem, QR code, OCR -------------------------------------------------------


def ocr_disponivel() -> bool:
    if shutil.which("tesseract") is None:
        return False
    try:
        import pytesseract

        return "por" in pytesseract.get_languages(config="")
    except Exception:
        return False


def _recortar_papel(cinza):
    """Recorta a região clara (o papel) e descarta o fundo escuro da foto."""
    import numpy as np

    g = np.asarray(cinza)
    # limite no meio do caminho entre o fundo escuro e o papel claro
    escuro, papel = np.percentile(g, 5), np.percentile(g, 95)
    if papel - escuro < 60:
        return cinza  # imagem sem contraste fundo/papel: nada a recortar
    claro = g > (escuro + papel) / 2
    linhas = np.where(claro.mean(axis=1) > 0.25)[0]
    colunas = np.where(claro.mean(axis=0) > 0.25)[0]
    if len(linhas) < 50 or len(colunas) < 50:
        return cinza  # sem fundo para cortar (PDF, print de tela)
    m = 10
    caixa = (
        max(0, colunas[0] - m),
        max(0, linhas[0] - m),
        min(g.shape[1], colunas[-1] + m),
        min(g.shape[0], linhas[-1] + m),
    )
    return cinza.crop(caixa)


def _preparar(imagem):
    """Foto de cupom -> imagem boa para OCR: recorta o papel, amplia, compensa a
    iluminação desigual (divide pelo fundo desfocado) e binariza."""
    import numpy as np
    from PIL import Image, ImageFilter, ImageOps

    img = _recortar_papel(ImageOps.exif_transpose(imagem).convert("L"))
    alvo = 1800  # ~30 px por letra num cupom de 40 colunas
    if img.width < alvo:
        fator = alvo / img.width
        img = img.resize((int(img.width * fator), int(img.height * fator)), Image.LANCZOS)
    fundo = np.asarray(img.filter(ImageFilter.GaussianBlur(radius=25)), dtype=np.float32)
    normal = np.clip(np.asarray(img, dtype=np.float32) / (fundo + 1) * 255, 0, 255)
    binaria = np.where(normal > 200, 255, 0).astype(np.uint8)
    return Image.fromarray(binaria)


def ler_qr(imagem) -> str | None:
    """Chave de acesso a partir do QR code da NFC-e (a URL traz os 44 dígitos)."""
    try:
        import zxingcpp
    except ImportError:
        return None
    for img in (imagem, _preparar(imagem)):
        for codigo in zxingcpp.read_barcodes(img):
            chave = achar_chave(re.sub(r"[|=&?]", " ", codigo.text))
            if chave:
                return chave
    return None


def ocr(imagem) -> str:
    import pytesseract

    return pytesseract.image_to_string(_preparar(imagem), lang="por", config="--psm 4")


def extrair_imagem(caminho: Path, hoje: date, origem: str = "foto") -> Extracao:
    from PIL import Image

    with Image.open(caminho) as aberta:
        imagem = aberta.copy()
    return _extrair_de_imagens([imagem], origem, hoje)


def _extrair_de_imagens(imagens: list, origem: str, hoje: date) -> Extracao:
    chave = next((c for c in (ler_qr(img) for img in imagens) if c), None)
    texto = "\n".join(ocr(img) for img in imagens) if ocr_disponivel() else ""
    if not texto.strip():
        return Extracao(
            origem=origem,
            texto_lido=False,
            chave_acesso=chave,
            cnpj=cnpj_da_chave(chave) if chave else None,
        )
    return interpretar_texto(texto, origem, hoje, chave_qr=chave)


def extrair_pdf(caminho: Path, hoje: date, max_paginas: int = 3) -> Extracao:
    import pdfplumber

    with pdfplumber.open(caminho) as pdf:
        paginas = pdf.pages[:max_paginas]
        texto = "\n".join(p.extract_text() or "" for p in paginas)
        if len(texto.strip()) >= MIN_TEXTO_PDF:
            return interpretar_texto(texto, "pdf", hoje)
        # PDF escaneado: renderiza as páginas e trata como foto
        imagens = [p.to_image(resolution=200).original for p in paginas]
    return _extrair_de_imagens(imagens, "pdf", hoje)


def extrair(caminho: Path, hoje: date) -> Extracao:
    if caminho.suffix.lower() == ".pdf":
        return extrair_pdf(caminho, hoje)
    return extrair_imagem(caminho, hoje)
