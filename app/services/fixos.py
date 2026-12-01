"""Gastos fixos e o controle mensal (`fixos_mes`)."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import date

from app.services import lancamentos
from app.services.carteiras import SALARIO
from app.services.periodo import dia_no_mes, mes_de


class FixoInexistente(LookupError):
    pass


@dataclass(frozen=True)
class FixoDoMes:
    fixo_id: int
    nome: str
    custo_meu_centavos: int
    valor_total_centavos: int
    parte_empresa_centavos: int
    dia_vencimento: int | None
    vencimento: date | None
    status: str
    lancamento_id: int | None
    reembolso_enviado: bool = False

    @property
    def aguarda_reembolso(self) -> bool:
        """Pago por você, com parte da empresa, e o comprovante ainda não foi enviado."""
        return (
            self.status == "pago"
            and self.parte_empresa_centavos > 0
            and not self.reembolso_enviado
        )


def custo_meu(row: sqlite3.Row) -> int:
    return row["valor_total_centavos"] - row["parte_empresa_centavos"]


def ativos(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    return conn.execute("SELECT * FROM fixos WHERE ativo = 1 ORDER BY id").fetchall()


def todos(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    """Ativos primeiro, depois inativos."""
    return conn.execute("SELECT * FROM fixos ORDER BY ativo DESC, id").fetchall()


def obter(conn: sqlite3.Connection, fixo_id: int) -> sqlite3.Row:
    row = conn.execute("SELECT * FROM fixos WHERE id = ?", (fixo_id,)).fetchone()
    if row is None:
        raise FixoInexistente(fixo_id)
    return row


def buscar_por_nome(conn: sqlite3.Connection, termo: str) -> sqlite3.Row:
    """Busca tolerante: nome exato (sem caixa) ou único que contenha o termo."""
    termo = termo.strip().lower()
    todos = ativos(conn)
    exatos = [f for f in todos if f["nome"].lower() == termo]
    if exatos:
        return exatos[0]
    parciais = [f for f in todos if termo in f["nome"].lower()]
    if len(parciais) == 1:
        return parciais[0]
    raise FixoInexistente(termo)


def salvar(
    conn: sqlite3.Connection,
    *,
    nome: str,
    valor_total_centavos: int,
    parte_empresa_centavos: int = 0,
    dia_vencimento: int | None = None,
    eventual_pagador: str | None = None,
    ativo: bool = True,
    fixo_id: int | None = None,
) -> int:
    valores = (
        nome, valor_total_centavos, parte_empresa_centavos, dia_vencimento,
        eventual_pagador, int(ativo),
    )
    with conn:
        if fixo_id is None:
            cur = conn.execute(
                "INSERT INTO fixos (nome, valor_total_centavos, parte_empresa_centavos,"
                " dia_vencimento, eventual_pagador, ativo) VALUES (?, ?, ?, ?, ?, ?)",
                valores,
            )
            return cur.lastrowid
        conn.execute(
            "UPDATE fixos SET nome = ?, valor_total_centavos = ?, parte_empresa_centavos = ?,"
            " dia_vencimento = ?, eventual_pagador = ?, ativo = ? WHERE id = ?",
            (*valores, fixo_id),
        )
        return fixo_id


def gerar_mes(conn: sqlite3.Connection, mes: str) -> int:
    """Cria a linha 'pendente' de cada fixo ativo no mês. Idempotente."""
    with conn:
        cur = conn.execute(
            "INSERT OR IGNORE INTO fixos_mes (fixo_id, mes)"
            " SELECT id, ? FROM fixos WHERE ativo = 1",
            (mes,),
        )
    return cur.rowcount


def do_mes(conn: sqlite3.Connection, mes: str) -> list[FixoDoMes]:
    gerar_mes(conn, mes)
    rows = conn.execute(
        "SELECT f.*, fm.status, fm.lancamento_id, fm.reembolso_enviado FROM fixos_mes fm"
        " JOIN fixos f ON f.id = fm.fixo_id WHERE fm.mes = ? ORDER BY f.id",
        (mes,),
    ).fetchall()
    return [
        FixoDoMes(
            fixo_id=r["id"],
            nome=r["nome"],
            custo_meu_centavos=custo_meu(r),
            valor_total_centavos=r["valor_total_centavos"],
            parte_empresa_centavos=r["parte_empresa_centavos"],
            dia_vencimento=r["dia_vencimento"],
            vencimento=dia_no_mes(mes, r["dia_vencimento"]) if r["dia_vencimento"] else None,
            status=r["status"],
            lancamento_id=r["lancamento_id"],
            reembolso_enviado=bool(r["reembolso_enviado"]),
        )
        for r in rows
    ]


def marcar_reembolso_enviado(conn: sqlite3.Connection, fixo_id: int, mes: str) -> None:
    with conn:
        conn.execute(
            "UPDATE fixos_mes SET reembolso_enviado = 1 WHERE fixo_id = ? AND mes = ?",
            (fixo_id, mes),
        )


def _status_atual(conn: sqlite3.Connection, fixo_id: int, mes: str) -> str:
    gerar_mes(conn, mes)
    row = conn.execute(
        "SELECT status FROM fixos_mes WHERE fixo_id = ? AND mes = ?", (fixo_id, mes)
    ).fetchone()
    if row is None:  # fixo inativo
        raise FixoInexistente(fixo_id)
    return row["status"]


class FixoJaPago(Exception):
    pass


def _registrar_pagamento(
    conn: sqlite3.Connection, fixo_id: int, data: date, *, pagador: str, status: str,
    origem: str, carteira: str,
) -> int:
    mes = mes_de(data)
    fixo = obter(conn, fixo_id)
    if _status_atual(conn, fixo_id, mes) in ("pago", "pago_outro"):
        raise FixoJaPago(fixo["nome"])
    with conn:  # lançamento e status na mesma transação
        lanc_id = lancamentos.lancar(
            conn,
            data=data,
            valor_centavos=custo_meu(fixo),
            tipo="gasto",
            origem=origem,
            carteira=carteira,
            categoria="fixo",
            descricao=fixo["nome"],
            pagador=pagador,
            fixo_id=fixo_id,
            commit=False,
        )
        conn.execute(
            "UPDATE fixos_mes SET status = ?, lancamento_id = ? WHERE fixo_id = ? AND mes = ?",
            (status, lanc_id, fixo_id, mes),
        )
    return lanc_id


def pagar(
    conn: sqlite3.Connection, fixo_id: int, data: date, *, origem: str = "texto",
    carteira: str = SALARIO,
) -> int:
    return _registrar_pagamento(
        conn, fixo_id, data, pagador="eu", status="pago", origem=origem, carteira=carteira
    )


def pagou_outro(
    conn: sqlite3.Connection, fixo_id: int, data: date, quem: str, *, origem: str = "texto"
) -> int:
    if not quem or quem.strip().lower() == "eu":
        raise ValueError("informe quem pagou")
    return _registrar_pagamento(
        conn, fixo_id, data, pagador=quem.strip().lower(), status="pago_outro",
        origem=origem, carteira=SALARIO,
    )


def atualizar_atrasados(conn: sqlite3.Connection, hoje: date) -> list[FixoDoMes]:
    """Marca como 'atrasado' os pendentes cujo vencimento já passou. Retorna os novos atrasados."""
    mes = mes_de(hoje)
    novos = [
        f for f in do_mes(conn, mes)
        if f.status == "pendente" and f.vencimento is not None and f.vencimento < hoje
    ]
    with conn:
        conn.executemany(
            "UPDATE fixos_mes SET status = 'atrasado' WHERE fixo_id = ? AND mes = ?",
            [(f.fixo_id, mes) for f in novos],
        )
    return novos
