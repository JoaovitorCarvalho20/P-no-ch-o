"""`python -m app.db init` cria/atualiza o banco e aplica o seed se estiver vazio."""

from __future__ import annotations

import argparse
import sys

from app.config import load_settings
from app.db import conectar, migrar
from app.db.seed import aplicar_seed


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.db")
    parser.add_argument("comando", choices=["init", "migrate"])
    args = parser.parse_args(argv)

    settings = load_settings()
    conn = conectar(settings.db_path)
    novas = migrar(conn)
    print(f"migrações aplicadas: {', '.join(novas) or 'nenhuma'}")
    if args.comando == "init":
        carregou = aplicar_seed(conn, settings.hoje())
        print("seed aplicado" if carregou else "seed ignorado (banco já tem dados)")
    print(f"banco: {settings.db_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
