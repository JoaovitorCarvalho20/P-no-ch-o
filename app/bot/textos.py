"""Textos das respostas do bot (HTML do Telegram). Funções puras, sem acesso ao banco."""

from __future__ import annotations

from datetime import date
from html import escape

from app.parsers.texto import CATEGORIAS, Rascunho
from app.services.dinheiro import formatar
from app.services.fixos import FixoDoMes
from app.services.periodo import nome_mes
from app.services.resumo import ResumoMes

NOMES_CARTEIRA = {"salario": "Salário", "va_swile": "VA Swile", "caixinha": "Caixinha"}
ICONE_STATUS = {"pendente": "⏳", "pago": "✅", "pago_outro": "🤝", "atrasado": "⚠️"}
NOME_STATUS = {
    "pendente": "pendente",
    "pago": "pago",
    "pago_outro": "pago por outro",
    "atrasado": "atrasado",
}

AJUDA = (
    "<b>Como lançar</b>\n"
    "Mande uma mensagem como <i>gastei 45,90 no mercado</i>, <i>uber 23 ontem</i> "
    "ou <i>farmácia 32,50 28/11</i>. Também pode mandar um áudio "
    "(<i>almoço, vinte e cinco reais</i>), a foto do cupom ou o PDF da nota. "
    "Eu confirmo antes de salvar.\n\n"
    "<b>Comandos</b>\n"
    "/hoje · gastos de hoje e total do mês\n"
    "/saldo · saldo de cada carteira\n"
    "/mes · resumo do mês\n"
    "/fixos · fixos do mês e status\n"
    "/pagar <i>fixo</i> · marca um fixo como pago\n"
    "/pagou_outro <i>fixo quem</i> · fixo pago por outra pessoa\n"
    "/aporte <i>valor</i> · aporte na caixinha\n"
    "/investimentos · carteira com rendimento e IR estimado\n"
    "/investi <i>ativo valor [qtd]</i> · aplicação (caixinha, tesouro selic 2029, btc…)\n"
    "/resgatei <i>ativo valor [qtd]</i> · resgate\n"
    "/saldo_real <i>ativo valor</i> · corrige o saldo pelo extrato\n"
    "/desfazer · desfaz o último lançamento\n"
    "/salario <i>valor</i> · informa o salário líquido\n"
    "/painel · como entrar no painel no navegador\n"
    "/feedback <i>texto</i> · sugestão ou problema\n"
    "/apagar_conta · apaga sua conta e seus dados"
)


def brl(centavos: int) -> str:
    return formatar(centavos, simbolo=True)


def nome_carteira(nome: str) -> str:
    return NOMES_CARTEIRA.get(nome, nome.replace("_", " ").title())


def nome_categoria(cat: str | None) -> str:
    return CATEGORIAS.get(cat or "", cat or "—")


def data_curta(d: date, hoje: date) -> str:
    if d == hoje:
        return f"hoje ({d:%d/%m})"
    if (hoje - d).days == 1:
        return f"ontem ({d:%d/%m})"
    return f"{d:%d/%m/%Y}" if d.year != hoje.year else f"{d:%d/%m}"


def brl_exato(centavos: int) -> str:
    """Sempre com centavos (R$ 25,00): usado onde o valor precisa ser conferido."""
    return formatar(centavos, simbolo=True, centavos_sempre=True)


def _ouvi(ouvido: str | None) -> list[str]:
    return [f"🎧 Ouvi: “{escape(ouvido)}”", ""] if ouvido else []


def pergunta_valor(ouvido: str | None) -> str:
    return "\n".join([*_ouvi(ouvido), "Entendi mais de um valor. Qual é o certo?"])


def nao_entendi(ouvido: str | None) -> str:
    dica = (
        "Não entendi o valor. Fale algo como <i>almoço, vinte e cinco reais</i>."
        if ouvido
        else "Não entendi o valor. Mande algo como <i>45,90 mercado</i> "
        "(um valor só por mensagem). /ajuda"
    )
    return "\n".join([*_ouvi(ouvido), dica])


MAX_ITENS_NA_CONFIRMACAO = 8
COMPROVANTE_ILEGIVEL = (
    "Não consegui ler esse comprovante. Dicas: foto de perto, papel esticado, boa luz e "
    "sem sombra, ou mande o PDF da nota. Também dá para lançar por texto (ex.: 14,48 mercado)."
)


