"""Ponto de entrada do bot: `python -m app.bot` (use `--check` para só validar a configuração)."""

from __future__ import annotations

import argparse
import logging
import sys
from datetime import time

from telegram import Update

from app.bot.app import construir_app
from app.config import load_settings
from app.db import conectar, migrar
from app.db.seed import aplicar_seed
from app.logging_setup import configurar_logs
from app.parsers.audio import WhisperLocal
from app.services import comprovantes
from app.services import contas as contas_svc

log = logging.getLogger(__name__)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.bot")
    parser.add_argument("--check", action="store_true", help="valida a configuração e sai")
    args = parser.parse_args(argv)

    settings = load_settings()
    configurar_logs(settings.log_dir, "bot")

    if not settings.telegram_token:
        log.error("TELEGRAM_TOKEN não definido (veja .env.example)")
        return 1
    if settings.owner_chat_id is None:
        log.error("OWNER_CHAT_ID não definido (veja .env.example)")
        return 1

    conn = conectar(settings.db_path)
    novas = migrar(conn)
    if novas:
        log.info("migrações aplicadas: %s", ", ".join(novas))
    if aplicar_seed(conn, settings.hoje()):
        log.info("seed inicial aplicado")

    for banco in contas_svc.bancos_dos_testadores(conn, settings):  # migra as contas existentes
        outro = conectar(banco)
        migrar(outro)
        outro.close()
    contas = contas_svc.Gerenciador(settings, conn)

    transcritor = (
        WhisperLocal(settings.whisper_modelo, settings.whisper_device)
        if settings.whisper_modelo
        else None
    )
    hora, minuto = (int(x) for x in settings.hora_avisos.split(":"))
    comprovantes.limpar_pendentes(settings.comprovantes_dir)
    app = construir_app(
        settings.telegram_token, settings.owner_chat_ids, conn, settings.hoje,
        transcritor=transcritor,
        hora_avisos=time(hora, minuto, tzinfo=settings.tz),
        comprovantes_dir=settings.comprovantes_dir,
        db_path=settings.db_path,
        contas=contas,
    )
    if args.check:
        log.info("configuração ok")
        return 0

    log.info("bot iniciado")
    app.run_polling(allowed_updates=Update.ALL_TYPES)
    return 0


if __name__ == "__main__":
    sys.exit(main())
