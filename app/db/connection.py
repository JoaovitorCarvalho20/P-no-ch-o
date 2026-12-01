from __future__ import annotations

import sqlite3
from pathlib import Path


def conectar(path: Path | str) -> sqlite3.Connection:
    """Abre o SQLite com chaves estrangeiras ligadas e linhas acessíveis por nome."""
    if str(path) != ":memory:":
        Path(path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn
