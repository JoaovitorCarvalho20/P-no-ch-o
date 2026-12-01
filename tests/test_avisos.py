"""Fase 4: avisos diários, virada do mês e salário no fim do mês."""

import asyncio
from datetime import date

from app.bot import avisos
from app.bot import handlers as h
from app.services import fixos, lancamentos
from app.services.resumo import periodo_da_renda, resumo_mes
from tests.test_bot_fluxo import DONO, botoes, clicar, comando


def nomes_nos_botoes(aviso):
    return {t.split(" · ")[0].removeprefix("Paguei ") for t in botoes(aviso.teclado)}


def test_dia_1_avisa_vencimentos(conn_seed):
    lista = avisos.avisos_do_dia(conn_seed, date(2026, 12, 1))
    assert len(lista) == 1
    assert "Vencem hoje" in lista[0].texto
    assert "Total: R$ 920" in lista[0].texto
    assert len(nomes_nos_botoes(lista[0])) == 5


def test_dia_2_avisa_atrasados_uma_vez(conn_seed):
    fixos.pagar(conn_seed, fixos.buscar_por_nome(conn_seed, "claude")["id"], date(2026, 12, 1))
    lista = avisos.avisos_do_dia(conn_seed, date(2026, 12, 2))
    assert len(lista) == 1 and "Fixos em atraso" in lista[0].texto
    assert "Claude" not in nomes_nos_botoes(lista[0])
    assert avisos.avisos_do_dia(conn_seed, date(2026, 12, 3)) == []


def test_aceite_fase4_virada_do_mes(conn_seed):
    for f in fixos.do_mes(conn_seed, "2026-12"):
        fixos.pagar(conn_seed, f.fixo_id, date(2026, 12, 1))
    fixos.marcar_reembolso_enviado(
        conn_seed, fixos.buscar_por_nome(conn_seed, "alura")["id"], "2026-12"
    )
    assert avisos.avisos_do_dia(conn_seed, date(2026, 12, 15)) == []

    lista = avisos.avisos_do_dia(conn_seed, date(2027, 1, 1))
    assert len(lista) == 1 and "Vencem hoje" in lista[0].texto
    assert {f.status for f in fixos.do_mes(conn_seed, "2027-01")} == {"pendente"}


def test_aceite_fase4_pai_nao_reduz_folga(conn_seed):
    contas = fixos.buscar_por_nome(conn_seed, "contas")
    fixos.pagou_outro(conn_seed, contas["id"], date(2026, 12, 1), "pai")
    r = resumo_mes(conn_seed, "2026-12", date(2026, 12, 1))
    assert r.folga_centavos == 38000 + 25000  # sobra mais para você
    assert r.gastos_total_mes_centavos == 25000  # mas aparece no total do mês
    lista = avisos.avisos_do_dia(conn_seed, date(2026, 12, 2))
    assert "Contas de casa" not in nomes_nos_botoes(lista[0])


def test_lembrete_reembolso_ate_confirmar(conn_seed):
    alura = fixos.buscar_por_nome(conn_seed, "alura")
    fixos.pagar(conn_seed, alura["id"], date(2026, 12, 1))
    lista = avisos.avisos_do_dia(conn_seed, date(2026, 12, 3))
    lembretes = [a for a in lista if "comprovante" in a.texto]
    assert len(lembretes) == 1 and "Alura" in lembretes[0].texto
    fixos.marcar_reembolso_enviado(conn_seed, alura["id"], "2026-12")
    lista = avisos.avisos_do_dia(conn_seed, date(2026, 12, 4))
    assert not [a for a in lista if "comprovante" in a.texto]


def test_pagar_alura_pelo_bot_mostra_lembrete(ctx, conn_seed):
    texto, teclado = comando(ctx, h.pagar_cmd, "alura")
    assert "Alura pago: R$ 60" in texto and "comprovante" in texto
    texto, _ = clicar(ctx, h.botao_reembolso, botoes(teclado)["📧 Já enviei"])
    assert "Anotado" in texto
    item = next(f for f in fixos.do_mes(conn_seed, "2026-12") if f.nome == "Alura")
    assert item.reembolso_enviado


def test_desfazer_pagamento_zera_reembolso(conn_seed):
    alura = fixos.buscar_por_nome(conn_seed, "alura")
    lid = fixos.pagar(conn_seed, alura["id"], date(2026, 12, 1))
    fixos.marcar_reembolso_enviado(conn_seed, alura["id"], "2026-12")
    lancamentos.excluir(conn_seed, lid)
    item = next(f for f in fixos.do_mes(conn_seed, "2026-12") if f.nome == "Alura")
    assert (item.status, item.reembolso_enviado) == ("pendente", False)


# --- job que envia ---------------------------------------------------------------------

class BotFalso:
    def __init__(self):
        self.enviadas = []

    async def send_message(self, chat_id, text, parse_mode=None, reply_markup=None):
        self.enviadas.append((chat_id, text))


class CtxJob:
    def __init__(self, conn, hoje):
        self.bot = BotFalso()
        self.bot_data = {"conn": conn, "hoje": lambda: hoje, "owner": DONO}


def test_job_envia_uma_vez_por_dia(conn_seed):
    ctx = CtxJob(conn_seed, date(2026, 12, 1))
    asyncio.run(avisos.enviar_avisos(ctx))
    assert len(ctx.bot.enviadas) == 1 and ctx.bot.enviadas[0][0] == DONO
    asyncio.run(avisos.enviar_avisos(ctx))  # bot reiniciou no mesmo dia
    assert len(ctx.bot.enviadas) == 1


# --- salário no fim do mês ---------------------------------------------------------------

def test_periodo_da_renda(conn_seed):
    assert periodo_da_renda(conn_seed, "2026-12") == (date(2026, 11, 25), date(2026, 12, 24))
    assert periodo_da_renda(conn_seed, "2027-03") == (date(2027, 2, 25), date(2027, 3, 24))


def test_salario_do_dia_30_vale_para_o_mes_seguinte(conn_seed):
    lancamentos.lancar(conn_seed, data=date(2026, 11, 30), valor_centavos=250000,
                       tipo="renda", carteira="salario", origem="texto")
    dez = resumo_mes(conn_seed, "2026-12", date(2026, 12, 1))
    assert dez.renda_centavos == 250000 and dez.renda_e_prevista is False
    nov = resumo_mes(conn_seed, "2026-11", date(2026, 11, 30))
    assert nov.renda_e_prevista is True  # novembro não ganhou um segundo salário

    lancamentos.lancar(conn_seed, data=date(2026, 12, 31), valor_centavos=240000,
                       tipo="renda", carteira="salario", origem="texto")
    jan = resumo_mes(conn_seed, "2027-01", date(2027, 1, 1))
    assert jan.renda_centavos == 240000
    assert resumo_mes(conn_seed, "2026-12", date(2026, 12, 31)).renda_centavos == 250000
