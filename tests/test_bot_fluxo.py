"""Fluxo do bot com objetos falsos do Telegram (sem rede)."""

import asyncio
from dataclasses import dataclass, field
from datetime import date

import pytest
from telegram.ext import ApplicationHandlerStop

from app.bot import handlers as h
from app.bot.app import construir_app
from app.services import carteiras, fixos, lancamentos
from tests.conftest import HOJE

DONO = 42


@dataclass
class Chat:
    id: int


@dataclass
class Mensagem:
    text: str = ""
    respostas: list = field(default_factory=list)

    async def reply_text(self, text, parse_mode=None, reply_markup=None):
        self.respostas.append((text, reply_markup))


@dataclass
class Query:
    data: str
    edicoes: list = field(default_factory=list)

    async def answer(self):
        pass

    async def edit_message_text(self, text, parse_mode=None, reply_markup=None):
        self.edicoes.append((text, reply_markup))


@dataclass
class Upd:
    effective_message: Mensagem | None = None
    callback_query: Query | None = None
    effective_chat: Chat = field(default_factory=lambda: Chat(DONO))


@dataclass
class Ctx:
    bot_data: dict
    chat_data: dict = field(default_factory=dict)
    args: list = field(default_factory=list)


def rodar(coro):
    return asyncio.run(coro)


def enviar(ctx, texto):
    msg = Mensagem(text=texto)
    rodar(h.texto_livre(Upd(effective_message=msg), ctx))
    return msg.respostas[-1]


def comando(ctx, func, *args):
    msg = Mensagem()
    ctx.args = list(args)
    rodar(func(Upd(effective_message=msg), ctx))
    return msg.respostas[-1]


def clicar(ctx, func, data):
    q = Query(data=data)
    rodar(func(Upd(callback_query=q), ctx))
    return q.edicoes[-1]


def botoes(teclado) -> dict[str, str]:
    return {b.text: b.callback_data for linha in teclado.inline_keyboard for b in linha}


def test_aceite_fase2(ctx, conn_seed):
    texto, teclado = enviar(ctx, "gastei 45,90 no mercado")
    assert "R$ 45,90" in texto
    assert "alimentação" in texto
    assert "VA Swile" in texto
    assert set(botoes(teclado)) == {"Salvar", "Mudar categoria", "Cancelar"}
    assert lancamentos.ultimo(conn_seed) is None  # só salva depois de confirmar

    texto, _ = clicar(ctx, h.botao_lancamento, botoes(teclado)["Salvar"])
    assert "Salvo" in texto
    assert "R$ 1.154,10" in texto

    lanc = lancamentos.ultimo(conn_seed)
    assert (lanc["valor_centavos"], lanc["categoria"], lanc["carteira"]) == (
        4590, "alimentacao", "va_swile"
    )

    texto, _ = comando(ctx, h.mes_cmd)
    assert "Fixos (sua parte): R$ 920" in texto
    assert "Folga: R$ 380" in texto
    assert "Pode investir: R$ 1.000" in texto
    assert "Aporte planejado: R$ 1.000" in texto


def test_mudar_categoria_muda_carteira(ctx, conn_seed):
    _, teclado = enviar(ctx, "mercado 30")
    _, cats = clicar(ctx, h.botao_lancamento, botoes(teclado)["Mudar categoria"])
    texto, teclado = clicar(ctx, h.botao_lancamento, botoes(cats)["lazer"])
    assert "lazer" in texto and "Salário" in texto
    clicar(ctx, h.botao_lancamento, botoes(teclado)["Salvar"])
    assert lancamentos.ultimo(conn_seed)["carteira"] == "salario"


def test_cancelar_nao_salva(ctx, conn_seed):
    _, teclado = enviar(ctx, "uber 20")
    texto, _ = clicar(ctx, h.botao_lancamento, botoes(teclado)["Cancelar"])
    assert "Cancelado" in texto
    assert lancamentos.ultimo(conn_seed) is None
    # clicar de novo num botão antigo não salva nada
    texto, _ = clicar(ctx, h.botao_lancamento, botoes(teclado)["Salvar"])
    assert "expirou" in texto
    assert lancamentos.ultimo(conn_seed) is None


def test_texto_sem_valor(ctx):
    texto, teclado = enviar(ctx, "fui ao mercado")
    assert "Não entendi" in texto
    assert teclado is None


def test_alerta_va(ctx):
    _, teclado = enviar(ctx, "mercado 1.100")
    texto, _ = clicar(ctx, h.botao_lancamento, botoes(teclado)["Salvar"])
    assert "VA abaixo de R$ 150" in texto


