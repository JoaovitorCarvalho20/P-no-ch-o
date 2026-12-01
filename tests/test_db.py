import sqlite3

import pytest

from app.db import migrar
from app.db.seed import aplicar_seed
from tests.conftest import HOJE


def test_migracao_idempotente(conn):
    assert migrar(conn) == []


def test_seed_so_em_banco_vazio(conn):
    assert aplicar_seed(conn, HOJE) is True
    assert aplicar_seed(conn, HOJE) is False
    assert conn.execute("SELECT COUNT(*) FROM fixos").fetchone()[0] == 5


def test_valor_negativo_recusado_pelo_banco(conn_seed):
    with pytest.raises(sqlite3.IntegrityError):
        conn_seed.execute(
            "INSERT INTO lancamentos (data, valor_centavos, tipo, carteira_id, origem)"
            " VALUES ('2026-12-01', -100, 'gasto', 1, 'texto')"
        )


def test_parte_empresa_maior_que_total_recusada(conn_seed):
    with pytest.raises(sqlite3.IntegrityError):
        conn_seed.execute(
            "INSERT INTO fixos (nome, valor_total_centavos, parte_empresa_centavos)"
            " VALUES ('x', 100, 200)"
        )
