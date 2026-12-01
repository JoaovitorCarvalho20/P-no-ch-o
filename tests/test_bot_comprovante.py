"""Fase 6: comprovantes pelo bot (foto e PDF), com dedup e confirmação dos campos lidos."""

from dataclasses import dataclass, field, replace
from datetime import date

from app.bot import handlers as h
from app.parsers.comprovante import Extracao, interpretar_texto
from app.services import lancamentos
from tests.cupons import CHAVE, CUPOM_MG, pdf_com_texto
from tests.test_bot_fluxo import Mensagem, Upd, botoes, clicar, enviar, rodar

HOJE = date(2026, 12, 1)


class ArquivoTelegram:
    def __init__(self, conteudo: bytes):
        self.conteudo = conteudo

    async def download_to_drive(self, caminho):
        caminho.write_bytes(self.conteudo)


@dataclass
class Midia:
    conteudo: bytes = b"\xff\xd8 foto"
    file_name: str | None = None
    file_size: int = 100

    async def get_file(self):
        return ArquivoTelegram(self.conteudo)


@dataclass
class MensagemArquivo(Mensagem):
    photo: list = field(default_factory=list)
    document: Midia | None = None

    async def reply_chat_action(self, action):
        pass


def mandar_foto(ctx, monkeypatch, extracao: Extracao):
    monkeypatch.setattr(h, "extrair_comprovante", lambda caminho, hoje: extracao)
    msg = MensagemArquivo(photo=[Midia(), Midia()])
    rodar(h.comprovante(Upd(effective_message=msg), ctx))
    return msg.respostas[-1]


def mandar_pdf(ctx, conteudo: bytes, nome="nota.pdf"):
    msg = MensagemArquivo(document=Midia(conteudo=conteudo, file_name=nome))
    rodar(h.comprovante(Upd(effective_message=msg), ctx))
    return msg.respostas[-1]


def extracao_mg(**mudancas) -> Extracao:
    return replace(interpretar_texto(CUPOM_MG, "foto", HOJE), **mudancas)


def pendentes(ctx):
    return list((ctx.bot_data["comprovantes_dir"] / "_pendentes").glob("*"))


def test_aceite_fase6_foto_depois_pdf_gera_um_lancamento(ctx, conn_seed, monkeypatch):
    # 1) foto: confirmação mostra estabelecimento, data, total e itens
    texto, teclado = mandar_foto(ctx, monkeypatch, extracao_mg())
    assert "MERCEARIA FICTICIA EXEMPLO LTDA" in texto
    assert "Data: hoje (01/12)" in texto
    assert "R$ 14,48" in texto
    assert "CHOC BARRA AMENDOIM · R$ 4,50" in texto and "ENERGETICO LATA · R$ 9,98" in texto
    assert "alimentação" in texto  # categoria deduzida pelos itens
    assert "Chave da NFC-e lida" in texto
    clicar(ctx, h.botao_lancamento, botoes(teclado)["Salvar"])

    lanc = lancamentos.ultimo(conn_seed)
    assert (lanc["valor_centavos"], lanc["origem"], lanc["carteira"]) == (1448, "foto", "va_swile")
    assert lanc["hash_comprovante"] == f"nfce:{CHAVE}"
    arquivo = ctx.bot_data["comprovantes_dir"] / lanc["comprovante_path"]
    assert arquivo.read_bytes() == b"\xff\xd8 foto"  # original guardado
    assert lanc["comprovante_path"].startswith("2026/12/")
    assert pendentes(ctx) == []

    # 2) o PDF do mesmo cupom (leitura real do PDF): "já registrado", nada novo
    texto, teclado = mandar_pdf(ctx, pdf_com_texto(CUPOM_MG.splitlines()))
    assert "já foi registrado" in texto and teclado is None
    assert conn_seed.execute("SELECT COUNT(*) FROM lancamentos").fetchone()[0] == 1
    assert pendentes(ctx) == []  # o PDF repetido não fica guardado


def test_total_nao_lido_pede_o_valor(ctx, conn_seed, monkeypatch):
    texto, teclado = mandar_foto(
        ctx, monkeypatch, extracao_mg(total_centavos=None, candidatos_total=())
    )
    assert "Não consegui ler o total" in texto
    assert set(botoes(teclado)) == {"Informar valor", "Cancelar"}

    texto, _ = enviar(ctx, "não sei")
    assert "Mande só o valor" in texto
    texto, teclado = enviar(ctx, "14,48")  # resposta vira o valor do comprovante
    assert "R$ 14,48" in texto and "Salvar" in botoes(teclado)
    clicar(ctx, h.botao_lancamento, botoes(teclado)["Salvar"])
    assert lancamentos.ultimo(conn_seed)["valor_centavos"] == 1448

    texto, _ = enviar(ctx, "uber 20")  # depois disso, texto volta a ser lançamento normal
    assert "Gasto de" in texto


def test_divergencia_oferece_alternativa(ctx, conn_seed, monkeypatch):
    e = extracao_mg(total_centavos=1446, candidatos_total=(1446, 1448), fontes_total=1)
    texto, teclado = mandar_foto(ctx, monkeypatch, e)
    assert "Confira o valor: também li R$ 14,48" in texto
    texto, teclado = clicar(ctx, h.botao_lancamento, botoes(teclado)["Usar R$ 14,48"])
    assert "R$ 14,48" in texto
    clicar(ctx, h.botao_lancamento, botoes(teclado)["Salvar"])
    assert lancamentos.ultimo(conn_seed)["valor_centavos"] == 1448


def test_corrigir_valor(ctx, conn_seed, monkeypatch):
    _, teclado = mandar_foto(ctx, monkeypatch, extracao_mg())
    texto, _ = clicar(ctx, h.botao_lancamento, botoes(teclado)["Corrigir valor"])
    assert "Mande o valor correto" in texto
    _, teclado = enviar(ctx, "15,00")
    clicar(ctx, h.botao_lancamento, botoes(teclado)["Salvar"])
    assert lancamentos.ultimo(conn_seed)["valor_centavos"] == 1500


def test_cancelar_apaga_o_arquivo(ctx, conn_seed, monkeypatch):
    _, teclado = mandar_foto(ctx, monkeypatch, extracao_mg())
    assert len(pendentes(ctx)) == 1
    clicar(ctx, h.botao_lancamento, botoes(teclado)["Cancelar"])
    assert pendentes(ctx) == [] and lancamentos.ultimo(conn_seed) is None


def test_sem_chave_dedup_por_loja_data_valor(ctx, conn_seed, monkeypatch):
    e = extracao_mg(chave_acesso=None)
    _, teclado = mandar_foto(ctx, monkeypatch, e)
    clicar(ctx, h.botao_lancamento, botoes(teclado)["Salvar"])
    assert lancamentos.ultimo(conn_seed)["hash_comprovante"].startswith("sha256:")
    texto, _ = mandar_foto(ctx, monkeypatch, e)
    assert "já foi registrado" in texto


def test_ilegivel_e_formato_invalido(ctx, monkeypatch):
    texto, _ = mandar_foto(ctx, monkeypatch, Extracao(origem="foto", texto_lido=False))
    assert "Não consegui ler esse comprovante" in texto
    assert pendentes(ctx) == []
    texto, _ = mandar_pdf(ctx, b"zip", nome="planilha.xlsx")
    assert "foto do cupom" in texto


def test_pdf_corrompido(ctx):
    texto, _ = mandar_pdf(ctx, b"isto nao e um pdf")
    assert "Não consegui abrir" in texto
    assert pendentes(ctx) == []
