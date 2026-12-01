"""Página Investimentos: meta da caixinha, posição de cada ativo e divisão da carteira."""

from __future__ import annotations

from html import escape

import altair as alt
import pandas as pd
import streamlit as st

from app.panel import comum as c
from app.panel.paginas.lancamentos import tabela_lancamentos
from app.services import investimentos, relatorios
from app.services.periodo import mes_de, nome_mes
from app.services.resumo import resumo_mes

ICONE = {"cdi": "🏦", "tesouro": "🇧🇷", "cripto": "🪙"}


def _meta(conn, hoje) -> None:
    mes = mes_de(hoje)
    rs = resumo_mes(conn, mes, hoje)
    if rs.meta is None:
        return
    m = rs.meta
    prev = relatorios.previsao_meta(conn, hoje)
    c.bloco(
        c.h2(f"{m.nome} · até {m.data_alvo:%d/%m/%Y}") + '<div class="pnc-linha">'
        f'<div><span class="pnc-valor">{c.r(m.saldo_atual_centavos)}</span> '
        f'<span class="pnc-sub">de {c.r(m.valor_alvo_centavos)}</span></div>'
        f'<div class="pnc-sub">{m.saldo_atual_centavos * 100 // m.valor_alvo_centavos}%</div>'
        "</div>"
        + c.barra(m.saldo_atual_centavos / m.valor_alvo_centavos)
        + c.nota("Inclui o rendimento do CDI.")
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


def _pct(p) -> str:
    return "" if p is None else f"{'+' if p >= 0 else ''}{str(p).replace('.', ',')}%"


def render() -> None:
    conn, hoje = c.conexao(), c.hoje()
    c.cabecalho("Investimentos", "valores em R$ · rendimento calculado com índices oficiais")
    posicoes = investimentos.posicoes(conn, hoje)

    if posicoes:
        aplicado = sum(p.investido_centavos for p in posicoes)
        bruto = sum(p.valor_bruto_centavos for p in posicoes)
        liquido = sum(p.valor_liquido_centavos for p in posicoes)
        cdi = investimentos.taxa_cdi_anual(conn)
        c.grade(
            c.card("Patrimônio", c.r(bruto), f"líquido estimado {c.r(liquido)}"),
            c.card("Aplicado", c.r(aplicado)),
            c.card("Rendimento", c.r(bruto - aplicado), "", "ok" if bruto >= aplicado else "bad"),
            c.card(
                "CDI",
                f"{str(cdi[1]).replace('.', ',')}% a.a." if cdi else "—",
                f"dado de {cdi[0]:%d/%m}" if cdi else "aguardando o Banco Central",
            ),
        )

    _meta(conn, hoje)

    if not posicoes:
        st.info(
            "Nenhum investimento. Pelo bot: /investi caixinha 500 · /investi tesouro selic "
            "2029 1000 · /investi btc 200"
        )
        return

    st.markdown(c.h2("Posição por ativo"), unsafe_allow_html=True)
    for p in posicoes:
        detalhe = (
            f"{p.percentual_cdi.normalize():f}% do CDI"
            if p.tipo == "cdi" and p.percentual_cdi
            else (f"{str(p.quantidade.normalize()).replace('.', ',')} un." if p.quantidade else "")
        )
        ref = f" · cotação de {p.referencia:%d/%m}" if p.referencia and p.tipo != "cdi" else ""
        ir = f" · IR estimado {c.r(p.ir_estimado_centavos)}" if p.ir_estimado_centavos else ""
        cls = "ok" if p.rendimento_centavos >= 0 else "bad"
        avisos = "".join(c.nota(f"⚠️ {a}") for a in p.avisos)
        c.bloco(
            f'<div class="pnc-linha"><div><b>{ICONE.get(p.tipo, "•")} {escape(p.nome)}</b> '
            f'<span class="pnc-sub">{escape(detalhe)}</span></div>'
            f'<div class="pnc-valor">{c.r(p.valor_bruto_centavos)}</div></div>'
            f'<div class="pnc-sub">aplicado {c.r(p.investido_centavos)} · rendimento '
            f'<span class="pnc-{cls}">{c.r(p.rendimento_centavos)} '
            f"{_pct(p.rendimento_percentual)}</span>{ir}{ref}</div>{avisos}"
        )

    if len(posicoes) > 1 and sum(p.valor_bruto_centavos for p in posicoes) > 0:
        st.markdown(c.h2("Divisão da carteira"), unsafe_allow_html=True)
        df = pd.DataFrame(
            {
                "Ativo": [p.nome for p in posicoes],
                "valor": [p.valor_bruto_centavos / 100 for p in posicoes],
                "rotulo": [c.r(p.valor_bruto_centavos) for p in posicoes],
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
                y=alt.Y("Ativo:N", sort="-x", title=None, axis=alt.Axis(labelColor=c.COR["txt"])),
                tooltip=[alt.Tooltip("Ativo:N"), alt.Tooltip("rotulo:N", title="R$")],
            )
            .properties(height=max(100, 40 * len(posicoes)))
            .configure_view(strokeWidth=0)
        )
        st.altair_chart(grafico, use_container_width=True)

    st.caption(
        "IR estimado pela tabela regressiva (22,5% a 15% conforme o prazo de cada aplicação); "
        "cripto sem IR estimado (isenção até R$ 35 mil de vendas por mês)."
    )
    st.markdown(c.h2("Aplicações e resgates"), unsafe_allow_html=True)
    movimentos = [m for p in posicoes for m in relatorios.movimentos_carteira(conn, p.carteira, 50)]
    movimentos.sort(key=lambda r: (r["data"], r["id"]), reverse=True)
    if movimentos:
        tabela_lancamentos(movimentos[:60])
    else:
        st.info("Nenhuma aplicação registrada ainda.")
