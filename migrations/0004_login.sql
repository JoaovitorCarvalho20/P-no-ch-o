-- Login do painel web (API). Senhas só como hash scrypt; sessões só como SHA-256 do token.

CREATE TABLE usuarios (
  id INTEGER PRIMARY KEY,
  nome TEXT NOT NULL UNIQUE,
  senha_hash TEXT NOT NULL,              -- 'scrypt$n$r$p$sal$hash' (base64)
  criado_em TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE sessoes (
  token_hash TEXT PRIMARY KEY,           -- SHA-256 do token; o token em si nunca é gravado
  usuario_id INTEGER NOT NULL REFERENCES usuarios(id) ON DELETE CASCADE,
  criada_em TEXT NOT NULL,
  ultimo_uso TEXT NOT NULL,
  expira_em TEXT NOT NULL,               -- limite absoluto
  ip TEXT
);

CREATE TABLE tentativas_login (
  id INTEGER PRIMARY KEY,
  quando TEXT NOT NULL,
  usuario TEXT NOT NULL,
  ip TEXT,
  sucesso INTEGER NOT NULL CHECK (sucesso IN (0,1))
);
CREATE INDEX idx_tentativas_quando ON tentativas_login(quando);
