from decimal import Decimal

import pytest

from app.services.dinheiro import dividir_arredondando_para_cima, formatar, reais_para_centavos


@pytest.mark.parametrize(
    ("entrada", "esperado"),
    [
        ("45", 4500),
        ("45,90", 4590),
        ("45.90", 4590),
        ("R$ 45,90", 4590),
        ("1.234,56", 123456),
        ("0,1", 10),
        (2400, 240000),
        (Decimal("0.005"), 1),
    ],
)
def test_reais_para_centavos(entrada, esperado):
    assert reais_para_centavos(entrada) == esperado


def test_float_e_recusado():
    with pytest.raises(TypeError):
        reais_para_centavos(45.9)


def test_valor_invalido():
    with pytest.raises(ValueError):
        reais_para_centavos("abc")


def test_formatar():
    assert formatar(92000) == "920"
    assert formatar(240000) == "2.400"
    assert formatar(4590, simbolo=True) == "R$ 45,90"
    assert formatar(2500, simbolo=True, centavos_sempre=True) == "R$ 25,00"
    assert formatar(-38000) == "−380"


def test_divisao_para_cima():
    assert dividir_arredondando_para_cima(200000, 2) == 100000
    assert dividir_arredondando_para_cima(10, 3) == 4
    assert dividir_arredondando_para_cima(0, 3) == 0
