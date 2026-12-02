"""Comandos de operação.

python -m app.ops snapshot DESTINO        cópia consistente do banco configurado
python -m app.ops snapshot-contas DESTINO copia o banco de cada testador (pasta)
python -m app.ops totais [--db CAMINHO]   totais em JSON (padrão: banco configurado)
python -m app.ops comparar A.db B.db      sai com erro se os totais diferirem
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from app.config import load_settings
from app.ops.backup import snapshot, snapshot_contas, totais


def _usuario(acao: str, nome: str, ler_senha=None) -> int:
    """Cria usuário ou troca a senha. A senha é digitada sem eco (nunca vai para argumentos)."""
    import getpass

    from app.db import conectar, migrar
    from app.services import autenticacao

    ler_senha = ler_senha or getpass.getpass
    senha = ler_senha("Senha (mín. 10 caracteres): ")
    if senha != ler_senha("Repita a senha: "):
        print("As senhas não conferem.")
        return 1
    conn = conectar(load_settings().db_path)
    migrar(conn)
    try:
        if acao == "criar":
            autenticacao.criar_usuario(conn, nome, senha)
            print(f"usuário '{nome.strip().lower()}' criado")
        else:
            autenticacao.trocar_senha(conn, nome, senha)
            print(f"senha de '{nome.strip().lower()}' trocada (sessões abertas foram encerradas)")
    except ValueError as e:
        print(f"erro: {e}")
        return 1
    except LookupError:
        print(f"erro: usuário '{nome}' não existe")
        return 1
    except Exception as e:  # nome repetido etc.
        print(f"erro: {type(e).__name__}")
        return 1
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.ops")
    sub = parser.add_subparsers(dest="comando", required=True)
    p_snap = sub.add_parser("snapshot")
    p_snap.add_argument("destino", type=Path)
    p_snc = sub.add_parser("snapshot-contas", help="copia o banco de cada testador")
    p_snc.add_argument("destino", type=Path)
    p_tot = sub.add_parser("totais")
    p_tot.add_argument("--db", type=Path)
    p_cmp = sub.add_parser("comparar")
    p_cmp.add_argument("a", type=Path)
    p_cmp.add_argument("b", type=Path)
    p_usr = sub.add_parser("usuario", help="login do painel web")
    p_usr.add_argument("acao", choices=["criar", "senha"])
    p_usr.add_argument("nome")
    args = parser.parse_args(argv)

    if args.comando == "usuario":
        return _usuario(args.acao, args.nome)
    if args.comando == "snapshot":
        snapshot(load_settings().db_path, args.destino)
        print(f"snapshot ok: {args.destino}")
    elif args.comando == "snapshot-contas":
        n = snapshot_contas(load_settings().contas_dir, args.destino)
        print(f"snapshot de {n} conta(s) ok: {args.destino}")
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
