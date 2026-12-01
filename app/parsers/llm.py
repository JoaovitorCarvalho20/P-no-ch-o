"""Fallback LLM para textos que a regex não resolve.

O provedor ainda não foi escolhido (PLANO.md, seção 11). Qualquer implementação deve
devolver um `Rascunho` (ou None) a partir do JSON {valor_centavos, categoria, descricao, data}.
Enquanto não houver provedor, o bot usa `SemLLM` e pede para o usuário reformular.
"""

from __future__ import annotations

from datetime import date
from typing import Protocol

from app.parsers.texto import Rascunho


class ExtratorLLM(Protocol):
    async def extrair(self, texto: str, hoje: date) -> Rascunho | None: ...


class SemLLM:
    async def extrair(self, texto: str, hoje: date) -> Rascunho | None:
        return None
