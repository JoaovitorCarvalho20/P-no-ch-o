from datetime import date

import pytest

from app.services import fixos, lancamentos
from app.services.fixos import FixoInexistente, FixoJaPago
from tests.conftest import HOJE


def test_gera_pendentes_idempotente(conn_seed):
    assert fixos.gerar_mes(conn_seed, "2026-12") == 5
    assert fixos.gerar_mes(conn_seed, "2026-12") == 0
    assert {f.status for f in fixos.do_mes(conn_seed, "2026-12")} == {"pendente"}


def test_virada_de_mes_gera_novos_pendentes(conn_seed):
    fixos.pagar(conn_seed, fixos.buscar_por_nome(conn_seed, "claude")["id"], HOJE)
    janeiro = fixos.do_mes(conn_seed, "2027-01")
    assert len(janeiro) == 5
    assert {f.status for f in janeiro} == {"pendente"}


def test_pagar_usa_custo_do_usuario(conn_seed):
    alura = fixos.buscar_por_nome(conn_seed, "alura")
    lid = fixos.pagar(conn_seed, alura["id"], HOJE)
    lanc = lancamentos.obter(conn_seed, lid)
    assert lanc["valor_centavos"] == 6000
    assert lanc["categoria"] == "fixo"
    status = {f.nome: f.status for f in fixos.do_mes(conn_seed, "2026-12")}
    assert status["Alura"] == "pago"
    with pytest.raises(FixoJaPago):
        fixos.pagar(conn_seed, alura["id"], HOJE)


def test_pagou_outro(conn_seed):
    contas = fixos.buscar_por_nome(conn_seed, "contas")
    lid = fixos.pagou_outro(conn_seed, contas["id"], HOJE, "Pai")
    assert lancamentos.obter(conn_seed, lid)["pagador"] == "pai"
    status = {f.nome: f.status for f in fixos.do_mes(conn_seed, "2026-12")}
    assert status["Contas de casa"] == "pago_outro"


def test_desfazer_pagamento_volta_para_pendente(conn_seed):
    jj = fixos.buscar_por_nome(conn_seed, "jiu")
    lid = fixos.pagar(conn_seed, jj["id"], HOJE)
    lancamentos.excluir(conn_seed, lid)
    status = {f.nome: f.status for f in fixos.do_mes(conn_seed, "2026-12")}
    assert status["Jiu-jítsu"] == "pendente"


def test_atrasados(conn_seed):
    # todos vencem dia 1 no seed
    assert fixos.atualizar_atrasados(conn_seed, date(2026, 12, 1)) == []
    fixos.pagar(conn_seed, fixos.buscar_por_nome(conn_seed, "claude")["id"], date(2026, 12, 1))
    novos = fixos.atualizar_atrasados(conn_seed, date(2026, 12, 2))
    assert len(novos) == 4 and "Claude" not in {f.nome for f in novos}
    # não repete o aviso
    assert fixos.atualizar_atrasados(conn_seed, date(2026, 12, 20)) == []


def test_sem_vencimento_nunca_atrasa(conn_seed):
    jj = fixos.buscar_por_nome(conn_seed, "jiu")
    fixos.salvar(conn_seed, fixo_id=jj["id"], nome=jj["nome"], valor_total_centavos=10000,
                 dia_vencimento=None)
    novos = fixos.atualizar_atrasados(conn_seed, date(2026, 12, 20))
    assert "Jiu-jítsu" not in {f.nome for f in novos}


def test_pagar_atrasado_e_reembolso(conn_seed):
    fixos.atualizar_atrasados(conn_seed, date(2026, 12, 5))
    alura = fixos.buscar_por_nome(conn_seed, "alura")
    fixos.pagar(conn_seed, alura["id"], date(2026, 12, 5))
    item = next(f for f in fixos.do_mes(conn_seed, "2026-12") if f.nome == "Alura")
    assert item.status == "pago" and item.aguarda_reembolso
    fixos.marcar_reembolso_enviado(conn_seed, alura["id"], "2026-12")
    item = next(f for f in fixos.do_mes(conn_seed, "2026-12") if f.nome == "Alura")
    assert not item.aguarda_reembolso


def test_vencimento_31_em_fevereiro(conn_seed):
    jj = fixos.buscar_por_nome(conn_seed, "jiu")
    fixos.salvar(conn_seed, fixo_id=jj["id"], nome=jj["nome"], valor_total_centavos=10000,
                 dia_vencimento=31)
    venc = {f.nome: f.vencimento for f in fixos.do_mes(conn_seed, "2027-02")}
    assert venc["Jiu-jítsu"] == date(2027, 2, 28)


def test_busca_ambigua(conn_seed):
    with pytest.raises(FixoInexistente):
        fixos.buscar_por_nome(conn_seed, "e")  # casa vários
