"""Números falados em português -> dígitos, para o texto vindo de transcrição de áudio.

'almoço vinte e cinco reais'                  -> 'almoço 25 reais'
'quarenta e cinco reais e noventa centavos'   -> '45,90'
'quarenta e cinco com noventa'                -> '45,90'
'mil e duzentos de aluguel'                   -> '1200 de aluguel'
'sessenta ou setenta'                         -> '60 ou 70' (ambíguo: o bot pergunta)
"""

from __future__ import annotations

import re

from app.parsers.texto import normalizar

_VALORES = {
    "zero": 0, "um": 1, "uma": 1, "dois": 2, "duas": 2, "tres": 3, "quatro": 4, "cinco": 5,
    "seis": 6, "sete": 7, "oito": 8, "nove": 9, "dez": 10, "onze": 11, "doze": 12,
    "treze": 13, "quatorze": 14, "catorze": 14, "quinze": 15, "dezesseis": 16,
    "dezasseis": 16, "dezessete": 17, "dezoito": 18, "dezenove": 19,
    "vinte": 20, "trinta": 30, "quarenta": 40, "cinquenta": 50, "sessenta": 60,
    "setenta": 70, "oitenta": 80, "noventa": 90,
    "cem": 100, "cento": 100, "duzentos": 200, "duzentas": 200, "trezentos": 300,
    "trezentas": 300, "quatrocentos": 400, "quatrocentas": 400, "quinhentos": 500,
    "quinhentas": 500, "seiscentos": 600, "seiscentas": 600, "setecentos": 700,
    "setecentas": 700, "oitocentos": 800, "oitocentas": 800, "novecentos": 900,
    "novecentas": 900,
}
_MOEDA = {"reais", "real", "conto", "contos", "pila", "pilas", "mil"}


def _ordem(v: int) -> int:
    if v >= 1000:
        return 1000
    if v >= 100:
        return 100
    if v >= 20:
        return 10
    return 1


def _chave(token: str) -> str:
    return normalizar(token.strip(".,;:!?"))


def _eh_numero(token: str) -> bool:
    return _chave(token) in _VALORES or _chave(token) == "mil"


def _ler_sequencia(tokens: list[str], i: int) -> tuple[int, int] | None:
    """Lê um número por extenso a partir de tokens[i]. Retorna (valor, próximo índice)."""
    total, atual, ultima_ordem = 0, 0, 10_000
    j, usados = i, 0
    while j < len(tokens):
        chave = _chave(tokens[j])
        if chave == "mil":
            total += (atual or 1) * 1000
            atual, ultima_ordem = 0, 1000
            j, usados = j + 1, usados + 1
        elif chave in _VALORES:
            v = _VALORES[chave]
            if _ordem(v) >= ultima_ordem:  # 'quarenta e cinco e noventa': para antes de noventa
                break
            atual += v
            ultima_ordem = _ordem(v)
            j, usados = j + 1, usados + 1
        else:
            break
        # 'e' só continua o número se o próximo token também for número e couber na ordem
        if j + 1 < len(tokens) and _chave(tokens[j]) == "e" and _eh_numero(tokens[j + 1]):
            prox = _chave(tokens[j + 1])
            if prox == "mil" or _ordem(_VALORES[prox]) < ultima_ordem:
                j += 1
                continue
        # sem 'e': só segue para 'mil' ('dois mil') ou após 'mil' ('mil duzentos')
        if j < len(tokens) and (_chave(tokens[j]) == "mil" or ultima_ordem == 1000):
            continue
        break
    if usados == 0:
        return None
    return total + atual, j


def fala_para_digitos(texto: str) -> str:
    tokens = texto.split()
    saida: list[str] = []
    i = 0
    while i < len(tokens):
        lido = _ler_sequencia(tokens, i) if _eh_numero(tokens[i]) else None
        if lido is None:
            saida.append(tokens[i])
            i += 1
            continue
        valor, j = lido
        sozinho_um = j == i + 1 and _chave(tokens[i]) in ("um", "uma")
        prox = _chave(tokens[j]) if j < len(tokens) else ""
        if sozinho_um and prox not in _MOEDA:
            saida.append(tokens[i])  # 'um café' é artigo, não valor
            i += 1
            continue
        pontuacao = tokens[j - 1][len(tokens[j - 1].rstrip(".,;:!?")):]
        saida.append(f"{valor}{pontuacao}")
        i = j
    resultado = " ".join(saida)

    def _centavos(m: re.Match) -> str:
        return f"{m.group(1)},{int(m.group(2)):02d}"

    # com a palavra 'centavos': '45 reais e 90 centavos', '45 e 5 centavos'
    resultado = re.sub(
        r"\b(\d+)(?:\s+(?:reais|real))?\s+(?:e|com)\s+(\d{1,2})\s+centavos?\b",
        _centavos, resultado, flags=re.IGNORECASE,
    )
    # sem 'centavos', só com dois dígitos: '45 com 90', '45 reais e 90', '45 e 90'
    resultado = re.sub(
        r"\b(\d+)(?:\s+(?:reais|real))?\s+(?:e|com)\s+(\d{2})\b(?![,.]\d)",
        _centavos, resultado, flags=re.IGNORECASE,
    )
    return resultado
