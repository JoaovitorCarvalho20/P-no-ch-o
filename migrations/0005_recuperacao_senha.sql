-- Recuperação de senha do painel: um código de 6 dígitos por usuário, enviado ao Telegram.
-- Guarda só o hash do código; expira em 10 minutos e aceita 5 tentativas.
CREATE TABLE recuperacoes_senha (
  usuario_id INTEGER PRIMARY KEY REFERENCES usuarios(id) ON DELETE CASCADE,
  codigo_hash TEXT NOT NULL,
  criado_em TEXT NOT NULL,
  expira_em TEXT NOT NULL,
  tentativas INTEGER NOT NULL DEFAULT 0
);
