#!/usr/bin/env bash
# Atualiza o servidor com a versão do main. Chamado pelo GitHub Actions (ver .github/workflows/ci.yml).
# Se a API não responder depois da atualização, volta para a versão anterior automaticamente.
set -euo pipefail

cd "$(dirname "$0")/.."
antes=$(git rev-parse --short HEAD)

git fetch -q origin main
git reset -q --hard origin/main
depois=$(git rev-parse --short HEAD)

if [[ "$antes" == "$depois" ]]; then
  echo "já estava na versão $depois: nada a fazer"
  exit 0
fi

echo "atualizando $antes -> $depois"
docker compose build api bot
docker compose up -d api bot

saudavel() {
  for _ in $(seq 1 30); do
    curl -sf http://127.0.0.1:8601/api/saude >/dev/null && return 0
    sleep 2
  done
  return 1
}

if saudavel; then
  echo "deploy ok: $antes -> $depois"
else
  echo "a API não respondeu na versão $depois: voltando para $antes" >&2
  git reset -q --hard "$antes"
  docker compose build api bot
  docker compose up -d api bot
  exit 1
fi
