from __future__ import annotations

import sqlite3

from app.services.dinheiro import reais_para_centavos


def obter(conn: sqlite3.Connection, chave: str, padrao: str | None = None) -> str | None:
    row = conn.execute("SELECT valor FROM configuracoes WHERE chave = ?", (chave,)).fetchone()
    if row is None or row["valor"] == "":
        return padrao
    return row["valor"]


def obter_centavos(conn: sqlite3.Connection, chave: str) -> int | None:
    """Configurações monetárias ficam em reais (texto) e são lidas como centavos."""
    valor = obter(conn, chave)
    return None if valor is None else reais_para_centavos(valor)


def definir(conn: sqlite3.Connection, chave: str, valor: str) -> None:
    with conn:
        conn.execute(
            "INSERT INTO configuracoes (chave, valor) VALUES (?, ?)"
            " ON CONFLICT(chave) DO UPDATE SET valor = excluded.valor",
            (chave, valor),
        )
