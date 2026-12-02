"""API do painel web: login (hash, bloqueio, expiração), proteção das rotas e dados."""

import re
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from app.api.main import criar_app
from app.config import load_settings
from app.db import conectar, migrar
from app.db.seed import aplicar_seed
from app.ops.__main__ import _usuario
from app.services import autenticacao, lancamentos
from tests.conftest import HOJE

SENHA = "senha-bem-longa-123"


@pytest.fixture
def ambiente(tmp_path, monkeypatch):
    caminho = tmp_path / "financas.db"
    conn = conectar(caminho)
    migrar(conn)
    aplicar_seed(conn, HOJE)
    autenticacao.criar_usuario(conn, "Joao", SENHA)
    monkeypatch.setenv("DB_PATH", str(caminho))
    monkeypatch.setenv("COMPROVANTES_DIR", str(tmp_path / "comprovantes"))
    avisos: list[str] = []
    app = criar_app(
        load_settings(), hoje=lambda: HOJE, avisar=lambda texto, chat=None: avisos.append(texto)
    )
    yield TestClient(app), conn, avisos
    conn.close()


def entrar(cliente, usuario="joao", senha=SENHA):
    return cliente.post("/api/login", json={"usuario": usuario, "senha": senha})


def autenticado(cliente) -> dict:
    return {"Authorization": f"Bearer {entrar(cliente).json()['token']}"}


def test_hash_nao_guarda_a_senha(ambiente):
    _, conn, _ = ambiente
    guardado = conn.execute("SELECT senha_hash FROM usuarios").fetchone()[0]
    assert SENHA not in guardado and guardado.startswith("scrypt$")
    assert autenticacao.conferir_hash(SENHA, guardado)
    assert not autenticacao.conferir_hash(SENHA + "x", guardado)


def test_rotas_exigem_login(ambiente):
    cliente, _, _ = ambiente
    for rota in ["/api/resumo", "/api/fixos", "/api/lancamentos", "/api/investimentos", "/api/eu"]:
        assert cliente.get(rota).status_code == 401
    assert (
        cliente.get("/api/resumo", headers={"Authorization": "Bearer inventado"}).status_code == 401
    )
    assert cliente.get("/api/saude").status_code == 200  # só a checagem de saúde é aberta
    assert cliente.get("/docs").status_code == 404  # sem documentação pública da API


def test_login_avisa_no_telegram_e_nao_grava_o_token(ambiente):
    cliente, conn, avisos = ambiente
    r = entrar(cliente, usuario=" JOAO ")
    assert r.status_code == 200 and r.json()["usuario"] == "joao"
    token = r.json()["token"]
    assert len(token) >= 40
    assert "Login no painel" in avisos[-1]
    assert (
        conn.execute("SELECT COUNT(*) FROM sessoes WHERE token_hash = ?", (token,)).fetchone()[0]
        == 0
    )
    assert (
        cliente.get("/api/eu", headers={"Authorization": f"Bearer {token}"}).json()["usuario"]
        == "joao"
    )


def test_senha_errada_e_usuario_inexistente_dao_a_mesma_resposta(ambiente):
    cliente, _, avisos = ambiente
    a, b = entrar(cliente, senha="errada"), entrar(cliente, usuario="fulano")
    assert a.status_code == b.status_code == 401
    assert a.json() == b.json()
    assert avisos == []


def test_bloqueio_apos_cinco_erros(ambiente):
    cliente, _, _ = ambiente
    for _ in range(5):
        assert entrar(cliente, senha="errada").status_code == 401
    assert entrar(cliente).status_code == 429  # nem a senha certa entra durante o bloqueio


def test_logout_e_expiracao(ambiente):
    cliente, conn, _ = ambiente
    cab = autenticado(cliente)
    assert cliente.post("/api/logout", headers=cab).status_code == 200
    assert cliente.get("/api/eu", headers=cab).status_code == 401

    cab = autenticado(cliente)
    velho = autenticacao._agora() - autenticacao.INATIVIDADE - timedelta(minutes=1)
    conn.execute("UPDATE sessoes SET ultimo_uso = ?", (autenticacao._iso(velho),))
    conn.commit()
    assert cliente.get("/api/eu", headers=cab).status_code == 401  # 12 h sem uso


def test_trocar_senha_derruba_sessoes(ambiente):
    cliente, conn, _ = ambiente
    cab = autenticado(cliente)
    autenticacao.trocar_senha(conn, "joao", "outra-senha-longa-456")
    assert cliente.get("/api/eu", headers=cab).status_code == 401
    assert entrar(cliente, senha="outra-senha-longa-456").status_code == 200


def test_senha_curta_recusada(ambiente):
    _, conn, _ = ambiente
    with pytest.raises(ValueError):
        autenticacao.criar_usuario(conn, "maria", "curta")


def test_resumo_bate_com_o_plano(ambiente):
    cliente, _, _ = ambiente
    r = cliente.get("/api/resumo", headers=autenticado(cliente)).json()
    assert (r["fixos"], r["folga"], r["pode_investir"]) == (92000, 38000, 100000)
    assert r["meta"]["previsao"]["nome_mes"] == "Janeiro/2027"
    assert sum(linha["valor"] for linha in r["distribuicao"]) == r["folga"]
    assert cliente.get("/api/resumo?mes=xx", headers=autenticado(cliente)).status_code == 422


