"use client";

import { BrandCredit } from "@/components/layout/footer";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { LogoMark } from "@/components/ui/logo";
import { entrar, ErroApi, pedirCodigoSenha, redefinirSenha, tokenAtual } from "@/lib/api";
import { ArrowLeft, Lock, User } from "lucide-react";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

const TITULO = "Seu dinheiro, com os pés no chão.";

type Modo = "entrar" | "esqueci" | "redefinir";

/** Pegada da marca, com a mesma forma do logo. */
function Pegada({ i }: { i: number }) {
  const esquerda = i % 2 === 0;
  return (
    <div
      className="absolute"
      aria-hidden="true"
      style={{ left: `${i * 11}%`, top: esquerda ? 0 : 34, transform: `rotate(${esquerda ? -8 : 8}deg)` }}
    >
      <svg viewBox="0 0 32 32" className="h-9 w-9 animate-step-walk text-white/50" style={{ animationDelay: `${i * 0.4}s` }}>
        <g fill="currentColor">
          <circle cx="9.6" cy="10.4" r="1.25" />
          <circle cx="12.3" cy="7.7" r="1.4" />
          <circle cx="15.2" cy="6.6" r="1.5" />
          <circle cx="18.1" cy="7.5" r="1.4" />
          <circle cx="20.6" cy="9.8" r="1.2" />
          <path d="M11.2 12.6C9.4 14.8 9.8 21.2 10.9 24.4C11.7 26.6 13.3 27.6 16 27.6C18.7 27.6 20.3 26.6 21.1 24.4C22.2 21.2 22.6 14.8 20.8 12.6C19.4 10.9 12.6 10.9 11.2 12.6Z" />
        </g>
      </svg>
    </div>
  );
}

