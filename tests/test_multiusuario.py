"""Multiusuário: cada testador tem o próprio banco; ninguém enxerga o dado do outro."""

from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from app.api.main import criar_app
from app.bot import handlers as h
from app.config import load_settings
from app.db import conectar, migrar
from app.db.seed import aplicar_seed
from app.services import autenticacao, contas, lancamentos
from tests.conftest import HOJE
from tests.test_bot_fluxo import DONO, Ctx, Mensagem, Upd, rodar

SENHA = "senha-bem-longa-123"


@pytest.fixture
def amb(tmp_path, monkeypatch):
    monkeypatch.setenv("DB_PATH", str(tmp_path / "financas.db"))
    monkeypatch.setenv("CONTAS_DIR", str(tmp_path / "contas"))
    monkeypatch.setenv("COMPROVANTES_DIR", str(tmp_path / "comprovantes"))
    monkeypatch.setenv("OWNER_CHAT_ID", str(DONO))
    settings = load_settings()
    master = conectar(settings.db_path)
    migrar(master)
    aplicar_seed(master, HOJE)
    contas._migrados.clear()
    yield settings, master
    master.close()


def novo_testador(settings, master, chat_id, nome="Ana"):
    codigo = contas.criar_convite(master, "teste")
    return contas.resgatar_convite(master, settings, codigo, chat_id, nome, HOJE)


def test_convite_cria_conta_com_banco_proprio_e_dados_neutros(amb):
    settings, master = amb
    conta = novo_testador(settings, master, 1001)
    assert conta.nome == "ana" and conta.papel == "beta"
    assert conta.db_path != settings.db_path and conta.db_path.is_file()
    conn = contas.abrir(conta)
    # só a estrutura: nenhum fixo, meta ou saldo do dono
    assert conn.execute("SELECT COUNT(*) FROM fixos").fetchone()[0] == 0
    assert conn.execute("SELECT COUNT(*) FROM metas").fetchone()[0] == 0
    assert conn.execute("SELECT COUNT(*) FROM carteiras").fetchone()[0] == 3
    conn.close()


def test_convite_so_vale_uma_vez_e_expira(amb):
    settings, master = amb
    codigo = contas.criar_convite(master)
    contas.resgatar_convite(master, settings, codigo, 1001, "Ana", HOJE)
    with pytest.raises(contas.ConviteInvalido):
        contas.resgatar_convite(master, settings, codigo, 1002, "Bia", HOJE)
    velho = contas.criar_convite(master)
    depois = contas._agora() + timedelta(days=8)
    with pytest.raises(contas.ConviteInvalido):
        contas.resgatar_convite(master, settings, velho, 1003, "Cai", HOJE, agora=depois)
    with pytest.raises(contas.ConviteInvalido):
        contas.resgatar_convite(master, settings, "codigo-inventado", 1004, "Dan", HOJE)


def test_mesmo_chat_nao_cria_duas_contas_e_nomes_repetidos_ganham_sufixo(amb):
    settings, master = amb
    novo_testador(settings, master, 1001, "Ana")
    with pytest.raises(contas.ConviteInvalido):
        novo_testador(settings, master, 1001, "Ana")
    assert novo_testador(settings, master, 1002, "Ana").nome == "ana2"
    assert novo_testador(settings, master, 1003, "José Ç").nome == "josec"


def test_dados_de_um_testador_nao_aparecem_no_outro_nem_no_dono(amb):
    settings, master = amb
    a = novo_testador(settings, master, 1001, "Ana")
    b = novo_testador(settings, master, 1002, "Bia")
    ca, cb = contas.abrir(a), contas.abrir(b)
    lancamentos.lancar(
        ca, data=HOJE, valor_centavos=9999, tipo="gasto", origem="texto",
        carteira="va_swile", categoria="alimentacao", descricao="segredo da ana",
    )
    assert cb.execute("SELECT COUNT(*) FROM lancamentos").fetchone()[0] == 0
    assert master.execute("SELECT COUNT(*) FROM lancamentos").fetchone()[0] == 0
    ca.close()
    cb.close()