def confirmacao_comprovante(r: Rascunho, carteira: str, hoje: date) -> str:
    e = r.extracao
    tipo = "PDF" if r.origem == "pdf" else "foto"
    valor = f"<b>{brl_exato(r.valor_centavos)}</b>" if r.valor_centavos else "<b>valor não lido</b>"
    linhas = [f"🧾 Comprovante ({tipo}) · {valor}"]
    if e.estabelecimento:
        linhas.append(f"Loja: {escape(e.estabelecimento)}")
    if e.cnpj:
        linhas.append(f"CNPJ: {e.cnpj}")
    linhas.append(
        f"Data: {data_curta(r.data, hoje)}" + ("" if e.data else " (não lida, usei hoje)")
    )
    if e.itens:
        linhas.append("Itens:")
        for desc, v in e.itens[:MAX_ITENS_NA_CONFIRMACAO]:
            linhas.append(f"• {escape(desc)} · {brl_exato(v)}")
        if len(e.itens) > MAX_ITENS_NA_CONFIRMACAO:
            linhas.append(f"• … e mais {len(e.itens) - MAX_ITENS_NA_CONFIRMACAO}")
    cat = nome_categoria(r.categoria)
    if not r.categoria_detectada:
        cat += " (não reconheci, confira)"
    linhas += [f"Categoria: {cat}", f"Carteira: {nome_carteira(carteira)}"]
    if e.chave_acesso:
        linhas.append("🔑 Chave da NFC-e lida: não tem como lançar duas vezes.")
    if not r.valor_centavos:
        linhas.append("\n❓ Não consegui ler o total. Responda com o valor (ex.: 14,48).")
    elif not e.confianca_alta and r.valor_centavos == e.total_centavos:
        outros = [brl_exato(v) for v in e.candidatos_total if v != r.valor_centavos]
        aviso = f"também li {', '.join(outros)}" if outros else "o total não foi confirmado"
        linhas.append(f"\n⚠️ Confira o valor: {aviso}.")
    return "\n".join(linhas)


def ja_registrado(row) -> str:
    return (
        f"🔁 Este comprovante já foi registrado:\n{linha_lancamento(row)}\nNada foi salvo de novo."
    )


def confirmacao(r: Rascunho, carteira: str, hoje: date, ouvido: str | None = None) -> str:
    if r.extracao is not None:
        return confirmacao_comprovante(r, carteira, hoje)
    if r.tipo == "renda":
        cabeca = f"💰 Renda de <b>{brl_exato(r.valor_centavos)}</b>"
        linhas = [cabeca, f"Carteira: {nome_carteira(carteira)}"]
    else:
        cabeca = f"🧾 Gasto de <b>{brl_exato(r.valor_centavos)}</b>"
        cat = nome_categoria(r.categoria)
        if not r.categoria_detectada:
            cat += " (não reconheci, confira)"
        linhas = [cabeca, f"Categoria: {cat}", f"Carteira: {nome_carteira(carteira)}"]
    linhas += [f"Data: {data_curta(r.data, hoje)}", f"Descrição: {escape(r.descricao)}"]
    return "\n".join([*_ouvi(ouvido), *linhas])


def salvo(r: Rascunho, carteira: str, saldo_carteira: int, alerta_va: int | None) -> str:
    linhas = [
        f"✅ Salvo: {brl_exato(r.valor_centavos)} · {escape(r.descricao)}",
        f"Saldo {nome_carteira(carteira)}: {brl(saldo_carteira)}",
    ]
    if alerta_va is not None:
        linhas.append(f"⚠️ VA abaixo de {brl(alerta_va)}")
    return "\n".join(linhas)


def linha_lancamento(row) -> str:
    quem = "" if row["pagador"] == "eu" else f" · pago por {escape(row['pagador'])}"
    return (
        f"• {brl(row['valor_centavos'])} · {nome_categoria(row['categoria'])} · "
        f"{nome_carteira(row['carteira'])} · {escape(row['descricao'] or '')}{quem}"
    )


def hoje_txt(gastos_hoje: list, r: ResumoMes, hoje: date) -> str:
    linhas = [f"<b>Hoje ({hoje:%d/%m})</b>"]
    if gastos_hoje:
        linhas += [linha_lancamento(g) for g in gastos_hoje]
        total = sum(g["valor_centavos"] for g in gastos_hoje if g["pagador"] == "eu")
        linhas.append(f"Total hoje: <b>{brl(total)}</b>")
    else:
        linhas.append("Nenhum gasto hoje.")
    linhas += [
        "",
        f"<b>{nome_mes(r.mes)}</b>",
        f"Variável (salário): {brl(r.gastos_variaveis_mes_centavos)} de "
        f"{brl(r.limite_variavel_centavos)}",
        f"VA: {brl(r.gastos_va_mes_centavos)}",
        f"Total de gastos no mês: {brl(r.gastos_total_mes_centavos)}",
    ]
    return "\n".join(linhas)


ICONE_ATIVO = {"cdi": "🏦", "tesouro": "🇧🇷", "cripto": "🪙"}


def quantidade_txt(q) -> str:
    texto = f"{q.normalize():f}" if q is not None else "?"
    return texto.replace(".", ",")


def _pct(p) -> str:
    if p is None:
        return ""
    return f" ({'+' if p >= 0 else ''}{str(p).replace('.', ',')}%)"


