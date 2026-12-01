from datetime import date

import pytest

from app.parsers.numeros import fala_para_digitos
from app.parsers.texto import candidatos_valor, interpretar


@pytest.mark.parametrize(
    ("fala", "esperado"),
    [
        ("almoço, vinte e cinco reais", "almoço, 25 reais"),
        ("uber vinte e três", "uber 23"),
        ("mercado cento e vinte", "mercado 120"),
        ("mercado cem reais", "mercado 100 reais"),
        ("aluguel mil e duzentos", "aluguel 1200"),
        ("dois mil e quinhentos", "2500"),
        ("mil duzentos e trinta", "1230"),
        ("quarenta e cinco reais e noventa centavos", "45,90"),
        ("quarenta e cinco e noventa", "45,90"),
        ("quarenta e cinco com noventa", "45,90"),
        ("trinta reais e cinco centavos", "30,05"),
        ("sessenta ou setenta", "60 ou 70"),
        ("um café cinco reais", "um café 5 reais"),
        ("um real de bala", "1 real de bala"),
        ("Farmácia, 32,50.", "Farmácia, 32,50."),  # já em dígitos: não mexe
        ("quinze reais.", "15 reais."),
    ],
)
def test_fala_para_digitos(fala, esperado):
    assert fala_para_digitos(fala) == esperado


def test_aceite_fase3_valor():
    r = interpretar(fala_para_digitos("almoço, vinte e cinco reais"), date(2026, 12, 1))
    assert r.valor_centavos == 2500
    assert r.categoria == "alimentacao"
    assert r.descricao == "almoço"


def test_aceite_fase3_ambiguo():
    texto = fala_para_digitos("mercado sessenta ou setenta")
    assert interpretar(texto, date(2026, 12, 1)) is None
    assert candidatos_valor(texto) == [6000, 7000]
