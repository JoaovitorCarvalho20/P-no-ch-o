"""Fontes públicas de índices e preços (sem cadastro e sem enviar nenhum dado pessoal).

  CDI diário      Banco Central, SGS série 12 (% ao dia)
  Tesouro Direto  Tesouro Transparente, CSV oficial de preços e taxas
  Cripto          CoinGecko, preço em reais

Cada fonte tem um `parse_*` puro (testado sem rede) e um `buscar_*` que faz o download.
"""

from __future__ import annotations

import csv
import io
import json
import urllib.parse
import urllib.request
from collections.abc import Iterable
from datetime import date, datetime
from decimal import Decimal

USER_AGENT = "pe-no-chao/1.0 (financas pessoais)"
TIMEOUT = 30

URL_SGS = "https://api.bcb.gov.br/dados/serie/bcdata.sgs.12/dados"
URL_TESOURO = (
    "https://www.tesourotransparente.gov.br/ckan/dataset/"
    "df56aa42-484a-4a59-8184-7676580c81e3/resource/"
    "796d2059-14e9-44e3-80c9-2d9e30b405c1/download/PrecoTaxaTesouroDireto.csv"
)
URL_COINGECKO = "https://api.coingecko.com/api/v3/simple/price"


def _baixar(url: str, timeout: int = TIMEOUT) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310 (URLs fixas)
        return resp.read()


def _decimal_br(texto: str) -> Decimal:
    return Decimal(texto.strip().replace(".", "").replace(",", "."))


# --- CDI ------------------------------------------------------------------------------------


def parse_sgs(conteudo: bytes) -> list[tuple[date, Decimal]]:
    dados = json.loads(conteudo)
    return [(datetime.strptime(p["data"], "%d/%m/%Y").date(), Decimal(p["valor"])) for p in dados]


def buscar_cdi(inicio: date, fim: date) -> list[tuple[date, Decimal]]:
    q = urllib.parse.urlencode(
        {"formato": "json", "dataInicial": f"{inicio:%d/%m/%Y}", "dataFinal": f"{fim:%d/%m/%Y}"}
    )
    return parse_sgs(_baixar(f"{URL_SGS}?{q}"))


# --- Tesouro Direto ---------------------------------------------------------------------------


def parse_tesouro(
    conteudo: bytes, codigos_historico: Iterable[str] = (), desde: date | None = None
) -> list[tuple[str, date, Decimal | None, Decimal]]:
    """Linhas (codigo, data, PU compra, PU venda). Guarda a cotação mais recente de cada
    título e, para os títulos da carteira (`codigos_historico`), o histórico desde `desde`."""
    historico = set(codigos_historico)
    leitor = csv.DictReader(io.StringIO(conteudo.decode("latin-1")), delimiter=";")
    ultimas: dict[str, tuple[date, Decimal | None, Decimal]] = {}
    linhas: list[tuple[str, date, Decimal | None, Decimal]] = []
    for r in leitor:
        try:
            venc = datetime.strptime(r["Data Vencimento"], "%d/%m/%Y").date()
            base = datetime.strptime(r["Data Base"], "%d/%m/%Y").date()
            venda = _decimal_br(r["PU Venda Manha"])
            compra_txt = (r.get("PU Compra Manha") or "").strip()
        except (KeyError, ValueError, ArithmeticError):
            continue
        compra = _decimal_br(compra_txt) if compra_txt and compra_txt != "0,00" else None
        codigo = f"{r['Tipo Titulo'].strip()}|{venc.isoformat()}"
        if base > venc:
            continue
        if codigo not in ultimas or base > ultimas[codigo][0]:
            ultimas[codigo] = (base, compra, venda)
        if codigo in historico and (desde is None or base >= desde):
            linhas.append((f"tesouro:{codigo}", base, compra, venda))
    if ultimas:  # só títulos à venda (cotados nos últimos dias), não os já vencidos
        mais_recente = max(d for d, _, _ in ultimas.values())
        ultimas = {c: v for c, v in ultimas.items() if (mais_recente - v[0]).days <= 10}
    linhas += [(f"tesouro:{c}", d, pc, pv) for c, (d, pc, pv) in ultimas.items()]
    return linhas


def buscar_tesouro(codigos_historico: Iterable[str] = (), desde: date | None = None):
    return parse_tesouro(_baixar(URL_TESOURO, timeout=120), codigos_historico, desde)


# --- Cripto -----------------------------------------------------------------------------------


def parse_coingecko(conteudo: bytes) -> dict[str, Decimal]:
    dados = json.loads(conteudo, parse_float=Decimal)
    return {cid: Decimal(v["brl"]) for cid, v in dados.items() if "brl" in v}


def buscar_cripto(ids: Iterable[str]) -> dict[str, Decimal]:
    ids = sorted(set(ids))
    if not ids:
        return {}
    q = urllib.parse.urlencode({"ids": ",".join(ids), "vs_currencies": "brl"})
    return parse_coingecko(_baixar(f"{URL_COINGECKO}?{q}"))
