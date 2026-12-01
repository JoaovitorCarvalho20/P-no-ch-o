# Plano de implementação: Bot financeiro pessoal + painel web

Este documento é o guia para o Claude Code implementar o projeto. Ele resume as decisões já tomadas, define o modelo de dados, as fases com critérios de aceite e as perguntas em aberto.

## 1. Objetivo

Um sistema pessoal para:
- registrar gastos por **texto, áudio, foto e PDF** de comprovante;
- controlar **gastos fixos** e a parte que a empresa paga;
- acompanhar **três carteiras**: salário, VA Swile e caixinha de investimento;
- mostrar num **painel web** (acessível pelo celular) quanto sobra no mês, quanto pode ser aportado e a tendência de gastos.

Premissas:
- uso pessoal, para uma única pessoa;
- rodará no servidor pessoal do dono, acessível só pela rede privada (Tailscale);
- investimentos começam simples (saldo da caixinha), com evolução posterior.

## 2. Decisões já tomadas

| Tema | Decisão |
|---|---|
| Canal do bot | Telegram Bot API |
| Linguagem | Python 3.12+ (desenvolvimento no Windows, deploy no servidor Linux; código sem dependência de SO) |
| Banco | SQLite (arquivo único, com backup diário) |
| Painel | Streamlit, na mesma base de código |
| Transcrição de áudio | faster-whisper local, modelo `small` em CPU (decidido na Fase 3: sem custo, áudio não sai do servidor) |
| Extração de comprovante | PDF com texto: pdfplumber. Foto e PDF escaneado: QR da NFC-e + OCR Tesseract (local) |
| Acesso remoto | Tailscale, sem exposição pública |
| VA Swile | Carteira separada, com saldo próprio |
| Investimentos | Só saldo da caixinha no início (aportes e resgates) |

## 3. Arquitetura

```
Telegram ──► bot (python-telegram-bot)
                │
                ├─ parser de texto (regex + fallback LLM)
                ├─ transcrição de áudio (Whisper)
                └─ extração de comprovante (pdfplumber / visão)
                        │
                        ▼
                   services/ (regras de negócio)
                        │
                        ▼
                   SQLite (financas.db)  ◄── painel Streamlit (leitura + cadastro de fixos)
```

Regra de organização: o bot e o painel **não acessam o banco diretamente**. Ambos usam a camada `services/`, para que as regras (cálculos, duplicatas, geração de fixos) fiquem num lugar só.

Estrutura (a raiz do repositório é a pasta do projeto):
```
./
├── app/
│   ├── bot/            # handlers do Telegram
│   ├── panel/          # páginas Streamlit
│   ├── services/       # regras de negócio
│   ├── parsers/        # texto, áudio, comprovantes
│   ├── db/             # conexão, migrações, modelos
│   └── config.py
├── migrations/         # SQL versionado
├── tests/
├── seeds/seed.json     # dados iniciais (carteiras, fixos)
├── deploy/             # unidades systemd, config Nginx/Caddy se usado, script de backup
├── .env.example
└── README.md
```

## 4. Modelo de dados

Tabelas (SQLite; valores em centavos inteiros, `valor_centavos INTEGER`, para evitar erro de ponto flutuante):

