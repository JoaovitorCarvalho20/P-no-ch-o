"""Handlers do Telegram. Toda regra de negócio fica em app/services."""

from __future__ import annotations

import asyncio
import contextlib
import logging
import re
import secrets
import sqlite3
import tempfile
from collections.abc import Callable, Iterable
from datetime import date
from html import escape
from pathlib import Path

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.constants import ChatAction, ParseMode
from telegram.ext import ApplicationHandlerStop, ContextTypes

from app.bot import avisos, textos
from app.parsers.audio import Transcritor
from app.parsers.comprovante import EXTENSOES_IMAGEM
from app.parsers.comprovante import extrair as extrair_comprovante
from app.parsers.llm import ExtratorLLM
from app.parsers.numeros import fala_para_digitos
from app.parsers.texto import (
    CATEGORIAS,
    Rascunho,
    candidatos_valor,
    detectar_categoria,
    extrair_valor,
    interpretar,
)
from app.services import (
    atualizacao,
    carteiras,
    comprovantes,
    configuracoes,
    fixos,
    investimentos,
    lancamentos,
)
from app.services import contas as contas_svc
from app.services.carteiras import VA
from app.services.dinheiro import reais_para_centavos
from app.services.lancamentos import carteira_padrao
from app.services.periodo import mes_de
from app.services.resumo import resumo_mes

log = logging.getLogger(__name__)

MAX_PENDENTES = 20
MAX_CANDIDATOS = 4
MAX_AUDIO_SEGUNDOS = 120
MAX_COMPROVANTE_BYTES = 20 * 1024 * 1024  # limite de download da API de bots


# --- acesso ao contexto -------------------------------------------------------------


def _conta(context: ContextTypes.DEFAULT_TYPE) -> contas_svc.Conta | None:
    """Conta do testador que está falando; None é o dono (banco principal)."""
    return context.chat_data.get("_conta") if context.chat_data is not None else None


def _conn(context: ContextTypes.DEFAULT_TYPE) -> sqlite3.Connection:
    conta = _conta(context)
    if conta is not None:
        return context.chat_data["_conn"]
    return context.bot_data["conn"]


def _raiz_comprovantes(context: ContextTypes.DEFAULT_TYPE) -> Path | None:
    conta = _conta(context)
    return conta.comprovantes_dir if conta is not None else context.bot_data.get("comprovantes_dir")


def _hoje(context: ContextTypes.DEFAULT_TYPE) -> date:
    hoje: Callable[[], date] = context.bot_data["hoje"]
    return hoje()


def _pendentes(context: ContextTypes.DEFAULT_TYPE) -> dict[str, Rascunho]:
    return context.chat_data.setdefault("pendentes", {})


async def _responder(update: Update, texto: str, teclado=None) -> None:
    await update.effective_message.reply_text(
        texto, parse_mode=ParseMode.HTML, reply_markup=teclado
    )


# --- porteiro -----------------------------------------------------------------------


BOAS_VINDAS = (
    "👋 Bem-vindo(a) ao <b>Pé no Chão</b>, <b>{nome}</b>! Você está numa versão de teste: "
    "seus dados ficam só na sua conta e você pode apagá-los quando quiser (/apagar_conta).\n\n"
    "<b>Para começar</b>\n"
    "1. /salario <i>valor</i> · informe seu salário líquido\n"
    "2. /saldo_real <i>carteira valor</i> · informe quanto tem hoje "
    "(ex.: <i>/saldo_real caixinha 500</i>)\n"
    "3. Mande um gasto, como <i>gastei 45,90 no mercado</i>\n\n"
    "Quer o painel no navegador? Mande /painel.\n"
    "Qualquer dúvida ou ideia: /feedback <i>texto</i>. Isso me ajuda muito. 🙏\n\n"
) + textos.AJUDA


