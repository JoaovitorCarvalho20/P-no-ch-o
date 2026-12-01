"""Página Tendência: gastos variáveis por mês, por categoria e comparação com a média."""

from __future__ import annotations

import altair as alt
import pandas as pd
import streamlit as st

from app.panel import comum as c
from app.parsers.texto import CATEGORIAS
from app.services import relatorios
from app.services.periodo import nome_mes, primeiro_dia, ultimo_dia
from app.services.resumo import resumo_mes


def render() -> None:
    conn, hoje, mes = c.conexao(), c.hoje(), c.mes_selecionado()
    c.cabecalho("Tendência", f"até {nome_mes(mes)} · valores em R$")

    n = st.segmented_control("Período", [3, 6, 12], default=6, format_func=lambda x: f"{x} meses")
    rs = resumo_mes(conn, mes, hoje)
    dados = relatorios.variaveis_por_mes(conn, mes, n or 6)
    st.markdown(c.h2("Gastos variáveis do salário por mês"), unsafe_allow_html=True)
    st.altair_chart(
        c.grafico_tendencia(dados, rs.limite_variavel_centavos), use_container_width=True
    )

    meses_com_gasto = [v for _, v in dados if v > 0]
    media = sum(meses_com_gasto) // len(meses_com_gasto) if meses_com_gasto else 0
    c.grade(
        c.card("Este mês", c.r(rs.gastos_variaveis_mes_centavos)),
        c.card("Média do período", c.r(media), "meses com gastos"),
        c.card("Limite", c.r(rs.limite_variavel_centavos), "sem comprometer o aporte"),
    )

    st.markdown(c.h2("Por categoria (salário + VA)"), unsafe_allow_html=True)
    atual = relatorios.por_categoria(conn, primeiro_dia(mes), ultimo_dia(mes))
    media_cat = relatorios.media_por_categoria(conn, mes)
    if not atual and not media_cat:
        st.info("Sem gastos variáveis registrados ainda. Os lançamentos do bot aparecem aqui.")
        return

    cats = sorted(set(atual) | set(media_cat), key=lambda k: -atual.get(k, 0))
    df = pd.DataFrame(
        {
            "Categoria": [CATEGORIAS.get(k, k) for k in cats],
            "valor": [atual.get(k, 0) / 100 for k in cats],
            "rotulo": [c.r(atual.get(k, 0)) for k in cats],
        }
    )
    grafico = (
        alt.Chart(df)
        .mark_bar(cornerRadiusEnd=6, color=c.COR["acc"])
        .encode(
            x=alt.X(
                "valor:Q",
                title=None,
                axis=alt.Axis(labelColor=c.COR["mut"], gridColor=c.COR["line"]),
            ),
            y=alt.Y("Categoria:N", sort=None, title=None, axis=alt.Axis(labelColor=c.COR["txt"])),
            tooltip=[alt.Tooltip("Categoria:N"), alt.Tooltip("rotulo:N", title="R$")],
        )
        .properties(height=max(120, 34 * len(cats)))
        .configure_view(strokeWidth=0)
    )
    st.altair_chart(grafico, use_container_width=True)

    def diferenca(k: str) -> str:
        d = atual.get(k, 0) - media_cat.get(k, 0)
        return ("+" if d > 0 else "") + c.r(d) if d else "="

    tabela = pd.DataFrame(
        {
            "Categoria": [CATEGORIAS.get(k, k) for k in cats],
            "Este mês": [c.r(atual.get(k, 0)) for k in cats],
            "Média 3 meses": [c.r(media_cat.get(k, 0)) for k in cats],
            "Diferença": [diferenca(k) for k in cats],
        }
    )
    st.dataframe(tabela, hide_index=True, use_container_width=True)
