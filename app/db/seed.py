"""Carga inicial a partir de seeds/seed.json (só roda em banco vazio)."""

from __future__ import annotations

import json
import sqlite3
from datetime import date
from pathlib import Path

from app.config import RAIZ
from app.services import carteiras, fixos
from app.services.dinheiro import reais_para_centavos

SEED_PADRAO = RAIZ / "seeds" / "seed.json"


def aplicar_seed(conn: sqlite3.Connection, hoje: date, caminho: Path = SEED_PADRAO) -> bool:
    """Retorna False se o banco já tinha carteiras (não sobrescreve nada)."""
    if conn.execute("SELECT 1 FROM carteiras LIMIT 1").fetchone():
        return False

    dados = json.loads(caminho.read_text(encoding="utf-8"))
    with conn:
        conn.executemany(
            "INSERT INTO carteiras (nome, tipo) VALUES (?, ?)",
            [(c["nome"], c["tipo"]) for c in dados["carteiras"]],
        )
        conn.executemany(
            "INSERT INTO configuracoes (chave, valor) VALUES (?, ?)",
            list(dados.get("configuracoes", {}).items()),
        )

    for f in dados.get("fixos", []):
        fixos.salvar(
            conn,
            nome=f["nome"],
            valor_total_centavos=reais_para_centavos(f["valor_total"]),
            parte_empresa_centavos=reais_para_centavos(f.get("parte_empresa", "0")),
            dia_vencimento=f.get("dia_vencimento"),
            eventual_pagador=f.get("eventual_pagador"),
        )

    with conn:
        for m in dados.get("metas", []):
            conn.execute(
                "INSERT INTO metas (nome, valor_alvo_centavos, data_alvo, carteira_id)"
                " VALUES (?, ?, ?, ?)",
                (
                    m["nome"], reais_para_centavos(m["valor_alvo"]), m["data_alvo"],
                    carteiras.id_por_nome(conn, m["carteira"]),
                ),
            )

    with conn:
        for a in dados.get("ativos", []):
            conn.execute(
                "INSERT OR IGNORE INTO ativos (carteira_id, nome, tipo, codigo, percentual_cdi)"
                " VALUES (?, ?, ?, ?, ?)",
                (
                    carteiras.id_por_nome(conn, a["carteira"]), a["nome"], a["tipo"],
                    a.get("codigo"), a.get("percentual_cdi"),
                ),
            )

    for s in dados.get("saldos", []):
        data = hoje if s["data"] == "hoje" else date.fromisoformat(s["data"])
        carteiras.informar_saldo(conn, s["carteira"], data, reais_para_centavos(s["valor"]))
    return True
