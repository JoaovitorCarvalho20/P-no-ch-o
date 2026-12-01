"use client";

// Cliente da API. O token de sessão (opaco, gerado pelo servidor) fica no localStorage;
// a senha nunca é guardada. Qualquer 401 derruba a sessão e volta para o login.

const CHAVE_TOKEN = "pnc.token";
const CHAVE_USUARIO = "pnc.usuario";

export class ErroApi extends Error {
  constructor(
    public status: number,
    mensagem: string,
  ) {
    super(mensagem);
  }
}

export function tokenAtual(): string | null {
  try {
    return localStorage.getItem(CHAVE_TOKEN);
  } catch {
    return null;
  }
}

export function usuarioAtual(): string | null {
  try {
    return localStorage.getItem(CHAVE_USUARIO);
  } catch {
    return null;
  }
}

function guardarSessao(token: string, usuario: string) {
  try {
    localStorage.setItem(CHAVE_TOKEN, token);
    localStorage.setItem(CHAVE_USUARIO, usuario);
  } catch {
    /* navegação privada sem storage: a sessão dura só esta aba */
  }
}

export function esquecerSessao() {
  try {
    localStorage.removeItem(CHAVE_TOKEN);
    localStorage.removeItem(CHAVE_USUARIO);
  } catch {
    /* nada a fazer */
  }
}

async function chamar<T>(caminho: string, init: RequestInit = {}): Promise<T> {
  const token = tokenAtual();
  const resposta = await fetch(caminho, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...init.headers,
    },
    credentials: "same-origin",
    cache: "no-store",
  });
  if (resposta.status === 401 && caminho !== "/api/login") {
    esquecerSessao();
    if (typeof window !== "undefined") window.location.replace("/login/");
    throw new ErroApi(401, "sessão expirada");
  }
  if (!resposta.ok) {
    let mensagem = `erro ${resposta.status}`;
    try {
      const corpo = await resposta.json();
      if (typeof corpo?.detail === "string") mensagem = corpo.detail;
    } catch {
      /* corpo não é JSON (ex.: página do Cloudflare Access) */
    }
    throw new ErroApi(resposta.status, mensagem);
  }
  return resposta.json() as Promise<T>;
}

export const api = {
  get: <T>(caminho: string) => chamar<T>(caminho),
  post: <T>(caminho: string, corpo?: unknown) =>
    chamar<T>(caminho, { method: "POST", body: corpo ? JSON.stringify(corpo) : undefined }),
  put: <T>(caminho: string, corpo: unknown) =>
    chamar<T>(caminho, { method: "PUT", body: JSON.stringify(corpo) }),
};

export async function entrar(usuario: string, senha: string) {
  const r = await chamar<{ token: string; usuario: string }>("/api/login", {
    method: "POST",
    body: JSON.stringify({ usuario, senha }),
  });
  guardarSessao(r.token, r.usuario);
  return r;
}

export async function sair() {
  try {
    await chamar("/api/logout", { method: "POST" });
  } finally {
    esquecerSessao();
    window.location.replace("/login/");
  }
}

export async function pedirCodigoSenha(usuario: string) {
  return chamar<{ ok: boolean; mensagem: string }>("/api/senha/esqueci", {
    method: "POST",
    body: JSON.stringify({ usuario }),
  });
}

export async function redefinirSenha(usuario: string, codigo: string, novaSenha: string) {
  return chamar<{ ok: boolean }>("/api/senha/redefinir", {
    method: "POST",
    body: JSON.stringify({ usuario, codigo, nova_senha: novaSenha }),
  });
}
