// Cloudflare Pages Function: repassa /api/* do painel para a API no servidor de casa, pelo
// túnel (api.penochao.dev.br), autenticando no Cloudflare Access com um service token.
// O navegador só fala com o domínio do painel (mesma origem: sem CORS e sem cookies de terceiros).
//
// Variáveis (Pages > Settings > Environment variables, como "Secret"):
//   API_ORIGIN               https://api.penochao.dev.br
//   CF_ACCESS_CLIENT_ID      id do service token do Access
//   CF_ACCESS_CLIENT_SECRET  segredo do service token

interface Env {
  API_ORIGIN: string;
  CF_ACCESS_CLIENT_ID: string;
  CF_ACCESS_CLIENT_SECRET: string;
}

const CABECALHOS_REPASSADOS = ["authorization", "content-type", "accept"];

export const onRequest: PagesFunction<Env> = async ({ request, env }) => {
  const url = new URL(request.url);
  const destino = new URL(url.pathname + url.search, env.API_ORIGIN);

  const cabecalhos = new Headers();
  for (const nome of CABECALHOS_REPASSADOS) {
    const valor = request.headers.get(nome);
    if (valor) cabecalhos.set(nome, valor);
  }
  cabecalhos.set("CF-Access-Client-Id", env.CF_ACCESS_CLIENT_ID);
  cabecalhos.set("CF-Access-Client-Secret", env.CF_ACCESS_CLIENT_SECRET);
  const ip = request.headers.get("CF-Connecting-IP");
  if (ip) cabecalhos.set("X-Painel-Client-IP", ip); // IP real do navegador, para o bloqueio de login

  const resposta = await fetch(destino.toString(), {
    method: request.method,
    headers: cabecalhos,
    body: ["GET", "HEAD"].includes(request.method) ? undefined : await request.arrayBuffer(),
    redirect: "manual",
  });

  const saida = new Headers(resposta.headers);
  saida.set("Cache-Control", "no-store");
  saida.delete("Set-Cookie"); // nenhum cookie do lado da API vaza para o navegador
  return new Response(resposta.body, { status: resposta.status, headers: saida });
};
