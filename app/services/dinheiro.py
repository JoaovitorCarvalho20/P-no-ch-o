"""Conversão e formatação de valores. Internamente tudo é centavo inteiro."""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal, InvalidOperation


def reais_para_centavos(valor: str | int | Decimal) -> int:
    """'45,90', '45.90', '2400', 2400 -> centavos. Nunca passa por float."""
    if isinstance(valor, bool):
        raise TypeError("valor booleano não é dinheiro")
    if isinstance(valor, float):
        raise TypeError("use str ou Decimal, nunca float")
    if isinstance(valor, int):
        return valor * 100
    texto = str(valor).strip().replace("R$", "").replace(" ", "")
    if "," in texto:
        texto = texto.replace(".", "").replace(",", ".")
    try:
        d = Decimal(texto)
    except InvalidOperation as e:
        raise ValueError(f"valor inválido: {valor!r}") from e
    return int((d * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def dividir_arredondando_para_cima(a: int, b: int) -> int:
    if b <= 0:
        raise ValueError("divisor deve ser positivo")
    return -(-a // b)


def formatar(centavos: int, *, simbolo: bool = False, centavos_sempre: bool = False) -> str:
    """92000 -> '920'; 4590 -> '45,90'; com simbolo -> 'R$ 45,90'."""
    negativo = centavos < 0
    reais, cent = divmod(abs(centavos), 100)
    inteiro = f"{reais:,}".replace(",", ".")
    texto = f"{inteiro},{cent:02d}" if cent or centavos_sempre else inteiro
    if simbolo:
        texto = f"R$ {texto}"
    return f"−{texto}" if negativo else texto