```sql
CREATE TABLE carteiras (
  id INTEGER PRIMARY KEY,
  nome TEXT NOT NULL UNIQUE,         -- 'salario', 'va_swile', 'caixinha'
  tipo TEXT NOT NULL CHECK (tipo IN ('renda','beneficio','investimento'))
);

CREATE TABLE fixos (
  id INTEGER PRIMARY KEY,
  nome TEXT NOT NULL,
  valor_total_centavos INTEGER NOT NULL,
  parte_empresa_centavos INTEGER NOT NULL DEFAULT 0,
  dia_vencimento INTEGER CHECK (dia_vencimento BETWEEN 1 AND 31),
  eventual_pagador TEXT,             -- NULL, ou nome de quem paga em algumas ocasiões
  ativo INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE lancamentos (
  id INTEGER PRIMARY KEY,
  data TEXT NOT NULL,                -- ISO 8601, data do fato
  valor_centavos INTEGER NOT NULL,
  tipo TEXT NOT NULL CHECK (tipo IN ('gasto','renda','aporte','resgate','ajuste')),
  carteira_id INTEGER REFERENCES carteiras(id),
  categoria TEXT,                    -- alimentacao, transporte, lazer, fixo, saude, outros...
  fixo_id INTEGER REFERENCES fixos(id),
  pagador TEXT NOT NULL DEFAULT 'eu',-- 'eu' ou nome de quem pagou (ex.: pai)
  descricao TEXT,
  origem TEXT NOT NULL CHECK (origem IN ('texto','audio','foto','pdf','importacao','automatico')),
  comprovante_path TEXT,
  hash_comprovante TEXT UNIQUE,      -- evita duplicata (foto + PDF do mesmo cupom)
  criado_em TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE fixos_mes (                -- uma linha por fixo por mês, gerada automaticamente
  fixo_id INTEGER REFERENCES fixos(id),
  mes TEXT NOT NULL,                    -- 'YYYY-MM'
  status TEXT NOT NULL DEFAULT 'pendente' CHECK (status IN ('pendente','pago','pago_outro','atrasado')),
  lancamento_id INTEGER REFERENCES lancamentos(id),
  PRIMARY KEY (fixo_id, mes)
);

CREATE TABLE metas (
  id INTEGER PRIMARY KEY,
  nome TEXT NOT NULL,                   -- 'caixinha ate janeiro'
  valor_alvo_centavos INTEGER NOT NULL,
  data_alvo TEXT NOT NULL,
  carteira_id INTEGER REFERENCES carteiras(id)
);

CREATE TABLE saldo_carteira (           -- saldo informado manualmente quando necessário (ex.: caixinha)
  carteira_id INTEGER REFERENCES carteiras(id),
  data TEXT NOT NULL,
  valor_centavos INTEGER NOT NULL,
  PRIMARY KEY (carteira_id, data)
);

CREATE TABLE configuracoes (            -- parâmetros editáveis (salário, recarga do VA, limites...)
  chave TEXT PRIMARY KEY,
  valor TEXT NOT NULL
);
```

Observações:
- O saldo de cada carteira é a soma dos lançamentos (renda/gasto/aporte/resgate), exceto quando houver `saldo_carteira` mais recente, que serve de ponto de partida para a caixinha.
- Gasto pago pelo pai: lançar com `pagador = 'pai'`. Ele entra no total de gastos do mês, mas não sai da sua sobra.
- A **parte da empresa** (ex.: Alura) é `parte_empresa_centavos`. O custo para o usuário é `valor_total − parte_empresa`. O lançamento gerado ao pagar um fixo usa esse custo, e não o valor total.
- `valor_centavos` é sempre positivo; o sinal vem do `tipo`. Só `ajuste` aceita valor negativo.
- Aporte e resgate são transferências entre salário e caixinha: um aporte soma na caixinha e sai do salário.

## 5. Regras de negócio

### 5.1 Fórmula do painel

A fórmula considera **só a carteira salário** e só o que o usuário paga (`pagador = 'eu'`). Gastos na carteira do VA não reduzem a folga nem o ritmo diário, porque já vêm de outro saldo. Gastos pagos por outra pessoa entram no total do mês, mas não na fórmula.

