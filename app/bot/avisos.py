"""Avisos automáticos (uma vez por dia): fixos vencendo, fixos atrasados e reembolsos.

`avisos_do_dia` é pura em relação ao Telegram (só usa services) para poder ser testada.
"""

from __future__ import annotations

import logging
import sqlite3
from dataclasses import dataclass
from datetime import date, datetime, time
from html import escape

from telegram import InlineKeyboardButton, InlineKeyboardMarkup
from telegram.constants import ParseMode
from telegram.ext import ContextTypes

from app.bot import textos
from app.services import comprovantes, configuracoes, fixos
from app.services.fixos import FixoDoMes
from app.services.periodo import mes_de

log = logging.getLogger(__name__)

CHAVE_ULTIMO_AVISO = "avisos_ultimo_dia"


@dataclass(frozen=True)
class Aviso:
    texto: str
    teclado: InlineKeyboardMarkup | None = None


def teclado_pagar(itens: list[FixoDoMes]) -> InlineKeyboardMarkup:
    linhas = [
        [InlineKeyboardButton(
            f"Paguei {f.nome} · {textos.brl(f.custo_meu_centavos)}", callback_data=f"pg:{f.fixo_id}"
        )]
        for f in itens
    ]
    return InlineKeyboardMarkup(linhas)


def teclado_reembolso(fixo_id: int, mes: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [[InlineKeyboardButton("📧 Já enviei", callback_data=f"rb:{fixo_id}:{mes}")]]
    )


def texto_reembolso(f: FixoDoMes) -> str:
    return (
        f"📧 Lembrete: mande o comprovante de <b>{escape(f.nome)}</b> para a empresa "
        f"(ela paga {textos.brl(f.parte_empresa_centavos)})."
    )


def _lista(itens: list[FixoDoMes]) -> str:
    return "\n".join(f"• {escape(f.nome)}: {textos.brl(f.custo_meu_centavos)}" for f in itens)


def avisos_do_dia(conn: sqlite3.Connection, hoje: date) -> list[Aviso]:
    mes = mes_de(hoje)
    fixos.gerar_mes(conn, mes)  # virada do mês: cria os pendentes
    avisos: list[Aviso] = []

    atrasados = fixos.atualizar_atrasados(conn, hoje)
    if atrasados:
        total = sum(f.custo_meu_centavos for f in atrasados)
        avisos.append(Aviso(
            f"⚠️ <b>Fixos em atraso</b>\n{_lista(atrasados)}\nTotal: {textos.brl(total)}\n\n"
            "Já pagou? Toque abaixo. Se outra pessoa pagou: /pagou_outro <i>fixo quem</i>",
            teclado_pagar(atrasados),
        ))

    itens = fixos.do_mes(conn, mes)
    vencendo = [f for f in itens if f.status == "pendente" and f.vencimento == hoje]
    if vencendo:
        total = sum(f.custo_meu_centavos for f in vencendo)
        avisos.append(Aviso(
            f"📅 <b>Vencem hoje</b>\n{_lista(vencendo)}\nTotal: {textos.brl(total)}",
            teclado_pagar(vencendo),
        ))

    for f in itens:
        if f.aguarda_reembolso:
            avisos.append(Aviso(texto_reembolso(f), teclado_reembolso(f.fixo_id, mes)))
    return avisos


async def enviar_avisos(context: ContextTypes.DEFAULT_TYPE) -> None:
    """Job diário. Guarda o dia do último envio para não repetir se o bot reiniciar."""
    conn: sqlite3.Connection = context.bot_data["conn"]
    hoje: date = context.bot_data["hoje"]()
    if configuracoes.obter(conn, CHAVE_ULTIMO_AVISO) == hoje.isoformat():
        return
    for aviso in avisos_do_dia(conn, hoje):
        await context.bot.send_message(
            context.bot_data["owner"], aviso.texto, parse_mode=ParseMode.HTML,
            reply_markup=aviso.teclado,
        )
    configuracoes.definir(conn, CHAVE_ULTIMO_AVISO, hoje.isoformat())
    if context.bot_data.get("comprovantes_dir"):
        comprovantes.limpar_pendentes(context.bot_data["comprovantes_dir"])
    log.info("avisos do dia enviados")


async def avisos_ao_iniciar(context: ContextTypes.DEFAULT_TYPE) -> None:
    """Se o bot subir depois do horário, manda os avisos de hoje (uma vez só)."""
    hora: time = context.bot_data["hora_avisos"]
    agora = datetime.now(hora.tzinfo).timetz()
    if agora >= hora:
        await enviar_avisos(context)
