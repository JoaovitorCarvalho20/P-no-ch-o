"""Registro de lançamentos."""

from __future__ import annotations

import sqlite3
from datetime import date

from app.services import carteiras
from app.services.carteiras import CAIXINHA, SALARIO, VA

TIPOS = ("gasto", "renda", "aporte", "resgate", "ajuste")
ORIGENS = ("texto", "audio", "foto", "pdf", "importacao", "automatico")


class LancamentoDuplicado(Exception):
    def __init__(self, existente: sqlite3.Row):
        super().__init__("comprovante já registrado")
        self.existente = existente


def carteira_padrao(tipo: str, categoria: str | None) -> str:
    """Regra do plano: alimentação vai para o VA; aporte/resgate para a caixinha."""
    if tipo in ("aporte", "resgate"):
        return CAIXINHA
    if tipo == "gasto" and categoria == "alimentacao":
        return VA
    return SALARIO


def lancar(
    conn: sqlite3.Connection,
    *,
    data: date,
    valor_centavos: int,
    tipo: str,
    origem: str,
    carteira: str | None = None,
    categoria: str | None = None,
    descricao: str | None = None,
    pagador: str = "eu",
    fixo_id: int | None = None,
    comprovante_path: str | None = None,
    hash_comprovante: str | None = None,
    commit: bool = True,
) -> int:
    """Insere um lançamento. Com commit=False, quem chama controla a transação."""
    if tipo not in TIPOS:
        raise ValueError(f"tipo inválido: {tipo}")
    if origem not in ORIGENS:
        raise ValueError(f"origem inválida: {origem}")
    if not isinstance(valor_centavos, int) or isinstance(valor_centavos, bool):
        raise TypeError("valor_centavos deve ser int")
    if tipo != "ajuste" and valor_centavos <= 0:
        raise ValueError("valor deve ser positivo")
    if (
        tipo in ("aporte", "resgate")
        and carteira not in (None, CAIXINHA)
        and carteiras.tipo_de(conn, carteira) != "investimento"
    ):
        raise ValueError("aporte/resgate só em carteiras de investimento")

    if hash_comprovante:
        existente = buscar_por_hash(conn, hash_comprovante)
        if existente is not None:
            raise LancamentoDuplicado(existente)

    carteira = carteira or carteira_padrao(tipo, categoria)
    carteira_id = carteiras.id_por_nome(conn, carteira)
    cur = conn.execute(
        "INSERT INTO lancamentos (data, valor_centavos, tipo, carteira_id, categoria,"
        " fixo_id, pagador, descricao, origem, comprovante_path, hash_comprovante)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            data.isoformat(), valor_centavos, tipo, carteira_id, categoria, fixo_id,
            pagador, descricao, origem, comprovante_path, hash_comprovante,
        ),
    )
    if commit:
        conn.commit()
    return cur.lastrowid


def obter(conn: sqlite3.Connection, lancamento_id: int) -> sqlite3.Row | None:
    return conn.execute(
        "SELECT l.*, c.nome AS carteira FROM lancamentos l"
        " JOIN carteiras c ON c.id = l.carteira_id WHERE l.id = ?",
        (lancamento_id,),
    ).fetchone()


def buscar_por_hash(conn: sqlite3.Connection, hash_comprovante: str) -> sqlite3.Row | None:
    return conn.execute(
        "SELECT * FROM lancamentos WHERE hash_comprovante = ?", (hash_comprovante,)
    ).fetchone()


def ultimo(conn: sqlite3.Connection) -> sqlite3.Row | None:
    row = conn.execute("SELECT id FROM lancamentos ORDER BY id DESC LIMIT 1").fetchone()
    return None if row is None else obter(conn, row["id"])


def excluir(conn: sqlite3.Connection, lancamento_id: int) -> None:
    """Exclui o lançamento e devolve o fixo vinculado (se houver) para 'pendente'."""
    with conn:
        conn.execute(
            "UPDATE fixos_mes SET status = 'pendente', lancamento_id = NULL, reembolso_enviado = 0"
            " WHERE lancamento_id = ?",
            (lancamento_id,),
        )
        conn.execute("DELETE FROM lancamentos WHERE id = ?", (lancamento_id,))


def do_periodo(conn: sqlite3.Connection, inicio: date, fim: date) -> list[sqlite3.Row]:
    return conn.execute(
        "SELECT l.*, c.nome AS carteira FROM lancamentos l"
        " JOIN carteiras c ON c.id = l.carteira_id"
        " WHERE l.data BETWEEN ? AND ? ORDER BY l.data, l.id",
        (inicio.isoformat(), fim.isoformat()),
    ).fetchall()
