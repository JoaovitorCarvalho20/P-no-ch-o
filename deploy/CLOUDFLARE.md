# Painel web no Cloudflare (penochao.dev.br)

```
Navegador ──► penochao.dev.br  (Cloudflare Pages: site estático + função /api)
                 │  Cloudflare Access: login por código no e-mail (1ª camada)
                 │  /api/* ─► função do Pages ─► api.penochao.dev.br (com service token)
                 ▼
          Túnel do Cloudflare (cloudflared, só conexões de saída do servidor)
                 ▼
          contêiner `api` (sem porta publicada) ─► nosso login: usuário + senha (2ª camada)
                 ▼
          SQLite no servidor de casa
```

Nenhuma porta é aberta no roteador. A API só é alcançável pelo túnel, e o túnel só aceita
requisições que passaram pelo Cloudflare Access.

## 1. Domínio no Cloudflare (você)

1. No Cloudflare: **Add a domain** → `penochao.dev.br` → plano **Free**.
2. O Cloudflare mostra **dois nameservers** (ex.: `xxx.ns.cloudflare.com`).
3. No **Registro.br** → seu domínio → **DNS** → **Alterar servidores DNS** → coloque os dois
   nameservers do Cloudflare e salve. A propagação leva de minutos a algumas horas; o
   Cloudflare avisa por e-mail quando o domínio ficar **Active**.

## 2. Zero Trust (você, uma vez)

1. No painel do Cloudflare: **Zero Trust** → escolha um nome de equipe e o plano **Free**.
2. **Settings → Authentication → Login methods**: deixe **One-time PIN** (código por e-mail).

## 3. Túnel até o servidor

1. **Zero Trust → Networks → Tunnels → Create a tunnel → Cloudflared**, nome `pe-no-chao`.
2. Copie o **token** (o texto longo depois de `--token`) e coloque no `.env` do servidor:
   `CLOUDFLARE_TUNNEL_TOKEN=...`
3. No servidor: `docker compose --profile tunel up -d` — o túnel aparece como **Healthy**.
4. No túnel, **Public hostname**: `api.penochao.dev.br` → serviço `HTTP` → `api:8601`.

## 4. Access protegendo a API (só a função do Pages entra)

1. **Zero Trust → Access → Service auth → Create service token**, nome `painel-pages`.
   Guarde o **Client ID** e o **Client Secret** (o segredo só aparece uma vez).
2. **Access → Applications → Add → Self-hosted**: domínio `api.penochao.dev.br`.
   Política **Service Auth** → incluir o service token `painel-pages`. Nenhuma outra regra.

## 5. Site no Pages

Na pasta `web/` do PC:

```bash
npx wrangler login                                   # abre o navegador uma vez
npx wrangler pages project create pe-no-chao --production-branch main
npm run build                                        # gera out/
npx wrangler pages deploy out --project-name pe-no-chao
npx wrangler pages secret put API_ORIGIN --project-name pe-no-chao              # https://api.penochao.dev.br
npx wrangler pages secret put CF_ACCESS_CLIENT_ID --project-name pe-no-chao
npx wrangler pages secret put CF_ACCESS_CLIENT_SECRET --project-name pe-no-chao
npx wrangler pages deploy out --project-name pe-no-chao   # de novo, para valer com os segredos
```

No Pages → projeto → **Custom domains** → `penochao.dev.br`.

## 6. Access protegendo o site (1ª camada de login)

**Access → Applications → Add → Self-hosted** com **dois** domínios:
`penochao.dev.br` **e** `pe-no-chao.pages.dev` (o endereço padrão do Pages também precisa
ficar protegido, senão ele seria um atalho sem a 1ª camada). Política **Allow** → **Emails**
→ o seu e-mail. Sessão de 24 h.

## 7. Usuário do painel (2ª camada)

```bash
docker compose exec -it api python -m app.ops usuario criar <seu-usuario>   # pede a senha
docker compose exec -it api python -m app.ops usuario senha <seu-usuario>   # trocar a senha
```

## Conferir

- `https://api.penochao.dev.br/api/saude` direto no navegador → página de login do Access
  (sem o service token, ninguém passa).
- `https://penochao.dev.br` → código no e-mail → tela de login do painel → dados.
- A cada login no painel chega um aviso no Telegram.