```
renda             = rendas lançadas na carteira salário no mês,
                    ou 'salario_liquido' da configuração se ainda não houver
fixos_meu         = Σ (valor_total − parte_empresa) dos fixos ativos
                    − custo dos fixos com status 'pago_outro' no mês
variavel_previsto = média dos gastos variáveis (salário, pagador 'eu', sem fixo_id)
                    dos últimos 3 meses com lançamentos,
                    ou 'variavel_previsto_padrao' da configuração se não houver histórico
meta_restante     = valor_alvo − saldo da caixinha sem os aportes/resgates do mês corrente
                    (assim o aporte planejado não "encolhe" depois que você aporta)
meses             = meses do mês corrente até o mês da data alvo, inclusive
aporte_planejado  = meta_restante / meses, arredondado para cima em reais inteiros (0 se a meta já foi batida)

folga             = renda − fixos_meu − variavel_previsto − aporte_planejado
pode_investir     = max(0, min(aporte_planejado, aporte_planejado + folga))
                    # se a folga for negativa, o aporte possível diminui; alerta quando folga < 0
limite_variavel   = renda − fixos_meu − aporte_planejado
                    (ou 'limite_variavel' da configuração, se definido)
ritmo_diario      = (renda − fixos_meu − aporte_planejado − gastos_variaveis_do_mes_até_hoje)
                    / dias_restantes (contando hoje)
```

Com os dados atuais, o resultado esperado é: fixos_meu = 860 + 60 = 920, folga = 2400 − 920 − 100 − 1000 = 380, pode_investir = 1000 e limite_variavel = 480. Use isto como teste de regressão.

### 5.2 Gastos fixos

- Todo mês, criar uma linha em `fixos_mes` para cada fixo ativo, com status `pendente`.
- Ao registrar pagamento (pelo bot ou pelo painel), marcar `pago` e vincular o lançamento.
- Se passar do `dia_vencimento` sem pagamento, mudar para `atrasado` e avisar no bot. Fixo sem `dia_vencimento` nunca fica atrasado (fica `pendente` até ser pago). Vencimento maior que o último dia do mês vale como o último dia.
- Quando o pagamento for do pai, marcar `pago_outro`.
- Reembolso ou parte da empresa: o usuário não precisa lançar o reembolso, o sistema usa `parte_empresa`. Mostrar um lembrete mensal para enviar o e-mail com o comprovante da Alura.

### 5.3 VA Swile

- Carteira `va_swile` com saldo inicial configurável. Recarga mensal de 900 é lançada como `renda` nesta carteira no dia configurado.
- Gastos de alimentação são lançados nesta carteira por padrão quando a categoria é `alimentacao`.
- Gastos no VA não entram na folga nem no ritmo diário do salário (ver 5.1).
- Alertar quando o saldo do VA estiver abaixo de um limite configurável.
- O sistema **não** assume regras de saque ou validade. Essas regras ficam como nota de configuração, a confirmar pelo usuário.

### 5.4 Caixinha e meta

- Meta: R$ 5.000 até janeiro de 2027. Saldo inicial: R$ 3.000 (lançar como `saldo_carteira` na data de hoje).
- Aportes entram como `aporte`; resgates como `resgate`.
- O painel mostra progresso, quanto falta e o aporte mensal necessário.

### 5.5 Duplicatas

- Antes de salvar um comprovante, calcular `hash_comprovante` com: chave de acesso da NFC-e, se existir; senão, SHA-256 de (estabelecimento normalizado + data + valor).
- Se o hash já existir, não salvar e responder "já registrado", com o lançamento existente.

### 5.6 Parser de texto

- Regex primeiro: valor (`45`, `45,90`, `45.90`, `R$ 45,90`), categoria por palavras-chave e data (`hoje`, `ontem`, `dd/mm`).
- Se a regex não resolver, usar LLM para extrair JSON `{valor_centavos, categoria, descricao, data}`.
- Sempre confirmar com botões inline antes de salvar: **Salvar / Mudar categoria / Cancelar**.

### 5.7 Áudio

- Baixar o áudio do Telegram, transcrever, aplicar o parser de texto e confirmar.
- Se a transcrição tiver valor ambíguo (ex.: "sessenta ou setenta"), pedir confirmação explicitamente.

## 6. Comandos do bot

| Comando | Função |
|---|---|
| `/hoje` | Gastos de hoje e total do mês |
| `/saldo` | Saldo de cada carteira |
| `/mes` | Resumo: renda, fixos, variável, aporte, folga, ritmo diário |
| `/fixos` | Lista de fixos do mês com status |
| `/pagar <fixo>` | Marca fixo como pago (cria lançamento) |
| `/pagou_outro <fixo> <quem>` | Marca fixo pago por outra pessoa |
| `/aporte <valor>` | Registra aporte na caixinha |
| `/desfazer` | Desfaz o último lançamento (com confirmação) |
| texto livre / áudio / foto / PDF | Lançamento (ver seções 5.3 a 5.7) |

