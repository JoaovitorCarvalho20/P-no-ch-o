"""Painel Streamlit. Rode com `python -m app.panel` (ou `streamlit run app/panel/app.py`)."""

import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

import streamlit as st  # noqa: E402

from app.panel import comum  # noqa: E402
from app.panel.paginas import caixinha, fixos, lancamentos, mes, tendencia, va  # noqa: E402

st.set_page_config(
    page_title="Pé no Chão",
    page_icon="💰",
    layout="centered",
    initial_sidebar_state="collapsed",
)
comum.aplicar_estilo()
comum.seletor_mes()

pagina = st.navigation(
    [
        st.Page(mes.render, title="Mês", icon="📅", default=True),  # padrão fica em "/"
        st.Page(tendencia.render, title="Tendência", icon="📈", url_path="tendencia"),
        st.Page(va.render, title="VA", icon="🍽️", url_path="va"),
        st.Page(caixinha.render, title="Investimentos", icon="💼", url_path="investimentos"),
        st.Page(fixos.render, title="Fixos", icon="📌", url_path="fixos"),
        st.Page(lancamentos.render, title="Lançamentos", icon="🧾", url_path="lancamentos"),
    ]
)
pagina.run()
