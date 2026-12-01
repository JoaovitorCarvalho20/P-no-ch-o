#!/usr/bin/env bash
# Agendador do contêiner de backup: roda deploy/backup.sh todo dia em BACKUP_HORA (padrão 03:30).
# Ao iniciar, se o último backup tiver mais de 24 h (servidor estava desligado), faz um na hora.
set -uo pipefail

HORA="${BACKUP_HORA:-03:30}"
DIR="${BACKUP_DIR:-/app/backups}"
BACKUP="$(dirname "$0")/backup.sh"

rodar() { "$BACKUP" || echo "[backup] FALHOU ($(date '+%F %T'))" >&2; }

echo "[backup] agendado para todo dia às $HORA"
if [[ -z "$(find "$DIR" -maxdepth 1 -name 'financas-*.tar.gz.age' -mmin -1440 2>/dev/null)" ]]; then
  echo "[backup] nenhum backup nas últimas 24 h: rodando agora"
  rodar
fi

while true; do
  agora=$(date +%s)
  alvo=$(date -d "today $HORA" +%s)
  (( alvo <= agora )) && alvo=$(date -d "tomorrow $HORA" +%s)
  sleep $(( alvo - agora ))
  rodar
done
