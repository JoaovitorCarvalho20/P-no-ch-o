"""Montagem da Application do python-telegram-bot."""

from __future__ import annotations

import sqlite3
from collections.abc import Callable
from datetime import date, time
from pathlib import Path

from telegram import BotCommand, Update
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    MessageHandler,
    TypeHandler,
    filters,
)

from app.bot import avisos
from app.bot import handlers as h
from app.parsers.audio import Transcritor
from app.parsers.llm import ExtratorLLM, SemLLM

COMANDOS = [
    ("hoje", "Gastos de hoje e total do mês"),
    ("saldo", "Saldo de cada carteira"),
    ("mes", "Resumo do mês"),
    ("fixos", "Fixos do mês com status"),
    ("pagar", "Marcar fixo como pago"),
    ("pagou_outro", "Fixo pago por outra pessoa"),
    ("aporte", "Aporte na caixinha"),
    ("desfazer", "Desfazer o último lançamento"),
    ("ajuda", "Como usar"),
]


async def _registrar_comandos(app: Application) -> None:
    await app.bot.set_my_commands([BotCommand(c, d) for c, d in COMANDOS])


def construir_app(
    token: str,
    owner_chat_id: int,
    conn: sqlite3.Connection,
    hoje: Callable[[], date],
    llm: ExtratorLLM | None = None,
    transcritor: Transcritor | None = None,
    hora_avisos: time | None = None,
    comprovantes_dir: Path | None = None,
) -> Application:
    """`hora_avisos` (com fuso) liga os avisos diários; None desliga (ex.: testes)."""
    app = Application.builder().token(token).post_init(_registrar_comandos).build()
    app.bot_data.update(
        conn=conn, hoje=hoje, llm=llm or SemLLM(), transcritor=transcritor,
        owner=owner_chat_id, hora_avisos=hora_avisos,
        comprovantes_dir=comprovantes_dir or Path("data/comprovantes"),
    )
    if hora_avisos is not None:
        app.job_queue.run_daily(avisos.enviar_avisos, time=hora_avisos, name="avisos")
        app.job_queue.run_once(avisos.avisos_ao_iniciar, when=5, name="avisos-inicio")

    app.add_handler(TypeHandler(Update, h.porteiro(owner_chat_id)), group=-1)

    app.add_handler(CommandHandler(["start", "ajuda", "help"], h.ajuda))
    app.add_handler(CommandHandler("hoje", h.hoje_cmd))
    app.add_handler(CommandHandler("saldo", h.saldo_cmd))
    app.add_handler(CommandHandler("mes", h.mes_cmd))
    app.add_handler(CommandHandler("fixos", h.fixos_cmd))
    app.add_handler(CommandHandler("pagar", h.pagar_cmd))
    app.add_handler(CommandHandler("pagou_outro", h.pagou_outro_cmd))
    app.add_handler(CommandHandler("aporte", h.aporte_cmd))
    app.add_handler(CommandHandler("desfazer", h.desfazer_cmd))
    app.add_handler(CallbackQueryHandler(h.botao_lancamento, pattern=r"^lc:"))
    app.add_handler(CallbackQueryHandler(h.botao_desfazer, pattern=r"^dz:"))
    app.add_handler(CallbackQueryHandler(h.botao_pagar, pattern=r"^pg:"))
    app.add_handler(CallbackQueryHandler(h.botao_valor, pattern=r"^vl:"))
    app.add_handler(CallbackQueryHandler(h.botao_reembolso, pattern=r"^rb:"))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, h.texto_livre))
    app.add_handler(MessageHandler(filters.VOICE | filters.AUDIO, h.audio))
    app.add_handler(
        MessageHandler(filters.PHOTO | filters.Document.PDF | filters.Document.IMAGE, h.comprovante)
    )
    app.add_error_handler(h.erro)
    return app
