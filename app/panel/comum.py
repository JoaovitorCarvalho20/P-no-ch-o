"""Peças compartilhadas do painel: conexão, data, seletor de mês, estilos e componentes."""

from __future__ import annotations

import sqlite3
from datetime import date
from html import escape

import altair as alt
import pandas as pd
import streamlit as st

from app.config import load_settings
from app.db import conectar, migrar
from app.services.dinheiro import formatar
from app.services.periodo import mes_de, nome_mes, somar_meses

# Cores do protótipo (index.html)
COR = {
    "bg": "#0f1115",
    "card": "#181b22",
    "txt": "#e8eaf0",
    "mut": "#8b91a1",
    "ok": "#3ecf8e",
    "warn": "#f5b942",
    "bad": "#ef5d60",
    "acc": "#6ea8fe",
    "line": "#262a33",
}

NOMES_CARTEIRA = {"salario": "Salário", "va_swile": "VA Swile", "caixinha": "Caixinha"}
def nome_carteira(nome: str) -> str:
    return NOMES_CARTEIRA.get(nome, nome.replace("_", " ").title())


NOMES_TIPO = {
    "gasto": "Gasto",
    "renda": "Renda",
    "aporte": "Aporte",
    "resgate": "Resgate",
    "ajuste": "Ajuste",
}

CSS = f"""
<style>
  :root {{
    --bg:{COR['bg']}; --card:{COR['card']}; --txt:{COR['txt']}; --mut:{COR['mut']};
    --ok:{COR['ok']}; --warn:{COR['warn']}; --bad:{COR['bad']}; --acc:{COR['acc']};
    --line:{COR['line']};
  }}
  .block-container {{ padding-top: 2.2rem; padding-left: 1rem; padding-right: 1rem;
                      max-width: 980px; }}
  .pnc-titulo {{ font-size: 22px !important; font-weight: 600; margin: 0 !important; }}
  .pnc-subtitulo {{ color: var(--mut); font-size: 13px !important; margin: 4px 0 12px !important; }}
  .pnc-grid {{ display: grid; gap: 12px; margin-bottom: 12px;
               grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); }}
  .pnc-card {{ background: var(--card); border: 1px solid var(--line); border-radius: 14px;
               padding: 14px; margin-bottom: 12px; }}
  .pnc-grid .pnc-card {{ margin-bottom: 0; }}
  .pnc-label {{ color: var(--mut); font-size: 12px; text-transform: uppercase;
                letter-spacing: .04em; }}
  .pnc-valor {{ font-size: 22px; font-weight: 600; margin-top: 6px;
                font-variant-numeric: tabular-nums; }}
  .pnc-sub {{ color: var(--mut); font-size: 12px; margin-top: 4px; }}
  .pnc-ok {{ color: var(--ok); }}
  .pnc-warn {{ color: var(--warn); }}
  .pnc-bad {{ color: var(--bad); }}
  .pnc-h2 {{ font-size: 14px; margin: 0 0 10px; color: var(--mut); font-weight: 500; }}
  .pnc-barra {{ height: 10px; background: var(--line); border-radius: 99px; overflow: hidden;
                margin-top: 10px; }}
  .pnc-barra > span {{ display: block; height: 100%; border-radius: 99px; }}
  .pnc-tabela {{ width: 100%; border-collapse: collapse; font-size: 14px; }}
  .pnc-tabela, .pnc-tabela tr {{ border: none !important; background: transparent !important; }}
  .pnc-tabela td {{ padding: 7px 0; border: none !important;
                   border-bottom: 1px solid var(--line) !important; font-weight: 400; }}
  .pnc-tabela td:last-child {{ text-align: right; font-variant-numeric: tabular-nums; }}
  .pnc-tabela tr.total td {{ font-weight: 600; border-bottom: none; padding-top: 10px; }}
  .pnc-nota {{ color: var(--mut); font-size: 12px; margin-top: 8px; }}
  .pnc-linha {{ display: flex; justify-content: space-between; align-items: baseline;
                gap: 8px; flex-wrap: wrap; }}
</style>
"""


# --- dados ------------------------------------------------------------------------------


def conexao() -> sqlite3.Connection:
    """Uma conexão por execução da página (o Streamlit roda cada sessão em outra thread)."""
    settings = load_settings()
    conn = conectar(settings.db_path)
    _migrar_uma_vez(str(settings.db_path), conn)
    return conn