def investimentos_txt(posicoes: list, cdi_anual=None) -> str:
    if not posicoes:
        return "Nenhum investimento cadastrado. Use /investi <ativo> <valor>."
    linhas = ["<b>💼 Investimentos</b>"]
    if cdi_anual:
        linhas.append(
            f"CDI: {str(cdi_anual[1]).replace('.', ',')}% ao ano (dado de {cdi_anual[0]:%d/%m})"
        )
    tot_inv = tot_bruto = tot_liq = 0
    for p in posicoes:
        extra = ""
        if p.tipo == "cdi" and p.percentual_cdi:
            extra = f" · {p.percentual_cdi.normalize():f}% do CDI"
        elif p.quantidade:
            extra = f" · {quantidade_txt(p.quantidade)} un."
        linhas += [
            "",
            f"{ICONE_ATIVO.get(p.tipo, '•')} <b>{escape(p.nome)}</b>{extra}",
            f"Aplicado {brl_exato(p.investido_centavos)} → "
            f"<b>{brl_exato(p.valor_bruto_centavos)}</b>",
            f"Rendimento {brl_exato(p.rendimento_centavos)}{_pct(p.rendimento_percentual)}",
        ]
        if p.ir_estimado_centavos:
            linhas.append(
                f"Líquido estimado {brl_exato(p.valor_liquido_centavos)} "
                f"(IR {brl_exato(p.ir_estimado_centavos)})"
            )
        if p.referencia and p.tipo != "cdi":
            linhas.append(f"Cotação de {p.referencia:%d/%m}")
        linhas += [f"⚠️ {a}" for a in p.avisos]
        tot_inv += p.investido_centavos
        tot_bruto += p.valor_bruto_centavos
        tot_liq += p.valor_liquido_centavos
    if len(posicoes) > 1:
        linhas += [
            "",
            f"<b>Total</b>: aplicado {brl_exato(tot_inv)} → <b>{brl_exato(tot_bruto)}</b> "
            f"(líquido ~{brl_exato(tot_liq)})",
        ]
    return "\n".join(linhas)


def saldo_txt(saldos: dict[str, int]) -> str:
    linhas = ["<b>Saldos</b>"]
    linhas += [f"{nome_carteira(n)}: {brl(v)}" for n, v in saldos.items()]
    return "\n".join(linhas)


def mes_txt(r: ResumoMes) -> str:
    renda = brl(r.renda_centavos) + (" (prevista)" if r.renda_e_prevista else "")
    folga = brl(r.folga_centavos) + (" ⚠️" if r.alerta_folga_negativa else "")
    linhas = [
        f"<b>{nome_mes(r.mes)}</b>",
        f"Renda: {renda}",
        f"Fixos (sua parte): {brl(r.fixos_meu_centavos)}",
    ]
    if r.fixos_pagos_por_outros_centavos:
        linhas.append(f"  pagos por outros: {brl(r.fixos_pagos_por_outros_centavos)}")
    linhas += [
        f"Variável previsto: {brl(r.variavel_previsto_centavos)}",
        f"Aporte planejado: {brl(r.aporte_planejado_centavos)}",
        f"<b>Folga: {folga}</b>",
        f"<b>Pode investir: {brl(r.pode_investir_centavos)}</b>",
        "",
        f"Variável até agora: {brl(r.gastos_variaveis_mes_centavos)} de "
        f"{brl(r.limite_variavel_centavos)}",
    ]
    if r.ritmo_diario_centavos is not None:
        linhas.append(f"Ritmo diário: {brl(r.ritmo_diario_centavos)}/dia ({r.dias_restantes} dias)")
    linhas.append(f"Aportado no mês: {brl(r.aporte_realizado_centavos)}")
    if r.meta:
        m = r.meta
        linhas.append(
            f"Caixinha: {brl(m.saldo_atual_centavos)} de {brl(m.valor_alvo_centavos)}"
            f" (faltam {brl(m.falta_centavos)})"
        )
    if r.alerta_folga_negativa:
        linhas.append("\n⚠️ A folga ficou negativa: o aporte possível foi reduzido.")
    return "\n".join(linhas)


def fixos_txt(itens: list[FixoDoMes], mes: str) -> str:
    linhas = [f"<b>Fixos · {nome_mes(mes)}</b>"]
    for f in itens:
        venc = f" · vence {f.vencimento:%d/%m}" if f.vencimento else ""
        empresa = (
            f" (empresa paga {brl(f.parte_empresa_centavos)})" if f.parte_empresa_centavos else ""
        )
        linhas.append(
            f"{ICONE_STATUS[f.status]} {escape(f.nome)}: {brl(f.custo_meu_centavos)}"
            f"{empresa}{venc} · {NOME_STATUS[f.status]}"
        )
    pendentes = sum(f.custo_meu_centavos for f in itens if f.status in ("pendente", "atrasado"))
    linhas.append(f"\nFalta pagar: {brl(pendentes)}")
    return "\n".join(linhas)
