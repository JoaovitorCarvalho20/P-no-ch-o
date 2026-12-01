"""Fase 5: painel Streamlit rodando de verdade (AppTest, sem navegador) num banco temporário."""

import re
from datetime import date

import pytest
from streamlit.testing.v1 import AppTest

from app.db import conectar, migrar
from app.db.seed import aplicar_seed
from app.services import fixos, lancamentos, relatorios
from app.services.resumo import resumo_mes
from tests.conftest import HOJE


@pytest.fixture
def banco(tmp_path, monkeypatch):
    caminho = tmp_path / "financas.db"
    conn = conectar(caminho)
    migrar(conn)
    aplicar_seed(conn, HOJE)
    monkeypatch.setenv("DB_PATH", str(caminho))
    monkeypatch.setenv("COMPROVANTES_DIR", str(tmp_path / "comprovantes"))
    yield conn
    conn.close()


def _rodar(pagina):
    import importlib

    from app.panel import comum

    comum.aplicar_estilo()
    importlib.import_module(f"app.panel.paginas.{pagina}").render()


def abrir(pagina: str) -> AppTest:
    at = AppTest.from_function(_rodar, args=(pagina,), default_timeout=30)
    at.session_state["hoje_fixo"] = HOJE
    at.run()
    assert not at.exception, at.exception
    return at


def html(at: AppTest) -> str:
    return " ".join(m.value for m in at.markdown)


def valor_do_card(at: AppTest, label: str) -> str:
    m = re.search(rf'pnc-label">{label}</div><div class="pnc-valor[^"]*">([^<]+)<', html(at))
    assert m, f"card {label!r} não encontrado"
    return m.group(1)


def test_aceite_fase5_pagina_mes(banco):
    at = abrir("mes")
    assert valor_do_card(at, "Gastos fixos") == "920"
    assert valor_do_card(at, "Pode investir") == "1.000"
    assert valor_do_card(at, "Folga do mês") == "380"
    assert valor_do_card(at, "Salário líquido") == "2.400"
    assert valor_do_card(at, "VA Swile") == "1.200"
    texto = html(at)
    assert "Sobra para lazer e imprevistos" in texto
    assert "Alura (sua parte)" in texto
    assert "a meta fecha em janeiro/2027" in texto
    assert len(at.get("arrow_vega_lite_chart")) == 1


def test_layout_responsivo_no_celular():
    """Cards em grade auto-fit (2 colunas em ~360px) e sem largura fixa que force rolagem."""
    from app.panel.comum import CSS

    assert "repeat(auto-fit, minmax(150px, 1fr))" in CSS
    assert not re.search(r"(?<![\w-])width:\s*\d{3,}px", CSS)  # max-width é permitido


@pytest.mark.parametrize("pagina", ["tendencia", "va", "caixinha", "fixos", "lancamentos"])
def test_paginas_abrem_sem_erro(banco, pagina):
    abrir(pagina)


def test_paginas_com_dados(banco):
    lancamentos.lancar(
        banco,
        data=HOJE,
        valor_centavos=4590,
        tipo="gasto",
        categoria="alimentacao",
        descricao="mercado",
        origem="texto",
    )
    lancamentos.lancar(
        banco,
        data=HOJE,
        valor_centavos=2300,
        tipo="gasto",
        categoria="transporte",
        descricao="uber",
        origem="audio",
    )
    lancamentos.lancar(banco, data=HOJE, valor_centavos=50000, tipo="aporte", origem="texto")

    at = abrir("va")
    assert valor_do_card(at, "Saldo") == "1.154,10"
    assert valor_do_card(at, "Usado no mês") == "45,90"

    at = abrir("caixinha")
    assert valor_do_card(at, "Aportado no mês") == "500"
    assert valor_do_card(at, "Falta") == "1.500"

    at = abrir("lancamentos")
    assert valor_do_card(at, "Lançamentos") == "3"
    assert valor_do_card(at, "Gastos seus") == "68,90"
    tabela = at.dataframe[0].value
    assert set(tabela["Descrição"]) >= {"mercado", "uber"}

    at = abrir("tendencia")
    assert valor_do_card(at, "Este mês") == "23"  # só salário; o mercado foi no VA


def test_fixos_marcar_pago_pelo_painel(banco):
    at = abrir("fixos")
    assert valor_do_card(at, "Falta pagar") == "920"
    at.button(key="pagar-4").click().run()  # Claude
    assert not at.exception
    assert valor_do_card(at, "Falta pagar") == "810"
    status = {f.nome: f.status for f in fixos.do_mes(banco, "2026-12")}
    assert status["Claude"] == "pago"


def test_fixos_cadastrar_e_validar(banco):
    at = abrir("fixos")

    def enviar():
        botao = next(b for b in at.button if b.label == "Adicionar fixo")
        botao.click().run()
        assert not at.exception, at.exception

    at.text_input(key="novo-fixo-nome").input("Academia")
    at.text_input(key="novo-fixo-total").input("89,90")
    at.text_input(key="novo-fixo-empresa").input("100")
    enviar()
    assert any("maior que o valor total" in e.value for e in at.error)
    assert "Academia" not in {f["nome"] for f in fixos.todos(banco)}

    at.text_input(key="novo-fixo-empresa").input("0")
    enviar()
    novo = next(f for f in fixos.todos(banco) if f["nome"] == "Academia")
    assert (novo["valor_total_centavos"], novo["dia_vencimento"]) == (8990, 1)


def test_app_completo_abre_na_pagina_mes(banco):
    at = AppTest.from_file("app/panel/app.py", default_timeout=30)
    at.session_state["hoje_fixo"] = HOJE
    at.run()
    assert not at.exception, at.exception
    assert valor_do_card(at, "Folga do mês") == "380"


# --- services de relatório ---------------------------------------------------------------


def test_distribuicao_salario_bate_com_a_folga(conn_seed):
    r = resumo_mes(conn_seed, "2026-12", HOJE)
    linhas = relatorios.distribuicao_salario(conn_seed, r)
    assert sum(v for _, v in linhas) == r.folga_centavos == 38000


def test_previsao_meta(conn_seed):
    p = relatorios.previsao_meta(conn_seed, HOJE)
    assert (p.mes_previsto, p.ritmo_e_planejado, p.ritmo_mensal_centavos) == (
        "2027-01",
        True,
        100000,
    )
    lancamentos.lancar(
        conn_seed, data=date(2026, 12, 2), valor_centavos=200000, tipo="aporte", origem="texto"
    )
    assert relatorios.previsao_meta(conn_seed, date(2026, 12, 3)) is None  # meta batida


def test_por_categoria_ignora_fixos_e_outros_pagadores(conn_seed):
    fixos.pagar(conn_seed, fixos.buscar_por_nome(conn_seed, "claude")["id"], HOJE)
    lancamentos.lancar(
        conn_seed,
        data=HOJE,
        valor_centavos=1000,
        tipo="gasto",
        categoria="lazer",
        pagador="pai",
        origem="texto",
    )
    lancamentos.lancar(
        conn_seed, data=HOJE, valor_centavos=2000, tipo="gasto", categoria="lazer", origem="texto"
    )
    assert relatorios.por_categoria(conn_seed, HOJE, HOJE) == {"lazer": 2000}
