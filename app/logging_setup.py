"""Logs em arquivo rotacionado. Nunca logar valores, comprovantes ou o token."""

from __future__ import annotations

import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path


def configurar_logs(log_dir: Path, nome: str) -> None:
    log_dir.mkdir(parents=True, exist_ok=True)
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")

    arquivo = RotatingFileHandler(
        log_dir / f"{nome}.log", maxBytes=1_000_000, backupCount=5, encoding="utf-8"
    )
    arquivo.setFormatter(fmt)
    console = logging.StreamHandler()
    console.setFormatter(fmt)

    raiz = logging.getLogger()
    raiz.setLevel(logging.INFO)
    raiz.handlers[:] = [arquivo, console]

    # O httpx loga a URL das requisições, que contém o token do bot.
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)
