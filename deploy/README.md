# Deploy com Docker (Fase 7)

## Os conceitos, em 1 minuto

| Termo | No projeto |
|---|---|
| **Imagem** | O "molde" pronto: Python 3.12 + dependências + código. Receita no [`Dockerfile`](../Dockerfile). Uma só imagem (`pe-no-chao:latest`) para tudo. |
| **Contêiner** | Um processo rodando a partir da imagem, isolado. Temos três: `bot`, `painel` e `backup`. Mesma imagem, comandos diferentes. |
| **Volume / bind mount** | Pasta do servidor "emprestada" ao contêiner (`./data` → `/app/data`). O contêiner é descartável; os dados ficam na pasta. |
| **Porta publicada** | `127.0.0.1:8501:8501`: a porta do painel só abre no próprio servidor. A Tailscale publica dentro da sua rede. |
| **Compose** | O [`compose.yaml`](../compose.yaml) descreve os três contêineres juntos; `docker compose` os gerencia. |
| **restart: unless-stopped** | Se o processo cair, ou quando o servidor reinicia, o Docker sobe de novo sozinho. |

Segredos (`.env`) **nunca entram na imagem**: o `.dockerignore` os exclui e o compose os
injeta como variáveis de ambiente na hora de rodar.

```
~/pe-no-chao/          (clone do GitHub)
  .env                 segredos, chmod 600
  data/                banco + comprovantes   ┐ montadas nos contêineres
  logs/  cache/        logs, modelo Whisper   │ (sobrevivem a rebuilds e
  backups/             backups cifrados       ┘  a `docker compose down`)
```

## 1. Chave do backup (no seu PC, uma vez)

O backup é cifrado com [age](https://github.com/FiloSottile/age). A chave **privada fica com
você, fora do servidor**. Dá para gerar com a própria imagem, sem instalar nada:

```bash
docker run --rm pe-no-chao:latest age-keygen > chave-backup-pe-no-chao.txt
# a linha "# public key: age1..." é a chave PÚBLICA, que vai no .env do servidor
```

Guarde o arquivo num lugar seguro (gerenciador de senhas, pendrive). Sem ele, os backups
não podem ser restaurados.

## 2. Instalar no servidor

```bash
# Docker (uma vez). Depois saia e entre de novo no SSH para o grupo valer.
curl -fsSL https://get.docker.com | sudo sh
sudo usermod -aG docker $USER

# Projeto
git clone https://github.com/JoaovitorCarvalho20/P-no-ch-o.git ~/pe-no-chao
cd ~/pe-no-chao
cp .env.example .env && chmod 600 .env
nano .env        # TELEGRAM_TOKEN, OWNER_CHAT_ID, BACKUP_AGE_RECIPIENT=age1...
mkdir -p data logs cache backups   # criadas pelo seu usuário (UID 1000, o mesmo do contêiner)

docker compose up -d --build       # constrói a imagem e sobe os três contêineres
tailscale serve --bg --https=8444 8501   # painel em https://<servidor>.<tailnet>.ts.net:8444
```

> **Nunca publique o painel na porta 443 se ela tiver Funnel** (`tailscale serve status`
> mostra "Funnel on"): Funnel abre para a internet inteira. Use uma porta própria
> (`--https=8444`), que fica só na sua rede Tailscale, e confira com `tailscale serve status`
> que ela aparece como `(tailnet only)`.

> **Desligue o bot do PC** quando o do servidor subir: dois processos com o mesmo token
> brigam pelas mensagens (erro 409 Conflict no log).

### Levar os dados que já estão no PC (opcional)

```powershell
# no PC: cópia consistente e envio
.\.venv\Scripts\python.exe -m app.ops snapshot migrar.db
scp migrar.db churimenos@<servidor>:~/pe-no-chao/data/financas.db
```

Faça isso **antes** do primeiro `docker compose up`. Se já subiu: `docker compose stop`,
apague `data/financas.db-wal` e `data/financas.db-shm`, copie e `docker compose start`.

## 3. Conferir os critérios de aceite

```bash
docker compose ps                  # bot e backup "Up", painel "Up (healthy)"
sudo reboot                        # na volta, `docker compose ps` deve mostrar tudo de novo

# backup agora + teste de restauração em outra pasta
docker compose exec backup /app/deploy/backup.sh
scp chave-backup-pe-no-chao.txt churimenos@<servidor>:/tmp/chave.txt   # (do PC, só para o teste)
ultimo=$(ls -t backups/*.age | head -1)
docker compose run --rm --no-deps -v /tmp/chave.txt:/tmp/chave.txt:ro backup \
  /app/deploy/restaurar.sh /app/$ultimo /tmp/chave.txt /tmp/restaurado /app/data/financas.db
# esperado: "totais iguais (N lançamentos)"
rm /tmp/chave.txt
```

E no celular, com o Tailscale ligado, abra `https://<servidor>.<tailnet>.ts.net:8444`.

## Dia a dia

| Tarefa | Comando (em `~/pe-no-chao`) |
|---|---|
| Ver o que está rodando | `docker compose ps` |
| Logs ao vivo | `docker compose logs -f bot` (ou `painel`, `backup`) |
| Atualizar para a versão do GitHub | `git pull && docker compose up -d --build` |
| Reiniciar um serviço | `docker compose restart bot` |
| Abrir um terminal dentro do contêiner | `docker compose exec bot bash` |
| Parar tudo (dados ficam) | `docker compose down` |
| Backup agora | `docker compose exec backup /app/deploy/backup.sh` |
| Espaço usado pelo Docker | `docker system df` |
| Limpar imagens antigas | `docker image prune` |

O backup roda todo dia às 03:30 (`BACKUP_HORA` no `.env` muda o horário), guarda 30 dias
(`BACKUP_RETENCAO_DIAS`) e, se o servidor estava desligado, faz um ao ligar. Os logs ficam
em `docker compose logs` e em `logs/` (rotacionados); nunca registram valores nem o token.
O modelo do Whisper (~480 MB) é baixado no primeiro áudio, em `cache/huggingface`.
