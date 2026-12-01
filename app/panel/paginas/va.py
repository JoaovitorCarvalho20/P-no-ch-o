"""Página VA: saldo, uso no mês e alerta de limite."""

from __future__ import annotations

import streamlit as st

from app.panel import comum as c
from app.panel.paginas.lancamentos import tabela_lancamentos
from app.services import relatorios
from app.services.carteiras import VA
from app.services.periodo import nome_mes


def render() -> None:
    conn, hoje, mes = c.conexao(), c.hoje(), c.mes_selecionado()
    c.cabecalho("VA Swile", f"{nome_mes(mes)} · valores em R$")
    va = relatorios.situacao_va(conn, mes, hoje)

    if va.abaixo_do_alerta:
        st.warning(f"Saldo do VA abaixo do alerta de {c.brl(va.alerta_centavos)}.", icon="⚠️")

    recarga = va.recarga_centavos or 0
    c.grade(
        c.card(
            "Saldo",
            c.r(va.saldo_centavos),
            "disponível agora",
            "bad" if va.abaixo_do_alerta else "ok",
            extra=c.barra(va.saldo_centavos / recarga if recarga else 1),
        ),
        c.card(
            "Usado no mês",
            c.r(va.gasto_mes_centavos),
            f"de {c.r(recarga)} de recarga" if recarga else "",
        ),
        c.card("Alerta", c.r(va.alerta_centavos or 0), "avisa abaixo deste saldo"),
    )
    st.caption(
        "Regras de validade e saque do VA não são assumidas pelo sistema: confira no app da Swile."
    )

    st.markdown(c.h2("Últimos movimentos"), unsafe_allow_html=True)
    movimentos = relatorios.movimentos_carteira(conn, VA, limite=30)
    if movimentos:
        tabela_lancamentos(movimentos, carteira=False)
    else:
        st.info("Nenhum movimento no VA ainda.")
