from datetime import date

import pytest

from app.db import conectar, migrar
from app.db.seed import aplicar_seed

HOJE = date(2026, 12, 1)


@pytest.fixture
def conn():
    c = conectar(":memory:")
    migrar(c)
    yield c
    c.close()


@pytest.fixture
def conn_seed(conn):
    aplicar_seed(conn, HOJE)
    return conn
