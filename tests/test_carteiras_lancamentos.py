from datetime import date

import pytest

from app.services import carteiras, lancamentos
from app.services.lancamentos import LancamentoDuplicado, carteira_padrao
from tests.conftest import HOJE


def test_saldos_iniciais(conn_seed):
    s = carteiras.saldos(conn_seed, HOJE)
    assert s == {"salario": 0, "va_swile": 120000, "caixinha": 300000}


def test_alimentacao_vai_para_o_va(conn_seed):
    assert carteira_padrao("gasto", "alimentacao") == "va_swile"
    assert carteira_padrao("gasto", "transporte") == "salario"
    assert carteira_padrao("aporte", None) == "caixinha"

    lid = lancamentos.lancar(
        conn_seed, data=HOJE, valor_centavos=4590, tipo="gasto",
        categoria="alimentacao", origem="texto",
    )
    assert lancamentos.obter(conn_seed, lid)["carteira"] == "va_swile"
    assert carteiras.saldo(conn_seed, "va_swile", HOJE) == 120000 - 4590


def test_aporte_transfere_do_salario_para_caixinha(conn_seed):
    lancamentos.lancar(conn_seed, data=HOJE, valor_centavos=240000, tipo="renda",
                       carteira="salario", origem="texto")
    lancamentos.lancar(conn_seed, data=HOJE, valor_centavos=100000, tipo="aporte",
                       origem="texto")
    assert carteiras.saldo(conn_seed, "caixinha", HOJE) == 400000
    assert carteiras.saldo(conn_seed, "salario", HOJE) == 140000

    lancamentos.lancar(conn_seed, data=HOJE, valor_centavos=20000, tipo="resgate",
                       origem="texto")
    assert carteiras.saldo(conn_seed, "caixinha", HOJE) == 380000
    assert carteiras.saldo(conn_seed, "salario", HOJE) == 160000


def test_gasto_pago_por_outro_nao_reduz_saldo(conn_seed):
    lancamentos.lancar(conn_seed, data=HOJE, valor_centavos=5000, tipo="gasto",
                       categoria="alimentacao", pagador="pai", origem="texto")
    assert carteiras.saldo(conn_seed, "va_swile", HOJE) == 120000


def test_lancamento_anterior_ao_saldo_informado_e_ignorado(conn_seed):
    lancamentos.lancar(conn_seed, data=date(2026, 11, 20), valor_centavos=5000,
                       tipo="gasto", categoria="alimentacao", origem="texto")
    assert carteiras.saldo(conn_seed, "va_swile", HOJE) == 120000


def test_saldo_informado_no_mesmo_dia_nao_conta_duas_vezes(conn_seed):
    lancamentos.lancar(conn_seed, data=HOJE, valor_centavos=5000, tipo="gasto",
                       categoria="alimentacao", origem="texto")
    carteiras.informar_saldo(conn_seed, "va_swile", HOJE, 115000)  # já inclui os 50
    assert carteiras.saldo(conn_seed, "va_swile", HOJE) == 115000
    lancamentos.lancar(conn_seed, data=HOJE, valor_centavos=1000, tipo="gasto",
                       categoria="alimentacao", origem="texto")
    assert carteiras.saldo(conn_seed, "va_swile", HOJE) == 114000


def test_duplicata_por_hash(conn_seed):
    kw = dict(data=HOJE, valor_centavos=1000, tipo="gasto", origem="foto",
              hash_comprovante="abc")
    primeiro = lancamentos.lancar(conn_seed, **kw)
    with pytest.raises(LancamentoDuplicado) as e:
        lancamentos.lancar(conn_seed, **{**kw, "origem": "pdf"})
    assert e.value.existente["id"] == primeiro


def test_validacoes(conn_seed):
    with pytest.raises(ValueError):
        lancamentos.lancar(conn_seed, data=HOJE, valor_centavos=0, tipo="gasto",
                           origem="texto")
    with pytest.raises(TypeError):
        lancamentos.lancar(conn_seed, data=HOJE, valor_centavos=10.5, tipo="gasto",
                           origem="texto")
    with pytest.raises(ValueError):
        lancamentos.lancar(conn_seed, data=HOJE, valor_centavos=100, tipo="aporte",
                           carteira="salario", origem="texto")


def test_desfazer_ultimo(conn_seed):
    lancamentos.lancar(conn_seed, data=HOJE, valor_centavos=100, tipo="gasto", origem="texto")
    ult = lancamentos.lancar(conn_seed, data=HOJE, valor_centavos=200, tipo="gasto",
                             origem="texto")
    assert lancamentos.ultimo(conn_seed)["id"] == ult
    lancamentos.excluir(conn_seed, ult)
    assert lancamentos.ultimo(conn_seed)["valor_centavos"] == 100
