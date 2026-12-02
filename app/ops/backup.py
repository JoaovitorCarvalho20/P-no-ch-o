"""Cópia consistente do banco e conferência de totais (para validar uma restauração).

A cifragem e a retenção ficam no deploy/backup.sh; aqui só o que precisa do SQLite.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path


def snapshot(origem: Path, destino: Path) -> None:
    """Cópia consistente mesmo com o bot/painel escrevendo (API de backup do SQLite,
    equivalente ao `sqlite3 .backup`). O destino sai em modo journal normal, arquivo único."""
    destino.parent.mkdir(parents=True, exist_ok=True)
    if destino.exists():
        destino.unlink()
    src = sqlite3.connect(origem, timeout=30)
    dst = sqlite3.connect(destino)
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()
    # reabre: a cópia herda o modo WAL da origem, e a troca só vale numa conexão nova
    dst = sqlite3.connect(destino)
    try:
        dst.execute("PRAGMA journal_mode = DELETE")
        resultado = dst.execute("PRAGMA integrity_check").fetchone()[0]
        if resultado != "ok":
            raise RuntimeError(f"integrity_check falhou: {resultado}")
    finally:
        dst.close()


def snapshot_contas(pasta_contas: Path, destino: Path) -> int:
    """Copia consistente do banco de cada testador para `destino/<id>.db`. Retorna quantos."""
    n = 0
    for banco in sorted(pasta_contas.glob("*.db")):
        snapshot(banco, destino / banco.name)
        n += 1
    return n


def totais(caminho: Path) -> dict[str, int]:
    """Números que precisam bater entre o banco original e um backup restaurado.
    Abre só para leitura: conferir um backup não pode alterá-lo."""
    if not caminho.is_file():
        raise FileNotFoundError(caminho)
    conn = sqlite3.connect(f"{caminho.resolve().as_uri()}?mode=ro", uri=True)
    try:
        q = lambda sql: conn.execute(sql).fetchone()[0] or 0  # noqa: E731
        t = {
            "lancamentos": q("SELECT COUNT(*) FROM lancamentos"),
            "fixos": q("SELECT COUNT(*) FROM fixos"),
            "fixos_mes": q("SELECT COUNT(*) FROM fixos_mes"),
            "metas": q("SELECT COUNT(*) FROM metas"),
            "saldos_informados": q("SELECT COUNT(*) FROM saldo_carteira"),
            "ultimo_lancamento_id": q("SELECT MAX(id) FROM lancamentos"),
        }
        for tipo in ("gasto", "renda", "aporte", "resgate", "ajuste"):
            t[f"soma_{tipo}"] = q(
                f"SELECT SUM(valor_centavos) FROM lancamentos WHERE tipo = '{tipo}'"
            )
        return t
    finally:
        conn.close()
