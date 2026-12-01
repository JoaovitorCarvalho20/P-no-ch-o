"""Fase 8: rendimento pelo CDI, Tesouro e cripto, IR estimado, fontes e comandos do bot."""

from datetime import date, timedelta
from decimal import Decimal

import pytest

from app.bot import handlers as h
from app.integracoes import cotacoes as fontes
from app.services import atualizacao, carteiras, investimentos, lancamentos
from app.services.investimentos import SERIE_CDI, aliquota_ir, separar_argumentos
from app.services.resumo import resumo_mes
from tests.conftest import HOJE
from tests.test_bot_fluxo import comando

TAXA = Decimal("0.05")  # % ao dia (fictícia, redonda para conferir na mão)
SELIC = "Tesouro Selic|2029-03-01"


def dias_uteis(inicio: date, n: int) -> list[date]:
    dias, d = [], inicio
    while len(dias) < n:
        if d.weekday() < 5:
            dias.append(d)
        d += timedelta(days=1)
    return dias


def com_cdi(conn, inicio=HOJE, n=5, taxa=TAXA):
    investimentos.salvar_serie(conn, SERIE_CDI, [(d, taxa) for d in dias_uteis(inicio, n)])


def caixinha(conn):
    return investimentos.por_carteira(conn, "caixinha")


# --- IR e CDI ---------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("dias", "aliquota"),
    [
        (0, "0.225"),
        (180, "0.225"),
        (181, "0.20"),
        (360, "0.20"),
        (361, "0.175"),
        (720, "0.175"),
        (721, "0.15"),
    ],
)
def test_tabela_regressiva(dias, aliquota):
    assert aliquota_ir(dias) == Decimal(aliquota)


def test_caixinha_ja_vem_cadastrada(conn_seed):
    a = caixinha(conn_seed)
    assert (a["nome"], a["tipo"], a["percentual_cdi"]) == ("Caixinha Nubank", "cdi", "100")


def test_sem_cdi_mostra_o_aplicado(conn_seed):
    p = investimentos.posicao(conn_seed, caixinha(conn_seed), HOJE)
    assert p.valor_bruto_centavos == p.investido_centavos == 300000
    assert p.avisos


def test_rendimento_pelo_cdi(conn_seed):
    com_cdi(conn_seed)  # 01/12 a 07/12: 5 dias úteis a 0,05%
    p = investimentos.posicao(conn_seed, caixinha(conn_seed), date(2026, 12, 8))
    esperado = Decimal(300000) * (1 + TAXA / 100) ** 5
    assert p.valor_bruto_centavos == round(esperado) == 300751  # 300.750,75
    assert p.rendimento_centavos == 751
    assert p.ir_estimado_centavos == round(Decimal("750.75") * Decimal("0.225"))  # 169
    assert p.valor_liquido_centavos == 300751 - 169
    assert p.referencia == dias_uteis(HOJE, 5)[-1]


def test_cdi_do_dia_paga_para_o_dia_seguinte(conn_seed):
    com_cdi(conn_seed)
    # no próprio dia do saldo nada rendeu; no dia seguinte, um dia de CDI
    assert investimentos.posicao(conn_seed, caixinha(conn_seed), HOJE).rendimento_centavos == 0
    p = investimentos.posicao(conn_seed, caixinha(conn_seed), date(2026, 12, 2))
    assert p.rendimento_centavos == 150  # 300000 × 0,05%


def test_percentual_do_cdi(conn_seed):
    com_cdi(conn_seed, n=1)
    conn_seed.execute("UPDATE ativos SET percentual_cdi = '110'")
    p = investimentos.posicao(conn_seed, caixinha(conn_seed), date(2026, 12, 2))
    assert p.rendimento_centavos == 165  # 110% de 150