def porteiro(donos: int | Iterable[int], contas: contas_svc.Gerenciador | None = None):
    """Roda antes de tudo (grupo -1). Dono: banco principal. Testador cadastrado: o banco dele.
    Qualquer outro chat: silêncio, salvo quem chega com um convite válido (`/start CODIGO`)."""
    permitidos = {donos} if isinstance(donos, int) else set(donos)

    async def _porteiro(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        chat = update.effective_chat
        if chat is None:
            raise ApplicationHandlerStop
        if chat.id in permitidos:
            if contas is not None:  # o dono usa o banco principal, nunca o de um testador
                context.chat_data.pop("_conta", None)
                context.chat_data.pop("_conn", None)
            return
        if contas is not None:
            conta = contas.por_chat(chat.id)
            if conta is not None:
                context.chat_data["_conta"] = conta
                context.chat_data["_conn"] = contas.conexao(conta)
                return
            await _tentar_convite(update, context, contas)
        # registra só o chat_id (nunca o conteúdo): mostra tentativas de estranhos e
        # permite descobrir o chat_id de uma conta nova do dono
        log.info("mensagem ignorada de chat_id %s (sem acesso)", chat.id)
        raise ApplicationHandlerStop

    return _porteiro


async def _tentar_convite(
    update: Update, context: ContextTypes.DEFAULT_TYPE, contas: contas_svc.Gerenciador
) -> None:
    msg = update.effective_message
    achou = re.match(r"^/start(?:@\w+)?\s+(\S+)\s*$", (getattr(msg, "text", None) or ""))
    if not achou:
        return
    usuario = getattr(update, "effective_user", None)
    try:
        conta = contas_svc.resgatar_convite(
            contas.master, contas.settings, achou.group(1), update.effective_chat.id,
            getattr(usuario, "first_name", None), context.bot_data["hoje"](),
        )
    except contas_svc.ConviteInvalido:
        await msg.reply_text("Esse convite não é válido (já foi usado ou expirou).")
        return
    await msg.reply_text(BOAS_VINDAS.format(nome=escape(conta.nome)), parse_mode=ParseMode.HTML)
    dono = context.bot_data.get("owner")
    if dono:
        await context.bot.send_message(dono, f"🆕 {conta.nome} entrou no beta.")
    log.info("conta criada: usuário %s", conta.usuario_id)


# --- teclados -----------------------------------------------------------------------


def teclado_confirmacao(pid: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("Salvar", callback_data=f"lc:{pid}:s"),
                InlineKeyboardButton("Mudar categoria", callback_data=f"lc:{pid}:m"),
            ],
            [InlineKeyboardButton("Cancelar", callback_data=f"lc:{pid}:c")],
        ]
    )


def teclado_comprovante(pid: str, r: Rascunho) -> InlineKeyboardMarkup:
    """Como o normal, mais 'Corrigir valor' e atalhos para os outros totais lidos no cupom."""
    if not r.valor_centavos:  # total não lido: só dá para informar o valor ou cancelar
        return InlineKeyboardMarkup(
            [
                [
                    InlineKeyboardButton("Informar valor", callback_data=f"lc:{pid}:r"),
                    InlineKeyboardButton("Cancelar", callback_data=f"lc:{pid}:c"),
                ]
            ]
        )
    linhas = [
        [
            InlineKeyboardButton("Salvar", callback_data=f"lc:{pid}:s"),
            InlineKeyboardButton("Mudar categoria", callback_data=f"lc:{pid}:m"),
        ],
        [
            InlineKeyboardButton("Corrigir valor", callback_data=f"lc:{pid}:r"),
            InlineKeyboardButton("Cancelar", callback_data=f"lc:{pid}:c"),
        ],
    ]
    e = r.extracao
    alternativas = [v for v in e.candidatos_total if v != r.valor_centavos][:2]
    if alternativas and not e.confianca_alta:
        linhas.insert(
            0,
            [
                InlineKeyboardButton(f"Usar {textos.brl_exato(v)}", callback_data=f"lc:{pid}:u:{v}")
                for v in alternativas
            ],
        )
    return InlineKeyboardMarkup(linhas)


def teclado_para(pid: str, r: Rascunho) -> InlineKeyboardMarkup:
    return teclado_comprovante(pid, r) if r.extracao is not None else teclado_confirmacao(pid)


def teclado_categorias(pid: str) -> InlineKeyboardMarkup:
    botoes = [
        InlineKeyboardButton(nome, callback_data=f"lc:{pid}:k:{chave}")
        for chave, nome in CATEGORIAS.items()
    ]
    linhas = [botoes[i : i + 2] for i in range(0, len(botoes), 2)]
    linhas.append([InlineKeyboardButton("« Voltar", callback_data=f"lc:{pid}:v")])
    return InlineKeyboardMarkup(linhas)


# --- comandos -----------------------------------------------------------------------


