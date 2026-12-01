"""Fórmula do painel (PLANO.md, seção 5.1).

Tudo considera só a carteira salário e o que o usuário paga (pagador = 'eu').
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import date, timedelta

from app.services import carteiras, configuracoes, fixos, investimentos
from app.services.carteiras import CAIXINHA, SALARIO, VA
from app.services.dinheiro import dividir_arredondando_para_cima
from app.services.periodo import (
    dia_no_mes,
    meses_entre_inclusive,
    primeiro_dia,
    somar_meses,
    ultimo_dia,
)

MESES_HISTORICO = 3

_VARIAVEL_SALARIO = (
    "l.tipo = 'gasto' AND l.pagador = 'eu' AND l.fixo_id IS NULL"
    " AND l.carteira_id = (SELECT id FROM carteiras WHERE nome = 'salario')"
)


@dataclass(frozen=True)
class Meta:
    nome: str
    valor_alvo_centavos: int
    data_alvo: date
    saldo_atual_centavos: int
    falta_centavos: int
    meses_restantes: int


@dataclass(frozen=True)
class ResumoMes:
    mes: str
    renda_centavos: int
    renda_e_prevista: bool
    fixos_meu_centavos: int
    fixos_pagos_por_outros_centavos: int
    variavel_previsto_centavos: int
    aporte_planejado_centavos: int
    aporte_realizado_centavos: int
    folga_centavos: int
    pode_investir_centavos: int
    limite_variavel_centavos: int
    gastos_variaveis_mes_centavos: int
    gastos_total_mes_centavos: int
    gastos_va_mes_centavos: int
    dias_restantes: int
    ritmo_diario_centavos: int | None
    meta: Meta | None

    @property
    def alerta_folga_negativa(self) -> bool:
        return self.folga_centavos < 0


def _soma(conn: sqlite3.Connection, where: str, params: tuple) -> int:
    row = conn.execute(
        f"SELECT COALESCE(SUM(l.valor_centavos), 0) AS s FROM lancamentos l WHERE {where}",
        params,
    ).fetchone()
    return row["s"]


def _no_periodo(inicio: date, fim: date) -> tuple[str, tuple]:
    return "l.data BETWEEN ? AND ?", (inicio.isoformat(), fim.isoformat())


DIA_VIRADA_SALARIO_PADRAO = 25


def periodo_da_renda(conn: sqlite3.Connection, mes: str) -> tuple[date, date]:
    """Renda recebida a partir do dia de virada vale para o mês seguinte (o salário cai no fim
    do mês e paga o mês que vem). Ex.: virada 25 -> dezembro = 25/11 a 24/12."""
    dia = int(configuracoes.obter(conn, "salario_dia_virada") or DIA_VIRADA_SALARIO_PADRAO)
    inicio = dia_no_mes(somar_meses(mes, -1), dia)
    fim = dia_no_mes(mes, dia) - timedelta(days=1)
    return inicio, fim


def renda_do_mes(conn: sqlite3.Connection, mes: str) -> tuple[int, bool]:
    periodo, p = _no_periodo(*periodo_da_renda(conn, mes))
    recebida = _soma(
        conn,
        f"l.tipo = 'renda' AND l.carteira_id = ? AND {periodo}",
        (carteiras.id_por_nome(conn, SALARIO), *p),
    )
    if recebida > 0:
        return recebida, False
    return configuracoes.obter_centavos(conn, "salario_liquido") or 0, True


def fixos_meu(conn: sqlite3.Connection, mes: str) -> tuple[int, int]:
    """(custo dos fixos para o usuário no mês, parte paga por outros)."""
    do_mes = fixos.do_mes(conn, mes)
    total = sum(f.custo_meu_centavos for f in do_mes)
    por_outros = sum(f.custo_meu_centavos for f in do_mes if f.status == "pago_outro")
    return total - por_outros, por_outros


def gastos_variaveis(conn: sqlite3.Connection, inicio: date, fim: date) -> int:
    periodo, p = _no_periodo(inicio, fim)
    return _soma(conn, f"{_VARIAVEL_SALARIO} AND {periodo}", p)


def variavel_previsto(conn: sqlite3.Connection, mes: str) -> int:
    """Média dos últimos 3 meses que têm lançamentos; sem histórico, usa a configuração."""
    valores = []
    for k in range(1, MESES_HISTORICO + 1):
        m = somar_meses(mes, -k)
        ini, fim = primeiro_dia(m), ultimo_dia(m)
        tem_dados = conn.execute(
            "SELECT 1 FROM lancamentos WHERE data BETWEEN ? AND ? LIMIT 1",
            (ini.isoformat(), fim.isoformat()),
        ).fetchone()
        if tem_dados:
            valores.append(gastos_variaveis(conn, ini, fim))
    if not valores:
        return configuracoes.obter_centavos(conn, "variavel_previsto_padrao") or 0
    return dividir_arredondando_para_cima(sum(valores), len(valores))


def _movimento_caixinha(
    conn: sqlite3.Connection, inicio: date, fim: date,
    base: carteiras.SaldoInformado | None = None,
) -> int:
    """Aportes − resgates na caixinha entre as datas (só os que não estão em `base`)."""
    cond_base, params = carteiras.filtro_apos(base)
    params.update(
        cid=carteiras.id_por_nome(conn, CAIXINHA), ini=inicio.isoformat(), fim=fim.isoformat()
    )
    row = conn.execute(
        "SELECT COALESCE(SUM(CASE WHEN l.tipo = 'aporte' THEN l.valor_centavos"
        " WHEN l.tipo = 'resgate' THEN -l.valor_centavos ELSE 0 END), 0) AS s"
        f" FROM lancamentos l WHERE l.carteira_id = :cid AND l.data BETWEEN :ini AND :fim"
        f" AND {cond_base}",
        params,
    ).fetchone()
    return row["s"]


def meta_caixinha(conn: sqlite3.Connection, mes: str, ate: date) -> tuple[Meta | None, int]:
    """(meta vigente, aporte planejado para o mês)."""
    row = conn.execute(
        "SELECT * FROM metas WHERE carteira_id = ? AND data_alvo >= ?"
        " ORDER BY data_alvo LIMIT 1",
        (carteiras.id_por_nome(conn, CAIXINHA), primeiro_dia(mes).isoformat()),
    ).fetchone()
    if row is None:
        return None, 0

    # valor aplicado + o que o CDI já rendeu (0 enquanto não houver dados do CDI)
    saldo_atual = carteiras.saldo(conn, CAIXINHA, ate) + investimentos.rendimento_carteira(
        conn, CAIXINHA, ate
    )
    base = carteiras.ultimo_saldo_informado(conn, CAIXINHA, ate)
    # Sem os movimentos do mês corrente, para o aporte planejado não "encolher" ao aportar.
    mov_mes = _movimento_caixinha(conn, primeiro_dia(mes), ate, base)
    saldo_inicio_mes = saldo_atual - mov_mes

    data_alvo = date.fromisoformat(row["data_alvo"])
    meses = meses_entre_inclusive(mes, f"{data_alvo.year:04d}-{data_alvo.month:02d}")
    restante = max(0, row["valor_alvo_centavos"] - saldo_inicio_mes)
    aporte = dividir_arredondando_para_cima(restante, meses * 100) * 100 if restante else 0

    meta = Meta(
        nome=row["nome"],
        valor_alvo_centavos=row["valor_alvo_centavos"],
        data_alvo=data_alvo,
        saldo_atual_centavos=saldo_atual,
        falta_centavos=max(0, row["valor_alvo_centavos"] - saldo_atual),
        meses_restantes=meses,
    )
    return meta, aporte


def resumo_mes(conn: sqlite3.Connection, mes: str, hoje: date) -> ResumoMes:
    ini, fim = primeiro_dia(mes), ultimo_dia(mes)
    ate = min(max(hoje, ini), fim)  # recorte "até hoje" dentro do mês

    renda, prevista = renda_do_mes(conn, mes)
    fixos_meus, por_outros = fixos_meu(conn, mes)
    previsto = variavel_previsto(conn, mes)
    meta, aporte = meta_caixinha(conn, mes, ate)

    folga = renda - fixos_meus - previsto - aporte
    pode_investir = max(0, min(aporte, aporte + folga))

    limite_cfg = configuracoes.obter_centavos(conn, "limite_variavel")
    limite = limite_cfg if limite_cfg is not None else renda - fixos_meus - aporte

    dias_restantes = 0 if hoje > fim else (fim - max(hoje, ini)).days + 1

    gastos_ate_hoje = gastos_variaveis(conn, ini, ate) if hoje >= ini else 0
    disponivel = renda - fixos_meus - aporte - gastos_ate_hoje
    ritmo = disponivel // dias_restantes if dias_restantes else None

    periodo, p = _no_periodo(ini, fim)
    return ResumoMes(
        mes=mes,
        renda_centavos=renda,
        renda_e_prevista=prevista,
        fixos_meu_centavos=fixos_meus,
        fixos_pagos_por_outros_centavos=por_outros,
        variavel_previsto_centavos=previsto,
        aporte_planejado_centavos=aporte,
        aporte_realizado_centavos=_movimento_caixinha(conn, ini, fim),
        folga_centavos=folga,
        pode_investir_centavos=pode_investir,
        limite_variavel_centavos=limite,
        gastos_variaveis_mes_centavos=gastos_variaveis(conn, ini, fim),
        gastos_total_mes_centavos=_soma(conn, f"l.tipo = 'gasto' AND {periodo}", p),
        gastos_va_mes_centavos=_soma(
            conn,
            f"l.tipo = 'gasto' AND l.pagador = 'eu' AND l.carteira_id = ? AND {periodo}",
            (carteiras.id_por_nome(conn, VA), *p),
        ),
        dias_restantes=dias_restantes,
        ritmo_diario_centavos=ritmo,
        meta=meta,
    )
