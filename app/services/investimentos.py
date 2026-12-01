"""Investimentos (Fase 8): posição, rendimento e IR estimado, calculados a partir de
aplicações/resgates (lançamentos) e dos índices/cotações oficiais guardados no banco.

- cdi:     cada aplicação é um lote corrigido pelo CDI diário × percentual do ativo.
- tesouro: quantidade de títulos (valor ÷ preço de compra do dia) × preço de venda atual.
- cripto:  quantidade de moedas × cotação em reais.

Resgates saem dos lotes mais antigos primeiro (FIFO). O IR estimado usa a tabela regressiva
da renda fixa pela idade de cada lote; cripto não tem IR estimado (isenção até R$ 35 mil de
vendas por mês). Tudo em Decimal; o resultado final é arredondado para centavos inteiros.
"""

from __future__ import annotations

import re
import sqlite3
import unicodedata
from bisect import bisect_left
from dataclasses import dataclass, field
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from app.services import carteiras, lancamentos

SERIE_CDI = "cdi"
DIAS_UTEIS_ANO = 252

TIPOS_TESOURO = {
    "selic": "Tesouro Selic",
    "ipca": "Tesouro IPCA+",
    "ipca_juros": "Tesouro IPCA+ com Juros Semestrais",
    "prefixado": "Tesouro Prefixado",
    "prefixado_juros": "Tesouro Prefixado com Juros Semestrais",
    "renda": "Tesouro Renda+ Aposentadoria Extra",
    "educa": "Tesouro Educa+",
}
CRIPTO_IDS = {
    "btc": ("bitcoin", "Bitcoin", "BTC"),
    "bitcoin": ("bitcoin", "Bitcoin", "BTC"),
    "eth": ("ethereum", "Ethereum", "ETH"),
    "ethereum": ("ethereum", "Ethereum", "ETH"),
    "sol": ("solana", "Solana", "SOL"),
    "solana": ("solana", "Solana", "SOL"),
    "usdt": ("tether", "Tether", "USDT"),
    "usdc": ("usd-coin", "USD Coin", "USDC"),
    "bnb": ("binancecoin", "BNB", "BNB"),
    "xrp": ("ripple", "XRP", "XRP"),
    "ada": ("cardano", "Cardano", "ADA"),
    "doge": ("dogecoin", "Dogecoin", "DOGE"),
}


class AtivoInexistente(LookupError):
    pass


class CotacaoIndisponivel(LookupError):
    pass


# --- IR regressivo -------------------------------------------------------------------------


def aliquota_ir(dias: int) -> Decimal:
    if dias <= 180:
        return Decimal("0.225")
    if dias <= 360:
        return Decimal("0.20")
    if dias <= 720:
        return Decimal("0.175")
    return Decimal("0.15")


def _centavos(valor: Decimal) -> int:
    return int(valor.quantize(Decimal("1"), rounding=ROUND_HALF_UP))


# --- cadastro de ativos ----------------------------------------------------------------------


def _slug(texto: str) -> str:
    sem = unicodedata.normalize("NFKD", texto)
    sem = "".join(c for c in sem if not unicodedata.combining(c)).lower()
    return re.sub(r"[^a-z0-9]+", "_", sem).strip("_")


def listar(conn: sqlite3.Connection, somente_ativos: bool = True) -> list[sqlite3.Row]:
    filtro = "WHERE a.ativo = 1" if somente_ativos else ""
    return conn.execute(
        "SELECT a.*, c.nome AS carteira FROM ativos a JOIN carteiras c ON c.id = a.carteira_id"
        f" {filtro} ORDER BY a.id"
    ).fetchall()


def por_carteira(conn: sqlite3.Connection, carteira: str) -> sqlite3.Row | None:
    return conn.execute(
        "SELECT a.*, c.nome AS carteira FROM ativos a JOIN carteiras c ON c.id = a.carteira_id"
        " WHERE c.nome = ?",
        (carteira,),
    ).fetchone()


def criar(
    conn: sqlite3.Connection,
    *,
    nome: str,
    tipo: str,
    codigo: str | None = None,
    percentual_cdi: str | None = None,
) -> sqlite3.Row:
    slug = _slug(nome)
    with conn:
        cur = conn.execute("INSERT INTO carteiras (nome, tipo) VALUES (?, 'investimento')", (slug,))
        conn.execute(
            "INSERT INTO ativos (carteira_id, nome, tipo, codigo, percentual_cdi)"
            " VALUES (?, ?, ?, ?, ?)",
            (cur.lastrowid, nome, tipo, codigo, percentual_cdi),
        )
    return por_carteira(conn, slug)


