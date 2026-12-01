-- Esquema inicial. Valores monetários sempre em centavos inteiros.

CREATE TABLE carteiras (
  id INTEGER PRIMARY KEY,
  nome TEXT NOT NULL UNIQUE,
  tipo TEXT NOT NULL CHECK (tipo IN ('renda','beneficio','investimento'))
);

CREATE TABLE fixos (
  id INTEGER PRIMARY KEY,
  nome TEXT NOT NULL UNIQUE,
  valor_total_centavos INTEGER NOT NULL CHECK (valor_total_centavos >= 0),
  parte_empresa_centavos INTEGER NOT NULL DEFAULT 0
    CHECK (parte_empresa_centavos BETWEEN 0 AND valor_total_centavos),
  dia_vencimento INTEGER CHECK (dia_vencimento BETWEEN 1 AND 31),
  eventual_pagador TEXT,
  ativo INTEGER NOT NULL DEFAULT 1 CHECK (ativo IN (0,1))
);

CREATE TABLE lancamentos (
  id INTEGER PRIMARY KEY,
  data TEXT NOT NULL,
  valor_centavos INTEGER NOT NULL CHECK (tipo = 'ajuste' OR valor_centavos > 0),
  tipo TEXT NOT NULL CHECK (tipo IN ('gasto','renda','aporte','resgate','ajuste')),
  carteira_id INTEGER NOT NULL REFERENCES carteiras(id),
  categoria TEXT,
  fixo_id INTEGER REFERENCES fixos(id),
  pagador TEXT NOT NULL DEFAULT 'eu',
  descricao TEXT,
  origem TEXT NOT NULL CHECK (origem IN ('texto','audio','foto','pdf','importacao','automatico')),
  comprovante_path TEXT,
  hash_comprovante TEXT UNIQUE,
  criado_em TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX idx_lancamentos_data ON lancamentos(data);
CREATE INDEX idx_lancamentos_carteira_data ON lancamentos(carteira_id, data);

CREATE TABLE fixos_mes (
  fixo_id INTEGER NOT NULL REFERENCES fixos(id),
  mes TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'pendente'
    CHECK (status IN ('pendente','pago','pago_outro','atrasado')),
  lancamento_id INTEGER REFERENCES lancamentos(id) ON DELETE SET NULL,
  PRIMARY KEY (fixo_id, mes)
);

CREATE TABLE metas (
  id INTEGER PRIMARY KEY,
  nome TEXT NOT NULL,
  valor_alvo_centavos INTEGER NOT NULL CHECK (valor_alvo_centavos > 0),
  data_alvo TEXT NOT NULL,
  carteira_id INTEGER REFERENCES carteiras(id)
);

CREATE TABLE saldo_carteira (
  carteira_id INTEGER NOT NULL REFERENCES carteiras(id),
  data TEXT NOT NULL,
  valor_centavos INTEGER NOT NULL,
  -- maior id de lançamento existente quando o saldo foi informado: lançamentos do
  -- mesmo dia com id maior ainda contam no saldo
  apos_lancamento_id INTEGER NOT NULL DEFAULT 0,
  PRIMARY KEY (carteira_id, data)
);

CREATE TABLE configuracoes (
  chave TEXT PRIMARY KEY,
  valor TEXT NOT NULL
);