async def ajuda(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await _responder(update, textos.AJUDA)


async def hoje_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    conn, hoje = _conn(context), _hoje(context)
    gastos = [g for g in lancamentos.do_periodo(conn, hoje, hoje) if g["tipo"] == "gasto"]
    await _responder(update, textos.hoje_txt(gastos, resumo_mes(conn, mes_de(hoje), hoje), hoje))


async def saldo_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    conn, hoje = _conn(context), _hoje(context)
    saldos = carteiras.saldos(conn, hoje)
    for p in investimentos.posicoes(conn, hoje):  # investimentos: valor atual, não só o aplicado
        saldos[p.carteira] = p.valor_bruto_centavos
    await _responder(update, textos.saldo_txt(saldos))


async def mes_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    hoje = _hoje(context)
    await _responder(update, textos.mes_txt(resumo_mes(_conn(context), mes_de(hoje), hoje)))


async def fixos_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    conn, hoje = _conn(context), _hoje(context)
    fixos.atualizar_atrasados(conn, hoje)
    mes = mes_de(hoje)
    await _responder(update, textos.fixos_txt(fixos.do_mes(conn, mes), mes))


def _teclado_fixos_a_pagar(itens: list[fixos.FixoDoMes]) -> InlineKeyboardMarkup | None:
    botoes = [
        [
            InlineKeyboardButton(
                f"{f.nome} · {textos.brl(f.custo_meu_centavos)}", callback_data=f"pg:{f.fixo_id}"
            )
        ]
        for f in itens
        if f.status in ("pendente", "atrasado")
    ]
    return InlineKeyboardMarkup(botoes) if botoes else None


def _efetivar_pagamento(conn, fixo_id: int, hoje: date) -> tuple[str, InlineKeyboardMarkup | None]:
    try:
        fixos.pagar(conn, fixo_id, hoje)
    except fixos.FixoJaPago as e:
        return f"{escape(str(e))} já está pago neste mês.", None
    fixo = fixos.obter(conn, fixo_id)
    texto = (
        f"✅ {escape(fixo['nome'])} pago: {textos.brl(fixos.custo_meu(fixo))}\n"
        "Use /desfazer se foi engano."
    )
    mes = mes_de(hoje)
    item = next(f for f in fixos.do_mes(conn, mes) if f.fixo_id == fixo_id)
    if item.aguarda_reembolso:
        return f"{texto}\n\n{avisos.texto_reembolso(item)}", avisos.teclado_reembolso(fixo_id, mes)
    return texto, None


async def pagar_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    conn, hoje = _conn(context), _hoje(context)
    termo = " ".join(context.args or []).strip()
    if not termo:
        teclado = _teclado_fixos_a_pagar(fixos.do_mes(conn, mes_de(hoje)))
        if teclado is None:
            await _responder(update, "Todos os fixos do mês já estão pagos. 🎉")
        else:
            await _responder(update, "Qual fixo você pagou?", teclado)
        return
    try:
        fixo = fixos.buscar_por_nome(conn, termo)
    except fixos.FixoInexistente:
        await _responder(
            update, f"Não achei um fixo único com “{escape(termo)}”. Veja a lista em /fixos."
        )
        return
    await _responder(update, *_efetivar_pagamento(conn, fixo["id"], hoje))


async def pagou_outro_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    conn, hoje = _conn(context), _hoje(context)
    args = context.args or []
    if len(args) < 2:
        await _responder(
            update, "Use: /pagou_outro <i>fixo</i> <i>quem</i>\nEx.: /pagou_outro lente pai"
        )
        return
    termo, quem = " ".join(args[:-1]), args[-1]
    try:
        fixo = fixos.buscar_por_nome(conn, termo)
        fixos.pagou_outro(conn, fixo["id"], hoje, quem)
    except fixos.FixoInexistente:
        await _responder(update, f"Não achei um fixo único com “{escape(termo)}”.")
        return
    except fixos.FixoJaPago:
        await _responder(update, f"{escape(fixo['nome'])} já está pago neste mês.")
        return
    except ValueError:
        await _responder(update, "Informe quem pagou (ex.: pai).")
        return
    await _responder(
        update,
        f"🤝 {escape(fixo['nome'])} marcado como pago por {escape(quem.lower())}. "
        "Não sai da sua folga.",
    )


async def aporte_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    conn, hoje = _conn(context), _hoje(context)
    valor = extrair_valor(" ".join(context.args or []))
    if valor is None:
        await _responder(update, "Use: /aporte <i>valor</i>\nEx.: /aporte 500")
        return
    lancamentos.lancar(
        conn,
        data=hoje,
        valor_centavos=valor,
        tipo="aporte",
        origem="texto",
        descricao="aporte na caixinha",
    )
    r = resumo_mes(conn, mes_de(hoje), hoje)
    linhas = [f"✅ Aporte de {textos.brl(valor)} na caixinha."]
    if r.meta:
        linhas.append(
            f"Caixinha: {textos.brl(r.meta.saldo_atual_centavos)} de "
            f"{textos.brl(r.meta.valor_alvo_centavos)} (faltam {textos.brl(r.meta.falta_centavos)})"
        )
    linhas.append(
        f"Aportado no mês: {textos.brl(r.aporte_realizado_centavos)} de "
        f"{textos.brl(r.aporte_planejado_centavos)} planejados"
    )
    await _responder(update, "\n".join(linhas))


async def desfazer_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    ult = lancamentos.ultimo(_conn(context))
    if ult is None:
        await _responder(update, "Não há lançamentos para desfazer.")
        return
    teclado = InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("Desfazer", callback_data=f"dz:{ult['id']}:s"),
                InlineKeyboardButton("Manter", callback_data=f"dz:{ult['id']}:n"),
            ]
        ]
    )
    await _responder(
        update, f"Desfazer o último lançamento?\n{textos.linha_lancamento(ult)}", teclado
    )


