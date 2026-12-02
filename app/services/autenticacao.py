"""Login do painel: senhas com scrypt, sessões opacas e bloqueio por tentativas.

- A senha nunca é gravada: só 'scrypt$n$r$p$sal$hash'.
- O token de sessão (aleatório, 256 bits) vai para o navegador; no banco fica só o SHA-256.
- Sessão expira por inatividade (12 h) e tem limite absoluto (7 dias).
- 5 erros em 15 min (por usuário ou por IP) bloqueiam novas tentativas por 15 min.
- Usuário inexistente gasta o mesmo tempo que senha errada (não revela quem existe).
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import sqlite3
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

SCRYPT_N, SCRYPT_R, SCRYPT_P = 2**15, 8, 1
INATIVIDADE = timedelta(hours=12)
VALIDADE_MAXIMA = timedelta(days=7)
JANELA_BLOQUEIO = timedelta(minutes=15)
MAX_ERROS = 5
TAMANHO_MINIMO_SENHA = 10


class Bloqueado(Exception):
    pass


class CredenciaisInvalidas(Exception):
    pass


def _agora() -> datetime:
    return datetime.now(UTC)


def _iso(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%d %H:%M:%S")


def _b64(b: bytes) -> str:
    return base64.b64encode(b).decode()


def gerar_hash(senha: str) -> str:
    sal = secrets.token_bytes(16)
    h = hashlib.scrypt(
        senha.encode(), salt=sal, n=SCRYPT_N, r=SCRYPT_R, p=SCRYPT_P, maxmem=64 * 1024 * 1024
    )
    return f"scrypt${SCRYPT_N}${SCRYPT_R}${SCRYPT_P}${_b64(sal)}${_b64(h)}"


def conferir_hash(senha: str, armazenado: str) -> bool:
    try:
        _, n, r, p, sal, h = armazenado.split("$")
        calculado = hashlib.scrypt(
            senha.encode(),
            salt=base64.b64decode(sal),
            n=int(n),
            r=int(r),
            p=int(p),
            maxmem=64 * 1024 * 1024,
        )
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(calculado, base64.b64decode(h))


_HASH_FALSO = gerar_hash(secrets.token_urlsafe(16))  # para usuário inexistente


def criar_usuario(conn: sqlite3.Connection, nome: str, senha: str) -> int:
    if len(senha) < TAMANHO_MINIMO_SENHA:
        raise ValueError(f"a senha precisa de pelo menos {TAMANHO_MINIMO_SENHA} caracteres")
    with conn:
        cur = conn.execute(
            "INSERT INTO usuarios (nome, senha_hash) VALUES (?, ?)",
            (nome.strip().lower(), gerar_hash(senha)),
        )
    return cur.lastrowid


def trocar_senha(conn: sqlite3.Connection, nome: str, senha: str) -> None:
    if len(senha) < TAMANHO_MINIMO_SENHA:
        raise ValueError(f"a senha precisa de pelo menos {TAMANHO_MINIMO_SENHA} caracteres")
    with conn:
        cur = conn.execute(
            "UPDATE usuarios SET senha_hash = ? WHERE nome = ?",
            (gerar_hash(senha), nome.strip().lower()),
        )
        if cur.rowcount == 0:
            raise LookupError(nome)
        # trocar a senha derruba todas as sessões abertas
        conn.execute(
            "DELETE FROM sessoes WHERE usuario_id = (SELECT id FROM usuarios WHERE nome = ?)",
            (nome.strip().lower(),),
        )


def _erros_recentes(conn: sqlite3.Connection, usuario: str, ip: str | None, agora: datetime) -> int:
    desde = _iso(agora - JANELA_BLOQUEIO)
    row = conn.execute(
        "SELECT COUNT(*) FROM tentativas_login WHERE sucesso = 0 AND quando >= ?"
        " AND (usuario = ? OR (ip IS NOT NULL AND ip = ?))",
        (desde, usuario, ip),
    ).fetchone()
    return row[0]


@dataclass(frozen=True)
class Sessao:
    usuario_id: int
    usuario: str
    expira_em: datetime
    papel: str = "dono"  # 'dono' (banco principal) ou 'beta' (banco próprio)


def entrar(conn: sqlite3.Connection, nome: str, senha: str, ip: str | None = None) -> str:
    """Retorna o token de sessão. Levanta Bloqueado ou CredenciaisInvalidas."""
    agora = _agora()
    usuario = nome.strip().lower()
    if _erros_recentes(conn, usuario, ip, agora) >= MAX_ERROS:
        raise Bloqueado
    row = conn.execute(
        "SELECT id, senha_hash FROM usuarios WHERE nome = ? AND ativo = 1", (usuario,)
    ).fetchone()
    ok = conferir_hash(senha, row["senha_hash"] if row else _HASH_FALSO) and row is not None
    with conn:
        conn.execute(
            "INSERT INTO tentativas_login (quando, usuario, ip, sucesso) VALUES (?, ?, ?, ?)",
            (_iso(agora), usuario, ip, int(ok)),
        )
        # mantém só 30 dias de histórico de tentativas
        conn.execute(
            "DELETE FROM tentativas_login WHERE quando < ?", (_iso(agora - timedelta(days=30)),)
        )
    if not ok:
        raise CredenciaisInvalidas
    token = secrets.token_urlsafe(32)
    with conn:
        conn.execute(
            "INSERT INTO sessoes (token_hash, usuario_id, criada_em, ultimo_uso, expira_em, ip)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            (
                _hash_token(token),
                row["id"],
                _iso(agora),
                _iso(agora),
                _iso(agora + VALIDADE_MAXIMA),
                ip,
            ),
        )
    return token


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def validar(conn: sqlite3.Connection, token: str | None) -> Sessao | None:
    """Sessão válida (e renova a inatividade) ou None."""
    if not token:
        return None
    agora = _agora()
    row = conn.execute(
        "SELECT s.token_hash, s.ultimo_uso, s.expira_em, u.id, u.nome, u.papel FROM sessoes s"
        " JOIN usuarios u ON u.id = s.usuario_id WHERE s.token_hash = ? AND u.ativo = 1",
        (_hash_token(token),),
    ).fetchone()
    if row is None:
        return None
    ultimo = datetime.strptime(row["ultimo_uso"], "%Y-%m-%d %H:%M:%S").replace(tzinfo=UTC)
    expira = datetime.strptime(row["expira_em"], "%Y-%m-%d %H:%M:%S").replace(tzinfo=UTC)
    if agora > expira or agora - ultimo > INATIVIDADE:
        with conn:
            conn.execute("DELETE FROM sessoes WHERE token_hash = ?", (row["token_hash"],))
        return None
    with conn:
        conn.execute(
            "UPDATE sessoes SET ultimo_uso = ? WHERE token_hash = ?",
            (_iso(agora), row["token_hash"]),
        )
    return Sessao(row["id"], row["nome"], expira, row["papel"])


def sair(conn: sqlite3.Connection, token: str) -> None:
    with conn:
        conn.execute("DELETE FROM sessoes WHERE token_hash = ?", (_hash_token(token),))


def existe_usuario(conn: sqlite3.Connection) -> bool:
    return conn.execute("SELECT 1 FROM usuarios LIMIT 1").fetchone() is not None


# --- recuperação de senha (código enviado ao Telegram do dono) ---

CODIGO_VALIDADE = timedelta(minutes=10)
INTERVALO_CODIGO = timedelta(seconds=60)
MAX_TENTATIVAS_CODIGO = 5


class CodigoInvalido(Exception):
    pass


class CodigoBloqueado(Exception):
    """Código expirado ou com tentativas esgotadas: é preciso pedir outro."""


def _ler(texto: str) -> datetime:
    return datetime.strptime(texto, "%Y-%m-%d %H:%M:%S").replace(tzinfo=UTC)


def _hash_codigo(usuario: str, codigo: str) -> str:
    return hashlib.sha256(f"{usuario}:{codigo}".encode()).hexdigest()


def pedir_codigo(conn: sqlite3.Connection, nome: str, enviar: Callable[[str], None]) -> None:
    """Gera o código e chama `enviar(codigo)`. Usuário inexistente: não faz nada, sem revelar."""
    usuario = nome.strip().lower()
    row = conn.execute(
        "SELECT id FROM usuarios WHERE nome = ? AND ativo = 1", (usuario,)
    ).fetchone()
    if row is None:
        return
    agora = _agora()
    atual = conn.execute(
        "SELECT criado_em FROM recuperacoes_senha WHERE usuario_id = ?", (row["id"],)
    ).fetchone()
    if atual and agora - _ler(atual["criado_em"]) < INTERVALO_CODIGO:
        return  # evita enxurrada de mensagens
    codigo = f"{secrets.randbelow(1_000_000):06d}"
    with conn:
        conn.execute(
            "INSERT INTO recuperacoes_senha (usuario_id, codigo_hash, criado_em,"
            " expira_em, tentativas)"
            " VALUES (?, ?, ?, ?, 0)"
            " ON CONFLICT(usuario_id) DO UPDATE SET codigo_hash = excluded.codigo_hash,"
            " criado_em = excluded.criado_em, expira_em = excluded.expira_em, tentativas = 0",
            (row["id"], _hash_codigo(usuario, codigo), _iso(agora), _iso(agora + CODIGO_VALIDADE)),
        )
    enviar(codigo)


def redefinir_senha(conn: sqlite3.Connection, nome: str, codigo: str, nova_senha: str) -> None:
    if len(nova_senha) < TAMANHO_MINIMO_SENHA:
        raise ValueError(f"a senha precisa de pelo menos {TAMANHO_MINIMO_SENHA} caracteres")
    usuario = nome.strip().lower()
    row = conn.execute(
        "SELECT u.id, r.codigo_hash, r.expira_em, r.tentativas FROM usuarios u"
        " JOIN recuperacoes_senha r ON r.usuario_id = u.id WHERE u.nome = ?",
        (usuario,),
    ).fetchone()
    if row is None:
        raise CodigoInvalido
    if row["tentativas"] >= MAX_TENTATIVAS_CODIGO or _agora() > _ler(row["expira_em"]):
        raise CodigoBloqueado
    if not hmac.compare_digest(row["codigo_hash"], _hash_codigo(usuario, codigo.strip())):
        with conn:
            conn.execute(
                "UPDATE recuperacoes_senha SET tentativas = tentativas + 1 WHERE usuario_id = ?",
                (row["id"],),
            )
        raise CodigoInvalido
    with conn:
        conn.execute(
            "UPDATE usuarios SET senha_hash = ? WHERE id = ?", (gerar_hash(nova_senha), row["id"])
        )
        conn.execute("DELETE FROM sessoes WHERE usuario_id = ?", (row["id"],))  # derruba sessões
        conn.execute("DELETE FROM recuperacoes_senha WHERE usuario_id = ?", (row["id"],))
