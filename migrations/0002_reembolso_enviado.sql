-- Controle do lembrete de reembolso (ex.: e-mail com o comprovante da Alura para a empresa).
ALTER TABLE fixos_mes ADD COLUMN reembolso_enviado INTEGER NOT NULL DEFAULT 0
  CHECK (reembolso_enviado IN (0,1));