# --- texto livre e áudio ------------------------------------------------------------


def _guardar(store: dict, item) -> str:
    while len(store) >= MAX_PENDENTES:
        store.pop(next(iter(store)))
    pid = secrets.token_hex(4)
    store[pid] = item
    return pid


def _ambiguos(context: ContextTypes.DEFAULT_TYPE) -> dict[str, tuple[str, str, str | None]]:
    return context.chat_data.setdefault("ambiguos", {})


async def _processar(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
    texto: str,
    origem: str,
    ouvido: str | None = None,
) -> None:
    """Interpreta o texto e pede confirmação. `ouvido` é a transcrição original do áudio."""
    hoje = _hoje(context)
    rascunho = interpretar(texto, hoje, origem=origem)
    if rascunho is None:
        candidatos = candidatos_valor(texto)
        if 2 <= len(candidatos) <= MAX_CANDIDATOS:
            pid = _guardar(_ambiguos(context), (texto, origem, ouvido))
            botoes = [
                InlineKeyboardButton(textos.brl_exato(v), callback_data=f"vl:{pid}:{v}")
                for v in candidatos
            ]
            teclado = InlineKeyboardMarkup(
                [botoes, [InlineKeyboardButton("Nenhum", callback_data=f"vl:{pid}:0")]]
            )
            await _responder(update, textos.pergunta_valor(ouvido), teclado)
            return
        extrator: ExtratorLLM = context.bot_data["llm"]
        rascunho = await extrator.extrair(texto, hoje)
    if rascunho is None:
        await _responder(update, textos.nao_entendi(ouvido))
        return

    pid = _guardar(_pendentes(context), rascunho)
    carteira = carteira_padrao(rascunho.tipo, rascunho.categoria)
    await _responder(
        update, textos.confirmacao(rascunho, carteira, hoje, ouvido), teclado_confirmacao(pid)
    )


