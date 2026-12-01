"use client";

import { BrandCredit } from "@/components/layout/footer";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { LogoMark } from "@/components/ui/logo";
import { entrar, ErroApi, tokenAtual } from "@/lib/api";
import { Lock, User } from "lucide-react";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

export default function LoginPage() {
  const router = useRouter();
  const [usuario, setUsuario] = useState("");
  const [senha, setSenha] = useState("");
  const [erro, setErro] = useState<string | null>(null);
  const [enviando, setEnviando] = useState(false);

  useEffect(() => {
    if (tokenAtual()) router.replace("/");
  }, [router]);

  async function enviar(e: React.FormEvent) {
    e.preventDefault();
    setErro(null);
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

  return (
    <div className="flex min-h-screen flex-col bg-background">
      <div className="grid flex-1 lg:grid-cols-2">
        <div className="relative hidden flex-col justify-between overflow-hidden bg-primary p-10 text-primary-foreground lg:flex">
          <div className="absolute -right-24 -top-24 h-80 w-80 rounded-full bg-white/10" aria-hidden="true" />
          <div className="absolute -bottom-32 -left-16 h-96 w-96 rounded-full bg-white/5" aria-hidden="true" />
          <LogoMark className="relative [&_p]:text-primary-foreground [&_p+p]:text-primary-foreground/70" />
          <div className="relative max-w-md">
            <h2 className="text-3xl font-bold leading-tight">Seu dinheiro, com os pés no chão.</h2>
            <p className="mt-3 text-primary-foreground/80">
              Folga do mês, fixos, VA, caixinha e investimentos num lugar só, alimentado pelo seu bot do
              Telegram.
            </p>
          </div>
          <p className="relative text-xs text-primary-foreground/60">Acesso restrito ao dono.</p>
        </div>

        <div className="flex items-center justify-center p-6 sm:p-10">
          <form onSubmit={enviar} className="w-full max-w-sm space-y-6 animate-fade-in-up">
            <LogoMark className="lg:hidden" />
            <div>
              <h1 className="text-2xl font-bold">Entrar</h1>
              <p className="mt-1 text-sm text-muted-foreground">Use o usuário e a senha do painel.</p>
            </div>
            <div className="space-y-4">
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
              <Button type="submit" className="w-full" isLoading={enviando}>
                Entrar
              </Button>
            </div>
            <p className="text-xs text-muted-foreground">
              5 tentativas erradas bloqueiam o acesso por 15 minutos. Cada login é avisado no seu Telegram.
            </p>
          </form>
        </div>
      </div>
      <footer className="flex justify-center px-4 py-4">
        <BrandCredit />
      </footer>
    </div>
  );
}