@dataclass(frozen=True)
class Pedido:
    """O que o usuário quis dizer com o nome do ativo num comando."""

    nome: str
    tipo: str
    codigo: str | None = None
    existente: sqlite3.Row | None = None


def _titulos_tesouro(conn: sqlite3.Connection) -> list[str]:
    rows = conn.execute(
        "SELECT DISTINCT codigo FROM cotacoes WHERE codigo LIKE 'tesouro:%'"
    ).fetchall()
    return [r["codigo"].removeprefix("tesouro:") for r in rows]


def nome_titulo(codigo: str) -> str:
    """'Tesouro Selic|2029-03-01' -> 'Tesouro Selic 2029'."""
    titulo, _, venc = codigo.partition("|")
    return f"{titulo} {venc[:4]}"


def interpretar_ativo(conn: sqlite3.Connection, termo: str) -> Pedido:
    """'caixinha', 'tesouro selic 2029', 'btc', 'Bitcoin'... -> ativo existente ou novo."""
    t = _slug(termo)
    for a in listar(conn, somente_ativos=False):
        if t in (_slug(a["nome"]), a["carteira"]) or (t == "caixinha" and a["tipo"] == "cdi"):
            return Pedido(a["nome"], a["tipo"], a["codigo"], a)

    if t.startswith("tesouro"):
        ano = re.search(r"(20[2-7]\d)", t)
        if not ano:
            raise AtivoInexistente("informe o ano de vencimento (ex.: tesouro selic 2029)")
        juros = "juros" in t or "semestra" in t
        if "selic" in t:
            chave = "selic"
        elif "ipca" in t:
            chave = "ipca_juros" if juros else "ipca"
        elif "prefix" in t or "_pre_" in f"_{t}_":
            chave = "prefixado_juros" if juros else "prefixado"
        elif "renda" in t:
            chave = "renda"
        elif "educa" in t:
            chave = "educa"
        else:
            raise AtivoInexistente("tipo de título não reconhecido (selic, ipca, prefixado...)")
        titulo = TIPOS_TESOURO[chave]
        candidatos = [
            c
            for c in _titulos_tesouro(conn)
            if c.split("|")[0] == titulo and c.split("|")[1].startswith(ano.group(1))
        ]
        if not candidatos:
            raise AtivoInexistente(f"não achei o {titulo} {ano.group(1)} nas cotações do Tesouro")
        codigo = sorted(candidatos)[0]
        nome = nome_titulo(codigo)
        return Pedido(nome, "tesouro", codigo)

    if t in CRIPTO_IDS:
        cid, nome, _ = CRIPTO_IDS[t]
        return Pedido(nome, "cripto", cid)
    raise AtivoInexistente(termo)


_NUMERO = re.compile(r"^\d{1,3}(?:\.\d{3})+(?:,\d+)?$|^\d+(?:[.,]\d+)?$")
_ANO_TITULO = re.compile(r"^20[2-7]\d$")


def separar_argumentos(args: list[str]) -> tuple[str, int, Decimal | None]:
    """['tesouro','selic','2029','1000'] -> ('tesouro selic 2029', 100000, None)
    ['btc','200','0,0005'] -> ('btc', 20000, Decimal('0.0005'))"""
    from app.parsers.texto import token_para_centavos

    tokens = list(args)
    numeros: list[str] = []
    while tokens and _NUMERO.match(tokens[-1]) and len(numeros) < 3:
        numeros.insert(0, tokens.pop())
    termo = " ".join(tokens)
    tesouro_sem_ano = termo.lower().startswith("tesouro") and not re.search(r"20[2-7]\d", termo)
    if tesouro_sem_ano and len(numeros) >= 2 and _ANO_TITULO.match(numeros[0]):
        termo = f"{termo} {numeros.pop(0)}"
    if not termo or not numeros or len(numeros) > 2:
        raise ValueError("formato: <ativo> <valor> [quantidade]")
    valor = token_para_centavos(numeros[0])
    if valor <= 0:
        raise ValueError("valor deve ser positivo")
    quantidade = None
    if len(numeros) == 2:
        q = numeros[1]
        quantidade = Decimal(q.replace(".", "").replace(",", ".") if "," in q else q)
    if quantidade is not None and quantidade <= 0:
        raise ValueError("quantidade deve ser positiva")
    return termo, valor, quantidade


def obter_ou_criar(conn: sqlite3.Connection, pedido: Pedido) -> sqlite3.Row:
    if pedido.existente is not None:
        return pedido.existente
    return criar(conn, nome=pedido.nome, tipo=pedido.tipo, codigo=pedido.codigo)


