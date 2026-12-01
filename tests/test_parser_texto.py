from datetime import date

import pytest

from app.parsers.texto import extrair_data, extrair_valor, extrair_valores, interpretar

HOJE = date(2026, 12, 1)


@pytest.mark.parametrize(
    ("texto", "centavos"),
    [
        ("45", 4500),
        ("45,90", 4590),
        ("45.90", 4590),
        ("R$ 45,90", 4590),
        ("r$45,9", 4590),
        ("gastei 1.234,56 no mercado", 123456),
        ("aluguel 1.200", 120000),
        ("uber 23 ontem", 2300),
        ("farmácia 32,50 28/11", 3250),
        ("almoço 25 reais", 2500),
    ],
)
def test_valor(texto, centavos):
    assert extrair_valor(texto) == centavos


@pytest.mark.parametrize("texto", ["mercado", "uber 20 ou 30", "28/11", "comprei 2x 30", "0"])
def test_valor_ausente_ou_ambiguo(texto):
    assert extrair_valor(texto) is None


def test_datas_nao_viram_valor():
    assert extrair_valores("cinema 40 dia 28/11/2026") == [4000]


@pytest.mark.parametrize(
    ("texto", "esperada"),
    [
        ("mercado 50", HOJE),
        ("mercado 50 hoje", HOJE),
        ("mercado 50 ontem", date(2026, 11, 30)),
        ("mercado 50 anteontem", date(2026, 11, 29)),
        ("mercado 50 28/11", date(2026, 11, 28)),
        ("mercado 50 28/11/25", date(2025, 11, 28)),
        ("mercado 50 31/02", HOJE),  # data inválida -> hoje
    ],
)
def test_data(texto, esperada):
    assert extrair_data(texto, HOJE) == esperada


def test_data_futura_sem_ano_e_do_ano_passado():
    assert extrair_data("pizza 60 30/12", date(2027, 1, 2)) == date(2026, 12, 30)


def test_aceite_fase2():
    r = interpretar("gastei 45,90 no mercado", HOJE)
    assert r.tipo == "gasto"
    assert r.valor_centavos == 4590
    assert r.categoria == "alimentacao"
    assert r.categoria_detectada
    assert r.descricao == "mercado"
    assert r.data == HOJE


@pytest.mark.parametrize(
    ("texto", "categoria", "descricao"),
    [
        ("Almoço 25", "alimentacao", "Almoço"),
        ("uber 23 ontem", "transporte", "uber"),
        ("paguei 32,50 na farmácia", "saude", "farmácia"),
        ("cinema com a galera 40", "lazer", "cinema com a galera"),
        ("presente pra mãe 80", "outros", "presente pra mãe"),
    ],
)
def test_categoria_e_descricao(texto, categoria, descricao):
    r = interpretar(texto, HOJE)
    assert r.categoria == categoria
    assert r.descricao == descricao


def test_categoria_nao_reconhecida():
    r = interpretar("presente 80", HOJE)
    assert r.categoria == "outros"
    assert r.categoria_detectada is False


def test_renda():
    r = interpretar("recebi 300 do freela", HOJE)
    assert r.tipo == "renda"
    assert r.categoria is None
    assert r.valor_centavos == 30000


def test_sem_valor():
    assert interpretar("fui ao mercado", HOJE) is None
