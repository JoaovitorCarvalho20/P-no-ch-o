"""Página Caixinha: progresso até a meta, aportes e previsão de data."""

from __future__ import annotations

import streamlit as st

from app.panel import comum as c
from app.panel.paginas.lancamentos import tabela_lancamentos
from app.services import relatorios
from app.services.carteiras import CAIXINHA
from app.services.periodo import mes_de, nome_mes
from app.services.resumo import resumo_mes


def render() -> None:
    conn, hoje = c.conexao(), c.hoje()
    mes = mes_de(hoje)
    rs = resumo_mes(conn, mes, hoje)
    c.cabecalho("Caixinha", "valores em R$")

    if rs.meta is None:
        st.info("Nenhuma meta ativa para a caixinha.")
        return
    m = rs.meta
    prev = relatorios.previsao_meta(conn, hoje)

    c.bloco(
        c.h2(f"{m.nome} · até {m.data_alvo:%d/%m/%Y}") + '<div class="pnc-linha">'
        f'<div><span class="pnc-valor">{c.r(m.saldo_atual_centavos)}</span> '
        f'<span class="pnc-sub">de {c.r(m.valor_alvo_centavos)}</span></div>'
        f'<div class="pnc-sub">{m.saldo_atual_centavos * 100 // m.valor_alvo_centavos}%</div>'
        "</div>" + c.barra(m.saldo_atual_centavos / m.valor_alvo_centavos)
    )

    if prev:
        origem = "aporte planejado" if prev.ritmo_e_planejado else "média dos últimos aportes"
        no_prazo = prev.mes_previsto <= mes_de(m.data_alvo)
        previsao = c.card(
            "Previsão",
            nome_mes(prev.mes_previsto),
            f"{c.r(prev.ritmo_mensal_centavos)}/mês ({origem})",
            "ok" if no_prazo else "warn",
        )
    else:
        previsao = c.card("Previsão", "Meta batida", "", "ok")

    c.grade(
        c.card("Falta", c.r(m.falta_centavos), f"{m.meses_restantes} meses até o prazo"),
        c.card("Aporte do mês", c.r(rs.aporte_planejado_centavos), "necessário para o prazo"),
        c.card(
            "Aportado no mês",
            c.r(rs.aporte_realizado_centavos),
            nome_mes(mes),
            "ok" if rs.aporte_realizado_centavos >= rs.aporte_planejado_centavos else "",
        ),
        previsao,
    )
    st.caption("Registre aportes pelo bot com /aporte valor.")

    st.markdown(c.h2("Aportes e resgates"), unsafe_allow_html=True)
    movimentos = relatorios.movimentos_carteira(conn, CAIXINHA, limite=50)
    if movimentos:
        tabela_lancamentos(movimentos, carteira=False)
    else:
        st.info("Nenhum aporte registrado ainda.")
