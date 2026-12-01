"""Consultas para o painel (tendência, categorias, distribuição do salário, caixinha)."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import date

from app.services import carteiras, configuracoes, fixos, resumo
from app.services.carteiras import VA
from app.services.dinheiro import dividir_arredondando_para_cima
from app.services.periodo import mes_de, primeiro_dia, somar_meses, ultimo_dia


def meses_ate(mes: str, n: int) -> list[str]:
    """Os n meses terminando em `mes`, do mais antigo ao mais novo."""
    return [somar_meses(mes, -k) for k in range(n - 1, -1, -1)]


def variaveis_por_mes(conn: sqlite3.Connection, ate_mes: str, n: int = 6) -> list[tuple[str, int]]:
    return [
        (m, resumo.gastos_variaveis(conn, primeiro_dia(m), ultimo_dia(m)))
        for m in meses_ate(ate_mes, n)
    ]


def por_categoria(conn: sqlite3.Connection, inicio: date, fim: date) -> dict[str, int]:
    """Gastos variáveis pagos por você (salário e VA), por categoria."""
    rows = conn.execute(
        "SELECT COALESCE(categoria, 'outros') AS cat, SUM(valor_centavos) AS total"
        " FROM lancamentos WHERE tipo = 'gasto' AND pagador = 'eu' AND fixo_id IS NULL"
        " AND data BETWEEN ? AND ? GROUP BY cat ORDER BY total DESC",
        (inicio.isoformat(), fim.isoformat()),
    ).fetchall()
    return {r["cat"]: r["total"] for r in rows}


def media_por_categoria(conn: sqlite3.Connection, mes: str, n: int = 3) -> dict[str, int]:
    """Média mensal por categoria nos n meses anteriores a `mes`."""
    ini = primeiro_dia(somar_meses(mes, -n))
    fim = ultimo_dia(somar_meses(mes, -1))
    return {
        c: dividir_arredondando_para_cima(v, n) for c, v in por_categoria(conn, ini, fim).items()
    }


def distribuicao_salario(conn: sqlite3.Connection, r: resumo.ResumoMes) -> list[tuple[str, int]]:
    """Linhas da tabela 'como o salário é distribuído' (valores a subtrair, com sinal)."""
    linhas: list[tuple[str, int]] = [("Salário líquido", r.renda_centavos)]
    for f in fixos.do_mes(conn, r.mes):
        if f.status == "pago_outro":
            continue
        nome = f"{f.nome} (sua parte)" if f.parte_empresa_centavos else f.nome
        linhas.append((nome, -f.custo_meu_centavos))
    linhas.append(("Variável previsto", -r.variavel_previsto_centavos))
    if r.aporte_planejado_centavos:
        linhas.append(("Aporte na caixinha", -r.aporte_planejado_centavos))
    return linhas


@dataclass(frozen=True)
class SituacaoVA:
    saldo_centavos: int
    gasto_mes_centavos: int
    recarga_centavos: int | None
    alerta_centavos: int | None

    @property
    def abaixo_do_alerta(self) -> bool:
        return self.alerta_centavos is not None and self.saldo_centavos < self.alerta_centavos


def situacao_va(conn: sqlite3.Connection, mes: str, hoje: date) -> SituacaoVA:
    ate = min(hoje, ultimo_dia(mes))
    r = resumo.resumo_mes(conn, mes, hoje)
    return SituacaoVA(
        saldo_centavos=carteiras.saldo(conn, VA, ate),
        gasto_mes_centavos=r.gastos_va_mes_centavos,
        recarga_centavos=configuracoes.obter_centavos(conn, "va_recarga_mensal"),
        alerta_centavos=configuracoes.obter_centavos(conn, "va_alerta_saldo"),
    )


def movimentos_carteira(conn: sqlite3.Connection, nome: str, limite: int = 50) -> list[sqlite3.Row]:
    return conn.execute(
        "SELECT l.*, c.nome AS carteira FROM lancamentos l JOIN carteiras c ON c.id = l.carteira_id"
        " WHERE l.carteira_id = ? ORDER BY l.data DESC, l.id DESC"
        " LIMIT ?",
        (carteiras.id_por_nome(conn, nome), limite),
    ).fetchall()


@dataclass(frozen=True)
class PrevisaoMeta:
    ritmo_mensal_centavos: int
    ritmo_e_planejado: bool  # True quando ainda não há histórico de aportes
    meses_necessarios: int
    mes_previsto: str


def previsao_meta(conn: sqlite3.Connection, hoje: date) -> PrevisaoMeta | None:
    """No ritmo médio de aportes (ou no planejado, sem histórico), quando a meta fecha."""
    mes = mes_de(hoje)
    r = resumo.resumo_mes(conn, mes, hoje)
    if r.meta is None or r.meta.falta_centavos == 0:
        return None
    historico = [
        resumo.resumo_mes(conn, m, ultimo_dia(m)).aporte_realizado_centavos
        for m in meses_ate(somar_meses(mes, -1), 3)
    ]
    historico = [v for v in historico if v > 0]
    if historico:
        ritmo, planejado = sum(historico) // len(historico), False
    else:
        ritmo, planejado = r.aporte_planejado_centavos, True
    if ritmo <= 0:
        return None
    # o que já foi aportado neste mês conta para o mês corrente
    falta_apos_mes = max(0, r.meta.falta_centavos - max(0, ritmo - r.aporte_realizado_centavos))
    meses = 1 + dividir_arredondando_para_cima(falta_apos_mes, ritmo)
    return PrevisaoMeta(ritmo, planejado, meses, somar_meses(mes, meses - 1))