Só o `chat_id` do dono é aceito. Qualquer outro usuário recebe silêncio.

## 7. Painel web

Páginas (Streamlit):
1. **Mês:** cards de renda, fixos, pode investir, folga e ritmo diário; tabela de distribuição do salário.
2. **Tendência:** gastos variáveis por mês com linha de limite; gastos por categoria; comparação com a média.
3. **VA:** saldo, uso no mês e alerta de limite.
4. **Caixinha:** progresso até a meta, aportes e previsão de data.
5. **Fixos:** cadastro e edição de fixos (valor, parte da empresa, vencimento, pagador eventual).
6. **Lançamentos:** lista filtrável, com link para o comprovante quando existir.

Requisitos: layout responsivo (funcionar no celular), tema escuro, sem chamadas a serviços externos para exibir os gráficos.

Protótipo de referência: `index.html` na raiz do projeto (layout e textos já validados).

## 8. Deploy no servidor

- Python em ambiente virtual, dependências em `requirements.txt`.
- Docker Compose com três contêineres (`bot`, `painel`, `backup`) a partir de uma imagem; `restart: unless-stopped` sobe tudo no boot. Painel publicado só em `127.0.0.1:8501`.
- Acesso: Tailscale. O painel escuta só em `127.0.0.1` ou na interface Tailscale. Sem porta aberta no roteador.
- Backup diário do SQLite com `sqlite3 .backup`, cifrado (ex.: `age` ou `gpg`), retenção de 30 dias.
- Logs em arquivo rotacionado. Nunca logar valores de comprovante, nem o conteúdo de PDFs.
- Segredos (`TELEGRAM_TOKEN`, chave de API de transcrição/visão) em `.env`, fora do git. Incluir `.env.example`.
- Imagens e PDFs de comprovantes em pasta própria, com permissão restrita ao usuário do serviço.

## 9. Fases de implementação

Cada fase termina com testes e um critério de aceite verificável. Não avançar sem cumprir o critério.

### Fase 0: base do projeto
- Repositório, estrutura de pastas, `.env.example`, `README.md`.
- Configuração de lint e testes (pytest).
- **Aceite:** `pytest` roda sem falhas (mesmo sem testes ainda); `python -m app.bot` sobe sem erro com um token de teste.

### Fase 1: banco e regras de cálculo
- Migrações SQL, seed com carteiras e fixos (`seeds/seed.json`, a partir dos dados da seção 10).
- Services: lançar, saldo por carteira, fixos do mês, fórmula de folga e aporte.
- **Aceite:** teste de regressão da seção 5.1 passa (folga = 380, fixos_meu = 920, aporte = 1000 com prazo de 2 meses).

### Fase 2: bot por texto
- Handlers: texto livre (regex), `/hoje`, `/saldo`, `/mes`, `/fixos`, `/pagar`, `/aporte`, `/desfazer`.
- Confirmação com botões inline. Restrição ao `chat_id` do dono.
- **Aceite:** lançar "gastei 45,90 no mercado" cria lançamento em alimentação, na carteira do VA; `/mes` mostra os mesmos números do teste da Fase 1.

### Fase 3: áudio
- Download do áudio, transcrição, parser e confirmação.
- Decidir provedor de transcrição (ver seção 11) e registrar a escolha no README.
- **Aceite:** áudio "almoço, vinte e cinco reais" gera confirmação com R$ 25,00; valor ambíguo pede confirmação.

### Fase 4: gastos fixos automatizados
- Geração mensal de `fixos_mes`, alerta de vencimento e atraso, `/pagou_outro`.
- Lembrete mensal do e-mail da Alura com o comprovante.
- **Aceite:** ao virar o mês, cada fixo ativo aparece como pendente; pagamento do pai não reduz a folga do usuário, mas aparece no total do mês.

