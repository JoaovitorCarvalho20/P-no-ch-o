"""Página Lançamentos: lista filtrável, com download do comprovante quando existir."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pandas as pd
import streamlit as st

from app.config import load_settings
from app.panel import comum as c
from app.parsers.texto import CATEGORIAS
from app.services import lancamentos
from app.services.periodo import primeiro_dia, ultimo_dia

NOMES_CATEGORIA = {**CATEGORIAS, "fixo": "fixo"}


def tabela_lancamentos(rows, carteira: bool = True) -> None:
    dados = {
        "Data": [date.fromisoformat(r["data"]).strftime("%d/%m/%Y") for r in rows],
        "Tipo": [c.NOMES_TIPO.get(r["tipo"], r["tipo"]) for r in rows],
        "Valor": [c.brl(r["valor_centavos"]) for r in rows],
        "Categoria": [NOMES_CATEGORIA.get(r["categoria"] or "", "—") for r in rows],
    }
    if carteira:
        dados["Carteira"] = [c.NOMES_CARTEIRA.get(r["carteira"], r["carteira"]) for r in rows]
    dados["Descrição"] = [r["descricao"] or "" for r in rows]
    dados["Pago por"] = [r["pagador"] for r in rows]
    dados["Origem"] = [r["origem"] for r in rows]
    st.dataframe(pd.DataFrame(dados), hide_index=True, use_container_width=True)


def _arquivo_comprovante(caminho: str) -> Path | None:
    """Só serve arquivos de dentro da pasta de comprovantes."""
    pasta = load_settings().comprovantes_dir.resolve()
    p = Path(caminho)
    p = (p if p.is_absolute() else pasta / p).resolve()
    return p if p.is_file() and p.is_relative_to(pasta) else None


def render() -> None:
    conn, mes = c.conexao(), c.mes_selecionado()
    c.cabecalho("Lançamentos", "filtre por período, carteira, categoria ou texto")

    col1, col2 = st.columns(2)
    periodo = col1.date_input(
        "Período", value=(primeiro_dia(mes), ultimo_dia(mes)), format="DD/MM/YYYY"
    )
    busca = col2.text_input("Buscar na descrição", placeholder="ex.: mercado")
    col3, col4, col5 = st.columns(3)
    carteiras_sel = col3.multiselect(
        "Carteira", list(c.NOMES_CARTEIRA), format_func=c.NOMES_CARTEIRA.get, placeholder="Todas"
    )
    categorias_sel = col4.multiselect(
        "Categoria", list(NOMES_CATEGORIA), format_func=NOMES_CATEGORIA.get, placeholder="Todas"
    )
    tipos_sel = col5.multiselect(
        "Tipo", list(c.NOMES_TIPO), format_func=c.NOMES_TIPO.get, placeholder="Todos"
    )

    if not isinstance(periodo, tuple) or len(periodo) != 2:
        st.info("Escolha a data final do período.")
        return
    rows = lancamentos.do_periodo(conn, periodo[0], periodo[1])
    termo = busca.strip().lower()
    rows = [
        r
        for r in reversed(rows)
        if (not carteiras_sel or r["carteira"] in carteiras_sel)
        and (not categorias_sel or r["categoria"] in categorias_sel)
        and (not tipos_sel or r["tipo"] in tipos_sel)
        and (not termo or termo in (r["descricao"] or "").lower())
    ]

    gastos = sum(r["valor_centavos"] for r in rows if r["tipo"] == "gasto" and r["pagador"] == "eu")
    outros = sum(r["valor_centavos"] for r in rows if r["tipo"] == "gasto" and r["pagador"] != "eu")
    rendas = sum(r["valor_centavos"] for r in rows if r["tipo"] == "renda")
    c.grade(
        c.card("Lançamentos", str(len(rows))),
        c.card("Gastos seus", c.r(gastos)),
        c.card("Pagos por outros", c.r(outros)),
        c.card("Rendas", c.r(rendas)),
    )

    if not rows:
        st.info("Nenhum lançamento com esses filtros.")
        return
    tabela_lancamentos(rows)

    com_comprovante = [r for r in rows if r["comprovante_path"]]
    if com_comprovante:
        st.markdown(c.h2("Comprovantes"), unsafe_allow_html=True)
        for r in com_comprovante:
            arquivo = _arquivo_comprovante(r["comprovante_path"])
            rotulo = (
                f"{date.fromisoformat(r['data']):%d/%m} · {c.brl(r['valor_centavos'])} · "
                f"{r['descricao'] or ''}"
            )
            if arquivo is None:
                st.caption(f"{rotulo} — arquivo não encontrado")
            else:
                st.download_button(
                    f"📎 {rotulo}",
                    arquivo.read_bytes(),
                    file_name=arquivo.name,
                    key=f"comp-{r['id']}",
                )
