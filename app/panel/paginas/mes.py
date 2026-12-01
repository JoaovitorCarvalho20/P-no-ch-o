"""Página Mês: o resumo do protótipo (cards, meta, VA, distribuição do salário, tendência)."""

from __future__ import annotations

from html import escape

import streamlit as st

from app.panel import comum as c
from app.services import fixos, relatorios
from app.services.periodo import nome_mes
from app.services.resumo import resumo_mes


def render() -> None:
    conn, hoje, mes = c.conexao(), c.hoje(), c.mes_selecionado()
    rs = resumo_mes(conn, mes, hoje)
    c.cabecalho("Meu mês", f"{nome_mes(mes)} · valores em R$")

    if rs.alerta_folga_negativa:
        st.warning("A folga ficou negativa: o aporte possível foi reduzido.", icon="⚠️")

    nomes_fixos = ", ".join(f.nome for f in fixos.do_mes(conn, mes) if f.status != "pago_outro")
    ritmo = (
        c.card(
            "Ritmo diário",
            c.r(rs.ritmo_diario_centavos),
            f"{rs.dias_restantes} dias restantes",
            "bad" if rs.ritmo_diario_centavos < 0 else "",
        )
        if rs.ritmo_diario_centavos is not None
        else ""
    )
    c.grade(
        c.card(
            "Salário líquido",
            c.r(rs.renda_centavos),
            "previsto" if rs.renda_e_prevista else "recebido no mês",
        ),
        c.card("Gastos fixos", c.r(rs.fixos_meu_centavos), nomes_fixos),
        c.card("Pode investir", c.r(rs.pode_investir_centavos), "meta de aporte do mês", "ok"),
        c.card(
            "Folga do mês",
            c.r(rs.folga_centavos),
            "para lazer e imprevistos",
            c.classe_folga(rs.folga_centavos, rs.renda_centavos),
        ),
        ritmo,
    )

    # Meta da caixinha
    if rs.meta:
        m = rs.meta
        prev = relatorios.previsao_meta(conn, hoje)
        texto_prev = (
            f"Tendência: aportando {c.r(prev.ritmo_mensal_centavos)} por mês, a meta fecha em "
            f"{nome_mes(prev.mes_previsto).lower()}."
            if prev
            else "Meta atingida. 🎉"
        )
        c.bloco(
            c.h2(f"Meta da caixinha · até {m.data_alvo:%d/%m/%Y}") + '<div class="pnc-linha">'
            f'<div><span class="pnc-valor">{c.r(m.saldo_atual_centavos)}</span> '
            f'<span class="pnc-sub">de {c.r(m.valor_alvo_centavos)}</span></div>'
            f'<div class="pnc-sub">faltam {c.r(m.falta_centavos)} · '
            f"~{c.r(rs.aporte_planejado_centavos)} por mês</div></div>"
            + c.barra(m.saldo_atual_centavos / m.valor_alvo_centavos)
            + c.nota(texto_prev)
        )

    # VA e variável
    va = relatorios.situacao_va(conn, mes, hoje)
    recarga = va.recarga_centavos or 0
    sub_va = f"saldo atual · de {c.r(recarga)} mensais" if recarga else "saldo atual"
    cor_va = c.COR["bad"] if va.abaixo_do_alerta else c.COR["ok"]
    nota_va = (
        "Saldo abaixo do alerta: segure os gastos no VA."
        if va.abaixo_do_alerta
        else "Use no mercado e restaurante para não tirar do salário."
    )
    limite = rs.limite_variavel_centavos
    gasto_var = rs.gastos_variaveis_mes_centavos
    cor_var = c.COR["bad"] if gasto_var > limite else c.COR["acc"]
    c.grade(
        c.card(
            "VA Swile",
            c.r(va.saldo_centavos),
            sub_va,
            extra=c.barra(va.saldo_centavos / recarga if recarga else 1, cor_va) + c.nota(nota_va),
        ),
        c.card(
            "Gasto variável",
            c.r(gasto_var),
            f"previsto {c.r(rs.variavel_previsto_centavos)} · limite {c.r(limite)}",
            "bad" if gasto_var > limite else "",
            extra=c.barra(gasto_var / limite if limite > 0 else 1, cor_var),
        ),
    )

    # Distribuição do salário
    linhas = relatorios.distribuicao_salario(conn, rs)
    corpo = "".join(
        f"<tr><td>{escape(rotulo)}</td><td>{c.r(v) if v >= 0 else '− ' + c.r(-v)}</td></tr>"
        for rotulo, v in linhas
    )
    cls = c.classe_folga(rs.folga_centavos, rs.renda_centavos)
    corpo += (
        f'<tr class="total"><td>Sobra para lazer e imprevistos</td>'
        f'<td class="pnc-{cls}">{c.r(rs.folga_centavos)}</td></tr>'
    )
    c.bloco(c.h2("Como o salário é distribuído") + f'<table class="pnc-tabela">{corpo}</table>')

    # Tendência
    st.markdown(c.h2("Tendência de gastos variáveis"), unsafe_allow_html=True)
    st.altair_chart(
        c.grafico_tendencia(relatorios.variaveis_por_mes(conn, mes, 4), limite),
        use_container_width=True,
    )
    st.caption(
        "Linha amarela: limite para não comprometer o aporte. Barras vermelhas passaram dele."
    )
