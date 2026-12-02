# Pé no Chão

Bot financeiro pessoal no Telegram + painel web (Streamlit). O plano completo, com regras e fases, está em [PLANO.md](PLANO.md). O protótipo do painel é o [index.html](index.html).

## Status

| Fase | Situação |
|---|---|
| 0. Base do projeto | ✅ |
| 1. Banco e regras de cálculo | ✅ (teste de regressão: fixos 920, folga 380, aporte 1.000) |
| 2. Bot por texto | ✅ (fallback LLM com interface pronta, sem provedor ainda) |
| 3. Áudio | ✅ faster-whisper local |
| 4. Fixos automatizados | ✅ avisos diários (vencimento, atraso, reembolso) |
| 5. Painel | ✅ Streamlit, 6 páginas, tema escuro, funciona no celular |
| 6. Comprovantes | ✅ foto e PDF lidos localmente (QR da NFC-e + Tesseract + pdfplumber), sem duplicatas |
| 7. Deploy | ✅ Docker Compose no servidor, painel via Tailscale (`:8444`), backup cifrado diário ([deploy/README.md](deploy/README.md)) |
| 8. Investimentos | ✅ CDI (Banco Central), Tesouro Direto e cripto, com IR estimado |
| 9. Painel web | 🟡 Next.js (visual DropX) + API com login, pronto; falta publicar no Cloudflare ([deploy/CLOUDFLARE.md](deploy/CLOUDFLARE.md)) |

## Preparar o ambiente

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate   |   Linux: source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env   # e preencha TELEGRAM_TOKEN e OWNER_CHAT_ID
```

## Beta com convidados (multiusuário)

Cada pessoa tem **o próprio banco SQLite** (`data/contas/<id>.db`) e os próprios comprovantes
(`data/comprovantes/u<id>/`); o seu banco (`DB_PATH`) continua igual. Como cada serviço só
enxerga a conexão que recebe, um convidado não tem como ler o dado de outro nem o seu.

Fluxo:

1. Você manda `/convidar nome` no bot e recebe um link `t.me/<bot>?start=CODIGO` (uso único, 7 dias).
2. A pessoa abre o link: a conta nasce na hora, com a estrutura vazia (sem nada seu), e ela recebe as boas-vindas.
3. Ela informa `/salario` e `/saldo_real`, e já pode lançar gastos, fixos pelo painel, etc.
4. Para o painel web: `/painel` mostra o usuário dela; na tela de login ela usa **Esqueceu a senha?** e o código chega no Telegram **dela** (não no seu).

Comandos do dono: `/convidar [nota]`, `/testadores`, `/revogar nome` (bloqueia sem apagar), `/liberar nome`.
Comandos do convidado: `/feedback texto` (grava e te avisa), `/apagar_conta confirmar` (apaga tudo dele).

Os avisos diários, o painel e as cotações rodam para todas as contas. O backup cifrado inclui
`contas/`. O painel Streamlit legado (`python -m app.panel`) segue só com o banco do dono.

## Comandos

```bash
pytest                       # testes
ruff check .                 # lint
python -m app.db init        # cria o banco, aplica migrações e o seed (só em banco vazio)
python -m app.bot --check    # valida a configuração sem conectar
python -m app.bot            # sobe o bot (cria o banco e aplica o seed na primeira vez)
python -m app.panel          # sobe o painel em http://127.0.0.1:8501
```

Para descobrir seu `OWNER_CHAT_ID`, mande uma mensagem para o bot e abra
`https://api.telegram.org/bot<TOKEN>/getUpdates`: o número está em `message.chat.id`.

## Áudio (decisão da Fase 3)

Transcrição com **faster-whisper rodando localmente**: sem custo por uso e o áudio não sai
do servidor. O arquivo fica numa pasta temporária e é apagado logo após a transcrição.

- Modelo em `WHISPER_MODEL` (padrão `small`, ~480 MB, baixado na primeira transcrição para
  `~/.cache/huggingface`). Em servidor fraco, use `base`; vazio desliga o áudio.
- Números falados viram dígitos (`vinte e cinco reais` → 25; `quarenta e cinco e noventa` → 45,90).
- Valor ambíguo (`sessenta ou setenta`) gera botões com cada opção.
- Áudios acima de 2 minutos são recusados.