def test_aplicacao_rende_desde_o_dia_e_resgate_sai_do_lote_mais_antigo(conn_seed):
    com_cdi(conn_seed, n=10)
    a = caixinha(conn_seed)
    investimentos.registrar(
        conn_seed, a, tipo="aporte", data=date(2026, 12, 3), valor_centavos=100000
    )
    investimentos.registrar(
        conn_seed, a, tipo="resgate", data=date(2026, 12, 4), valor_centavos=50000
    )
    p = investimentos.posicao(conn_seed, a, date(2026, 12, 4))
    # antes do resgate: 300000×1,0005³ + 100000×1,0005 = 450500,15... −50000
    bruto = Decimal(300000) * Decimal("1.0005") ** 3 + Decimal(100000) * Decimal("1.0005") - 50000
    assert p.valor_bruto_centavos == round(bruto)
    assert carteiras.saldo(conn_seed, "caixinha", date(2026, 12, 4)) == 350000


def test_meta_da_caixinha_conta_o_rendimento(conn_seed):
    com_cdi(conn_seed, n=5)
    r = resumo_mes(conn_seed, "2026-12", date(2026, 12, 8))
    assert r.meta.saldo_atual_centavos == 300751
    assert r.meta.falta_centavos == 500000 - 300751
    # o rendimento reduz o aporte necessário: 1.992,49 / 2 meses = 996,25 -> 997 por mês
    assert r.aporte_planejado_centavos == 99700


def test_saldo_real_reancora(conn_seed):
    com_cdi(conn_seed, n=5)
    carteiras.informar_saldo(conn_seed, "caixinha", date(2026, 12, 8), 301000)
    p = investimentos.posicao(conn_seed, caixinha(conn_seed), date(2026, 12, 8))
    assert p.valor_bruto_centavos == p.investido_centavos == 301000


# --- Tesouro e cripto -------------------------------------------------------------------------


def tesouro_em_cache(conn, preco_compra="15000.00", preco_venda="14990.00", dia=HOJE):
    investimentos.salvar_cotacoes(
        conn, [(f"tesouro:{SELIC}", dia, Decimal(preco_compra), Decimal(preco_venda))]
    )


def test_tesouro_quantidade_pelo_preco_de_compra_e_ir(conn_seed):
    tesouro_em_cache(conn_seed)
    pedido = investimentos.interpretar_ativo(conn_seed, "tesouro selic 2029")
    assert (pedido.nome, pedido.codigo) == ("Tesouro Selic 2029", SELIC)
    ativo = investimentos.obter_ou_criar(conn_seed, pedido)
    investimentos.registrar(conn_seed, ativo, tipo="aporte", data=HOJE, valor_centavos=150000)

    tesouro_em_cache(conn_seed, "15300.00", "15240.00", date(2026, 12, 20))
    p = investimentos.posicao(conn_seed, ativo, date(2026, 12, 20))
    assert p.quantidade == Decimal("0.1")  # 1.500 ÷ 15.000
    assert p.valor_bruto_centavos == 152400  # 0,1 × 15.240
    assert p.ir_estimado_centavos == round(Decimal(2400) * Decimal("0.225"))
    # a aplicação saiu do salário
    assert carteiras.saldo(conn_seed, "salario", HOJE) == -150000


def test_tesouro_sem_lista_de_titulos(conn_seed):
    with pytest.raises(investimentos.AtivoInexistente):
        investimentos.interpretar_ativo(conn_seed, "tesouro selic 2029")
    with pytest.raises(investimentos.AtivoInexistente):
        investimentos.interpretar_ativo(conn_seed, "tesouro selic")  # sem ano


def test_cripto_com_quantidade_informada_e_sem_ir(conn_seed):
    ativo = investimentos.obter_ou_criar(
        conn_seed, investimentos.interpretar_ativo(conn_seed, "btc")
    )
    assert (ativo["nome"], ativo["codigo"]) == ("Bitcoin", "bitcoin")
    investimentos.registrar(
        conn_seed,
        ativo,
        tipo="aporte",
        data=HOJE,
        valor_centavos=20000,
        quantidade=Decimal("0.0006"),
    )
    investimentos.salvar_cotacoes(conn_seed, [("cripto:bitcoin", HOJE, None, Decimal("400000"))])
    p = investimentos.posicao(conn_seed, ativo, HOJE)
    assert p.valor_bruto_centavos == 24000 and p.ir_estimado_centavos == 0
    assert p.rendimento_percentual == Decimal("20.00")