# --- índices e cotações ----------------------------------------------------------------------


def salvar_serie(conn: sqlite3.Connection, serie: str, pontos: list[tuple[date, Decimal]]) -> int:
    with conn:
        conn.executemany(
            "INSERT INTO indices (serie, data, valor) VALUES (?, ?, ?)"
            " ON CONFLICT(serie, data) DO UPDATE SET valor = excluded.valor",
            [(serie, d.isoformat(), str(v)) for d, v in pontos],
        )
    return len(pontos)


def ultima_data_serie(conn: sqlite3.Connection, serie: str) -> date | None:
    row = conn.execute("SELECT MAX(data) AS d FROM indices WHERE serie = ?", (serie,)).fetchone()
    return date.fromisoformat(row["d"]) if row["d"] else None


def _serie(conn: sqlite3.Connection, serie: str) -> tuple[list[date], list[Decimal]]:
    rows = conn.execute(
        "SELECT data, valor FROM indices WHERE serie = ? ORDER BY data", (serie,)
    ).fetchall()
    return [date.fromisoformat(r["data"]) for r in rows], [Decimal(r["valor"]) for r in rows]


def salvar_cotacoes(
    conn: sqlite3.Connection, linhas: list[tuple[str, date, Decimal | None, Decimal]]
) -> int:
    with conn:
        conn.executemany(
            "INSERT INTO cotacoes (codigo, data, preco_compra, preco_venda) VALUES (?, ?, ?, ?)"
            " ON CONFLICT(codigo, data) DO UPDATE SET preco_compra = excluded.preco_compra,"
            " preco_venda = excluded.preco_venda",
            [
                (c, d.isoformat(), str(pc) if pc is not None else None, str(pv))
                for c, d, pc, pv in linhas
            ],
        )
    return len(linhas)


def cotacao(
    conn: sqlite3.Connection, codigo: str, ate: date | None = None
) -> tuple[date, Decimal | None, Decimal] | None:
    """Última cotação até a data (inclusive)."""
    row = conn.execute(
        "SELECT data, preco_compra, preco_venda FROM cotacoes WHERE codigo = ? AND data <= ?"
        " ORDER BY data DESC LIMIT 1",
        (codigo, (ate or date.max).isoformat()),
    ).fetchone()
    if row is None:
        return None
    compra = Decimal(row["preco_compra"]) if row["preco_compra"] else None
    return date.fromisoformat(row["data"]), compra, Decimal(row["preco_venda"])


def codigo_cotacao(ativo: sqlite3.Row) -> str:
    return f"{ativo['tipo']}:{ativo['codigo']}"


def taxa_cdi_anual(conn: sqlite3.Connection) -> tuple[date, Decimal] | None:
    """CDI do último dia, anualizado (base 252), em %."""
    datas, taxas = _serie(conn, SERIE_CDI)
    if not datas:
        return None
    anual = ((1 + taxas[-1] / 100) ** DIAS_UTEIS_ANO - 1) * 100
    return datas[-1], anual.quantize(Decimal("0.01"))


# --- aplicações e resgates -------------------------------------------------------------------


def _quantidade_pela_cotacao(
    conn: sqlite3.Connection, ativo: sqlite3.Row, data: date, valor: int, tipo: str
) -> Decimal | None:
    c = cotacao(conn, codigo_cotacao(ativo), data)
    if c is None:
        return None
    _, compra, venda = c
    preco = (compra or venda) if tipo == "aporte" else venda
    return (Decimal(valor) / 100 / preco).quantize(Decimal("0.00000001"))


def registrar(
    conn: sqlite3.Connection,
    ativo: sqlite3.Row,
    *,
    tipo: str,  # 'aporte' (aplicação) ou 'resgate'
    data: date,
    valor_centavos: int,
    quantidade: Decimal | None = None,
) -> int:
    lid = lancamentos.lancar(
        conn,
        data=data,
        valor_centavos=valor_centavos,
        tipo=tipo,
        origem="texto",
        carteira=ativo["carteira"],
        descricao=f"{'aplicação em' if tipo == 'aporte' else 'resgate de'} {ativo['nome']}",
    )
    if ativo["tipo"] != "cdi":
        qtd = quantidade or _quantidade_pela_cotacao(conn, ativo, data, valor_centavos, tipo)
        if qtd is not None:
            with conn:
                conn.execute(
                    "INSERT INTO quantidades (lancamento_id, quantidade) VALUES (?, ?)",
                    (lid, str(qtd)),
                )
    return lid


