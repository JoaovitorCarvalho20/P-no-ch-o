"""Aplica os arquivos de migrations/ em ordem, uma única vez cada."""

from __future__ import annotations

import sqlite3
from pathlib import Path

from app.config import RAIZ

PASTA_MIGRACOES = RAIZ / "migrations"


def migrar(conn: sqlite3.Connection, pasta: Path = PASTA_MIGRACOES) -> list[str]:
    conn.execute(
        "CREATE TABLE IF NOT EXISTS schema_migrations ("
        " nome TEXT PRIMARY KEY, aplicada_em TEXT NOT NULL DEFAULT (datetime('now')))"
    )
    aplicadas = {r[0] for r in conn.execute("SELECT nome FROM schema_migrations")}
    novas = []
    for arquivo in sorted(pasta.glob("*.sql")):
        if arquivo.name in aplicadas:
            continue
        sql = arquivo.read_text(encoding="utf-8")
        with conn:
            conn.executescript("BEGIN;" + sql)
            conn.execute("INSERT INTO schema_migrations (nome) VALUES (?)", (arquivo.name,))
        novas.append(arquivo.name)
    return novas
