from __future__ import annotations

import sqlite3
from pathlib import Path


def conectar(path: Path | str, entre_threads: bool = False) -> sqlite3.Connection:
    """Abre o SQLite com chaves estrangeiras ligadas e linhas acessíveis por nome.

    `entre_threads=True` só para quem garante uso sequencial (a API abre uma conexão por
    requisição, mas o FastAPI pode criá-la, usá-la e fechá-la em threads diferentes)."""
    if str(path) != ":memory:":
        Path(path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, timeout=5, check_same_thread=not entre_threads)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    if str(path) != ":memory:":
        # bot e painel usam o mesmo arquivo: WAL deixa um ler enquanto o outro escreve
        conn.execute("PRAGMA journal_mode = WAL")
    return conn