def test_hoje(ctx):
    _, teclado = enviar(ctx, "uber 23")
    clicar(ctx, h.botao_lancamento, botoes(teclado)["Salvar"])
    texto, _ = comando(ctx, h.hoje_cmd)
    assert "R$ 23 · transporte · Salário · uber" in texto
    assert "Total hoje: <b>R$ 23</b>" in texto
    assert "Variável (salário): R$ 23 de R$ 480" in texto


def test_saldo(ctx):
    texto, _ = comando(ctx, h.saldo_cmd)
    assert "VA Swile: R$ 1.200" in texto
    assert "Caixinha: R$ 3.000" in texto


def test_fixos_e_pagar(ctx, conn_seed):
    texto, _ = comando(ctx, h.fixos_cmd)
    assert "Alura: R$ 60 (empresa paga R$ 60)" in texto
    assert "Falta pagar: R$ 920" in texto

    texto, _ = comando(ctx, h.pagar_cmd, "claude")
    assert "Claude pago: R$ 110" in texto
    texto, _ = comando(ctx, h.pagar_cmd, "claude")
    assert "já está pago" in texto

    _, teclado = comando(ctx, h.pagar_cmd)  # sem argumento: botões dos pendentes
    opcoes = botoes(teclado)
    assert not any(t.startswith("Claude") for t in opcoes)
    clicar(ctx, h.botao_pagar, opcoes["Jiu-jítsu · R$ 100"])

    texto, _ = comando(ctx, h.fixos_cmd)
    assert "Falta pagar: R$ 710" in texto


def test_pagar_fixo_inexistente(ctx):
    texto, _ = comando(ctx, h.pagar_cmd, "academia")
    assert "Não achei" in texto


def test_pagou_outro(ctx):
    texto, _ = comando(ctx, h.pagou_outro_cmd, "contas", "de", "casa", "Pai")
    assert "pago por pai" in texto
    texto, _ = comando(ctx, h.mes_cmd)
    assert "Folga: R$ 630" in texto


def test_aporte(ctx, conn_seed):
    texto, _ = comando(ctx, h.aporte_cmd, "500")
    assert "Aporte de R$ 500" in texto
    assert "Caixinha: R$ 3.500 de R$ 5.000" in texto
    assert carteiras.saldo(conn_seed, "caixinha", HOJE) == 350000
    texto, _ = comando(ctx, h.aporte_cmd)
    assert "Use: /aporte" in texto


def test_desfazer(ctx, conn_seed):
    texto, _ = comando(ctx, h.desfazer_cmd)
    assert "Não há" in texto

    fixos.pagar(conn_seed, fixos.buscar_por_nome(conn_seed, "claude")["id"], HOJE)
    _, teclado = comando(ctx, h.desfazer_cmd)
    texto, _ = clicar(ctx, h.botao_desfazer, botoes(teclado)["Manter"])
    assert lancamentos.ultimo(conn_seed) is not None

    _, teclado = comando(ctx, h.desfazer_cmd)
    texto, _ = clicar(ctx, h.botao_desfazer, botoes(teclado)["Desfazer"])
    assert "Desfeito" in texto
    assert lancamentos.ultimo(conn_seed) is None
    status = {f.nome: f.status for f in fixos.do_mes(conn_seed, "2026-12")}
    assert status["Claude"] == "pendente"


def test_lancamento_de_ontem_usa_data_certa(ctx, conn_seed):
    _, teclado = enviar(ctx, "pizza 60 ontem")
    clicar(ctx, h.botao_lancamento, botoes(teclado)["Salvar"])
    assert lancamentos.ultimo(conn_seed)["data"] == date(2026, 11, 30).isoformat()


# --- áudio ---------------------------------------------------------------------------

class ArquivoFalso:
    def __init__(self):
        self.caminho = None

    async def download_to_drive(self, caminho):
        self.caminho = caminho
        caminho.write_bytes(b"OggS")


@dataclass
class VozFalsa:
    duration: int = 3
    arquivo: ArquivoFalso = field(default_factory=ArquivoFalso)

    async def get_file(self):
        return self.arquivo


@dataclass
class MensagemVoz(Mensagem):
    voice: VozFalsa | None = None
    audio: None = None

    async def reply_chat_action(self, action):
        pass


class TranscritorFalso:
    def __init__(self, texto):
        self.texto = texto
        self.existia_arquivo = None

    def transcrever(self, caminho):
        self.existia_arquivo = caminho.exists()
        return self.texto


def falar(ctx, transcricao, duracao=3):
    ctx.bot_data["transcritor"] = t = TranscritorFalso(transcricao)
    voz = VozFalsa(duration=duracao)
    msg = MensagemVoz(voice=voz)
    rodar(h.audio(Upd(effective_message=msg), ctx))
    return msg.respostas[-1], t, voz


