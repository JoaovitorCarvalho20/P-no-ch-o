"""Configuração lida do ambiente (.env)."""

from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from dotenv import load_dotenv

RAIZ = Path(__file__).resolve().parent.parent


def _caminho(valor: str) -> Path:
    p = Path(valor)
    return p if p.is_absolute() else RAIZ / p


@dataclass(frozen=True)
class Settings:
    telegram_token: str
    owner_chat_id: int | None
    db_path: Path
    comprovantes_dir: Path
    log_dir: Path
    tz_name: str
    whisper_modelo: str  # vazio desliga a transcrição
    whisper_device: str
    hora_avisos: str  # 'HH:MM' no fuso TZ_NAME

    @property
    def tz(self) -> ZoneInfo:
        return ZoneInfo(self.tz_name)

    def hoje(self) -> date:
        return datetime.now(self.tz).date()


def load_settings() -> Settings:
    load_dotenv(RAIZ / ".env")
    owner = os.getenv("OWNER_CHAT_ID", "").strip()
    return Settings(
        telegram_token=os.getenv("TELEGRAM_TOKEN", "").strip(),
        owner_chat_id=int(owner) if owner else None,
        db_path=_caminho(os.getenv("DB_PATH", "data/financas.db")),
        comprovantes_dir=_caminho(os.getenv("COMPROVANTES_DIR", "data/comprovantes")),
        log_dir=_caminho(os.getenv("LOG_DIR", "logs")),
        tz_name=os.getenv("TZ_NAME", "America/Sao_Paulo"),
        whisper_modelo=os.getenv("WHISPER_MODEL", "small").strip(),
        whisper_device=os.getenv("WHISPER_DEVICE", "cpu").strip(),
        hora_avisos=os.getenv("HORA_AVISOS", "09:00").strip(),
    )
