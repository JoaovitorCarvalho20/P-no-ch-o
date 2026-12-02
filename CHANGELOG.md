# Changelog

Formato: [Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/). Versões seguem [SemVer](https://semver.org/lang/pt-BR/).

## [Não lançado]

### Adicionado
- Multiusuário para o beta: convite de uso único (`/convidar`), banco SQLite próprio por pessoa, login do painel e avisos no Telegram de cada um, `/feedback`, `/apagar_conta`, `/testadores`, `/revogar`, `/liberar` e backup dos bancos dos testadores.
- Pipeline de CI/CD no GitHub Actions: testes, lint, build do painel e da imagem, publicação automática do site e atualização do servidor a cada push no `main`.
- Atualização automática de dependências (Dependabot) e checagens locais antes do commit (pre-commit).
- Recuperação de senha do painel pelo Telegram.
- Painel web (Next.js) com login, animações e paleta preto/branco/azul escuro.

### Alterado
- A API passou a ficar publicada só no localhost do servidor; o acesso externo é pelo túnel do Cloudflare.

### Corrigido
- Corrida na migração quando a API e o bot sobem juntos.

## [1.0.0] - 2026-12-01
Primeira versão em uso: bot de Telegram (texto, áudio, foto e PDF), painel, fixos automáticos, investimentos e backup cifrado.