def preencher_quantidades(conn: sqlite3.Connection) -> int:
    """Aplicações de tesouro/cripto feitas sem cotação no momento: completa quando chegar."""
    rows = conn.execute(
        "SELECT l.id, l.data, l.tipo, l.valor_centavos, a.id AS ativo_id FROM lancamentos l"
        " JOIN ativos a ON a.carteira_id = l.carteira_id"
        " LEFT JOIN quantidades q ON q.lancamento_id = l.id"
        " WHERE a.tipo != 'cdi' AND l.tipo IN ('aporte','resgate') AND q.lancamento_id IS NULL"
    ).fetchall()
    feitos = 0
    for r in rows:
        ativo = next(a for a in listar(conn, False) if a["id"] == r["ativo_id"])
        qtd = _quantidade_pela_cotacao(
            conn, ativo, date.fromisoformat(r["data"]), r["valor_centavos"], r["tipo"]
        )
        if qtd is not None:
            with conn:
                conn.execute(
                    "INSERT INTO quantidades (lancamento_id, quantidade) VALUES (?, ?)",
                    (r["id"], str(qtd)),
                )
            feitos += 1
    return feitos


# --- posição ---------------------------------------------------------------------------------


@dataclass
class _Lote:
    data: date
    custo: Decimal  # centavos aplicados (em Decimal) que continuam no lote
    quantidade: Decimal | None = None  # tesouro/cripto


@dataclass
class Posicao:
    ativo_id: int
    nome: str
    tipo: str
    carteira: str
    investido_centavos: int
    valor_bruto_centavos: int
    ir_estimado_centavos: int
    referencia: date | None  # data do índice/cotação usada
    quantidade: Decimal | None = None
    percentual_cdi: Decimal | None = None
    avisos: list[str] = field(default_factory=list)

    @property
    def rendimento_centavos(self) -> int:
        return self.valor_bruto_centavos - self.investido_centavos

    @property
    def valor_liquido_centavos(self) -> int:
        return self.valor_bruto_centavos - self.ir_estimado_centavos

    @property
    def rendimento_percentual(self) -> Decimal | None:
        if self.investido_centavos <= 0:
            return None
        return (Decimal(self.rendimento_centavos) / self.investido_centavos * 100).quantize(
            Decimal("0.01")
        )


def _movimentos(conn: sqlite3.Connection, carteira: str, ate: date, base=None) -> list:
    cond, params = carteiras.filtro_apos(base)
    params.update(cid=carteiras.id_por_nome(conn, carteira), ate=ate.isoformat())
    return conn.execute(
        "SELECT l.id, l.data, l.tipo, l.valor_centavos, q.quantidade FROM lancamentos l"
        " LEFT JOIN quantidades q ON q.lancamento_id = l.id"
        " WHERE l.carteira_id = :cid AND l.tipo IN ('aporte','resgate')"
        f" AND {cond} AND l.data <= :ate ORDER BY l.data, l.id",
        params,
    ).fetchall()


class _FatorCDI:
    """Fator acumulado do CDI × percentual entre duas datas, por produto dos dias úteis."""

    def __init__(self, datas: list[date], taxas: list[Decimal], percentual: Decimal):
        self.datas = datas
        self.acumulado = [Decimal(1)]
        for t in taxas:
            self.acumulado.append(self.acumulado[-1] * (1 + t / 100 * percentual / 100))

    def entre(self, inicio: date, fim: date) -> Decimal:
        """Rende nos dias úteis d com inicio <= d < fim (o CDI do dia d paga de d para d+1)."""
        if fim <= inicio:
            return Decimal(1)
        i, f = bisect_left(self.datas, inicio), bisect_left(self.datas, fim)
        return self.acumulado[f] / self.acumulado[i]


