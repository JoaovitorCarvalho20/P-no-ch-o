#!/usr/bin/env bash
# Restaura um backup numa pasta separada e mostra os totais (não mexe no banco em uso).
#
#   deploy/restaurar.sh BACKUP.tar.gz.age CHAVE_PRIVADA_AGE PASTA_DESTINO [BANCO_PARA_COMPARAR]
#
# Com BANCO_PARA_COMPARAR, sai com erro se os totais forem diferentes (teste de restauração).
set -euo pipefail

if [[ $# -lt 3 ]]; then
  sed -n '2,6p' "$0" | sed 's/^# \{0,1\}//'
  exit 2
fi
BACKUP="$1"; CHAVE="$2"; DESTINO="$3"; COMPARAR="${4:-}"
APP_DIR="${APP_DIR:-$(cd "$(dirname "$0")/.." && pwd)}"
# no PC/servidor usa o .venv; no contêiner (sem .venv) usa o python do sistema
if [[ -z "${PYTHON:-}" ]]; then
  if [[ -x "$APP_DIR/.venv/bin/python" ]]; then PYTHON="$APP_DIR/.venv/bin/python"; else PYTHON=python3; fi
fi

if [[ -e "$DESTINO" && -n "$(ls -A "$DESTINO" 2>/dev/null)" ]]; then
  echo "erro: $DESTINO não está vazia (a restauração nunca sobrescreve)" >&2
  exit 1
fi
mkdir -p "$DESTINO"
umask 077
age -d -i "$CHAVE" "$BACKUP" | tar xzf - -C "$DESTINO"
echo "restaurado em $DESTINO:"
ls -la "$DESTINO"

cd "$APP_DIR"
"$PYTHON" -m app.ops totais --db "$DESTINO/financas.db"
if [[ -n "$COMPARAR" ]]; then
  "$PYTHON" -m app.ops comparar "$DESTINO/financas.db" "$COMPARAR"
fi