def _migrar_uma_vez(caminho: str, conn: sqlite3.Connection) -> None:
    feitos: set[str] = _migrados()
    if caminho not in feitos:
        migrar(conn)
        feitos.add(caminho)


@st.cache_resource
def _migrados() -> set[str]:
    return set()


def hoje() -> date:
    # 'hoje_fixo' permite aos testes simular uma data
    return st.session_state.get("hoje_fixo") or load_settings().hoje()


def mes_selecionado() -> str:
    return st.session_state.get("mes") or mes_de(hoje())


def seletor_mes() -> None:
    atual = mes_de(hoje())
    opcoes = [somar_meses(atual, -k) for k in range(0, 12)]
    st.sidebar.selectbox("Mês", opcoes, format_func=nome_mes, key="mes")


def aplicar_estilo() -> None:
    st.markdown(CSS, unsafe_allow_html=True)


# --- formatação e componentes ---------------------------------------------------------------


def r(centavos: int) -> str:
    """Valor sem símbolo, como no protótipo ('valores em R$'): 92000 -> '920'."""
    return formatar(centavos)


def brl(centavos: int) -> str:
    return formatar(centavos, simbolo=True, centavos_sempre=True)


def cabecalho(titulo: str, subtitulo: str) -> None:
    st.markdown(
        f'<p class="pnc-titulo">{escape(titulo)}</p>'
        f'<p class="pnc-subtitulo">{escape(subtitulo)}</p>',
        unsafe_allow_html=True,
    )


def card(label: str, valor: str, sub: str = "", classe: str = "", extra: str = "") -> str:
    cls = f" pnc-{classe}" if classe else ""
    sub_html = f'<div class="pnc-sub">{escape(sub)}</div>' if sub else ""
    return (
        f'<div class="pnc-card"><div class="pnc-label">{escape(label)}</div>'
        f'<div class="pnc-valor{cls}">{escape(valor)}</div>{sub_html}{extra}</div>'
    )


def barra(fracao: float, cor: str = COR["acc"]) -> str:
    pct = max(0.0, min(1.0, fracao)) * 100
    return f'<div class="pnc-barra"><span style="width:{pct:.0f}%;background:{cor}"></span></div>'


def nota(texto: str) -> str:
    return f'<div class="pnc-nota">{escape(texto)}</div>'


def grade(*cards: str) -> None:
    st.markdown(f'<div class="pnc-grid">{"".join(cards)}</div>', unsafe_allow_html=True)


def bloco(html: str) -> None:
    st.markdown(f'<div class="pnc-card">{html}</div>', unsafe_allow_html=True)


def h2(texto: str) -> str:
    return f'<p class="pnc-h2">{escape(texto)}</p>'


def classe_folga(folga: int, renda: int) -> str:
    if folga < 0:
        return "bad"
    return "warn" if folga < renda // 5 else "ok"


def grafico_tendencia(dados: list[tuple[str, int]], limite: int) -> alt.LayerChart:
    """Barras de gasto variável por mês com a linha tracejada do limite (como no protótipo)."""
    df = pd.DataFrame(
        {
            "mes": [nome_mes(m).split("/")[0][:3] + "/" + m[2:4] for m, _ in dados],
            "valor": [v / 100 for _, v in dados],
            "rotulo": [r(v) for _, v in dados],
            "acima": [v > limite for _, v in dados],
        }
    )
    base = alt.Chart(df).encode(
        x=alt.X("mes:N", sort=None, title=None, axis=alt.Axis(labelAngle=0, labelColor=COR["mut"]))
    )
    barras = base.mark_bar(cornerRadiusTopLeft=6, cornerRadiusTopRight=6).encode(
        y=alt.Y("valor:Q", title=None, axis=alt.Axis(labelColor=COR["mut"], gridColor=COR["line"])),
        color=alt.condition("datum.acima", alt.value(COR["bad"]), alt.value(COR["acc"])),
        tooltip=[alt.Tooltip("mes:N", title="Mês"), alt.Tooltip("rotulo:N", title="R$")],
    )
    textos = base.mark_text(dy=-8, color=COR["txt"]).encode(y="valor:Q", text="rotulo:N")
    linha = (
        alt.Chart(pd.DataFrame({"limite": [limite / 100]}))
        .mark_rule(color=COR["warn"], strokeDash=[5, 4])
        .encode(y="limite:Q")
    )
    return (barras + textos + linha).properties(height=220).configure_view(strokeWidth=0)