def _posicao_cdi(conn: sqlite3.Connection, ativo: sqlite3.Row, hoje: date) -> Posicao:
    percentual = Decimal(ativo["percentual_cdi"] or "100")
    datas, taxas = _serie(conn, SERIE_CDI)
    fator = _FatorCDI(datas, taxas, percentual)
    base = carteiras.ultimo_saldo_informado(conn, ativo["carteira"], hoje)
    lotes: list[_Lote] = []
    if base:
        lotes.append(_Lote(date.fromisoformat(base.data), Decimal(base.valor_centavos)))
    for m in _movimentos(conn, ativo["carteira"], hoje, base):
        d = date.fromisoformat(m["data"])
        if m["tipo"] == "aporte":
            lotes.append(_Lote(d, Decimal(m["valor_centavos"])))
            continue
        restante = Decimal(m["valor_centavos"])
        for lote in lotes:  # FIFO
            if restante <= 0:
                break
            valor_lote = lote.custo * fator.entre(lote.data, d)
            if valor_lote <= 0:
                continue
            tirar = min(restante, valor_lote)
            lote.custo -= lote.custo * (tirar / valor_lote)
            restante -= tirar
    bruto = ir = investido = Decimal(0)
    for lote in lotes:
        valor = lote.custo * fator.entre(lote.data, hoje)
        investido += lote.custo
        bruto += valor
        ir += max(Decimal(0), valor - lote.custo) * aliquota_ir((hoje - lote.data).days)
    referencia = datas[-1] if datas else None
    avisos = [] if datas else ["sem dados do CDI ainda: mostrando só o valor aplicado"]
    return Posicao(
        ativo["id"],
        ativo["nome"],
        "cdi",
        ativo["carteira"],
        _centavos(investido),
        _centavos(bruto),
        _centavos(ir),
        referencia,
        percentual_cdi=percentual,
        avisos=avisos,
    )


def _posicao_quantidade(conn: sqlite3.Connection, ativo: sqlite3.Row, hoje: date) -> Posicao:
    lotes: list[_Lote] = []
    avisos: list[str] = []
    sem_qtd = False
    for m in _movimentos(conn, ativo["carteira"], hoje):
        d, valor = date.fromisoformat(m["data"]), Decimal(m["valor_centavos"])
        qtd = Decimal(m["quantidade"]) if m["quantidade"] else None
        if m["tipo"] == "aporte":
            lotes.append(_Lote(d, valor, qtd))
            sem_qtd = sem_qtd or qtd is None
            continue
        # resgate: tira quantidade (ou custo, se a quantidade for desconhecida) dos mais antigos
        restante_qtd, restante_valor = qtd, valor
        for lote in lotes:
            if lote.quantidade is not None and restante_qtd is not None:
                if restante_qtd <= 0 or lote.quantidade <= 0:
                    continue
                tirar = min(restante_qtd, lote.quantidade)
                lote.custo -= lote.custo * (tirar / lote.quantidade)
                lote.quantidade -= tirar
                restante_qtd -= tirar
            else:
                if restante_valor <= 0:
                    break
                tirar = min(restante_valor, lote.custo)
                lote.custo -= tirar
                restante_valor -= tirar
    c = cotacao(conn, codigo_cotacao(ativo), hoje)
    investido = sum((lt.custo for lt in lotes), Decimal(0))
    quantidade = sum((lt.quantidade or Decimal(0) for lt in lotes), Decimal(0))
    if c is None or sem_qtd:
        avisos.append("sem cotação ainda: mostrando só o valor aplicado")
        return Posicao(
            ativo["id"],
            ativo["nome"],
            ativo["tipo"],
            ativo["carteira"],
            _centavos(investido),
            _centavos(investido),
            0,
            c[0] if c else None,
            quantidade or None,
            avisos=avisos,
        )
    data_ref, _, preco_venda = c
    bruto = ir = Decimal(0)
    for lote in lotes:
        valor = (lote.quantidade or Decimal(0)) * preco_venda * 100
        bruto += valor
        if ativo["tipo"] == "tesouro":
            ganho = max(Decimal(0), valor - lote.custo)
            ir += ganho * aliquota_ir((hoje - lote.data).days)
    return Posicao(
        ativo["id"],
        ativo["nome"],
        ativo["tipo"],
        ativo["carteira"],
        _centavos(investido),
        _centavos(bruto),
        _centavos(ir),
        data_ref,
        quantidade,
        avisos=avisos,
    )


def posicao(conn: sqlite3.Connection, ativo: sqlite3.Row, hoje: date) -> Posicao:
    if ativo["tipo"] == "cdi":
        return _posicao_cdi(conn, ativo, hoje)
    return _posicao_quantidade(conn, ativo, hoje)


def posicoes(conn: sqlite3.Connection, hoje: date) -> list[Posicao]:
    return [posicao(conn, a, hoje) for a in listar(conn)]


def rendimento_carteira(conn: sqlite3.Connection, carteira: str, ate: date) -> int:
    """Quanto o ativo dessa carteira rendeu além do valor aplicado (0 se não houver ativo)."""
    ativo = por_carteira(conn, carteira)
    if ativo is None:
        return 0
    p = posicao(conn, ativo, ate)
    return max(0, p.valor_bruto_centavos - carteiras.saldo(conn, carteira, ate))
