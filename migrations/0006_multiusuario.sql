-- Multiusuário (beta): cada pessoa tem o próprio arquivo SQLite (data/contas/<id>.db).
-- Este banco (o principal) guarda só o cadastro: quem pode entrar, convites e feedbacks.
-- Quem já existia é o dono (papel 'dono'); os dados dele continuam neste mesmo arquivo.

ALTER TABLE usuarios ADD COLUMN papel TEXT NOT NULL DEFAULT 'dono' CHECK (papel IN ('dono','beta'));
ALTER TABLE usuarios ADD COLUMN chat_id INTEGER;
ALTER TABLE usuarios ADD COLUMN ativo INTEGER NOT NULL DEFAULT 1 CHECK (ativo IN (0,1));
CREATE UNIQUE INDEX idx_usuarios_chat ON usuarios(chat_id) WHERE chat_id IS NOT NULL;

-- Convite de uso único: guarda só o hash do código (o código vai ao amigo, nunca fica no banco)
CREATE TABLE convites (
  codigo_hash TEXT PRIMARY KEY,
  nota TEXT,
  criado_em TEXT NOT NULL,
  expira_em TEXT NOT NULL,
  usado_por INTEGER REFERENCES usuarios(id) ON DELETE SET NULL,
  usado_em TEXT
);

CREATE TABLE feedbacks (
  id INTEGER PRIMARY KEY,
  usuario_id INTEGER REFERENCES usuarios(id) ON DELETE SET NULL,
  nome TEXT NOT NULL,
  texto TEXT NOT NULL,
  criado_em TEXT NOT NULL DEFAULT (datetime('now'))
);