export default function LoginPage() {
  const router = useRouter();
  const [modo, setModo] = useState<Modo>("entrar");
  const [usuario, setUsuario] = useState("");
  const [senha, setSenha] = useState("");
  const [codigo, setCodigo] = useState("");
  const [novaSenha, setNovaSenha] = useState("");
  const [repetirSenha, setRepetirSenha] = useState("");
  const [erro, setErro] = useState<string | null>(null);
  const [aviso, setAviso] = useState<string | null>(null);
  const [enviando, setEnviando] = useState(false);

  useEffect(() => {
    if (tokenAtual()) router.replace("/");
  }, [router]);

  function trocarModo(novo: Modo) {
    setErro(null);
    setAviso(null);
    setModo(novo);
  }

  async function enviarEntrar(e: React.FormEvent) {
    e.preventDefault();
    setErro(null);
    setAviso(null);
    setEnviando(true);
    try {
      await entrar(usuario, senha);
      router.replace("/");
    } catch (err) {
      setSenha("");
      setErro(
        err instanceof ErroApi
          ? err.status === 429
            ? "Muitas tentativas. Aguarde 15 minutos."
            : err.status === 401
              ? "Usuário ou senha incorretos."
              : err.message
          : "Não foi possível falar com o servidor.",
      );
    } finally {
      setEnviando(false);
    }
  }

  async function enviarPedidoCodigo(e: React.FormEvent) {
    e.preventDefault();
    setErro(null);
    setEnviando(true);
    try {
      await pedirCodigoSenha(usuario);
      // a resposta é a mesma exista o usuário ou não
      setAviso("Se o usuário existir, enviamos um código de 6 dígitos ao seu Telegram.");
      setModo("redefinir");
    } catch (err) {
      setErro(err instanceof ErroApi ? err.message : "Não foi possível falar com o servidor.");
    } finally {
      setEnviando(false);
    }
  }

  async function enviarRedefinicao(e: React.FormEvent) {
    e.preventDefault();
    setErro(null);
    if (novaSenha.length < 10) return setErro("A nova senha precisa ter pelo menos 10 caracteres.");
    if (novaSenha !== repetirSenha) return setErro("As duas senhas não conferem.");
    setEnviando(true);
    try {
      await redefinirSenha(usuario, codigo.trim(), novaSenha);
      setCodigo("");
      setNovaSenha("");
      setRepetirSenha("");
      setSenha("");
      setModo("entrar");
      setAviso("Senha alterada. Entre com a nova senha.");
    } catch (err) {
      setErro(
        err instanceof ErroApi
          ? err.status === 429
            ? "O código expirou ou errou demais. Peça um novo."
            : err.status === 400
              ? "Código incorreto."
              : err.message
          : "Não foi possível falar com o servidor.",
      );
    } finally {
      setEnviando(false);
    }
  }

  const cabecalho = {
    entrar: { titulo: "Entrar", texto: "Use o usuário e a senha do painel." },
    esqueci: { titulo: "Recuperar senha", texto: "Digite seu usuário. O código vai para o seu Telegram." },
    redefinir: { titulo: "Nova senha", texto: "Digite o código recebido no Telegram e escolha a nova senha." },
  }[modo];

  return (
    <div className="flex min-h-screen flex-col bg-background">
      <div className="grid flex-1 lg:grid-cols-2">
        <div className="relative hidden flex-col justify-between overflow-hidden bg-primary p-10 text-primary-foreground lg:flex">
          {/* fundo: grade em movimento + duas auroras azuis + círculos */}
          <div
            className="absolute inset-0 opacity-[0.06] animate-grid"
            aria-hidden="true"
            style={{
              backgroundImage: "linear-gradient(#fff 1px, transparent 1px), linear-gradient(90deg, #fff 1px, transparent 1px)",
              backgroundSize: "48px 48px",
            }}
          />
          <div className="absolute -bottom-1/4 left-[10%] h-[70%] w-[80%] rounded-full bg-blue-400/25 blur-3xl animate-aurora" aria-hidden="true" />
          <div className="absolute top-[35%] -right-1/4 h-[60%] w-[60%] rounded-full bg-blue-300/15 blur-3xl animate-aurora [animation-delay:-8s]" aria-hidden="true" />
          <div className="absolute -right-24 -top-24 h-80 w-80 rounded-full bg-white/10 animate-drift" aria-hidden="true" />
          <div className="absolute -bottom-32 -left-16 h-96 w-96 rounded-full bg-white/5 animate-drift-slow" aria-hidden="true" />

          {/* pegadas caminhando pela parte de baixo do painel */}
          <div className="absolute inset-x-10 bottom-24 h-16">
            {Array.from({ length: 9 }, (_, i) => (
              <Pegada key={i} i={i} />
            ))}
          </div>

          <div className="relative animate-fade-in-down">
            <LogoMark className="[&_p]:text-primary-foreground [&_p+p]:text-primary-foreground/70" />
          </div>

          <div className="relative max-w-md">
            <h2 aria-label={TITULO} className="text-3xl font-bold leading-tight [perspective:600px]">
              {TITULO.split(" ").map((palavra, p, lista) => {
                let antes = 0;
                for (let k = 0; k < p; k++) antes += lista[k].length + 1;
                return (
                  <span key={p} aria-hidden="true" className="inline-block whitespace-nowrap">
                    {Array.from(palavra).map((letra, i) => (
                      <span
                        key={i}
                        className="inline-block animate-letter-in"
                        style={{ animationDelay: `${150 + (antes + i) * 38}ms` }}
                      >
                        {letra}
                      </span>
                    ))}
                    {p < lista.length - 1 ? " " : ""}
                  </span>
                );
              })}
            </h2>
            <p className="mt-3 text-primary-foreground/80">
              Folga do mês, fixos, VA, caixinha e investimentos num lugar só, alimentado pelo seu bot do
              Telegram.
            </p>
          </div>
          <p className="relative text-xs text-primary-foreground/60">Acesso restrito a quem recebeu convite.</p>
        </div>

        <div className="relative flex items-center justify-center p-6 pb-14 sm:p-10 sm:pb-14">
          {/* crédito obrigatório pela licença do template (LICENSE-DROPX.txt), discreto no canto */}
          <div className="absolute inset-x-0 bottom-4 flex justify-center">
            <BrandCredit />
          </div>
          <div className="w-full max-w-sm space-y-6 animate-fade-in-up">
            <LogoMark className="lg:hidden" />
            <div>
              <h1 className="text-2xl font-bold">{cabecalho.titulo}</h1>
              <p className="mt-1 text-sm text-muted-foreground">{cabecalho.texto}</p>
            </div>

            {aviso && (
              <p role="status" className="rounded-lg border border-success/30 bg-success/10 px-3 py-2 text-sm text-success">
                {aviso}
              </p>
            )}

            {modo === "entrar" && (
              <form onSubmit={enviarEntrar} className="space-y-4 animate-fade-in-up">
                <Input
                  label="Usuário"
                  name="username"
                  autoComplete="username"
                  autoCapitalize="none"
                  spellCheck={false}
                  required
                  value={usuario}
                  onChange={(e) => setUsuario(e.target.value)}
                  icon={<User className="h-4 w-4" />}
                />
                <div className="space-y-1.5">
                  <Input
                    label="Senha"
                    type="password"
                    name="password"
                    autoComplete="current-password"
                    required
                    value={senha}
                    onChange={(e) => setSenha(e.target.value)}
                    icon={<Lock className="h-4 w-4" />}
                    error={erro ?? undefined}
                  />
                </div>
                <div className="flex gap-2">
                  <Button type="submit" className="flex-1" isLoading={enviando}>
                    Entrar
                  </Button>
                  <Button
                    type="button"
                    variant="ghost"
                    className="text-muted-foreground"
                    onClick={() => trocarModo("esqueci")}
                  >
                    Esqueceu a senha?
                  </Button>
                </div>
                <p className="text-xs text-muted-foreground">
                  5 tentativas erradas bloqueiam o acesso por 15 minutos. Cada login é avisado no seu Telegram.
                </p>
              </form>
            )}

            {modo === "esqueci" && (
              <form onSubmit={enviarPedidoCodigo} className="space-y-4 animate-fade-in-up">
                <Input
                  label="Usuário"
                  name="username"
                  autoComplete="username"
                  autoCapitalize="none"
                  spellCheck={false}
                  required
                  value={usuario}
                  onChange={(e) => setUsuario(e.target.value)}
                  icon={<User className="h-4 w-4" />}
                  error={erro ?? undefined}
                />
                <Button type="submit" className="w-full" isLoading={enviando}>
                  Enviar código
                </Button>
                <button
                  type="button"
                  onClick={() => trocarModo("entrar")}
                  className="inline-flex items-center gap-1.5 text-xs font-medium text-muted-foreground hover:text-foreground"
                >
                  <ArrowLeft className="h-3.5 w-3.5" /> Voltar ao login
                </button>
              </form>
            )}

            {modo === "redefinir" && (
              <form onSubmit={enviarRedefinicao} className="space-y-4 animate-fade-in-up">
                <Input
                  label="Código de 6 dígitos"
                  name="codigo"
                  inputMode="numeric"
                  autoComplete="one-time-code"
                  maxLength={6}
                  required
                  value={codigo}
                  onChange={(e) => setCodigo(e.target.value.replace(/\D/g, ""))}
                />
                <Input
                  label="Nova senha"
                  type="password"
                  name="nova-senha"
                  autoComplete="new-password"
                  minLength={10}
                  required
                  value={novaSenha}
                  onChange={(e) => setNovaSenha(e.target.value)}
                  hint="Mínimo de 10 caracteres"
                />
                <Input
                  label="Repita a nova senha"
                  type="password"
                  name="repetir-senha"
                  autoComplete="new-password"
                  required
                  value={repetirSenha}
                  onChange={(e) => setRepetirSenha(e.target.value)}
                  error={erro ?? undefined}
                />
                <Button type="submit" className="w-full" isLoading={enviando}>
                  Redefinir senha
                </Button>
                <div className="flex flex-wrap justify-between gap-2 text-xs">
                  <button type="button" onClick={() => trocarModo("esqueci")} className="font-medium text-primary hover:underline dark:text-blue-400">
                    Não recebi, pedir outro código
                  </button>
                  <button
                    type="button"
                    onClick={() => trocarModo("entrar")}
                    className="inline-flex items-center gap-1.5 text-muted-foreground hover:text-foreground"
                  >
                    <ArrowLeft className="h-3.5 w-3.5" /> Voltar ao login
                  </button>
                </div>
              </form>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