### Fase 5: painel Streamlit
- Páginas da seção 7, com o layout validado no protótipo.
- Cadastro de fixos pelo painel.
- **Aceite:** com os dados de seed, a página Mês mostra fixos 920, pode investir 1.000 e folga 380; a tela funciona em largura de celular.

### Fase 6: comprovantes (foto e PDF)
- PDF com texto: pdfplumber. PDF escaneado ou foto: visão. Ambos chegam ao mesmo formato de lançamento.
- Dedup por hash (seção 5.5). Armazenar o arquivo original.
- Se a extração tiver baixa confiança, mostrar os campos extraídos para confirmação.
- **Aceite:** o mesmo cupom enviado como foto e depois como PDF gera um único lançamento; a confirmação mostra estabelecimento, data, total e itens.

### Fase 7: deploy e operação
- Docker Compose, Tailscale (`tailscale serve`), backup cifrado com teste de restauração, rotação de logs.
- **Aceite:** painel acessível pelo celular via Tailscale; reinício do servidor sobe os dois serviços; restauração de backup em outra pasta reproduz os mesmos totais.

### Fase 8 (futura): investimentos
- Cotações, rentabilidade, importação de extrato de corretora. Só começar quando o usuário pedir.

## 10. Dados iniciais (seed)

Usar apenas para testes e para a primeira carga. Valores em reais.

Renda e carteiras:
- salário líquido mensal: 2400
- VA Swile: recarga 900/mês; saldo atual 1200
- caixinha: saldo 3000; meta 5000 até 31/01/2027

Fixos (valor total | parte da empresa | vencimento | pagador eventual):
- Contas de casa | 250 | 0 | a definir | pai (eventual)? confirmar
- Jiu-jítsu | 100 | 0 | a definir | —
- Lente de contato | 400 | 0 | a definir | pai (eventual)
- Claude | 110 | 0 | a definir | —
- Alura | 120 | 60 | a definir | —

Variável:
- Transporte: 100/mês (previsto) → `variavel_previsto_padrao` enquanto não houver histórico.

Limite para variável sem comprometer o aporte: calculado (2400 − 920 − 1000 = 480). O valor 540 do protótipo parece ter esquecido a parte da Alura (2400 − 860 − 1000); ver pergunta 8.

## 11. Perguntas em aberto (confirmar antes ou durante a implementação)

1. **Transcrição:** API da OpenAI (paga por uso, simples) ou faster-whisper local (sem custo recorrente, mais lento no servidor)? Qual o hardware do servidor?
2. ~~**Visão para comprovantes**~~ → local, sem modelo de IA: QR da NFC-e (zxing-cpp) + Tesseract + pdfplumber, com votação do total e confirmação. O servidor (i5-5200U, sem GPU) levaria 1 a 3 min por cupom com um modelo de visão de 3B.
3. ~~**Dia de vencimento** de cada fixo~~ → todos no dia 1 (salário cai no último dia do mês e conta para o mês seguinte; renda a partir do dia 25 vira competência do mês seguinte).
4. ~~**Lente de contato:** mensal ou periódica?~~ → fixo mensal de R$ 400.
5. **Pagamentos do pai:** quais fixos ele paga em algumas ocasiões? Isso muda a contagem do mês.
6. **VA Swile:** regras de validade do saldo e de saque, confirmadas no app. Até lá, o sistema não assume nenhuma delas.
7. **13º salário:** se houver em dezembro, entra como renda extra e reduz o aporte necessário.
8. **Limite de variável:** o sistema calcula 480 (renda − fixos − aporte). Se preferir um valor fixo (ex.: 540), basta definir `limite_variavel` na configuração.

## 12. Critérios gerais de qualidade

- Nenhum valor monetário em ponto flutuante: sempre centavos inteiros.
- Toda regra financeira tem teste unitário.
- Nenhum dado de comprovante ou de saldo aparece em logs.
- Nenhum endereço do painel exposto fora da rede Tailscale.
- Cada lançamento guarda a origem (`origem`) e o comprovante quando houver, para auditoria.