async def texto_livre(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    texto = update.effective_message.text or ""
    # Resposta ao "qual é o valor?" de um comprovante?
    pid = context.chat_data.get("aguardando_valor")
    r = _pendentes(context).get(pid) if pid else None
    if r is not None:
        valor = extrair_valor(texto)
        if valor is None:
            await _responder(update, "Não entendi. Mande só o valor do comprovante (ex.: 14,48).")
            return
        context.chat_data.pop("aguardando_valor", None)
        r = _pendentes(context)[pid] = r.com_valor(valor)
        hoje = _hoje(context)
        carteira = carteira_padrao(r.tipo, r.categoria)
        await _responder(update, textos.confirmacao(r, carteira, hoje), teclado_para(pid, r))
        return
    await _processar(update, context, texto, "texto")


async def comprovante(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Foto do cupom, imagem enviada como arquivo ou PDF da nota."""
    msg = update.effective_message
    raiz: Path = _raiz_comprovantes(context)
    if msg.photo:
        midia, extensao = msg.photo[-1], ".jpg"  # a maior resolução disponível
    else:
        midia = msg.document
        extensao = Path(midia.file_name or "").suffix.lower()
        if extensao not in {".pdf", *EXTENSOES_IMAGEM}:
            await _responder(update, "Mande a foto do cupom, uma imagem ou o PDF da nota.")
            return
        if midia.file_size and midia.file_size > MAX_COMPROVANTE_BYTES:
            await _responder(update, "Arquivo grande demais (máx. 20 MB).")
            return

    with contextlib.suppress(Exception):
        await msg.reply_chat_action(ChatAction.TYPING)
    caminho = comprovantes.pasta_pendentes(raiz) / f"{secrets.token_hex(8)}{extensao}"
    arquivo = await midia.get_file()
    await arquivo.download_to_drive(caminho)
    hoje = _hoje(context)
    try:
        e = await asyncio.to_thread(extrair_comprovante, caminho, hoje)
    except Exception as erro_leitura:  # arquivo corrompido, PDF protegido etc.
        log.warning("falha ao ler comprovante: %s", type(erro_leitura).__name__)
        comprovantes.descartar(caminho)
        await _responder(update, "Não consegui abrir esse arquivo. Tente outra foto ou o PDF.")
        return

    if not e.texto_lido and not e.chave_acesso:
        comprovantes.descartar(caminho)
        await _responder(update, textos.COMPROVANTE_ILEGIVEL)
        return

    data, valor = e.data or hoje, e.total_centavos or 0
    conn = _conn(context)
    if e.chave_acesso or valor:  # duplicata já na chegada (ex.: mesma nota por foto e PDF)
        existente = lancamentos.buscar_por_hash(
            conn, comprovantes.calcular_hash(e.chave_acesso, e.estabelecimento, data, valor)
        )
        if existente is not None:
            comprovantes.descartar(caminho)
            await _responder(update, textos.ja_registrado(lancamentos.obter(conn, existente["id"])))
            return

    categoria = detectar_categoria(" ".join([e.estabelecimento or "", *(d for d, _ in e.itens)]))
    r = Rascunho(
        tipo="gasto",
        valor_centavos=valor,
        categoria=categoria or "outros",
        categoria_detectada=categoria is not None,
        descricao=e.estabelecimento or "comprovante",
        data=data,
        texto_original="",
        origem="pdf" if e.origem == "pdf" else "foto",
        arquivo=str(caminho),
        extracao=e,
    )
    pid = _guardar(_pendentes(context), r)
    if not valor:
        context.chat_data["aguardando_valor"] = pid
    carteira = carteira_padrao(r.tipo, r.categoria)
    await _responder(update, textos.confirmacao(r, carteira, hoje), teclado_para(pid, r))


async def audio(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    msg = update.effective_message
    midia = msg.voice or msg.audio
    transcritor: Transcritor | None = context.bot_data.get("transcritor")
    if transcritor is None:
        await _responder(update, "A transcrição de áudio está desativada neste servidor.")
        return
    if midia.duration and midia.duration > MAX_AUDIO_SEGUNDOS:
        await _responder(update, f"Áudio muito longo (máx. {MAX_AUDIO_SEGUNDOS} s).")
        return

    with contextlib.suppress(Exception):
        await msg.reply_chat_action(ChatAction.TYPING)
    # O áudio fica só numa pasta temporária, apagada logo após a transcrição.
    with tempfile.TemporaryDirectory() as pasta:
        caminho = Path(pasta) / "audio.ogg"
        arquivo = await midia.get_file()
        await arquivo.download_to_drive(caminho)
        ouvido = await asyncio.to_thread(transcritor.transcrever, caminho)

    if not ouvido.strip():
        await _responder(update, "Não consegui entender o áudio. Tente de novo ou mande por texto.")
        return
    await _processar(update, context, fala_para_digitos(ouvido), "audio", ouvido=ouvido)


async def botao_valor(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    _, pid, valor = query.data.split(":")
    item = _ambiguos(context).pop(pid, None)
    if item is None:
        await query.edit_message_text("Essa pergunta expirou. Mande o lançamento de novo.")
        return
    if valor == "0":
        await query.edit_message_text("Ok, nada foi salvo. Mande de novo com um valor só.")
        return
    texto, origem, ouvido = item
    hoje = _hoje(context)
    rascunho = interpretar(texto, hoje, valor=int(valor), origem=origem)
    novo = _guardar(_pendentes(context), rascunho)
    carteira = carteira_padrao(rascunho.tipo, rascunho.categoria)
    await query.edit_message_text(
        textos.confirmacao(rascunho, carteira, hoje, ouvido),
        parse_mode=ParseMode.HTML,
        reply_markup=teclado_confirmacao(novo),
    )


# --- botões -------------------------------------------------------------------------


def _salvar(conn, r: Rascunho, hoje: date, raiz_comprovantes: Path | None = None) -> str:
    carteira = carteira_padrao(r.tipo, r.categoria)
    caminho_rel = hash_ = None
    if r.arquivo:
        e = r.extracao
        hash_ = comprovantes.calcular_hash(
            e.chave_acesso, e.estabelecimento, r.data, r.valor_centavos
        )
        existente = lancamentos.buscar_por_hash(conn, hash_)
        if existente is not None:
            comprovantes.descartar(r.arquivo)
            return textos.ja_registrado(lancamentos.obter(conn, existente["id"]))
        caminho_rel = comprovantes.arquivar(Path(r.arquivo), raiz_comprovantes, hash_, r.data)
    try:
        lancamentos.lancar(
            conn,
            data=r.data,
            valor_centavos=r.valor_centavos,
            tipo=r.tipo,
            origem=r.origem,
            carteira=carteira,
            categoria=r.categoria,
            descricao=r.descricao,
            comprovante_path=caminho_rel,
            hash_comprovante=hash_,
        )
    except lancamentos.LancamentoDuplicado as dup:
        comprovantes.descartar(raiz_comprovantes / caminho_rel if caminho_rel else None)
        return textos.ja_registrado(lancamentos.obter(conn, dup.existente["id"]))
    saldo = carteiras.saldo(conn, carteira, max(hoje, r.data))
    alerta = None
    if carteira == VA:
        limite = configuracoes.obter_centavos(conn, "va_alerta_saldo")
        if limite is not None and saldo < limite:
            alerta = limite
    return textos.salvo(r, carteira, saldo, alerta)


async def botao_lancamento(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    _, pid, acao, *resto = query.data.split(":")
    pendentes = _pendentes(context)
    r = pendentes.get(pid)
    if r is None:
        await query.edit_message_text("Essa confirmação expirou. Mande o lançamento de novo.")
        return

    hoje = _hoje(context)
    if acao == "s" and not r.valor_centavos:
        acao = "r"  # comprovante sem valor: pede o valor em vez de salvar
    if acao == "s":
        pendentes.pop(pid)
        texto = _salvar(_conn(context), r, hoje, _raiz_comprovantes(context))
        await query.edit_message_text(texto, parse_mode=ParseMode.HTML)
    elif acao == "c":
        pendentes.pop(pid)
        comprovantes.descartar(r.arquivo)
        if context.chat_data.get("aguardando_valor") == pid:
            context.chat_data.pop("aguardando_valor")
        await query.edit_message_text("Cancelado. Nada foi salvo.")
    elif acao == "m":
        await query.edit_message_text("Escolha a categoria:", reply_markup=teclado_categorias(pid))
    elif acao == "r":
        context.chat_data["aguardando_valor"] = pid
        await query.edit_message_text(
            textos.confirmacao(r, carteira_padrao(r.tipo, r.categoria), hoje)
            + "\n\n✏️ Mande o valor correto (ex.: 14,48).",
            parse_mode=ParseMode.HTML,
        )
    elif acao in ("k", "v", "u"):
        if acao == "k" and resto and resto[0] in CATEGORIAS:
            r = pendentes[pid] = r.com_categoria(resto[0])
        if acao == "u" and resto and resto[0].isdigit():
            r = pendentes[pid] = r.com_valor(int(resto[0]))
        carteira = carteira_padrao(r.tipo, r.categoria)
        await query.edit_message_text(
            textos.confirmacao(r, carteira, hoje),
            parse_mode=ParseMode.HTML,
            reply_markup=teclado_para(pid, r),
        )


async def botao_desfazer(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    _, lid, acao = query.data.split(":")
    if acao != "s":
        await query.edit_message_text("Ok, mantido.")
        return
    conn = _conn(context)
    row = lancamentos.obter(conn, int(lid))
    if row is None:
        await query.edit_message_text("Esse lançamento já não existe.")
        return
    lancamentos.excluir(conn, row["id"])
    await query.edit_message_text(
        f"↩️ Desfeito: {textos.linha_lancamento(row)}", parse_mode=ParseMode.HTML
    )


async def botao_pagar(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    fixo_id = int(query.data.split(":")[1])
    texto, teclado = _efetivar_pagamento(_conn(context), fixo_id, _hoje(context))
    await query.edit_message_text(texto, parse_mode=ParseMode.HTML, reply_markup=teclado)


async def botao_reembolso(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    _, fixo_id, mes = query.data.split(":")
    fixos.marcar_reembolso_enviado(_conn(context), int(fixo_id), mes)
    await query.edit_message_text("📧 Anotado: comprovante enviado. Não lembro mais este mês.")


# --- investimentos (Fase 8) ------------------------------------------------------------


def _atualizar_com_conexao_propria(
    db_paths: list[Path], hoje: date, so_cripto: bool = False
) -> dict:
    """Roda numa thread: o SQLite não deixa compartilhar a conexão do bot entre threads.
    Índices e cotações são públicos, mas cada banco guarda a própria cópia; o resultado
    devolvido é o do primeiro (o do dono)."""
    from app.db import conectar

    resultado: dict = {}
    for i, db_path in enumerate(db_paths):
        conn = conectar(db_path)
        try:
            r = (
                {"cripto": atualizacao.atualizar_cripto(conn, hoje)}
                if so_cripto
                else atualizacao.atualizar(conn, hoje)
            )
        except Exception as e:  # um banco com problema não pode impedir os outros
            if i == 0:
                raise
            log.warning("falha ao atualizar cotações de uma conta: %s", type(e).__name__)
            continue
        finally:
            conn.close()
        if i == 0:
            resultado = r
    return resultado


async def atualizar_cotacoes(context: ContextTypes.DEFAULT_TYPE, so_cripto: bool = False) -> dict:
    """Job (e uso sob demanda): busca índices/cotações sem travar o bot."""
    db_path = context.bot_data.get("db_path")
    if db_path is None:
        return {}
    contas = context.bot_data.get("contas")
    bancos = contas.bancos_para_cotacao() if contas is not None else [db_path]
    try:
        return await asyncio.to_thread(
            _atualizar_com_conexao_propria, bancos, _hoje(context), so_cripto
        )
    except Exception as e:
        log.warning("falha na atualização de cotações: %s", type(e).__name__)
        return {}


async def job_cotacoes(context: ContextTypes.DEFAULT_TYPE) -> None:
    await atualizar_cotacoes(context)


async def job_cripto(context: ContextTypes.DEFAULT_TYPE) -> None:
    await atualizar_cotacoes(context, so_cripto=True)


async def investimentos_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    conn, hoje = _conn(context), _hoje(context)
    texto = textos.investimentos_txt(
        investimentos.posicoes(conn, hoje), investimentos.taxa_cdi_anual(conn)
    )
    await _responder(update, texto)


async def _movimentar(update: Update, context: ContextTypes.DEFAULT_TYPE, tipo: str) -> None:
    conn, hoje = _conn(context), _hoje(context)
    comando = "investi" if tipo == "aporte" else "resgatei"
    try:
        termo, valor, quantidade = investimentos.separar_argumentos(context.args or [])
    except ValueError:
        await _responder(
            update,
            f"Use: /{comando} <i>ativo valor [quantidade]</i>\n"
            f"Ex.: /{comando} caixinha 500 · /{comando} tesouro selic 2029 1000 · "
            f"/{comando} btc 200 0,00059",
        )
        return
    try:
        pedido = investimentos.interpretar_ativo(conn, termo)
    except investimentos.AtivoInexistente as e:
        texto = f"Não reconheci o ativo “{escape(termo)}”: {escape(str(e))}."
        if termo.lower().startswith("tesouro"):
            texto += "\nVou atualizar a lista de títulos do Tesouro; tente de novo em 1 minuto."
            context.application.create_task(atualizar_cotacoes(context))
        await _responder(update, texto)
        return
    if tipo == "resgate" and pedido.existente is None:
        await _responder(update, f"Você não tem {escape(pedido.nome)} para resgatar.")
        return

    ativo = investimentos.obter_ou_criar(conn, pedido)
    novo = pedido.existente is None
    investimentos.registrar(
        conn, ativo, tipo=tipo, data=hoje, valor_centavos=valor, quantidade=quantidade
    )
    if novo and ativo["tipo"] == "cripto":  # primeira compra: já busca a cotação
        await atualizar_cotacoes(context, so_cripto=True)
        investimentos.preencher_quantidades(conn)
    p = investimentos.posicao(conn, ativo, hoje)
    verbo = "Aplicado" if tipo == "aporte" else "Resgatado"
    linhas = [
        f"✅ {verbo} {textos.brl_exato(valor)} {'em' if tipo == 'aporte' else 'de'} "
        f"{escape(ativo['nome'])}" + (" (novo ativo)" if novo else ""),
        f"Posição: {textos.brl_exato(p.valor_bruto_centavos)}"
        + (f" · {textos.quantidade_txt(p.quantidade)} un." if p.quantidade else ""),
        "Use /desfazer se foi engano.",
    ]
    linhas += [f"⚠️ {a}" for a in p.avisos]
    await _responder(update, "\n".join(linhas))


async def investi_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await _movimentar(update, context, "aporte")


async def resgatei_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await _movimentar(update, context, "resgate")


async def saldo_real_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Corrige o valor da caixinha/CDB pelo extrato: vira o novo ponto de partida."""
    conn, hoje = _conn(context), _hoje(context)
    args = context.args or []
    valor = extrair_valor(args[-1]) if args else None
    termo = " ".join(args[:-1]) or "caixinha"
    try:
        pedido = investimentos.interpretar_ativo(conn, termo)
    except investimentos.AtivoInexistente:
        pedido = None
    if valor is None or pedido is None or pedido.existente is None:
        await _responder(
            update, "Use: /saldo_real <i>ativo valor</i>\nEx.: /saldo_real caixinha 3.012,45"
        )
        return
    if pedido.tipo != "cdi":
        await _responder(
            update,
            "Tesouro e cripto são calculados por quantidade × cotação; "
            "ajuste com /investi ou /resgatei informando a quantidade.",
        )
        return
    antes = investimentos.posicao(conn, pedido.existente, hoje)
    carteiras.informar_saldo(conn, pedido.existente["carteira"], hoje, valor)
    diferenca = valor - antes.valor_bruto_centavos
    await _responder(
        update,
        f"✅ Saldo de {escape(pedido.nome)} ajustado para {textos.brl_exato(valor)} "
        f"(o cálculo estimava {textos.brl_exato(antes.valor_bruto_centavos)}, "
        f"diferença {textos.brl_exato(diferenca)}). "
        "Daqui em diante o rendimento parte desse valor.",
    )


async def erro(update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
    # Só o tipo do erro: a mensagem poderia conter valores.
    log.error("erro ao processar update: %s", type(context.error).__name__, exc_info=context.error)
    if isinstance(update, Update) and update.effective_message:
        await update.effective_message.reply_text(
            "Algo deu errado. Confira com /hoje antes de repetir."
        )


# --- contas do beta -----------------------------------------------------------------------


def _eh_dono(context: ContextTypes.DEFAULT_TYPE) -> bool:
    return _conta(context) is None


def _gerenciador(context: ContextTypes.DEFAULT_TYPE) -> contas_svc.Gerenciador | None:
    return context.bot_data.get("contas")


async def salario_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    conn = _conn(context)
    try:
        valor = reais_para_centavos(" ".join(context.args or []))
        if valor <= 0:
            raise ValueError
    except (ValueError, TypeError, ArithmeticError):
        await _responder(update, "Use: /salario <i>valor</i>. Ex.: /salario 2400")
        return
    configuracoes.definir(conn, "salario_liquido", f"{valor // 100}.{valor % 100:02d}")
    await _responder(update, f"✅ Salário líquido: {textos.brl(valor)}")


async def painel_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    conta = _conta(context)
    if conta is None:
        await _responder(update, "Você já tem o painel: use o seu usuário e senha de sempre.")
        return
    await _responder(
        update,
        "🖥️ <b>Painel no navegador</b>\n"
        f"Seu usuário é <code>{escape(conta.nome)}</code>.\n"
        "Na tela de login, toque em <b>Esqueceu a senha?</b>, digite esse usuário e eu envio "
        "aqui o código para você escolher a sua senha.",
    )


async def feedback_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    texto = " ".join(context.args or []).strip()
    if not texto:
        await _responder(
            update,
            "Conte o que achou, o que travou ou o que faltou: /feedback <i>seu texto</i>",
        )
        return
    gerenciador, conta = _gerenciador(context), _conta(context)
    if gerenciador is None:
        await _responder(update, "Anotado! Obrigado. 🙏")
        return
    nome = conta.nome if conta else "dono"
    contas_svc.registrar_feedback(
        gerenciador.master, conta.usuario_id if conta else None, nome, texto
    )
    dono = context.bot_data.get("owner")
    if dono and conta is not None:
        await context.bot.send_message(dono, f"💬 Feedback de {nome}:\n{texto[:1500]}")
    await _responder(update, "Anotado! Obrigado, isso ajuda muito. 🙏")


async def apagar_conta_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    conta, gerenciador = _conta(context), _gerenciador(context)
    if conta is None or gerenciador is None:
        await _responder(update, "Este comando é só para contas de teste.")
        return
    if [a.lower() for a in (context.args or [])] != ["confirmar"]:
        await _responder(
            update,
            "⚠️ Isso apaga <b>todos</b> os seus lançamentos, fixos, comprovantes e o login do "
            "painel, sem volta.\nPara confirmar: /apagar_conta confirmar",
        )
        return
    gerenciador.esquecer(conta)
    context.chat_data.pop("_conta", None)
    context.chat_data.pop("_conn", None)
    contas_svc.apagar_conta(gerenciador.master, gerenciador.settings, conta.usuario_id)
    await _responder(update, "Pronto, sua conta e seus dados foram apagados. Obrigado por testar!")


async def convidar_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    gerenciador = _gerenciador(context)
    if not _eh_dono(context) or gerenciador is None:
        return
    codigo = contas_svc.criar_convite(gerenciador.master, " ".join(context.args or []))
    usuario_bot = (await context.bot.get_me()).username
    await _responder(
        update,
        "🎟️ Convite criado (uso único, vale 7 dias). Mande este link para a pessoa:\n"
        f"https://t.me/{usuario_bot}?start={codigo}",
    )


async def testadores_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    gerenciador = _gerenciador(context)
    if not _eh_dono(context) or gerenciador is None:
        return
    linhas = [
        f"• {escape(r['nome'])}{'' if r['ativo'] else ' (revogado)'} · desde {r['criado_em'][:10]}"
        for r in contas_svc.listar_testadores(gerenciador.master)
    ]
    await _responder(
        update,
        "<b>Testadores</b>\n" + ("\n".join(linhas) or "Ninguém ainda. Use /convidar.")
        + "\n\nRevogar: /revogar <i>nome</i> · devolver: /liberar <i>nome</i>",
    )


async def _alterar_acesso(update: Update, context: ContextTypes.DEFAULT_TYPE, ativo: bool) -> None:
    gerenciador = _gerenciador(context)
    if not _eh_dono(context) or gerenciador is None:
        return
    nome = " ".join(context.args or []).strip()
    if not nome or not contas_svc.definir_ativo(gerenciador.master, nome, ativo):
        await _responder(update, "Não achei esse testador. Veja a lista em /testadores.")
        return
    await _responder(
        update,
        f"{'✅ Acesso devolvido' if ativo else '🚫 Acesso revogado'}: {escape(nome)}"
        + ("" if ativo else " (os dados dele continuam guardados)."),
    )


async def revogar_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await _alterar_acesso(update, context, False)


async def liberar_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await _alterar_acesso(update, context, True)
