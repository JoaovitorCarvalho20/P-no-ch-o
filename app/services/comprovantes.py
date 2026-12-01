"""Regras dos comprovantes: hash contra duplicata (PLANO 5.5) e armazenamento do original."""

from __future__ import annotations

import hashlib
import re
import shutil
import time
import unicodedata
from datetime import date
from pathlib import Path

PENDENTES = "_pendentes"  # arquivos aguardando confirmação no bot


def _normalizar_estabelecimento(nome: str | None) -> str:
    sem = unicodedata.normalize("NFKD", nome or "")
    sem = "".join(c for c in sem if not unicodedata.combining(c)).upper()
    return re.sub(r"[^A-Z0-9]", "", sem)[:30]


def calcular_hash(
    chave_acesso: str | None, estabelecimento: str | None, data: date, valor_centavos: int
) -> str:
    """Chave da NFC-e quando existir (idêntica na foto e no PDF do mesmo cupom);
    senão SHA-256 de estabelecimento normalizado + data + valor."""
    if chave_acesso:
        return f"nfce:{chave_acesso}"
    base = f"{_normalizar_estabelecimento(estabelecimento)}|{data.isoformat()}|{valor_centavos}"
    return "sha256:" + hashlib.sha256(base.encode()).hexdigest()


def pasta_pendentes(raiz: Path) -> Path:
    pasta = raiz / PENDENTES
    pasta.mkdir(parents=True, exist_ok=True, mode=0o700)
    return pasta


def arquivar(temporario: Path, raiz: Path, hash_: str, data: date) -> str:
    """Move o original para <raiz>/AAAA/MM/<hash>.<ext> (permissão 600).
    Retorna o caminho relativo à raiz, que é o que vai no banco."""
    nome = re.sub(r"[^a-z0-9]", "", hash_.split(":", 1)[-1].lower())[:24]
    destino_rel = (
        Path(f"{data.year:04d}") / f"{data.month:02d}" / f"{nome}{temporario.suffix.lower()}"
    )
    destino = raiz / destino_rel
    destino.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    shutil.move(str(temporario), destino)
    destino.chmod(0o600)
    return destino_rel.as_posix()


def descartar(caminho: Path | str | None) -> None:
    if caminho:
        Path(caminho).unlink(missing_ok=True)


def limpar_pendentes(raiz: Path, horas: int = 24) -> int:
    """Apaga arquivos de confirmações abandonadas."""
    pasta = raiz / PENDENTES
    if not pasta.is_dir():
        return 0
    limite = time.time() - horas * 3600
    apagados = 0
    for arquivo in pasta.iterdir():
        if arquivo.is_file() and arquivo.stat().st_mtime < limite:
            arquivo.unlink(missing_ok=True)
            apagados += 1
    return apagados
