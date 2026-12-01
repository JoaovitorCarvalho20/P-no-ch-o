"""Fase 6: leitura de comprovantes (texto do cupom, chave, QR, PDF) e regras de hash."""

import os
import time
from datetime import date

import pytest

from app.parsers.comprovante import (
    Extracao,
    achar_chave,
    chave_valida,
    extrair,
    interpretar_texto,
    ler_qr,
    ocr_disponivel,
)
from app.services import comprovantes
from tests.cupons import CHAVE, CUPOM_MG, CUPOM_SP, agrupar, imagem_cupom, imagem_qr, pdf_com_texto

HOJE = date(2026, 12, 1)


def test_chave_com_digito_verificador():
    assert chave_valida(CHAVE)
    errada = CHAVE[:43] + str((int(CHAVE[43]) + 1) % 10)
    assert not chave_valida(errada)
    assert achar_chave(f"consulte\n{agrupar(CHAVE)}\nfim") == CHAVE
    assert achar_chave(agrupar(errada)) is None  # DV errado: OCR leu algum dígito errado


def test_layout_mg():
    e = interpretar_texto(CUPOM_MG, "foto", HOJE)
    assert e.estabelecimento == "MERCEARIA FICTICIA EXEMPLO LTDA"  # da linha do CNPJ
    assert e.cnpj == "11.222.333/0001-81"
    assert e.data == date(2026, 12, 1)  # "Emis:01:12:2026"
    assert e.total_centavos == 1448
    assert e.fontes_total >= 3  # TOTAL, cartão, VALOR do TEF e soma dos itens
    assert e.itens == (("CHOC BARRA AMENDOIM", 450), ("ENERGETICO LATA", 998))
    assert e.chave_acesso == CHAVE
    assert e.confianca_alta


def test_layout_sp_prefere_valor_a_pagar_e_ignora_tributos():
    e = interpretar_texto(CUPOM_SP, "foto", HOJE)
    assert e.estabelecimento == "SUPERMERCADO EXEMPLO LTDA"
    assert e.cnpj == "99.888.777/0001-66"
    assert e.data == date(2026, 11, 28)
    assert e.total_centavos == 4000  # valor a pagar (com desconto), não o total bruto
    assert len(e.itens) == 2


def test_votacao_corrige_erro_de_ocr_no_total():
    # o OCR leu 14,46 na linha TOTAL, mas cartão e VALOR do TEF dizem 14,48
    texto = CUPOM_MG.replace("TOTAL R$ 14,48", "TOTAL R$ 14,46")
    e = interpretar_texto(texto, "foto", HOJE)
    assert e.total_centavos == 1448
    assert 1446 in e.candidatos_total


def test_empate_vira_confianca_baixa_com_alternativas():
    texto = "\n".join(
        linha for linha in CUPOM_MG.splitlines() if not linha.startswith(("Cartao", "DOC="))
    ).replace("TOTAL R$ 14,48", "TOTAL R$ 14,46")
    e = interpretar_texto(texto, "foto", HOJE)
    assert e.total_centavos == 1446  # a linha TOTAL tem prioridade no empate...
    assert e.candidatos_total == (1446, 1448)  # ...mas a soma dos itens fica como alternativa
    assert not e.confianca_alta


@pytest.mark.parametrize(
    ("trecho", "esperada"),
    [
        ("Emissao 28/11/2026 12:00", date(2026, 11, 28)),
        ("Emis:05:10:2026 08:00:00", date(2026, 10, 5)),
        ("2026-11-30T10:33:02-03:00", date(2026, 11, 30)),
        ("30/11/26 10:33 - PDV: 1", date(2026, 11, 30)),
        ("data 31/12/2026", None),  # futura: descartada
    ],
)
def test_formatos_de_data(trecho, esperada):
    assert interpretar_texto(f"LOJA\n{trecho}\nTOTAL 1,00", "foto", HOJE).data == esperada


def test_pdf_com_texto(tmp_path):
    arquivo = tmp_path / "nota.pdf"
    arquivo.write_bytes(pdf_com_texto(CUPOM_MG.splitlines()))
    e = extrair(arquivo, HOJE)
    assert (e.origem, e.texto_lido) == ("pdf", True)
    assert (e.total_centavos, e.chave_acesso, e.data) == (1448, CHAVE, date(2026, 12, 1))
    assert e.confianca_alta


def test_qr_code_da_nfce():
    assert ler_qr(imagem_qr(CHAVE)) == CHAVE


def test_foto_sem_ocr_ainda_le_a_chave(tmp_path, monkeypatch):
    monkeypatch.setattr("app.parsers.comprovante.ocr_disponivel", lambda: False)
    arquivo = tmp_path / "foto.png"
    imagem_qr(CHAVE).save(arquivo)
    e = extrair(arquivo, HOJE)
    assert (e.texto_lido, e.chave_acesso, e.total_centavos) == (False, CHAVE, None)
    assert e.cnpj == "11.222.333/0001-81"  # vem da própria chave


@pytest.mark.skipif(not ocr_disponivel(), reason="Tesseract não instalado (roda no Docker)")
def test_ocr_de_ponta_a_ponta(tmp_path):
    arquivo = tmp_path / "cupom.jpg"
    imagem_cupom(CUPOM_MG, chave=CHAVE).save(arquivo, quality=90)
    e = extrair(arquivo, HOJE)
    assert e.chave_acesso == CHAVE
    assert e.total_centavos == 1448
    assert e.data == date(2026, 12, 1)
    assert "MERCEARIA" in (e.estabelecimento or "")


# --- regras de negócio --------------------------------------------------------------------


def test_hash_foto_e_pdf_do_mesmo_cupom_coincidem():
    # com chave: o hash ignora diferenças de leitura do nome/valor entre foto e PDF
    a = comprovantes.calcular_hash(CHAVE, "MERCEARIA FICTICIA", date(2026, 12, 1), 1448)
    b = comprovantes.calcular_hash(CHAVE, "MERCEAR1A FICT1CIA", date(2026, 12, 1), 1446)
    assert a == b == f"nfce:{CHAVE}"


def test_hash_sem_chave_normaliza_o_estabelecimento():
    a = comprovantes.calcular_hash(None, "Padaria São João", date(2026, 12, 1), 1000)
    b = comprovantes.calcular_hash(None, "PADARIA SAO JOAO.", date(2026, 12, 1), 1000)
    c = comprovantes.calcular_hash(None, "PADARIA SAO JOAO", date(2026, 12, 1), 1001)
    assert a == b != c
    assert a.startswith("sha256:")


def test_arquivar_e_limpar_pendentes(tmp_path):
    pend = comprovantes.pasta_pendentes(tmp_path)
    tmp = pend / "abc.jpg"
    tmp.write_bytes(b"x")
    rel = comprovantes.arquivar(tmp, tmp_path, f"nfce:{CHAVE}", date(2026, 12, 1))
    assert rel.startswith("2026/12/") and rel.endswith(".jpg")
    assert (tmp_path / rel).read_bytes() == b"x" and not tmp.exists()

    velho, novo = pend / "velho.pdf", pend / "novo.pdf"
    velho.write_bytes(b"v")
    novo.write_bytes(b"n")
    antigo = time.time() - 30 * 3600
    os.utime(velho, (antigo, antigo))
    assert comprovantes.limpar_pendentes(tmp_path) == 1
    assert not velho.exists() and novo.exists()


def test_extracao_vazia_nao_tem_confianca():
    assert not Extracao(origem="foto", texto_lido=False).confianca_alta
