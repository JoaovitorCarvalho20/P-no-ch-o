"""Comandos de operação.

python -m app.ops snapshot DESTINO        cópia consistente do banco configurado
python -m app.ops totais [--db CAMINHO]   totais em JSON (padrão: banco configurado)
python -m app.ops comparar A.db B.db      sai com erro se os totais diferirem
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from app.config import load_settings
from app.ops.backup import snapshot, totais


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.ops")
    sub = parser.add_subparsers(dest="comando", required=True)
    p_snap = sub.add_parser("snapshot")
    p_snap.add_argument("destino", type=Path)
    p_tot = sub.add_parser("totais")
    p_tot.add_argument("--db", type=Path)
    p_cmp = sub.add_parser("comparar")
    p_cmp.add_argument("a", type=Path)
    p_cmp.add_argument("b", type=Path)
    args = parser.parse_args(argv)

    if args.comando == "snapshot":
        snapshot(load_settings().db_path, args.destino)
        print(f"snapshot ok: {args.destino}")
    elif args.comando == "totais":
        print(json.dumps(totais(args.db or load_settings().db_path), indent=2))
    else:
        ta, tb = totais(args.a), totais(args.b)
        diferencas = {
            k: (ta.get(k), tb.get(k)) for k in ta.keys() | tb.keys() if ta.get(k) != tb.get(k)
        }
        if diferencas:
            print("TOTAIS DIFERENTES:", json.dumps(diferencas, indent=2))
            return 1
        print(f"totais iguais ({ta['lancamentos']} lançamentos)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
