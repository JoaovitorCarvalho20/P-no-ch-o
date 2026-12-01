"""Transcrição de áudio com faster-whisper, rodando localmente (sem custo, sem enviar áudio
para fora). O modelo é baixado na primeira transcrição e fica em cache."""

from __future__ import annotations

import logging
import threading
from pathlib import Path
from typing import Protocol

log = logging.getLogger(__name__)

# Direciona o Whisper a escrever valores em dígitos e no formato brasileiro.
PROMPT_INICIAL = "Gastos do dia: mercado R$ 45,90; uber R$ 23; almoço R$ 25,00; farmácia R$ 32,50."


class Transcritor(Protocol):
    def transcrever(self, caminho: Path) -> str: ...


class WhisperLocal:
    def __init__(self, modelo: str = "small", device: str = "cpu", compute_type: str = "int8"):
        self.modelo_nome = modelo
        self.device = device
        self.compute_type = compute_type
        self._modelo = None
        self._lock = threading.Lock()

    def _carregar(self):
        with self._lock:
            if self._modelo is None:
                from faster_whisper import WhisperModel  # import pesado: só quando usar

                log.info("carregando modelo whisper '%s'", self.modelo_nome)
                self._modelo = WhisperModel(
                    self.modelo_nome, device=self.device, compute_type=self.compute_type
                )
        return self._modelo

    def transcrever(self, caminho: Path) -> str:
        segmentos, _ = self._carregar().transcribe(
            str(caminho),
            language="pt",
            beam_size=5,
            vad_filter=True,
            initial_prompt=PROMPT_INICIAL,
        )
        return " ".join(s.text.strip() for s in segmentos).strip()
