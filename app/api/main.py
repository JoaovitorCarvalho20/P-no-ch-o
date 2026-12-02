"""API do painel web (lida pelo site no Cloudflare Pages). Toda regra vem de app/services.

Segurança em camadas:
  1. Cloudflare Access na frente (quando publicado): só passa quem fez login no Access.
  2. Nosso login: usuário + senha (scrypt), sessão opaca com expiração, bloqueio por erros.
  3. Aviso no Telegram a cada login bem-sucedido.

Rodar: `python -m app.api` (escuta só em 127.0.0.1; o túnel do Cloudflare leva até aqui).
Valores sempre em centavos inteiros; datas em ISO 8601.

(Sem `from __future__ import annotations`: o FastAPI precisa resolver os tipos definidos
dentro de `criar_app`, e com anotações adiadas eles virariam parâmetros de URL.)
"""

import logging
import sqlite3
import urllib.parse
import urllib.request
from collections.abc import Callable, Iterator
from datetime import date
from pathlib import Path
from typing import Annotated

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from app.config import Settings, load_settings
from app.db import conectar, migrar
from app.services import (
    autenticacao,
    carteiras,
    fixos,
    investimentos,
    lancamentos,
    relatorios,
)
from app.services import contas as contas_svc
from app.services.dinheiro import reais_para_centavos
from app.services.periodo import mes_de, nome_mes, primeiro_dia, ultimo_dia
from app.services.resumo import resumo_mes

log = logging.getLogger(__name__)


