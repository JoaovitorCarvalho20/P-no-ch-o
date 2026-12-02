#!/usr/bin/env bash
# Backup diário: snapshot consistente do SQLite + comprovantes, cifrado com age, retenção N dias.
# Variáveis (ambiente ou .env): BACKUP_AGE_RECIPIENT (obrigatória, chave PÚBLICA age1...),
#                      BACKUP_DIR (padrão: <app>/backups), BACKUP_RETENCAO_DIAS (padrão: 30)
set -euo pipefail

APP_DIR="${APP_DIR:-$(cd "$(dirname "$0")/.." && pwd)}"
# no PC/servidor usa o .venv; no contêiner (sem .venv) usa o python do sistema
if [[ -z "${PYTHON:-}" ]]; then
  if [[ -x "$APP_DIR/.venv/bin/python" ]]; then PYTHON="$APP_DIR/.venv/bin/python"; else PYTHON=python3; fi
fi
cd "$APP_DIR"

ler_env() {  # lê uma chave do .env sem executar o arquivo (no contêiner não há .env)
  [[ -f .env ]] || return 0
  sed -n "s/^$1=//p" .env | tail -n 1
}
RECIPIENT="${BACKUP_AGE_RECIPIENT:-$(ler_env BACKUP_AGE_RECIPIENT)}"
BACKUP_DIR="${BACKUP_DIR:-$(ler_env BACKUP_DIR)}"
BACKUP_DIR="${BACKUP_DIR:-$APP_DIR/backups}"
RETENCAO="${BACKUP_RETENCAO_DIAS:-$(ler_env BACKUP_RETENCAO_DIAS)}"
RETENCAO="${RETENCAO:-30}"
COMPROVANTES="${COMPROVANTES_DIR:-$(ler_env COMPROVANTES_DIR)}"
COMPROVANTES="${COMPROVANTES:-data/comprovantes}"

if [[ -z "$RECIPIENT" ]]; then
  echo "erro: defina BACKUP_AGE_RECIPIENT no .env (chave pública do age)" >&2
  exit 1
fi
command -v age >/dev/null || { echo "erro: 'age' não instalado" >&2; exit 1; }

umask 077
tmp="$(mktemp -d)"
nome="financas-$(date +%Y%m%d-%H%M%S).tar.gz.age"
trap 'rm -rf "$tmp" "$BACKUP_DIR/$nome.parcial"' EXIT

"$PYTHON" -m app.ops snapshot "$tmp/financas.db" >/dev/null
partes=(-C "$tmp" financas.db)
# bancos dos testadores (beta): um arquivo por pessoa, em contas/
"$PYTHON" -m app.ops snapshot-contas "$tmp/contas" >/dev/null
[[ -d "$tmp/contas" ]] && partes+=(-C "$tmp" contas)
if [[ -d "$COMPROVANTES" ]]; then
  # caminho absoluto: no tar, cada -C é relativo ao -C anterior
  pai="$(cd "$(dirname "$COMPROVANTES")" && pwd)"
  partes+=(-C "$pai" "$(basename "$COMPROVANTES")")
fi

mkdir -p "$BACKUP_DIR"
tar czf - "${partes[@]}" | age -r "$RECIPIENT" -o "$BACKUP_DIR/$nome.parcial"
mv "$BACKUP_DIR/$nome.parcial" "$BACKUP_DIR/$nome"

find "$BACKUP_DIR" -maxdepth 1 -name 'financas-*.tar.gz.age' -mtime +"$RETENCAO" -delete
echo "backup ok: $nome ($(du -h "$BACKUP_DIR/$nome" | cut -f1))"