def test_demais_leituras(ambiente):
    cliente, conn, _ = ambiente
    lancamentos.lancar(
        conn,
        data=HOJE,
        valor_centavos=4590,
        tipo="gasto",
        categoria="alimentacao",
        descricao="mercado",
        origem="texto",
    )
    cab = autenticado(cliente)
    assert cliente.get("/api/lancamentos", headers=cab).json()[0]["descricao"] == "mercado"
    assert cliente.get("/api/va", headers=cab).json()["saldo"] == 120000 - 4590
    assert (
        cliente.get("/api/tendencia", headers=cab).json()["categorias"][0]["categoria"]
        == "alimentacao"
    )
    inv = cliente.get("/api/investimentos", headers=cab).json()
    assert inv["posicoes"][0]["nome"] == "Caixinha Nubank"
    assert len(cliente.get("/api/meses", headers=cab).json()) == 12


def test_fixos_pelo_painel(ambiente):
    cliente, _, _ = ambiente
    cab = autenticado(cliente)
    f = cliente.get("/api/fixos", headers=cab).json()
    claude = next(x for x in f["do_mes"] if x["nome"] == "Claude")
    assert cliente.post(f"/api/fixos/{claude['id']}/pagar", headers=cab).status_code == 200
    assert cliente.post(f"/api/fixos/{claude['id']}/pagar", headers=cab).status_code == 409

    novo = {"nome": "Academia", "valor_total": "89,90", "parte_empresa": "100"}
    assert cliente.post("/api/fixos", json=novo, headers=cab).status_code == 422
    novo["parte_empresa"] = "0"
    assert cliente.post("/api/fixos", json=novo, headers=cab).status_code == 200
    assert cliente.post("/api/fixos", json=novo, headers=cab).status_code == 409  # nome repetido


def test_comprovante_so_dentro_da_pasta(ambiente, tmp_path):
    cliente, conn, _ = ambiente
    lid = lancamentos.lancar(
        conn,
        data=HOJE,
        valor_centavos=100,
        tipo="gasto",
        origem="foto",
        comprovante_path="../../etc/passwd",
    )
    cab = autenticado(cliente)
    assert cliente.get(f"/api/comprovantes/{lid}", headers=cab).status_code == 404


def test_cli_criar_usuario(ambiente, monkeypatch, capsys):
    senhas = iter(["nova-senha-maria-1", "nova-senha-maria-1"])
    assert _usuario("criar", "Maria", ler_senha=lambda _: next(senhas)) == 0
    senhas = iter(["abc", "xyz"])
    assert _usuario("criar", "outra", ler_senha=lambda _: next(senhas)) == 1
    assert "não conferem" in capsys.readouterr().out


# --- recuperação de senha ---

NOVA = "nova-senha-longa-789"


def codigo_da_mensagem(avisos):
    pat = r"\b(\d{6})\b"
    return re.search(pat, avisos[-1]).group(1)


def errado(codigo):
    return "000000" if codigo != "000000" else "111111"


def test_esqueci_senha_e_redefinir(ambiente):
    cliente, _, avisos = ambiente
    r = cliente.post("/api/senha/esqueci", json={"usuario": "joao"})
    assert r.status_code == 200
    codigo = codigo_da_mensagem(avisos)
    # usuário inexistente: mesma resposta e nenhuma mensagem enviada
    n = len(avisos)
    assert cliente.post("/api/senha/esqueci", json={"usuario": "ninguem"}).json() == r.json()
    assert len(avisos) == n
    cab = autenticado(cliente)  # sessão aberta antes da troca
    assert (
        cliente.post(
            "/api/senha/redefinir",
            json={"usuario": "joao", "codigo": errado(codigo), "nova_senha": NOVA},
        ).status_code
        == 400
    )
    assert (
        cliente.post(
            "/api/senha/redefinir", json={"usuario": "joao", "codigo": codigo, "nova_senha": NOVA}
        ).status_code
        == 200
    )
    assert cliente.get("/api/eu", headers=cab).status_code == 401  # sessões derrubadas
    assert entrar(cliente, senha=SENHA).status_code == 401
    assert entrar(cliente, senha=NOVA).status_code == 200
    # código usado não vale de novo
    assert (
        cliente.post(
            "/api/senha/redefinir",
            json={"usuario": "joao", "codigo": codigo, "nova_senha": "outra-senha-longa-1"},
        ).status_code
        == 400
    )


def test_codigo_tem_intervalo_e_bloqueia_apos_5_erros(ambiente):
    cliente, _, avisos = ambiente
    cliente.post("/api/senha/esqueci", json={"usuario": "joao"})
    codigo = codigo_da_mensagem(avisos)
    n = len(avisos)
    cliente.post("/api/senha/esqueci", json={"usuario": "joao"})  # dentro do intervalo de 60 s
    assert len(avisos) == n
    for _ in range(5):
        assert (
            cliente.post(
                "/api/senha/redefinir",
                json={"usuario": "joao", "codigo": errado(codigo), "nova_senha": NOVA},
            ).status_code
            == 400
        )
    # mesmo com o código certo, depois de 5 erros é preciso pedir outro
    assert (
        cliente.post(
            "/api/senha/redefinir", json={"usuario": "joao", "codigo": codigo, "nova_senha": NOVA}
        ).status_code
        == 429
    )


def test_codigo_expira(ambiente):
    cliente, conn, avisos = ambiente
    cliente.post("/api/senha/esqueci", json={"usuario": "joao"})
    codigo = codigo_da_mensagem(avisos)
    conn.execute("UPDATE recuperacoes_senha SET expira_em = '2000-01-01 00:00:00'")
    conn.commit()
    assert (
        cliente.post(
            "/api/senha/redefinir", json={"usuario": "joao", "codigo": codigo, "nova_senha": NOVA}
        ).status_code
        == 429
    )
