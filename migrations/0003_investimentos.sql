-- Fase 8: investimentos. Cada ativo é uma carteira de investimento (aplicações e resgates
-- continuam sendo lançamentos 'aporte'/'resgate'); o rendimento é CALCULADO a partir dos
-- índices e cotações oficiais guardados aqui, nunca gravado.

CREATE TABLE ativos (
  id INTEGER PRIMARY KEY,
  carteira_id INTEGER NOT NULL UNIQUE REFERENCES carteiras(id),
  nome TEXT NOT NULL UNIQUE,                 -- 'Caixinha Nubank', 'Tesouro Selic 2029', 'Bitcoin'
  tipo TEXT NOT NULL CHECK (tipo IN ('cdi','tesouro','cripto')),
  codigo TEXT,                               -- tesouro: 'Tesouro Selic|2029-03-01'; cripto: 'bitcoin'
  percentual_cdi TEXT,                       -- cdi: '100' = 100% do CDI (Decimal em texto)
  ativo INTEGER NOT NULL DEFAULT 1 CHECK (ativo IN (0,1))
);

-- Quantidade de títulos/moedas de cada aplicação ou resgate (Decimal em texto, nunca float)
CREATE TABLE quantidades (
  lancamento_id INTEGER PRIMARY KEY REFERENCES lancamentos(id) ON DELETE CASCADE,
  quantidade TEXT NOT NULL
);

-- Séries oficiais (ex.: 'cdi' = CDI diário em % ao dia, série 12 do Banco Central)
CREATE TABLE indices (
  serie TEXT NOT NULL,
  data TEXT NOT NULL,
  valor TEXT NOT NULL,
  PRIMARY KEY (serie, data)
);

-- Preços unitários em reais ('tesouro:<titulo>|<vencimento>' ou 'cripto:<id>')
CREATE TABLE cotacoes (
  codigo TEXT NOT NULL,
  data TEXT NOT NULL,
  preco_compra TEXT,
  preco_venda TEXT NOT NULL,
  PRIMARY KEY (codigo, data)
);

-- A caixinha que já existe vira o primeiro ativo (Nubank, 100% do CDI).
INSERT INTO ativos (carteira_id, nome, tipo, percentual_cdi)
  SELECT id, 'Caixinha Nubank', 'cdi', '100' FROM carteiras WHERE nome = 'caixinha';
