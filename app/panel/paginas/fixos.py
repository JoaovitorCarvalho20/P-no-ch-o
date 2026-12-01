"""Página Fixos: status do mês, pagamento e cadastro/edição de fixos."""

from __future__ import annotations

import streamlit as st

from app.panel import comum as c
from app.services import fixos
from app.services.dinheiro import formatar, reais_para_centavos
from app.services.periodo import mes_de, nome_mes

ICONE = {"pendente": "⏳", "pago": "✅", "pago_outro": "🤝", "atrasado": "⚠️"}
NOME_STATUS = {
    "pendente": "pendente",
    "pago": "pago",
    "pago_outro": "pago por outro",
    "atrasado": "atrasado",
}


def _valor(texto: str, campo: str, erros: list[str]) -> int | None:
    try:
        v = reais_para_centavos(texto or "0")
    except ValueError:
        erros.append(f"{campo}: valor inválido ({texto!r}).")
        return None
    if v < 0:
        erros.append(f"{campo}: não pode ser negativo.")
        return None
    return v


def _formulario(chave: str, fixo=None) -> None:
    """Formulário de criação (fixo=None) ou edição."""
    with st.form(chave, clear_on_submit=fixo is None, border=False):
        nome = st.text_input("Nome", key=f"{chave}-nome", value=fixo["nome"] if fixo else "")
        col1, col2 = st.columns(2)
        total_txt = col1.text_input(
            "Valor total (R$)",
            key=f"{chave}-total",
            value=formatar(fixo["valor_total_centavos"], centavos_sempre=True) if fixo else "",
            placeholder="120,00",
        )
        empresa_txt = col2.text_input(
            "Parte da empresa (R$)",
            key=f"{chave}-empresa",
            value=formatar(fixo["parte_empresa_centavos"], centavos_sempre=True) if fixo else "0",
        )
        col3, col4 = st.columns(2)
        dia = col3.number_input(
            "Vencimento (dia)",
            key=f"{chave}-dia",
            min_value=0,
            max_value=31,
            step=1,
            value=(fixo["dia_vencimento"] or 0) if fixo else 1,
            help="0 = sem vencimento (nunca fica atrasado)",
        )
        pagador = col4.text_input(
            "Pagador eventual",
            key=f"{chave}-pagador",
            value=(fixo["eventual_pagador"] or "") if fixo else "",
            placeholder="ex.: pai",
        )
        ativo = st.checkbox(
            "Ativo", key=f"{chave}-ativo", value=bool(fixo["ativo"]) if fixo else True
        )
        enviar = st.form_submit_button("Salvar" if fixo else "Adicionar fixo", type="primary")

    if not enviar:
        return
    erros: list[str] = []
    total = _valor(total_txt, "Valor total", erros)
    empresa = _valor(empresa_txt, "Parte da empresa", erros)
    if not nome.strip():
        erros.append("Informe o nome.")
    if total is not None and empresa is not None and empresa > total:
        erros.append("A parte da empresa não pode ser maior que o valor total.")
    if total == 0:
        erros.append("O valor total precisa ser maior que zero.")
    if erros:
        for e in erros:
            st.error(e)
        return
    try:
        fixos.salvar(
            c.conexao(),
            fixo_id=fixo["id"] if fixo else None,
            nome=nome.strip(),
            valor_total_centavos=total,
            parte_empresa_centavos=empresa,
            dia_vencimento=int(dia) or None,
            eventual_pagador=pagador.strip().lower() or None,
            ativo=ativo,
        )
    except Exception as e:  # nome duplicado etc.
        st.error(f"Não foi possível salvar: {type(e).__name__}")
        return
    st.toast("Fixo salvo ✅")
    st.rerun()


def render() -> None:
    conn, hoje = c.conexao(), c.hoje()
    mes = mes_de(hoje)
    fixos.atualizar_atrasados(conn, hoje)
    itens = fixos.do_mes(conn, mes)
    c.cabecalho("Fixos", f"{nome_mes(mes)} · valores em R$")

    sua_parte = sum(f.custo_meu_centavos for f in itens if f.status != "pago_outro")
    falta = sum(f.custo_meu_centavos for f in itens if f.status in ("pendente", "atrasado"))
    c.grade(
        c.card("Sua parte no mês", c.r(sua_parte)),
        c.card("Falta pagar", c.r(falta), "", "warn" if falta else "ok"),
    )

    st.markdown(c.h2("Status do mês"), unsafe_allow_html=True)
    for f in itens:
        col1, col2 = st.columns([4, 1], vertical_alignment="center")
        venc = f" · vence {f.vencimento:%d/%m}" if f.vencimento else ""
        empresa = (
            f" (empresa paga {c.r(f.parte_empresa_centavos)})" if f.parte_empresa_centavos else ""
        )
        col1.markdown(
            f"{ICONE[f.status]} **{f.nome}** · {c.brl(f.custo_meu_centavos)}{empresa}{venc}  \n"
            f"<span style='color:{c.COR['mut']};font-size:13px'>{NOME_STATUS[f.status]}</span>",
            unsafe_allow_html=True,
        )
        if f.status in ("pendente", "atrasado") and col2.button("Paguei", key=f"pagar-{f.fixo_id}"):
            fixos.pagar(conn, f.fixo_id, hoje)
            st.toast(f"{f.nome} pago ✅")
            st.rerun()
        if f.aguarda_reembolso and col2.button(
            "📧 Enviei", key=f"reemb-{f.fixo_id}", help="Comprovante enviado para a empresa"
        ):
            fixos.marcar_reembolso_enviado(conn, f.fixo_id, mes)
            st.rerun()

    st.markdown(c.h2("Cadastro"), unsafe_allow_html=True)
    for fixo in fixos.todos(conn):
        titulo = f"{fixo['nome']} · {c.brl(fixo['valor_total_centavos'])}"
        if not fixo["ativo"]:
            titulo += " (inativo)"
        with st.expander(titulo):
            _formulario(f"editar-{fixo['id']}", fixo)
    with st.expander("➕ Novo fixo"):
        _formulario("novo-fixo")