def test_quantidade_preenchida_quando_a_cotacao_chega(conn_seed):
    ativo = investimentos.obter_ou_criar(
        conn_seed, investimentos.interpretar_ativo(conn_seed, "eth")
    )
    investimentos.registrar(conn_seed, ativo, tipo="aporte", data=HOJE, valor_centavos=10000)
    p = investimentos.posicao(conn_seed, ativo, HOJE)
    assert p.valor_bruto_centavos == 10000 and p.avisos  # sem cotação: mostra o aplicado
    investimentos.salvar_cotacoes(conn_seed, [("cripto:ethereum", HOJE, None, Decimal("10000"))])
    assert investimentos.preencher_quantidades(conn_seed) == 1
    assert investimentos.posicao(conn_seed, ativo, HOJE).quantidade == Decimal("0.01")


def test_aporte_so_em_carteira_de_investimento(conn_seed):
    with pytest.raises(ValueError):
        lancamentos.lancar(
            conn_seed,
            data=HOJE,
            valor_centavos=100,
            tipo="aporte",
            carteira="va_swile",
            origem="texto",
        )


@pytest.mark.parametrize(
    ("args", "esperado"),
    [
        (["caixinha", "500"], ("caixinha", 50000, None)),
        (["tesouro", "selic", "2029", "1.000,50"], ("tesouro selic 2029", 100050, None)),
        (["btc", "200", "0,00059"], ("btc", 20000, Decimal("0.00059"))),
        (["btc", "200", "0.00059"], ("btc", 20000, Decimal("0.00059"))),
    ],
)
def test_separar_argumentos(args, esperado):
    assert separar_argumentos(args) == esperado


@pytest.mark.parametrize("args", [[], ["caixinha"], ["500"], ["btc", "1", "2", "3"]])
def test_separar_argumentos_invalidos(args):
    with pytest.raises(ValueError):
        separar_argumentos(args)


# --- fontes (parse sem rede) e atualização ------------------------------------------------------


def test_parse_sgs():
    pontos = fontes.parse_sgs(b'[{"data":"28/11/2026","valor":"0.050788"}]')
    assert pontos == [(date(2026, 11, 28), Decimal("0.050788"))]


def test_parse_tesouro_guarda_ultimos_e_historico_da_carteira():
    csv = (
        "Tipo Titulo;Data Vencimento;Data Base;Taxa Compra Manha;Taxa Venda Manha;"
        "PU Compra Manha;PU Venda Manha;PU Base Manha\n"
        "Tesouro Selic;01/03/2029;27/11/2026;0,05;0,06;15.000,10;14.990,20;14.990,20\n"
        "Tesouro Selic;01/03/2029;30/11/2026;0,05;0,06;15.010,10;15.000,20;15.000,20\n"
        "Tesouro IPCA+;15/05/2035;30/11/2026;7,1;7,2;2.100,00;2.090,00;2.090,00\n"
        "Tesouro Prefixado;01/01/2020;30/12/2019;0;0;0,00;999,00;999,00\n"  # vencido
    ).encode("latin-1")
    linhas = fontes.parse_tesouro(csv, [SELIC], desde=date(2026, 11, 1))
    ultimas = {(c, d) for c, d, _, _ in linhas}
    assert (f"tesouro:{SELIC}", date(2026, 11, 27)) in ultimas  # histórico (está na carteira)
    assert (f"tesouro:{SELIC}", date(2026, 11, 30)) in ultimas
    assert ("tesouro:Tesouro IPCA+|2035-05-15", date(2026, 11, 30)) in ultimas
    assert not any("2020-01-01" in c for c, *_ in linhas)  # título vencido fica de fora
    sel = next(x for x in linhas if x[0] == f"tesouro:{SELIC}" and x[1] == date(2026, 11, 30))
    assert (sel[2], sel[3]) == (Decimal("15010.10"), Decimal("15000.20"))