def test_revogar_bloqueia_chat_e_login_sem_apagar_dados(amb):
    settings, master = amb
    a = novo_testador(settings, master, 1001)
    assert contas.conta_por_chat(master, settings, 1001) is not None
    assert contas.definir_ativo(master, "ana", False)
    assert contas.conta_por_chat(master, settings, 1001) is None
    assert a.db_path.is_file()
    assert contas.definir_ativo(master, "ana", True)
    assert contas.conta_por_chat(master, settings, 1001) is not None
    assert not contas.definir_ativo(master, "ninguem", False)


def test_apagar_conta_remove_banco_e_cadastro(amb):
    settings, master = amb
    a = novo_testador(settings, master, 1001)
    contas.apagar_conta(master, settings, a.usuario_id)
    assert not a.db_path.exists()
    assert contas.conta_por_chat(master, settings, 1001) is None
    with pytest.raises(contas.ContaInexistente):
        contas.apagar_conta(master, settings, a.usuario_id)


def test_codigo_de_senha_vai_para_o_chat_de_cada_um(amb):
    settings, master = amb
    novo_testador(settings, master, 1001)
    autenticacao.criar_usuario(master, "joao", SENHA)
    assert contas.chat_do_usuario(master, settings, "ana") == 1001
    assert contas.chat_do_usuario(master, settings, "joao") == DONO
    assert contas.chat_do_usuario(master, settings, "fantasma") is None


def test_api_cada_login_enxerga_so_o_proprio_banco(amb):
    settings, master = amb
    autenticacao.criar_usuario(master, "joao", SENHA)
    a = novo_testador(settings, master, 1001)
    autenticacao.trocar_senha(master, "ana", SENHA)
    ca = contas.abrir(a)
    lancamentos.lancar(
        ca, data=HOJE, valor_centavos=7777, tipo="gasto", origem="texto",
        carteira="va_swile", categoria="lazer", descricao="so da ana",
    )
    ca.close()
    avisos = []
    cliente = TestClient(criar_app(
        settings, hoje=lambda: HOJE, avisar=lambda t, chat=None: avisos.append((t, chat))
    ))

    def token(usuario):
        r = cliente.post("/api/login", json={"usuario": usuario, "senha": SENHA})
        assert r.status_code == 200
        return {"Authorization": f"Bearer {r.json()['token']}"}

    ana, joao = token("ana"), token("joao")
    # cada login foi avisado no Telegram da própria pessoa
    assert {c for _, c in avisos} == {1001, DONO}
    da_ana = cliente.get("/api/lancamentos", headers=ana).json()
    do_joao = cliente.get("/api/lancamentos", headers=joao).json()
    assert [x["valor"] for x in da_ana] == [7777]
    assert 7777 not in [x["valor"] for x in do_joao]
    assert cliente.get("/api/fixos", headers=ana).json()["cadastro"] == []
    assert cliente.get("/api/fixos", headers=joao).json()["cadastro"] != []
    # conta recém-criada (sem salário, fixos ou saldos) não pode quebrar nenhuma tela
    for rota in ("resumo", "tendencia", "va", "investimentos", "carteiras", "meses"):
        assert cliente.get(f"/api/{rota}", headers=ana).status_code == 200, rota
    # conta revogada perde o acesso na hora, mesmo com sessão aberta
    contas.definir_ativo(master, "ana", False)
    assert cliente.get("/api/lancamentos", headers=ana).status_code == 401


def test_snapshot_de_todas_as_contas(amb, tmp_path):
    from app.ops.backup import snapshot_contas

    settings, master = amb
    novo_testador(settings, master, 1001)
    novo_testador(settings, master, 1002, "Bia")
    assert snapshot_contas(settings.contas_dir, tmp_path / "bkp") == 2
    assert sorted(p.name for p in (tmp_path / "bkp").iterdir()) == ["1.db", "2.db"]


# --- bot -------------------------------------------------------------------------------


@pytest.fixture
def bot(amb):
    settings, master = amb
    ger = contas.Gerenciador(settings, master)
    ctx_dono = Ctx(bot_data={"conn": master, "hoje": lambda: HOJE, "contas": ger, "owner": DONO,
                             "comprovantes_dir": settings.comprovantes_dir})
    return settings, master, ger, ctx_dono


