"""Saldos por carteira.

Saldo = último `saldo_carteira` até a data (se houver) + lançamentos posteriores a ele.
Efeito de cada tipo:
  renda   +   na carteira
  gasto   −   na carteira (só se pagador = 'eu')
  aporte  +   na caixinha, − no salário (transferência)
  resgate −   na caixinha, + no salário
  ajuste  ±   valor com sinal
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import date

SALARIO = "salario"
VA = "va_swile"
CAIXINHA = "caixinha"


class CarteiraInexistente(LookupError):
    pass


def id_por_nome(conn: sqlite3.Connection, nome: str) -> int:
    row = conn.execute("SELECT id FROM carteiras WHERE nome = ?", (nome,)).fetchone()
    if row is None:
        raise CarteiraInexistente(nome)
    return row["id"]


def tipo_de(conn: sqlite3.Connection, nome: str) -> str:
    row = conn.execute("SELECT tipo FROM carteiras WHERE nome = ?", (nome,)).fetchone()
    if row is None:
        raise CarteiraInexistente(nome)
    return row["tipo"]


def listar(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    return conn.execute("SELECT id, nome, tipo FROM carteiras ORDER BY id").fetchall()


@dataclass(frozen=True)
class SaldoInformado:
    data: str
    valor_centavos: int
    apos_lancamento_id: int


def ultimo_saldo_informado(
    conn: sqlite3.Connection, nome: str, ate: date
) -> SaldoInformado | None:
    row = conn.execute(
        "SELECT data, valor_centavos, apos_lancamento_id FROM saldo_carteira"
        " WHERE carteira_id = ? AND data <= ? ORDER BY data DESC LIMIT 1",
        (id_por_nome(conn, nome), ate.isoformat()),
    ).fetchone()
    return None if row is None else SaldoInformado(*row)


def filtro_apos(base: SaldoInformado | None) -> tuple[str, dict]:
    """Condição SQL (alias `l`) dos lançamentos que ainda não estão no saldo informado."""
    if base is None:
        return "1 = 1", {}
    return (
        "(l.data > :base_data OR (l.data = :base_data AND l.id > :base_id))",
        {"base_data": base.data, "base_id": base.apos_lancamento_id},
    )


def _efeito_sql(carteira_alvo: str) -> str:
    """Expressão SQL do efeito de um lançamento no saldo da carteira `carteira_alvo`."""
    if carteira_alvo == SALARIO:
        transf = (
            "WHEN l.tipo = 'aporte' THEN -l.valor_centavos "
            "WHEN l.tipo = 'resgate' THEN l.valor_centavos "
        )
    else:
        transf = (
            "WHEN l.tipo = 'aporte' THEN l.valor_centavos "
            "WHEN l.tipo = 'resgate' THEN -l.valor_centavos "
        )
    return (
        "CASE "
        "WHEN l.tipo = 'renda' THEN l.valor_centavos "
        "WHEN l.tipo = 'gasto' AND l.pagador = 'eu' THEN -l.valor_centavos "
        "WHEN l.tipo = 'gasto' THEN 0 "
        "WHEN l.tipo = 'ajuste' THEN l.valor_centavos "
        f"{transf}"
        "ELSE 0 END"
    )


def saldo(conn: sqlite3.Connection, nome: str, ate: date) -> int:
    cid = id_por_nome(conn, nome)
    base = ultimo_saldo_informado(conn, nome, ate)
    cond_base, params_base = filtro_apos(base)

    if nome == SALARIO:
        # Aportes/resgates são lançados no investimento, mas também mexem no salário.
        filtro = (
            "(l.carteira_id = :cid OR (l.tipo IN ('aporte','resgate') AND l.carteira_id IN"
            " (SELECT id FROM carteiras WHERE tipo = 'investimento')))"
        )
        params = {"cid": cid}
    else:
        filtro = "l.carteira_id = :cid"
        params = {"cid": cid}

    params.update(params_base, ate=ate.isoformat())
    row = conn.execute(
        f"SELECT COALESCE(SUM({_efeito_sql(nome)}), 0) AS s FROM lancamentos l"
        f" WHERE {filtro} AND {cond_base} AND l.data <= :ate",
        params,
    ).fetchone()
    return (base.valor_centavos if base else 0) + row["s"]


def saldos(conn: sqlite3.Connection, ate: date) -> dict[str, int]:
    return {r["nome"]: saldo(conn, r["nome"], ate) for r in listar(conn)}


def informar_saldo(conn: sqlite3.Connection, nome: str, data: date, valor_centavos: int) -> None:
    """Registra o saldo real da carteira em `data`, já considerando tudo lançado até agora."""
    with conn:
        conn.execute(
            "INSERT INTO saldo_carteira (carteira_id, data, valor_centavos, apos_lancamento_id)"
            " VALUES (?, ?, ?, (SELECT COALESCE(MAX(id), 0) FROM lancamentos))"
            " ON CONFLICT(carteira_id, data) DO UPDATE SET"
            " valor_centavos = excluded.valor_centavos,"
            " apos_lancamento_id = excluded.apos_lancamento_id",
            (id_por_nome(conn, nome), data.isoformat(), valor_centavos),
        )
