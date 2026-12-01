"""Utilitários de mês ('YYYY-MM') e datas."""

from __future__ import annotations

import calendar
from datetime import date, timedelta

MESES = (
    "janeiro", "fevereiro", "março", "abril", "maio", "junho",
    "julho", "agosto", "setembro", "outubro", "novembro", "dezembro",
)


def nome_mes(mes: str) -> str:
    """'2026-12' -> 'Dezembro/2026'."""
    ano, m = mes.split("-")
    return f"{MESES[int(m) - 1].capitalize()}/{ano}"


def mes_de(d: date) -> str:
    return f"{d.year:04d}-{d.month:02d}"


def _partes(mes: str) -> tuple[int, int]:
    ano, m = mes.split("-")
    return int(ano), int(m)


def primeiro_dia(mes: str) -> date:
    ano, m = _partes(mes)
    return date(ano, m, 1)


def ultimo_dia(mes: str) -> date:
    ano, m = _partes(mes)
    return date(ano, m, calendar.monthrange(ano, m)[1])


def somar_meses(mes: str, n: int) -> str:
    ano, m = _partes(mes)
    total = ano * 12 + (m - 1) + n
    return f"{total // 12:04d}-{total % 12 + 1:02d}"


def meses_entre_inclusive(inicio: str, fim: str) -> int:
    a1, m1 = _partes(inicio)
    a2, m2 = _partes(fim)
    return (a2 * 12 + m2) - (a1 * 12 + m1) + 1


def dia_no_mes(mes: str, dia: int) -> date:
    """Dia do mês limitado ao último dia (vencimento 31 em fevereiro -> 28/29)."""
    fim = ultimo_dia(mes)
    return fim.replace(day=min(dia, fim.day))


def ontem(d: date) -> date:
    return d - timedelta(days=1)
