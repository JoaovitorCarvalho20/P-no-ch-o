"""Teste de regressão da seção 5.1 do PLANO.md e regras derivadas."""

from datetime import date

from app.services import configuracoes, fixos, lancamentos
from app.services.resumo import resumo_mes
from tests.conftest import HOJE

MES = "2026-12"


def test_regressao_plano(conn_seed):
    r = resumo_mes(conn_seed, MES, HOJE)
    assert r.renda_centavos == 240000
    assert r.renda_e_prevista is True
    assert r.fixos_meu_centavos == 92000
    assert r.variavel_previsto_centavos == 10000
    assert r.aporte_planejado_centavos == 100000
    assert r.meta.meses_restantes == 2
    assert r.folga_centavos == 38000
    assert r.pode_investir_centavos == 100000
    assert r.limite_variavel_centavos == 48000
    assert r.alerta_folga_negativa is False


def test_ritmo_diario(conn_seed):
    r = resumo_mes(conn_seed, MES, HOJE)
    # (2400 − 920 − 1000) / 31 dias
    assert r.dias_restantes == 31
    assert r.ritmo_diario_centavos == 48000 // 31

    lancamentos.lancar(conn_seed, data=date(2026, 12, 5), valor_centavos=8000,
                       tipo="gasto", categoria="transporte", origem="texto")
    r = resumo_mes(conn_seed, MES, date(2026, 12, 22))
    assert r.dias_restantes == 10
    assert r.ritmo_diario_centavos == (48000 - 8000) // 10


def test_gasto_no_va_nao_mexe_na_folga_nem_no_ritmo(conn_seed):
    antes = resumo_mes(conn_seed, MES, HOJE)
    lancamentos.lancar(conn_seed, data=HOJE, valor_centavos=4590, tipo="gasto",
                       categoria="alimentacao", origem="texto")
    depois = resumo_mes(conn_seed, MES, HOJE)
    assert depois.folga_centavos == antes.folga_centavos
    assert depois.ritmo_diario_centavos == antes.ritmo_diario_centavos
    assert depois.gastos_va_mes_centavos == 4590
    assert depois.gastos_total_mes_centavos == 4590


def test_fixo_pago_pelo_pai_nao_reduz_folga_mas_entra_no_total(conn_seed):
    contas = fixos.buscar_por_nome(conn_seed, "contas")
    fixos.pagou_outro(conn_seed, contas["id"], HOJE, "pai")
    r = resumo_mes(conn_seed, MES, HOJE)
    assert r.fixos_meu_centavos == 92000 - 25000
    assert r.fixos_pagos_por_outros_centavos == 25000
    assert r.folga_centavos == 38000 + 25000
    assert r.gastos_total_mes_centavos == 25000


def test_pagar_fixo_nao_conta_duas_vezes(conn_seed):
    fixos.pagar(conn_seed, fixos.buscar_por_nome(conn_seed, "claude")["id"], HOJE)
    r = resumo_mes(conn_seed, MES, HOJE)
    assert r.fixos_meu_centavos == 92000
    assert r.gastos_variaveis_mes_centavos == 0
    assert r.ritmo_diario_centavos == 48000 // 31


def test_aporte_planejado_nao_encolhe_depois_de_aportar(conn_seed):
    lancamentos.lancar(conn_seed, data=date(2026, 12, 5), valor_centavos=100000,
                       tipo="aporte", origem="texto")
    r = resumo_mes(conn_seed, MES, date(2026, 12, 6))
    assert r.aporte_planejado_centavos == 100000
    assert r.aporte_realizado_centavos == 100000
    assert r.meta.saldo_atual_centavos == 400000
    assert r.meta.falta_centavos == 100000

    jan = resumo_mes(conn_seed, "2027-01", date(2027, 1, 2))
    assert jan.aporte_planejado_centavos == 100000
    assert jan.meta.meses_restantes == 1


def test_meta_batida_zera_aporte(conn_seed):
    lancamentos.lancar(conn_seed, data=date(2026, 12, 2), valor_centavos=200000,
                       tipo="aporte", origem="texto")
    r = resumo_mes(conn_seed, "2027-01", date(2027, 1, 1))
    assert r.aporte_planejado_centavos == 0
    assert r.pode_investir_centavos == 0


def test_folga_negativa_limita_pode_investir(conn_seed):
    configuracoes.definir(conn_seed, "salario_liquido", "1900")
    r = resumo_mes(conn_seed, MES, HOJE)
    assert r.folga_centavos == -12000
    assert r.pode_investir_centavos == 88000
    assert r.alerta_folga_negativa is True


def test_renda_lancada_substitui_a_prevista(conn_seed):
    lancamentos.lancar(conn_seed, data=date(2026, 12, 5), valor_centavos=250000,
                       tipo="renda", carteira="salario", origem="texto")
    r = resumo_mes(conn_seed, MES, HOJE)
    assert r.renda_centavos == 250000
    assert r.renda_e_prevista is False


def test_variavel_previsto_usa_media_do_historico(conn_seed):
    for mes, valor in (("2026-09", 62000), ("2026-10", 54000), ("2026-11", 71000)):
        lancamentos.lancar(conn_seed, data=date.fromisoformat(f"{mes}-15"),
                           valor_centavos=valor, tipo="gasto", categoria="lazer",
                           origem="texto")
    r = resumo_mes(conn_seed, MES, HOJE)
    assert r.variavel_previsto_centavos == (62000 + 54000 + 71000 + 2) // 3


def test_limite_variavel_configurado(conn_seed):
    configuracoes.definir(conn_seed, "limite_variavel", "540")
    assert resumo_mes(conn_seed, MES, HOJE).limite_variavel_centavos == 54000
