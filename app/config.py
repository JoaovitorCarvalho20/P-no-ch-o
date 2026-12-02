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
    # OWNER_CHAT_ID aceita vários, separados por vírgula: todos usam o bot; o primeiro é o
    # principal (recebe os avisos automáticos e os alertas de login do painel)
    owner_chat_ids: tuple[int, ...]

    @property
    def owner_chat_id(self) -> int | None:
        return self.owner_chat_ids[0] if self.owner_chat_ids else None
    db_path: Path
    contas_dir: Path  # um banco SQLite por testador (beta), ao lado do banco do dono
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
        owner_chat_ids=tuple(int(x) for x in owner.replace(" ", "").split(",") if x),
        db_path=_caminho(os.getenv("DB_PATH", "data/financas.db")),
        contas_dir=_caminho(os.getenv("CONTAS_DIR", "data/contas")),
        comprovantes_dir=_caminho(os.getenv("COMPROVANTES_DIR", "data/comprovantes")),
        log_dir=_caminho(os.getenv("LOG_DIR", "logs")),
        tz_name=os.getenv("TZ_NAME", "America/Sao_Paulo"),
        whisper_modelo=os.getenv("WHISPER_MODEL", "small").strip(),
        whisper_device=os.getenv("WHISPER_DEVICE", "cpu").strip(),
        hora_avisos=os.getenv("HORA_AVISOS", "09:00").strip(),
    )
