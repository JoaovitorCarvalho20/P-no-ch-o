"""Atualiza índices e cotações a partir das fontes públicas (chamado pelo job do bot).

As fontes são injetáveis (`Fontes`) para os testes rodarem sem rede. Falhas de uma fonte não
impedem as outras; nada de valores da carteira vai para o log.
"""

from __future__ import annotations

import logging
import sqlite3
from dataclasses import dataclass
from datetime import date, timedelta

from app.integracoes import cotacoes as fontes_reais
from app.services import carteiras, investimentos
from app.services.investimentos import SERIE_CDI

log = logging.getLogger(__name__)

JANELA_INICIAL_CDI = 400  # dias de histórico na primeira carga


@dataclass
class Fontes:
    cdi: object = fontes_reais.buscar_cdi
    tesouro: object = fontes_reais.buscar_tesouro
    cripto: object = fontes_reais.buscar_cripto


def _inicio_cdi(conn: sqlite3.Connection, hoje: date) -> date:
    ultima = investimentos.ultima_data_serie(conn, SERIE_CDI)
    if ultima:
        return ultima + timedelta(days=1)
    # primeira carga: desde o lançamento/saldo mais antigo das carteiras de investimento
    row = conn.execute(
        "SELECT MIN(d) AS d FROM ("
        " SELECT MIN(data) AS d FROM lancamentos WHERE carteira_id IN"
        "  (SELECT carteira_id FROM ativos)"
        " UNION ALL SELECT MIN(data) FROM saldo_carteira WHERE carteira_id IN"
        "  (SELECT carteira_id FROM ativos))"
    ).fetchone()
    mais_antiga = date.fromisoformat(row["d"]) if row["d"] else hoje
    return min(mais_antiga, hoje - timedelta(days=JANELA_INICIAL_CDI))


def atualizar(conn: sqlite3.Connection, hoje: date, fontes: Fontes | None = None) -> dict:
    """Busca o que falta e grava. Retorna um resumo (contagens e falhas)."""
    fontes = fontes or Fontes()
    resultado: dict[str, object] = {}
    ativos = investimentos.listar(conn)

    if any(a["tipo"] == "cdi" for a in ativos):
        inicio = _inicio_cdi(conn, hoje)
        if inicio <= hoje:
            try:
                resultado["cdi"] = investimentos.salvar_serie(
                    conn, SERIE_CDI, fontes.cdi(inicio, hoje)
                )
            except Exception as e:  # rede, formato, limite da API...
                resultado["cdi_erro"] = type(e).__name__
                log.warning("falha ao atualizar CDI: %s", type(e).__name__)

    # Tesouro: sempre baixa a lista (para aceitar compras novas); histórico dos da carteira
    tesouro = [a for a in ativos if a["tipo"] == "tesouro"]
    try:
        desde = _primeira_data(conn, tesouro)
        linhas = fontes.tesouro([a["codigo"] for a in tesouro], desde)
        resultado["tesouro"] = investimentos.salvar_cotacoes(conn, linhas)
    except Exception as e:
        resultado["tesouro_erro"] = type(e).__name__
        log.warning("falha ao atualizar Tesouro: %s", type(e).__name__)

    cripto = [a for a in ativos if a["tipo"] == "cripto"]
    if cripto:
        try:
            precos = fontes.cripto([a["codigo"] for a in cripto])
            resultado["cripto"] = investimentos.salvar_cotacoes(
                conn, [(f"cripto:{cid}", hoje, None, p) for cid, p in precos.items()]
            )
        except Exception as e:
            resultado["cripto_erro"] = type(e).__name__
            log.warning("falha ao atualizar cripto: %s", type(e).__name__)

    resultado["quantidades"] = investimentos.preencher_quantidades(conn)
    return resultado


def atualizar_cripto(conn: sqlite3.Connection, hoje: date, fontes: Fontes | None = None) -> int:
    """Só os preços de cripto (rápido, para rodar de hora em hora)."""
    fontes = fontes or Fontes()
    cripto = [a for a in investimentos.listar(conn) if a["tipo"] == "cripto"]
    if not cripto:
        return 0
    precos = fontes.cripto([a["codigo"] for a in cripto])
    return investimentos.salvar_cotacoes(
        conn, [(f"cripto:{cid}", hoje, None, p) for cid, p in precos.items()]
    )


def _primeira_data(conn: sqlite3.Connection, ativos) -> date | None:
    datas = []
    for a in ativos:
        row = conn.execute(
            "SELECT MIN(data) AS d FROM lancamentos WHERE carteira_id = ?",
            (carteiras.id_por_nome(conn, a["carteira"]),),
        ).fetchone()
        if row["d"]:
            datas.append(date.fromisoformat(row["d"]) - timedelta(days=7))
    return min(datas) if datas else None
