"""Contas do beta: cada testador tem o próprio arquivo SQLite, isolado dos demais.

O banco principal (DB_PATH) é o do dono e também guarda o cadastro (usuários, convites,
feedbacks). Cada testador ganha `<CONTAS_DIR>/<id>.db` com o esquema completo e uma carga
inicial neutra; os comprovantes dele ficam em `<COMPROVANTES_DIR>/u<id>/`. Como um serviço só
enxerga a conexão que recebe, um testador não tem como ler dados de outro.

Entrada: o dono gera um convite (uso único, 7 dias); o amigo abre o link do bot
(`/start CODIGO`) e a conta nasce ali, ligada ao chat do Telegram dele.
"""

from __future__ import annotations

import hashlib
import re
import secrets
import shutil
import sqlite3
import unicodedata
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

from app.config import RAIZ, Settings
from app.db import conectar, migrar
from app.db.seed import aplicar_seed
from app.services import autenticacao

SEED_BETA = RAIZ / "seeds" / "seed_beta.json"
VALIDADE_CONVITE = timedelta(days=7)
MAX_FEEDBACK = 1500

DONO = "dono"
BETA = "beta"


class ConviteInvalido(Exception):
    """Código inexistente, expirado ou já usado."""


class ContaInexistente(Exception):
    pass


@dataclass(frozen=True)
class Conta:
    usuario_id: int | None  # None: o dono sem login cadastrado
    nome: str
    chat_id: int | None
    papel: str
    db_path: Path
    comprovantes_dir: Path

    @property
    def eh_dono(self) -> bool:
        return self.papel == DONO


def _agora() -> datetime:
    return datetime.now(UTC)


