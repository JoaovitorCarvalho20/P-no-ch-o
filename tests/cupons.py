"""Cupons fictícios para os testes (nunca usar notas reais: os testes vão para o GitHub)."""

from __future__ import annotations

from app.parsers.comprovante import dv_chave


def chave_ficticia(uf: str = "31", aamm: str = "2612", cnpj: str = "11222333000181") -> str:
    base = f"{uf}{aamm}{cnpj}65006000123456100012345"[:43]
    return base + str(dv_chave(base))


def agrupar(chave: str) -> str:
    return " ".join(chave[i : i + 4] for i in range(0, 44, 4))


CHAVE = chave_ficticia()

# Layout de MG: nome na linha do CNPJ, data "Emis:dd:mm:aaaa"
CUPOM_MG = f"""CNPJ: 11222333000181 - MERCEARIA FICTICIA EXEMPLO LTDA
AV DAS FLORES,100 - CENTRO
CIDADE EXEMPLO - MG
Fone: 3100000000
DOCUMENTO AUXILIAR DE NOTA FISCAL DE CONSUMIDOR
#|COD| DESC| QTD| UN| VL UN R$| VL ITEM R$
01 7890000000017 CHOC BARRA AMENDOIM 1,000Un 4,50 4,50
02 7890000000024 ENERGETICO LATA 1,000Un 9,98 9,98
Qtde. Total de Itens: 2
TOTAL R$ 14,48
Cartao de Debito 14,48
Cx/Serie:006 Num.NFCe:000123 Emis:01:12:2026 10:33:01
Consulte pela Chave de Acesso em
https://portalsped.fazenda.mg.gov.br/portalnfce/sistema/qrcode
{agrupar(CHAVE)}
Valor Total Aprox. dos Tributos:R$ 1,51(10,43%)
DOC=200 AUT=abc123 VALOR: 14,48
Cartao de Debito a Vista
"""

# Layout "clássico" (SP): nome em linha própria, "Valor a Pagar", data dd/mm/aaaa
CUPOM_SP = """SUPERMERCADO EXEMPLO LTDA
CNPJ: 99.888.777/0001-66 IE: 123456789
RUA DOS TESTES, 50 - SAO PAULO - SP
DANFE NFC-e - Documento Auxiliar da Nota Fiscal de Consumidor Eletronica
Codigo Descricao Qtde UN Vl Unit Vl Total
001 7891000100103 ARROZ BRANCO 5KG 1 UN 25,90 25,90
002 7891000053508 FEIJAO CARIOCA 1KG 2 UN 8,49 16,98
Qtd. total de itens 3
Valor total R$ 42,88
Desconto R$ 2,88
Valor a Pagar R$ 40,00
Cartao de Credito 40,00
NFC-e n 000001234 Serie 001 Emissao 28/11/2026 12:34:56
"""


def pdf_com_texto(linhas: list[str]) -> bytes:
    """PDF mínimo (uma página, Helvetica) com as linhas dadas, montado à mão."""
    texto = []
    for linha in linhas:
        segura = linha.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        texto.append(f"({segura}) Tj T*")
    conteudo = ("BT /F1 9 Tf 11 TL 20 800 Td " + " ".join(texto) + " ET").encode("latin-1")
    objetos = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 300 842] /Contents 4 0 R "
        b"/Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length " + str(len(conteudo)).encode() + b" >>\nstream\n" + conteudo + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
    ]
    saida = bytearray(b"%PDF-1.4\n")
    offsets = []
    for i, obj in enumerate(objetos, start=1):
        offsets.append(len(saida))
        saida += f"{i} 0 obj\n".encode() + obj + b"\nendobj\n"
    xref = len(saida)
    saida += f"xref\n0 {len(objetos) + 1}\n0000000000 65535 f \n".encode()
    for off in offsets:
        saida += f"{off:010d} 00000 n \n".encode()
    saida += (
        f"trailer\n<< /Size {len(objetos) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    )
    return bytes(saida)


def imagem_qr(chave: str, tamanho: int = 600):
    """Imagem com o QR code de uma NFC-e (URL de consulta com a chave)."""
    import zxingcpp
    from PIL import Image

    url = f"https://portalsped.fazenda.mg.gov.br/portalnfce/sistema/qrcode.xhtml?p={chave}|2|1|1|ABCDEF"
    codigo = zxingcpp.create_barcode(url, zxingcpp.BarcodeFormat.QRCode)
    img = zxingcpp.write_barcode_to_image(codigo, scale=8)
    pil = img if isinstance(img, Image.Image) else Image.fromarray(img)
    fundo = Image.new("L", (tamanho, tamanho), 255)
    pil = pil.convert("L").resize((tamanho // 2, tamanho // 2))
    fundo.paste(pil, (tamanho // 4, tamanho // 4))
    return fundo


def imagem_cupom(texto: str, chave: str | None = None):
    """Foto 'sintética' de cupom: texto preto em papel branco sobre fundo escuro (+ QR)."""
    from PIL import Image, ImageDraw, ImageFont

    fonte = ImageFont.load_default(size=26)
    linhas = texto.splitlines()
    papel = Image.new("L", (1000, 40 * len(linhas) + (420 if chave else 60)), 250)
    desenho = ImageDraw.Draw(papel)
    for i, linha in enumerate(linhas):
        desenho.text((30, 30 + 40 * i), linha, fill=10, font=fonte)
    if chave:
        papel.paste(imagem_qr(chave, 360), (320, 40 * len(linhas) + 40))
    foto = Image.new("L", (papel.width + 300, papel.height + 300), 25)  # "mesa" escura
    foto.paste(papel, (150, 150))
    return foto.convert("RGB")
