# Imagem única do Pé no Chão. O mesmo "molde" vira três contêineres (bot, painel, backup);
# o que muda entre eles é só o comando, definido no compose.yaml.

# 1) Base: Debian enxuto já com Python 3.12 (a versão do plano), seja qual for o servidor.
FROM python:3.12-slim

# 2) Variáveis de ambiente fixas da imagem.
#    PYTHONUNBUFFERED: logs aparecem na hora no `docker compose logs`.
#    HF_HOME: onde o Whisper guarda o modelo (vai num volume, para não baixar de novo).
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    TZ=America/Sao_Paulo \
    HOME=/app/cache \
    HF_HOME=/app/cache/huggingface \
    HF_HUB_DISABLE_TELEMETRY=1

# 3) Pacotes do sistema: age (cifra o backup), tzdata (fuso para o `date` do backup) e
#    Tesseract com o idioma português (OCR das fotos de comprovante).
RUN apt-get update \
 && apt-get install -y --no-install-recommends age tzdata tesseract-ocr tesseract-ocr-por \
 && rm -rf /var/lib/apt/lists/*
# O OCR usa no máximo 2 threads: o servidor tem 4 e roda outros serviços.
ENV OMP_THREAD_LIMIT=2

WORKDIR /app

# 4) Dependências ANTES do código: o Docker reaproveita esta camada (cache) enquanto o
#    requirements.txt não mudar, então rebuilds depois de editar o código ficam rápidos.
COPY requirements.txt .
RUN pip install -r requirements.txt

# 5) Código da aplicação (o .dockerignore deixa de fora .env, dados, testes, .git...).
COPY app ./app
COPY migrations ./migrations
COPY seeds ./seeds
COPY deploy/backup.sh deploy/backup-loop.sh deploy/restaurar.sh ./deploy/
COPY .streamlit ./.streamlit

# 6) Usuário sem privilégios (UID 1000, o mesmo do usuário comum na maioria dos Linux,
#    para os arquivos nas pastas montadas ficarem com o dono certo).
RUN useradd --uid 1000 --create-home --home-dir /app/cache app \
 && chmod +x deploy/*.sh \
 && mkdir -p data/comprovantes logs backups cache \
 && chown -R app:app data logs backups cache
USER app

# Comando padrão (o compose.yaml troca por serviço).
CMD ["python", "-m", "app.bot"]