def test_parse_coingecko_sem_float():
    assert fontes.parse_coingecko(b'{"bitcoin":{"brl":337735.12}}') == {
        "bitcoin": Decimal("337735.12")
    }


def test_atualizacao_com_fontes_falsas(conn_seed):
    chamadas = {}

    def cdi(inicio, fim):
        chamadas["cdi"] = (inicio, fim)
        return [(d, TAXA) for d in dias_uteis(HOJE, 3)]

    def tesouro(codigos, desde):
        return [(f"tesouro:{SELIC}", HOJE, Decimal("15000"), Decimal("14990"))]

    def cripto_quebrado(ids):
        raise TimeoutError

    investimentos.obter_ou_criar(conn_seed, investimentos.interpretar_ativo(conn_seed, "btc"))
    r = atualizacao.atualizar(
        conn_seed,
        date(2026, 12, 5),
        atualizacao.Fontes(cdi=cdi, tesouro=tesouro, cripto=cripto_quebrado),
    )
    assert r["cdi"] == 3 and r["tesouro"] == 1
    assert r["cripto_erro"] == "TimeoutError"  # uma fonte falhar não derruba as outras
    assert chamadas["cdi"][1] == date(2026, 12, 5)
    # segunda rodada só pede o que falta
    atualizacao.atualizar(
        conn_seed,
        date(2026, 12, 5),
        atualizacao.Fontes(cdi=cdi, tesouro=tesouro, cripto=lambda ids: {}),
    )
    assert chamadas["cdi"][0] == dias_uteis(HOJE, 3)[-1] + timedelta(days=1)


# --- bot --------------------------------------------------------------------------------------


def test_bot_investi_investimentos_e_desfazer(ctx, conn_seed):
    com_cdi(conn_seed, n=1)
    texto, _ = comando(ctx, h.investi_cmd, "caixinha", "500")
    assert "Aplicado R$ 500,00 em Caixinha Nubank" in texto

    investimentos.salvar_cotacoes(conn_seed, [("cripto:bitcoin", HOJE, None, Decimal("400000"))])
    texto, _ = comando(ctx, h.investi_cmd, "btc", "200", "0,0006")
    assert "Bitcoin (novo ativo)" in texto and "R$ 240,00" in texto

    texto, _ = comando(ctx, h.investimentos_cmd)
    assert "Caixinha Nubank" in texto and "100% do CDI" in texto and "Bitcoin" in texto
    assert "CDI:" in texto and "Total" in texto

    texto, _ = comando(ctx, h.saldo_cmd)
    assert "Bitcoin: R$ 240" in texto  # /saldo mostra o valor atual do investimento

    # desfazer a compra de bitcoin apaga a quantidade junto (ON DELETE CASCADE)
    ult = lancamentos.ultimo(conn_seed)
    lancamentos.excluir(conn_seed, ult["id"])
    assert conn_seed.execute("SELECT COUNT(*) FROM quantidades").fetchone()[0] == 0


def test_bot_resgatei_e_erros(ctx, conn_seed):
    texto, _ = comando(ctx, h.resgatei_cmd, "caixinha", "100")
    assert "Resgatado R$ 100,00 de Caixinha Nubank" in texto
    texto, _ = comando(ctx, h.resgatei_cmd, "btc", "100")
    assert "não tem Bitcoin" in texto
    texto, _ = comando(ctx, h.investi_cmd, "acoes", "100")
    assert "Não reconheci" in texto
    texto, _ = comando(ctx, h.investi_cmd)
    assert "Use: /investi" in texto


def test_bot_saldo_real(ctx, conn_seed):
    com_cdi(conn_seed, n=5)
    ctx.bot_data["hoje"] = lambda: date(2026, 12, 8)
    texto, _ = comando(ctx, h.saldo_real_cmd, "caixinha", "3.010,00")
    assert "ajustado para R$ 3.010,00" in texto and "estimava R$ 3.007,51" in texto
    p = investimentos.posicao(conn_seed, caixinha(conn_seed), date(2026, 12, 8))
    assert p.valor_bruto_centavos == 301000