def criar_app(
    settings: Settings | None = None,
    hoje: Callable[[], date] | None = None,
    avisar: Callable[[str], None] | None = None,
) -> FastAPI:
    settings = settings or load_settings()
    hoje = hoje or settings.hoje
    app = FastAPI(title="Pé no Chão", docs_url=None, redoc_url=None, openapi_url=None)

    conn0 = conectar(settings.db_path)
    migrar(conn0)
    conn0.close()

    def notificar(texto: str, chat_id: int | None) -> None:
        """Manda a mensagem ao Telegram de quem é dono do login (cada pessoa recebe os seus)."""
        if avisar is not None:
            avisar(texto, chat_id)
            return
        if not (settings.telegram_token and chat_id):
            return
        try:  # aviso de login no Telegram; falha aqui não impede o login
            dados = urllib.parse.urlencode({"chat_id": chat_id, "text": texto})
            urllib.request.urlopen(  # noqa: S310 (URL fixa da API do Telegram)
                f"https://api.telegram.org/bot{settings.telegram_token}/sendMessage",
                data=dados.encode(),
                timeout=10,
            )
        except Exception as e:
            log.warning("falha ao avisar login no Telegram: %s", type(e).__name__)

    # --- dependências ----------------------------------------------------------------

    def banco_principal() -> Iterator[sqlite3.Connection]:
        # cadastro: usuários, sessões, convites. Uma conexão por requisição, usada em
        # sequência (o FastAPI pode trocar de thread entre abrir, usar e fechar)
        conn = conectar(settings.db_path, entre_threads=True)
        try:
            yield conn
        finally:
            conn.close()

    Master = Annotated[sqlite3.Connection, Depends(banco_principal)]

    def ip_de(request: Request) -> str | None:
        # Navegador -> função do Pages (repassa o IP real em X-Painel-Client-IP) -> túnel.
        # Só o Access (com service token) chega até aqui, então o cabeçalho é confiável.
        return (
            request.headers.get("x-painel-client-ip")
            or request.headers.get("cf-connecting-ip")
            or (request.client.host if request.client else None)
        )

    def sessao(
        conn: Master, authorization: Annotated[str | None, Header()] = None
    ) -> autenticacao.Sessao:
        token = (authorization or "").removeprefix("Bearer ").strip()
        s = autenticacao.validar(conn, token)
        if s is None:
            raise HTTPException(401, "sessão inválida ou expirada")
        return s

    Logado = Annotated[autenticacao.Sessao, Depends(sessao)]

    def conta_da(s: autenticacao.Sessao, master: sqlite3.Connection) -> contas_svc.Conta:
        if s.papel == contas_svc.DONO:
            return contas_svc.conta_do_dono(settings)
        return contas_svc.conta_do_usuario(master, settings, s.usuario_id)

    def db(s: Logado, master: Master) -> Iterator[sqlite3.Connection]:
        # os dados financeiros ficam no banco de quem fez login: não há como alcançar o de outro
        conn = contas_svc.abrir(conta_da(s, master), entre_threads=True)
        try:
            yield conn
        finally:
            conn.close()

    Db = Annotated[sqlite3.Connection, Depends(db)]

    # --- login -----------------------------------------------------------------------

    class Credenciais(BaseModel):
        usuario: str = Field(min_length=1, max_length=64)
        senha: str = Field(min_length=1, max_length=256)

    @app.post("/api/login")
    def login(dados: Credenciais, request: Request, conn: Master):
        ip = ip_de(request)
        try:
            token = autenticacao.entrar(conn, dados.usuario, dados.senha, ip)
        except autenticacao.Bloqueado:
            raise HTTPException(429, "muitas tentativas; aguarde 15 minutos") from None
        except autenticacao.CredenciaisInvalidas:
            raise HTTPException(401, "usuário ou senha incorretos") from None
        notificar(
            f"🔐 Login no painel Pé no Chão (usuário {dados.usuario.strip().lower()}, IP {ip})",
            contas_svc.chat_do_usuario(conn, settings, dados.usuario),
        )
        return {"token": token, "usuario": dados.usuario.strip().lower()}

    class PedidoCodigo(BaseModel):
        usuario: str = Field(min_length=1, max_length=64)

    @app.post("/api/senha/esqueci")
    def esqueci_senha(dados: PedidoCodigo, conn: Master):
        def enviar(codigo: str) -> None:
            usuario = dados.usuario.strip().lower()
            notificar(
                "🔑 Código para redefinir a senha do painel (usuário "
                + usuario
                + "): "
                + codigo
                + chr(10)
                + "Vale por 10 minutos. Se não foi você, ignore esta mensagem.",
                contas_svc.chat_do_usuario(conn, settings, usuario),
            )

        autenticacao.pedir_codigo(conn, dados.usuario, enviar)
        # mesma resposta exista ou não o usuário
        return {
            "ok": True,
            "mensagem": "Se o usuário existir, o código foi enviado ao Telegram dele.",
        }

    class Redefinicao(BaseModel):
        usuario: str = Field(min_length=1, max_length=64)
        codigo: str = Field(min_length=6, max_length=6)
        nova_senha: str = Field(min_length=10, max_length=256)

    @app.post("/api/senha/redefinir")
    def redefinir(dados: Redefinicao, conn: Master):
        try:
            autenticacao.redefinir_senha(conn, dados.usuario, dados.codigo, dados.nova_senha)
        except autenticacao.CodigoBloqueado:
            raise HTTPException(
                429, "código expirado ou tentativas esgotadas: peça um novo"
            ) from None
        except autenticacao.CodigoInvalido:
            raise HTTPException(400, "código incorreto") from None
        return {"ok": True}

    @app.post("/api/logout")
    def logout(conn: Master, authorization: Annotated[str | None, Header()] = None):
        token = (authorization or "").removeprefix("Bearer ").strip()
        if token:
            autenticacao.sair(conn, token)
        return {"ok": True}

    @app.get("/api/eu")
    def eu(s: Logado):
        return {"usuario": s.usuario, "expira_em": s.expira_em.isoformat()}

    @app.get("/api/saude")
    def saude():
        return {"ok": True}

    # --- leitura ---------------------------------------------------------------------

    def _mes(mes: str | None) -> str:
        if mes is None:
            return mes_de(hoje())
        try:
            primeiro_dia(mes)
        except (ValueError, IndexError):
            raise HTTPException(422, "mês inválido (use AAAA-MM)") from None
        return mes

    @app.get("/api/meses")
    def meses(_: Logado):
        atual = mes_de(hoje())
        return [{"mes": m, "nome": nome_mes(m)} for m in reversed(relatorios.meses_ate(atual, 12))]

    @app.get("/api/resumo")
    def resumo(_: Logado, conn: Db, mes: str | None = None):
        mes = _mes(mes)
        r = resumo_mes(conn, mes, hoje())
        va = relatorios.situacao_va(conn, mes, hoje())
        prev = relatorios.previsao_meta(conn, hoje())
        return {
            "mes": mes,
            "nome_mes": nome_mes(mes),
            "renda": r.renda_centavos,
            "renda_prevista": r.renda_e_prevista,
            "fixos": r.fixos_meu_centavos,
            "fixos_pagos_por_outros": r.fixos_pagos_por_outros_centavos,
            "variavel_previsto": r.variavel_previsto_centavos,
            "aporte_planejado": r.aporte_planejado_centavos,
            "aporte_realizado": r.aporte_realizado_centavos,
            "folga": r.folga_centavos,
            "pode_investir": r.pode_investir_centavos,
            "limite_variavel": r.limite_variavel_centavos,
            "gastos_variaveis": r.gastos_variaveis_mes_centavos,
            "gastos_total": r.gastos_total_mes_centavos,
            "gastos_va": r.gastos_va_mes_centavos,
            "dias_restantes": r.dias_restantes,
            "ritmo_diario": r.ritmo_diario_centavos,
            "alerta_folga_negativa": r.alerta_folga_negativa,
            "meta": None
            if r.meta is None
            else {
                "nome": r.meta.nome,
                "alvo": r.meta.valor_alvo_centavos,
                "data_alvo": r.meta.data_alvo.isoformat(),
                "saldo": r.meta.saldo_atual_centavos,
                "falta": r.meta.falta_centavos,
                "meses_restantes": r.meta.meses_restantes,
                "previsao": None
                if prev is None
                else {
                    "mes": prev.mes_previsto,
                    "nome_mes": nome_mes(prev.mes_previsto),
                    "ritmo_mensal": prev.ritmo_mensal_centavos,
                    "planejado": prev.ritmo_e_planejado,
                },
            },
            "va": {
                "saldo": va.saldo_centavos,
                "gasto_mes": va.gasto_mes_centavos,
                "recarga": va.recarga_centavos,
                "alerta": va.alerta_centavos,
                "abaixo_do_alerta": va.abaixo_do_alerta,
            },
            "distribuicao": [
                {"rotulo": rot, "valor": v} for rot, v in relatorios.distribuicao_salario(conn, r)
            ],
            "nomes_fixos": [f.nome for f in fixos.do_mes(conn, mes) if f.status != "pago_outro"],
        }

    @app.get("/api/tendencia")
    def tendencia(_: Logado, conn: Db, mes: str | None = None, n: int = 6):
        mes = _mes(mes)
        n = max(3, min(12, n))
        r = resumo_mes(conn, mes, hoje())
        atual = relatorios.por_categoria(conn, primeiro_dia(mes), ultimo_dia(mes))
        media = relatorios.media_por_categoria(conn, mes)
        return {
            "limite": r.limite_variavel_centavos,
            "meses": [
                {"mes": m, "nome": nome_mes(m), "valor": v}
                for m, v in relatorios.variaveis_por_mes(conn, mes, n)
            ],
            "categorias": [
                {"categoria": c, "atual": atual.get(c, 0), "media": media.get(c, 0)}
                for c in sorted(set(atual) | set(media), key=lambda k: -atual.get(k, 0))
            ],
        }

    def _lancamento(row) -> dict:
        return {
            "id": row["id"],
            "data": row["data"],
            "tipo": row["tipo"],
            "valor": row["valor_centavos"],
            "categoria": row["categoria"],
            "carteira": row["carteira"],
            "descricao": row["descricao"],
            "pagador": row["pagador"],
            "origem": row["origem"],
            "tem_comprovante": bool(row["comprovante_path"]),
        }

    @app.get("/api/lancamentos")
    def listar_lancamentos(
        _: Logado, conn: Db, inicio: date | None = None, fim: date | None = None
    ):
        mes = mes_de(hoje())
        inicio = inicio or primeiro_dia(mes)
        fim = fim or ultimo_dia(mes)
        if (fim - inicio).days > 400:
            raise HTTPException(422, "período máximo de 400 dias")
        rows = lancamentos.do_periodo(conn, inicio, fim)
        return [_lancamento(r) for r in reversed(rows)]

    @app.get("/api/va")
    def va(_: Logado, conn: Db, mes: str | None = None):
        mes = _mes(mes)
        s = relatorios.situacao_va(conn, mes, hoje())
        return {
            "saldo": s.saldo_centavos,
            "gasto_mes": s.gasto_mes_centavos,
            "recarga": s.recarga_centavos,
            "alerta": s.alerta_centavos,
            "abaixo_do_alerta": s.abaixo_do_alerta,
            "movimentos": [
                _lancamento(r) for r in relatorios.movimentos_carteira(conn, "va_swile", 30)
            ],
        }

    @app.get("/api/investimentos")
    def listar_investimentos(_: Logado, conn: Db):
        cdi = investimentos.taxa_cdi_anual(conn)
        return {
            "cdi_anual": None if cdi is None else {"data": cdi[0].isoformat(), "taxa": str(cdi[1])},
            "posicoes": [
                {
                    "nome": p.nome,
                    "tipo": p.tipo,
                    "carteira": p.carteira,
                    "investido": p.investido_centavos,
                    "valor_bruto": p.valor_bruto_centavos,
                    "ir_estimado": p.ir_estimado_centavos,
                    "valor_liquido": p.valor_liquido_centavos,
                    "rendimento": p.rendimento_centavos,
                    "rendimento_pct": None
                    if p.rendimento_percentual is None
                    else str(p.rendimento_percentual),
                    "referencia": p.referencia.isoformat() if p.referencia else None,
                    "quantidade": None if p.quantidade is None else str(p.quantidade.normalize()),
                    "percentual_cdi": None
                    if p.percentual_cdi is None
                    else str(p.percentual_cdi.normalize()),
                    "avisos": p.avisos,
                }
                for p in investimentos.posicoes(conn, hoje())
            ],
        }

    def _fixo_mes(f: fixos.FixoDoMes) -> dict:
        return {
            "id": f.fixo_id,
            "nome": f.nome,
            "custo_meu": f.custo_meu_centavos,
            "valor_total": f.valor_total_centavos,
            "parte_empresa": f.parte_empresa_centavos,
            "dia_vencimento": f.dia_vencimento,
            "vencimento": f.vencimento.isoformat() if f.vencimento else None,
            "status": f.status,
            "aguarda_reembolso": f.aguarda_reembolso,
        }

    @app.get("/api/fixos")
    def listar_fixos(_: Logado, conn: Db):
        h = hoje()
        fixos.atualizar_atrasados(conn, h)
        mes = mes_de(h)
        return {
            "mes": mes,
            "nome_mes": nome_mes(mes),
            "do_mes": [_fixo_mes(f) for f in fixos.do_mes(conn, mes)],
            "cadastro": [
                {
                    "id": f["id"],
                    "nome": f["nome"],
                    "valor_total": f["valor_total_centavos"],
                    "parte_empresa": f["parte_empresa_centavos"],
                    "dia_vencimento": f["dia_vencimento"],
                    "eventual_pagador": f["eventual_pagador"],
                    "ativo": bool(f["ativo"]),
                }
                for f in fixos.todos(conn)
            ],
        }

    # --- escrita (só o essencial do painel) ------------------------------------------

    class FixoEntrada(BaseModel):
        nome: str = Field(min_length=1, max_length=60)
        valor_total: str = Field(description="em reais, ex.: '120,00'")
        parte_empresa: str = "0"
        dia_vencimento: int | None = Field(default=None, ge=1, le=31)
        eventual_pagador: str | None = Field(default=None, max_length=40)
        ativo: bool = True

    def _salvar_fixo(conn: sqlite3.Connection, dados: FixoEntrada, fixo_id: int | None) -> dict:
        try:
            total = reais_para_centavos(dados.valor_total)
            empresa = reais_para_centavos(dados.parte_empresa or "0")
        except (ValueError, TypeError):
            raise HTTPException(422, "valor inválido") from None
        if total <= 0 or empresa < 0 or empresa > total:
            raise HTTPException(422, "valores inconsistentes (parte da empresa > total?)")
        try:
            novo_id = fixos.salvar(
                conn,
                fixo_id=fixo_id,
                nome=dados.nome.strip(),
                valor_total_centavos=total,
                parte_empresa_centavos=empresa,
                dia_vencimento=dados.dia_vencimento,
                eventual_pagador=(dados.eventual_pagador or "").strip().lower() or None,
                ativo=dados.ativo,
            )
        except sqlite3.IntegrityError:
            raise HTTPException(409, "já existe um fixo com esse nome") from None
        return {"id": novo_id}

    @app.post("/api/fixos")
    def criar_fixo(dados: FixoEntrada, _: Logado, conn: Db):
        return _salvar_fixo(conn, dados, None)

    @app.put("/api/fixos/{fixo_id}")
    def editar_fixo(fixo_id: int, dados: FixoEntrada, _: Logado, conn: Db):
        try:
            fixos.obter(conn, fixo_id)
        except fixos.FixoInexistente:
            raise HTTPException(404, "fixo não encontrado") from None
        return _salvar_fixo(conn, dados, fixo_id)

    @app.post("/api/fixos/{fixo_id}/pagar")
    def pagar_fixo(fixo_id: int, _: Logado, conn: Db):
        try:
            lid = fixos.pagar(conn, fixo_id, hoje(), origem="importacao")
        except fixos.FixoInexistente:
            raise HTTPException(404, "fixo não encontrado") from None
        except fixos.FixoJaPago:
            raise HTTPException(409, "fixo já pago neste mês") from None
        return {"lancamento_id": lid}

    @app.post("/api/fixos/{fixo_id}/reembolso")
    def reembolso_enviado(fixo_id: int, _: Logado, conn: Db):
        fixos.marcar_reembolso_enviado(conn, fixo_id, mes_de(hoje()))
        return {"ok": True}

    @app.get("/api/comprovantes/{lancamento_id}")
    def comprovante(lancamento_id: int, s: Logado, conn: Db, master: Master):
        row = lancamentos.obter(conn, lancamento_id)
        if row is None or not row["comprovante_path"]:
            raise HTTPException(404, "sem comprovante")
        raiz = conta_da(s, master).comprovantes_dir.resolve()
        arquivo = (raiz / row["comprovante_path"]).resolve()
        if not arquivo.is_file() or not arquivo.is_relative_to(raiz):
            raise HTTPException(404, "arquivo não encontrado")
        return FileResponse(arquivo, filename=Path(row["comprovante_path"]).name)

    @app.get("/api/carteiras")
    def listar_carteiras(_: Logado, conn: Db):
        return {r["nome"]: r["tipo"] for r in carteiras.listar(conn)}

    return app
