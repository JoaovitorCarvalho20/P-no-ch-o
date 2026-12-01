"""Parser de texto livre: 'gastei 45,90 no mercado ontem' -> rascunho de lançamento.

Regex primeiro. Se não achar exatamente um valor, devolve None e o bot pode tentar o
extrator LLM (app/parsers/llm.py) ou pedir para o usuário reformular.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, replace
from datetime import date, timedelta
from decimal import Decimal

CATEGORIAS = {
    "alimentacao": "alimentação",
    "transporte": "transporte",
    "lazer": "lazer",
    "saude": "saúde",
    "casa": "casa",
    "educacao": "educação",
    "vestuario": "vestuário",
    "outros": "outros",
}

# Palavras-chave já sem acento e em minúsculas. A primeira categoria que casar vence.
PALAVRAS_CHAVE: dict[str, tuple[str, ...]] = {
    "alimentacao": (
        "mercado", "supermercado", "almoco", "jantar", "janta", "lanche", "restaurante",
        "ifood", "padaria", "cafe", "pizza", "comida", "feira", "acougue", "hortifruti",
        "sorvete", "hamburguer", "marmita", "pao", "acai",
        # produtos comuns em cupom fiscal
        "choc", "chocolate", "energetico", "refrigerante", "refri", "biscoito", "bolacha",
        "leite", "arroz", "feijao", "carne", "frango", "queijo", "presunto", "iogurte",
    ),
    "transporte": (
        "uber", "onibus", "metro", "gasolina", "combustivel", "estacionamento",
        "passagem", "bilhete", "taxi", "pedagio", "trem", "brt",
    ),
    "saude": (
        "farmacia", "remedio", "medico", "consulta", "dentista", "exame", "hospital",
        "drogaria", "psicologo", "terapia",
    ),
    "lazer": (
        "cinema", "bar", "cerveja", "show", "jogo", "steam", "netflix", "spotify", "festa",
        "viagem", "role", "balada", "ingresso", "livro",
    ),
    "casa": ("luz", "agua", "internet", "aluguel", "gas", "limpeza", "condominio", "moveis"),
    "educacao": ("curso", "faculdade", "apostila", "material escolar"),
    "vestuario": ("roupa", "camisa", "calca", "tenis", "sapato", "kimono"),
}

_VERBOS_RENDA = ("recebi", "ganhei")
_VERBOS = (
    "gastei", "paguei", "comprei", "foi", "deu", "custou", "torrei", *_VERBOS_RENDA,
)
_LIGACOES = (
    "no", "na", "nos", "nas", "em", "de", "do", "da", "com", "pro", "pra", "para", "o", "a",
    "um", "uma", "e",
)
_UNIDADES = ("reais", "real", "conto", "contos", "pila", "pilas")

_RE_DATA = re.compile(r"(?<![\d,.])(\d{1,2})/(\d{1,2})(?:/(\d{4}|\d{2}))?(?![\d/])")
_RE_VALOR = re.compile(
    r"(?<![\w,./])(?:r\$\s*)?"
    r"(\d{1,3}(?:\.\d{3})+(?:,\d{1,2})?|\d+(?:[.,]\d{1,2})?)"
    r"(?![\w/]|[.,]\d)",
    re.IGNORECASE,
)
_RE_MULTIPLICADOR = re.compile(r"\b\d+\s*x\b", re.IGNORECASE)
_RE_MILHAR = re.compile(r"\d{1,3}(?:\.\d{3})+(?:,\d{1,2})?")


@dataclass(frozen=True)
class Rascunho:
    tipo: str  # 'gasto' ou 'renda'
    valor_centavos: int
    categoria: str | None  # None para renda
    categoria_detectada: bool
    descricao: str
    data: date
    texto_original: str
    origem: str = "texto"
    # comprovante (foto/PDF): arquivo aguardando confirmação e o que foi lido dele
    arquivo: str | None = None
    extracao: object | None = None  # app.parsers.comprovante.Extracao

    def com_categoria(self, categoria: str) -> Rascunho:
        """Escolher uma categoria transforma o rascunho em gasto (uma renda vira gasto)."""
        return replace(self, tipo="gasto", categoria=categoria, categoria_detectada=True)

    def com_valor(self, valor_centavos: int) -> Rascunho:
        return replace(self, valor_centavos=valor_centavos)


def normalizar(texto: str) -> str:
    sem_acento = unicodedata.normalize("NFKD", texto)
    sem_acento = "".join(c for c in sem_acento if not unicodedata.combining(c))
    return sem_acento.lower()


def token_para_centavos(token: str) -> int:
    """'45,90' / '45.90' / '1.234,56' / '1.234' -> centavos."""
    token = token.strip()
    if _RE_MILHAR.fullmatch(token):
        token = token.replace(".", "").replace(",", ".")
    else:
        token = token.replace(",", ".")
    return int((Decimal(token) * 100).to_integral_value())


def extrair_valores(texto: str) -> list[int]:
    """Todos os valores monetários do texto (datas dd/mm são ignoradas)."""
    sem_datas = _RE_DATA.sub(" ", texto)
    return [token_para_centavos(m.group(1)) for m in _RE_VALOR.finditer(sem_datas)]


def extrair_valor(texto: str) -> int | None:
    """Valor único e positivo, ou None se não houver, houver mais de um ou houver
    multiplicador ('2x 30' pode ser 30 ou 60)."""
    if _RE_MULTIPLICADOR.search(texto):
        return None
    valores = [v for v in extrair_valores(texto) if v > 0]
    return valores[0] if len(valores) == 1 else None


def extrair_data(texto: str, hoje: date) -> date:
    norm = normalizar(texto)
    if re.search(r"\banteontem\b", norm):
        return hoje - timedelta(days=2)
    if re.search(r"\bontem\b", norm):
        return hoje - timedelta(days=1)
    m = _RE_DATA.search(texto)
    if m:
        dia, mes, ano = int(m.group(1)), int(m.group(2)), m.group(3)
        ano_n = hoje.year if ano is None else int(ano) + (2000 if len(ano) == 2 else 0)
        try:
            d = date(ano_n, mes, dia)
        except ValueError:
            return hoje
        # "30/12" mandado em janeiro é do ano passado
        if ano is None and d > hoje:
            d = d.replace(year=d.year - 1)
        return d
    return hoje


def detectar_categoria(texto: str) -> str | None:
    norm = normalizar(texto)
    for categoria, palavras in PALAVRAS_CHAVE.items():
        for p in palavras:
            if re.search(rf"\b{re.escape(p)}s?\b", norm):
                return categoria
    return None


def _descricao(texto: str) -> str:
    t = _RE_DATA.sub(" ", texto)
    t = _RE_VALOR.sub(" ", t)
    t = re.sub(r"r\$", " ", t, flags=re.IGNORECASE)
    palavras = t.split()
    descartar = {*_UNIDADES, "hoje", "ontem", "anteontem"}
    palavras = [p for p in palavras if normalizar(p.strip(".,;!")) not in descartar]
    # tira verbos e palavras de ligação do começo e do fim
    inicio_fim = {*_VERBOS, *_LIGACOES}
    while palavras and normalizar(palavras[0].strip(".,;!")) in inicio_fim:
        palavras.pop(0)
    while palavras and normalizar(palavras[-1].strip(".,;!")) in inicio_fim:
        palavras.pop()
    return " ".join(palavras).strip(" .,;!")[:200]


def candidatos_valor(texto: str) -> list[int]:
    """Valores distintos e positivos do texto, na ordem em que aparecem."""
    vistos: list[int] = []
    for v in extrair_valores(texto):
        if v > 0 and v not in vistos:
            vistos.append(v)
    return vistos


def interpretar(
    texto: str, hoje: date, *, valor: int | None = None, origem: str = "texto"
) -> Rascunho | None:
    """Monta o rascunho. `valor` força o valor (quando o usuário escolheu entre candidatos)."""
    texto = texto.strip()
    if valor is None:
        valor = extrair_valor(texto)
    if valor is None:
        return None

    norm = normalizar(texto)
    renda = any(re.search(rf"\b{v}\b", norm) for v in _VERBOS_RENDA)
    categoria = None if renda else detectar_categoria(texto)
    descricao = _descricao(texto)
    return Rascunho(
        tipo="renda" if renda else "gasto",
        valor_centavos=valor,
        categoria=None if renda else (categoria or "outros"),
        categoria_detectada=renda or categoria is not None,
        descricao=descricao or (CATEGORIAS.get(categoria or "", "") if not renda else "renda"),
        data=extrair_data(texto, hoje),
        texto_original=texto,
        origem=origem,
    )
