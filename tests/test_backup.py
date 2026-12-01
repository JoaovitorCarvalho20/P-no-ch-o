"""Fase 7: snapshot consistente e conferência de totais (teste de restauração)."""

import sqlite3

from app.db import conectar, migrar
from app.db.seed import aplicar_seed
from app.ops.__main__ import main as ops
from app.ops.backup import snapshot, totais
from app.services import fixos, lancamentos
from tests.conftest import HOJE


def banco_com_dados(caminho):
    conn = conectar(caminho)  # modo WAL, como em produção
    migrar(conn)
    aplicar_seed(conn, HOJE)
    lancamentos.lancar(
        conn, data=HOJE, valor_centavos=4590, tipo="gasto", categoria="alimentacao", origem="texto"
    )
    lancamentos.lancar(conn, data=HOJE, valor_centavos=100000, tipo="aporte", origem="texto")
    fixos.pagar(conn, fixos.buscar_por_nome(conn, "claude")["id"], HOJE)
    return conn


def test_snapshot_reproduz_os_totais(tmp_path):
    conn = banco_com_dados(tmp_path / "financas.db")
    destino = tmp_path / "restaurado" / "financas.db"
    snapshot(tmp_path / "financas.db", destino)  # com a conexão do "bot" ainda aberta

    original, copia = totais(tmp_path / "financas.db"), totais(destino)
    assert original == copia
    assert original["lancamentos"] == 3
    assert original["soma_gasto"] == 4590 + 11000
    assert original["soma_aporte"] == 100000
    # a cópia é um arquivo único (sem -wal), pronta para ser compactada
    modo = sqlite3.connect(destino).execute("PRAGMA journal_mode").fetchone()[0]
    assert modo == "delete"
    conn.close()


def test_comparar_detecta_diferenca(tmp_path, capsys):
    conn = banco_com_dados(tmp_path / "financas.db")
    copia = tmp_path / "copia.db"
    snapshot(tmp_path / "financas.db", copia)
    assert ops(["comparar", str(copia), str(tmp_path / "financas.db")]) == 0

    lancamentos.lancar(conn, data=HOJE, valor_centavos=100, tipo="gasto", origem="texto")
    assert ops(["comparar", str(copia), str(tmp_path / "financas.db")]) == 1
    assert "TOTAIS DIFERENTES" in capsys.readouterr().out
    conn.close()
