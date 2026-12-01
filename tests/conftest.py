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


@pytest.fixture
def ctx(conn_seed, tmp_path):
    """Contexto falso do Telegram para chamar handlers sem rede."""
    from app.parsers.llm import SemLLM
    from tests.test_bot_fluxo import Ctx

    return Ctx(
        bot_data={
            "conn": conn_seed,
            "hoje": lambda: HOJE,
            "llm": SemLLM(),
            "comprovantes_dir": tmp_path / "comprovantes",
        }
    )