def passar_porteiro(ger, chat_id, texto="oi"):
    from dataclasses import dataclass

    from telegram.ext import ApplicationHandlerStop

    from tests.test_bot_fluxo import Chat

    @dataclass
    class U:
        first_name: str = "Ana"

    msg = Mensagem(text=texto)
    upd = Upd(effective_message=msg, effective_chat=Chat(chat_id))
    upd.effective_user = U()
    ctx = Ctx(bot_data={"conn": ger.master, "hoje": lambda: HOJE, "owner": DONO,
                        "comprovantes_dir": ger.settings.comprovantes_dir, "contas": ger})

    class Bot:
        enviados: list = []

        async def send_message(self, chat, texto, **kw):
            self.enviados.append((chat, texto))

    ctx.bot = Bot()
    try:
        rodar(h.porteiro(DONO, ger)(upd, ctx))
        passou = True
    except ApplicationHandlerStop:
        passou = False
    return passou, msg, ctx


def test_bot_estranho_sem_convite_fica_em_silencio(bot):
    _, _, ger, _ = bot
    passou, msg, _ = passar_porteiro(ger, 555, "/start")
    assert not passou and msg.respostas == []
    passou, msg, _ = passar_porteiro(ger, 555, "/start codigo-errado")
    assert not passou and "não é válido" in msg.respostas[0][0]


def test_bot_convite_cria_conta_e_depois_usa_o_proprio_banco(bot):
    settings, master, ger, _ = bot
    codigo = contas.criar_convite(master)
    passou, msg, ctx = passar_porteiro(ger, 777, f"/start {codigo}")
    assert not passou and "Bem-vindo" in msg.respostas[0][0]
    assert ctx.bot.enviados[0][0] == DONO  # o dono é avisado

    passou, _, ctx = passar_porteiro(ger, 777, "gastei 10 no mercado")
    assert passou
    assert h._conn(ctx) is not master
    assert h._raiz_comprovantes(ctx).name.startswith("u")

    # e o dono segue no banco principal
    passou, _, ctx_dono = passar_porteiro(ger, DONO)
    assert passou and h._conn(ctx_dono) is master


def test_bot_comandos_de_dono_nao_funcionam_para_testador(bot):
    settings, master, ger, _ = bot
    novo_testador(settings, master, 888)
    _, _, ctx = passar_porteiro(ger, 888)
    msg = Mensagem()
    rodar(h.convidar_cmd(Upd(effective_message=msg), ctx))
    rodar(h.testadores_cmd(Upd(effective_message=msg), ctx))
    assert msg.respostas == []


def test_bot_salario_feedback_e_apagar(bot):
    settings, master, ger, _ = bot
    conta = novo_testador(settings, master, 888)
    _, _, ctx = passar_porteiro(ger, 888)

    def cmd(func, *args):
        msg = Mensagem()
        ctx.args = list(args)
        rodar(func(Upd(effective_message=msg), ctx))
        return msg.respostas[-1][0]

    assert "R$ 2.400" in cmd(h.salario_cmd, "2400")
    assert "Use:" in cmd(h.salario_cmd, "abc")
    conn = h._conn(ctx)
    assert conn.execute("SELECT valor FROM configuracoes WHERE chave='salario_liquido'"
                        ).fetchone()[0] == "2400.00"
    assert master.execute("SELECT valor FROM configuracoes WHERE chave='salario_liquido'"
                          ).fetchone()[0] != "2400.00"

    assert "Anotado" in cmd(h.feedback_cmd, "muito", "bom")
    assert master.execute("SELECT nome, texto FROM feedbacks").fetchone()[:] == ("ana", "muito bom")
    assert ctx.bot.enviados[-1][0] == DONO

    assert "confirmar" in cmd(h.apagar_conta_cmd)  # sem confirmar não apaga
    assert conta.db_path.exists()
    assert "apagados" in cmd(h.apagar_conta_cmd, "confirmar")
    assert not conta.db_path.exists()