## Fixos e salário (Fase 4)

- Todos os fixos vencem no **dia 1**. Às `HORA_AVISOS` (padrão 9h) o bot manda os que vencem
  hoje, com botões "Paguei". No dia seguinte, os que ficaram pendentes viram **atrasados** e
  são avisados uma vez. Se o bot subir depois do horário, manda o aviso do dia na hora; se
  reiniciar, não repete.
- Fixo com parte da empresa (Alura): ao pagar, o bot lembra de mandar o comprovante e repete
  o lembrete diariamente até você tocar em "Já enviei".
- **Salário no fim do mês:** renda recebida a partir do dia 25 (`salario_dia_virada`) conta
  para o mês seguinte. O salário de 30/11 paga dezembro.

## Painel (Fase 5)

`python -m app.panel` abre o Streamlit em `127.0.0.1:8501` (só local; no servidor, o acesso
será pela Tailscale). Configuração em `.streamlit/config.toml`: tema escuro com as cores do
protótipo e telemetria desligada. Os gráficos (Altair/Vega) vêm embutidos no Streamlit e não
fazem chamadas externas.

| Página | O que mostra |
|---|---|
| Mês (`/`) | cards de renda, fixos, pode investir, folga e ritmo diário; meta; VA; distribuição do salário; tendência |
| Tendência | gastos variáveis por mês (3, 6 ou 12) com linha de limite; por categoria; comparação com a média |
| VA | saldo, uso no mês, alerta e movimentos |
| Caixinha | progresso, aportes, previsão de quando a meta fecha |
| Fixos | status do mês com botão "Paguei"; cadastro e edição |
| Lançamentos | lista filtrável e download do comprovante (quando houver) |

O mês exibido é escolhido no menu lateral. Bot e painel usam o mesmo SQLite em modo WAL.

## Comprovantes (Fase 6)

Mande ao bot a **foto do cupom**, uma imagem como arquivo ou o **PDF da nota**. Tudo é lido
no próprio servidor, sem serviços externos nem modelo de IA:

- **PDF com texto:** `pdfplumber` (exato). PDF escaneado é tratado como foto.
- **Foto:** o QR code da NFC-e (`zxing-cpp`) dá a **chave de acesso** de 44 dígitos (com
  dígito verificador conferido); o **Tesseract** (OCR em português) lê loja, data, total e
  itens. Antes do OCR a foto é recortada, ampliada e tem a iluminação compensada.
- **Total por votação:** linha TOTAL, forma de pagamento, `VALOR:` do cartão e soma dos itens
  (descontando o desconto, se houver). Sem duas fontes concordando, a confirmação avisa e
  oferece os outros valores lidos como botões. Sem total legível, o bot pede o valor.
- **Duplicatas:** hash = chave da NFC-e, ou SHA-256 de loja+data+valor. Foto e PDF do mesmo
  cupom geram um único lançamento ("já registrado").
- O original fica em `data/comprovantes/AAAA/MM/` (permissão 600) e pode ser baixado na página
  Lançamentos do painel. Arquivos de confirmações abandonadas são apagados em 24 h.

Dica: foto de perto, papel esticado e sem sombra. Se der, mande o PDF.

## Organização

```
app/
  bot/        handlers do Telegram
  panel/      páginas Streamlit
  services/   regras de negócio (única camada que acessa o banco)
  parsers/    texto, áudio, comprovantes
  db/         conexão, migrações, seed
migrations/   SQL versionado (aplicado em ordem, uma vez)
seeds/        dados iniciais
tests/
```

## Regras que valem para todo o código

- Dinheiro é sempre **centavo inteiro** (`int`). `reais_para_centavos` recusa `float`.
- `valor_centavos` é sempre positivo; o sinal vem do `tipo` (só `ajuste` aceita negativo).
- A folga e o ritmo diário consideram só a carteira **salário** e só o que você paga. Gastos no VA e gastos pagos por outra pessoa entram no total do mês, mas não na folga.
- Saldo informado (`saldo_carteira`) é o ponto de partida da carteira. Lançamentos feitos depois dele contam, inclusive no mesmo dia.
- Nada de valores, comprovantes ou token nos logs.
