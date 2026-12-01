"""`python -m app.api` sobe a API em 127.0.0.1:8601 (API_HOST/API_PORT mudam isso)."""

import os

import uvicorn

from app.api.main import criar_app
from app.config import load_settings
from app.logging_setup import configurar_logs

if __name__ == "__main__":
    settings = load_settings()
    configurar_logs(settings.log_dir, "api")
    uvicorn.run(
        criar_app(settings),
        host=os.getenv("API_HOST", "127.0.0.1"),
        port=int(os.getenv("API_PORT", "8601")),
        proxy_headers=True,
        forwarded_allow_ips="127.0.0.1",
        access_log=False,  # o log de acesso traria caminhos com datas/ids; não precisamos
    )