def _iso(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%d %H:%M:%S")


def _hash_codigo(codigo: str) -> str:
    return hashlib.sha256(codigo.strip().encode()).hexdigest()


def caminho_banco(settings: Settings, usuario_id: int) -> Path:
    return settings.contas_dir / f"{usuario_id}.db"


def pasta_comprovantes(settings: Settings, usuario_id: int) -> Path:
    return settings.comprovantes_dir / f"u{usuario_id}"


def _conta_de(settings: Settings, row: sqlite3.Row) -> Conta:
    if row["papel"] == DONO:
        return Conta(
            row["id"], row["nome"], row["chat_id"], DONO,
            settings.db_path, settings.comprovantes_dir,
        )
    return Conta(
        row["id"], row["nome"], row["chat_id"], BETA,
        caminho_banco(settings, row["id"]), pasta_comprovantes(settings, row["id"]),
    )


def conta_do_dono(settings: Settings, chat_id: int | None = None) -> Conta:
    return Conta(None, "dono", chat_id, DONO, settings.db_path, settings.comprovantes_dir)


def conta_do_usuario(master: sqlite3.Connection, settings: Settings, usuario_id: int) -> Conta:
    row = master.execute(
        "SELECT id, nome, chat_id, papel FROM usuarios WHERE id = ? AND ativo = 1", (usuario_id,)
    ).fetchone()
    if row is None:
        raise ContaInexistente(usuario_id)
    return _conta_de(settings, row)


def conta_por_chat(master: sqlite3.Connection, settings: Settings, chat_id: int) -> Conta | None:
    """Conta ativa ligada a um chat do Telegram (só testadores; o dono vem de OWNER_CHAT_ID)."""
    row = master.execute(
        "SELECT id, nome, chat_id, papel FROM usuarios"
        " WHERE chat_id = ? AND ativo = 1 AND papel = ?",
        (chat_id, BETA),
    ).fetchone()
    return None if row is None else _conta_de(settings, row)


def chat_do_usuario(master: sqlite3.Connection, settings: Settings, nome: str) -> int | None:
    """Para onde vão os códigos e avisos de um login: o chat do testador ou o do dono."""
    row = master.execute(
        "SELECT chat_id, papel FROM usuarios WHERE nome = ?", (nome.strip().lower(),)
    ).fetchone()
    if row is None:
        return None
    if row["papel"] == DONO:
        return settings.owner_chat_id
    return row["chat_id"]


# --- abrir bancos ----------------------------------------------------------------------

_migrados: set[str] = set()


def abrir(conta: Conta, entre_threads: bool = False) -> sqlite3.Connection:
    """Conexão com o banco da conta; aplica migrações novas na primeira abertura do processo."""
    conn = conectar(conta.db_path, entre_threads=entre_threads)
    chave = str(conta.db_path)
    if chave not in _migrados:
        migrar(conn)
        _migrados.add(chave)
    return conn


def bancos_dos_testadores(master: sqlite3.Connection, settings: Settings) -> list[Path]:
    rows = master.execute("SELECT id FROM usuarios WHERE papel = ? AND ativo = 1", (BETA,))
    return [p for p in (caminho_banco(settings, r["id"]) for r in rows) if p.is_file()]


def contas_ativas(master: sqlite3.Connection, settings: Settings) -> list[Conta]:
    rows = master.execute(
        "SELECT id, nome, chat_id, papel FROM usuarios"
        " WHERE papel = ? AND ativo = 1 AND chat_id IS NOT NULL ORDER BY id",
        (BETA,),
    )
    return [_conta_de(settings, r) for r in rows]


# --- convites e cadastro -----------------------------------------------------------------


def criar_convite(master: sqlite3.Connection, nota: str = "", agora: datetime | None = None) -> str:
    agora = agora or _agora()
    codigo = secrets.token_urlsafe(9)  # 72 bits
    with master:
        master.execute(
            "INSERT INTO convites (codigo_hash, nota, criado_em, expira_em) VALUES (?, ?, ?, ?)",
            (_hash_codigo(codigo), nota.strip()[:60] or None, _iso(agora),
             _iso(agora + VALIDADE_CONVITE)),
        )
    return codigo


def _nome_livre(master: sqlite3.Connection, base: str) -> str:
    sem = unicodedata.normalize("NFKD", base or "")
    sem = "".join(c for c in sem if not unicodedata.combining(c)).lower()
    base = re.sub(r"[^a-z0-9]", "", sem)[:20] or "amigo"
    nome, n = base, 1
    while master.execute("SELECT 1 FROM usuarios WHERE nome = ?", (nome,)).fetchone():
        n += 1
        nome = f"{base}{n}"
    return nome


def resgatar_convite(
    master: sqlite3.Connection, settings: Settings, codigo: str, chat_id: int,
    nome_sugerido: str | None, hoje: date, agora: datetime | None = None,
) -> Conta:
    """Cria a conta (cadastro + banco próprio) e queima o convite. Levanta ConviteInvalido."""
    agora = agora or _agora()
    h = _hash_codigo(codigo)
    convite = master.execute(
        "SELECT expira_em, usado_por FROM convites WHERE codigo_hash = ?", (h,)
    ).fetchone()
    if (
        convite is None
        or convite["usado_por"] is not None
        or convite["expira_em"] < _iso(agora)
        or master.execute("SELECT 1 FROM usuarios WHERE chat_id = ?", (chat_id,)).fetchone()
    ):
        raise ConviteInvalido
    nome = _nome_livre(master, nome_sugerido or "")
    # senha aleatória e descartada: o login do painel nasce pelo "esqueci a senha"
    # (o código vai para o Telegram da pessoa), então ninguém precisa digitar senha no chat
    senha_hash = autenticacao.gerar_hash(secrets.token_urlsafe(32))
    with master:
        cur = master.execute(
            "INSERT INTO usuarios (nome, senha_hash, papel, chat_id) VALUES (?, ?, ?, ?)",
            (nome, senha_hash, BETA, chat_id),
        )
        uid = cur.lastrowid
        queimou = master.execute(
            "UPDATE convites SET usado_por = ?, usado_em = ? WHERE codigo_hash = ?"
            " AND usado_por IS NULL",
            (uid, _iso(agora), h),
        )
        if queimou.rowcount != 1:
            raise ConviteInvalido
    conta = Conta(
        uid, nome, chat_id, BETA, caminho_banco(settings, uid), pasta_comprovantes(settings, uid)
    )
    conn = abrir(conta)
    try:
        aplicar_seed(conn, hoje, SEED_BETA)
    finally:
        conn.close()
    return conta


def listar_testadores(master: sqlite3.Connection) -> list[sqlite3.Row]:
    return master.execute(
        "SELECT id, nome, chat_id, ativo, criado_em FROM usuarios WHERE papel = ? ORDER BY id",
        (BETA,),
    ).fetchall()


def definir_ativo(master: sqlite3.Connection, nome: str, ativo: bool) -> bool:
    """Revoga (ou devolve) o acesso sem apagar nada. Retorna False se o nome não existe."""
    with master:
        cur = master.execute(
            "UPDATE usuarios SET ativo = ? WHERE nome = ? AND papel = ?",
            (int(ativo), nome.strip().lower(), BETA),
        )
        if not ativo:  # revogar derruba as sessões abertas do painel
            master.execute(
                "DELETE FROM sessoes WHERE usuario_id = (SELECT id FROM usuarios WHERE nome = ?)",
                (nome.strip().lower(),),
            )
    return cur.rowcount == 1


def apagar_conta(master: sqlite3.Connection, settings: Settings, usuario_id: int) -> None:
    """Remove o cadastro, o banco e os comprovantes da pessoa (irreversível)."""
    row = master.execute(
        "SELECT id FROM usuarios WHERE id = ? AND papel = ?", (usuario_id, BETA)
    ).fetchone()
    if row is None:
        raise ContaInexistente(usuario_id)
    with master:
        master.execute("DELETE FROM usuarios WHERE id = ?", (usuario_id,))
    banco = caminho_banco(settings, usuario_id)
    _migrados.discard(str(banco))
    for sufixo in ("", "-wal", "-shm"):
        Path(f"{banco}{sufixo}").unlink(missing_ok=True)
    shutil.rmtree(pasta_comprovantes(settings, usuario_id), ignore_errors=True)


# --- feedback --------------------------------------------------------------------------


def registrar_feedback(
    master: sqlite3.Connection, usuario_id: int | None, nome: str, texto: str
) -> None:
    with master:
        master.execute(
            "INSERT INTO feedbacks (usuario_id, nome, texto) VALUES (?, ?, ?)",
            (usuario_id, nome, texto.strip()[:MAX_FEEDBACK]),
        )


# --- uso pelo bot ----------------------------------------------------------------------


class Gerenciador:
    """Contas em uso pelo bot. O bot roda numa thread só, então cada conta mantém uma
    conexão aberta (como o dono sempre teve); quem usa threads abre a própria com `abrir`."""

    def __init__(self, settings: Settings, master: sqlite3.Connection):
        self.settings = settings
        self.master = master
        self._conexoes: dict[int, sqlite3.Connection] = {}

    def por_chat(self, chat_id: int) -> Conta | None:
        return conta_por_chat(self.master, self.settings, chat_id)

    def conexao(self, conta: Conta) -> sqlite3.Connection:
        if conta.usuario_id is None or conta.eh_dono:
            return self.master
        conn = self._conexoes.get(conta.usuario_id)
        if conn is None:
            conn = self._conexoes[conta.usuario_id] = abrir(conta)
        return conn

    def esquecer(self, conta: Conta) -> None:
        """Fecha a conexão (ao revogar ou apagar uma conta)."""
        if conta.usuario_id is not None:
            conn = self._conexoes.pop(conta.usuario_id, None)
            if conn is not None:
                conn.close()

    def ativas(self) -> list[Conta]:
        return contas_ativas(self.master, self.settings)

    def bancos_para_cotacao(self) -> list[Path]:
        return [self.settings.db_path, *bancos_dos_testadores(self.master, self.settings)]