def test_aceite_fase3_audio(ctx, conn_seed):
    (texto, teclado), transcritor, voz = falar(ctx, "Almoço, vinte e cinco reais.")
    assert "Ouvi: “Almoço, vinte e cinco reais.”" in texto
    assert "R$ 25,00" in texto
    assert "alimentação" in texto
    assert transcritor.existia_arquivo is True
    assert not voz.arquivo.caminho.exists()  # áudio apagado depois de transcrever

    clicar(ctx, h.botao_lancamento, botoes(teclado)["Salvar"])
    lanc = lancamentos.ultimo(conn_seed)
    assert (lanc["valor_centavos"], lanc["origem"]) == (2500, "audio")


def test_aceite_fase3_valor_ambiguo(ctx, conn_seed):
    (texto, teclado), _, _ = falar(ctx, "mercado sessenta ou setenta")
    assert "mais de um valor" in texto
    opcoes = botoes(teclado)
    assert set(opcoes) == {"R$ 60,00", "R$ 70,00", "Nenhum"}

    texto, teclado = clicar(ctx, h.botao_valor, opcoes["R$ 70,00"])
    assert "R$ 70,00" in texto and "Ouvi:" in texto
    clicar(ctx, h.botao_lancamento, botoes(teclado)["Salvar"])
    assert lancamentos.ultimo(conn_seed)["valor_centavos"] == 7000


def test_valor_ambiguo_nenhum(ctx, conn_seed):
    _, teclado = enviar(ctx, "uber 20 ou 30")
    texto, _ = clicar(ctx, h.botao_valor, botoes(teclado)["Nenhum"])
    assert "nada foi salvo" in texto
    assert lancamentos.ultimo(conn_seed) is None


def test_audio_sem_valor(ctx):
    (texto, teclado), _, _ = falar(ctx, "fui ao mercado")
    assert "Não entendi" in texto and "Ouvi:" in texto
    assert teclado is None


def test_audio_longo_e_vazio(ctx):
    (texto, _), transcritor, _ = falar(ctx, "x", duracao=300)
    assert "muito longo" in texto
    assert transcritor.existia_arquivo is None  # nem baixou
    (texto, _), _, _ = falar(ctx, "  ")
    assert "Não consegui entender" in texto


def test_audio_desligado(ctx):
    ctx.bot_data["transcritor"] = None
    msg = MensagemVoz(voice=VozFalsa())
    rodar(h.audio(Upd(effective_message=msg), ctx))
    assert "desativada" in msg.respostas[-1][0]


def test_porteiro_registra_so_o_chat_id_de_estranhos(caplog):
    import logging

    caplog.set_level(logging.INFO)
    with pytest.raises(ApplicationHandlerStop):
        rodar(h.porteiro(DONO)(Upd(effective_chat=Chat(777)), None))
    assert "chat_id 777" in caplog.text


def test_porteiro_com_varios_donos():
    porteiro = h.porteiro([DONO, 99])
    rodar(porteiro(Upd(effective_chat=Chat(DONO)), None))
    rodar(porteiro(Upd(effective_chat=Chat(99)), None))  # segunda conta do dono
    with pytest.raises(ApplicationHandlerStop):
        rodar(porteiro(Upd(effective_chat=Chat(123)), None))


def test_config_varios_donos(monkeypatch):
    from app.config import load_settings

    monkeypatch.setenv("OWNER_CHAT_ID", "8895195682, 8969671758")
    s = load_settings()
    assert s.owner_chat_ids == (8895195682, 8969671758)
    assert s.owner_chat_id == 8895195682  # o primeiro é o principal (recebe os avisos)
    monkeypatch.setenv("OWNER_CHAT_ID", "")
    assert load_settings().owner_chat_id is None


def test_porteiro_silencia_estranhos():
    porteiro = h.porteiro(DONO)
    rodar(porteiro(Upd(effective_chat=Chat(DONO)), None))  # dono passa
    with pytest.raises(ApplicationHandlerStop):
        rodar(porteiro(Upd(effective_chat=Chat(999)), None))
    with pytest.raises(ApplicationHandlerStop):
        rodar(porteiro(Upd(effective_chat=None), None))


def test_app_constroi_sem_rede(conn_seed):
    app = construir_app("123456:TESTE", DONO, conn_seed, lambda: HOJE)
    assert -1 in app.handlers  # porteiro antes de tudo
    app2 = construir_app("123456:TESTE", (DONO, 99), conn_seed, lambda: HOJE)
    assert app2.bot_data["owner"] == DONO  # avisos vão para o primeiro
    assert app.bot_data["conn"] is conn_seed
