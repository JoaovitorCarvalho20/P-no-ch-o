"use client";

import { sair, usuarioAtual } from "@/lib/api";
import type { Mes } from "@/lib/tipos";
import { useDados } from "@/lib/use-dados";
import { cn, getInitials } from "@/lib/utils";
import { CalendarRange, ChevronDown, LogOut, Menu, Moon, PanelLeftClose, PanelLeftOpen, ShieldCheck, Sun } from "lucide-react";
import { useTheme } from "next-themes";
import { useEffect, useRef, useState } from "react";
import { usePainel } from "./painel-context";

const botaoAcao =
  "flex h-9 w-9 items-center justify-center rounded-lg border border-border/80 bg-background text-muted-foreground shadow-card transition-colors hover:border-primary/30 hover:bg-primary/5 hover:text-primary";

function SeletorMes() {
  const { mes, setMes } = usePainel();
  const { dados } = useDados<Mes[]>("/api/meses");
  return (
    <label className="inline-flex h-9 items-center gap-2 rounded-lg border border-border/80 bg-background px-2.5 text-sm shadow-card">
      <CalendarRange className="h-4 w-4 text-muted-foreground" aria-hidden="true" />
      <span className="sr-only">Mês</span>
      <select
        value={mes ?? dados?.[0]?.mes ?? ""}
        onChange={(e) => setMes(e.target.value === dados?.[0]?.mes ? null : e.target.value)}
        className="bg-transparent pr-1 text-sm outline-none"
      >
        {(dados ?? []).map((m) => (
          <option key={m.mes} value={m.mes} className="bg-card">
            {m.nome}
          </option>
        ))}
      </select>
    </label>
  );
}

function MenuUsuario() {
  const [aberto, setAberto] = useState(false);
  const raiz = useRef<HTMLDivElement>(null);
  const [usuario, setUsuario] = useState("");
  useEffect(() => setUsuario(usuarioAtual() ?? ""), []);
  useEffect(() => {
    if (!aberto) return;
    const fora = (e: PointerEvent) => !raiz.current?.contains(e.target as Node) && setAberto(false);
    const esc = (e: KeyboardEvent) => e.key === "Escape" && setAberto(false);
    document.addEventListener("pointerdown", fora);
    document.addEventListener("keydown", esc);
    return () => {
      document.removeEventListener("pointerdown", fora);
      document.removeEventListener("keydown", esc);
    };
  }, [aberto]);

  return (
    <div ref={raiz} className="relative ml-1">
      <button
        type="button"
        onClick={() => setAberto(!aberto)}
        aria-haspopup="menu"
        aria-expanded={aberto}
        aria-label="Menu do usuário"
        className="flex h-9 items-center gap-2 rounded-xl border border-border/80 bg-background px-1 shadow-card transition-colors hover:border-primary/30 hover:bg-primary/5 sm:px-2.5"
      >
        <span className="flex h-7 w-7 items-center justify-center rounded-lg bg-gradient-to-br from-primary to-teal-500 text-2xs font-bold text-white">
          {getInitials(usuario || "?")}
        </span>
        <span className="hidden text-left md:block">
          <span className="block text-xs font-semibold leading-none">{usuario}</span>
          <span className="mt-0.5 flex items-center gap-1 text-2xs text-muted-foreground">
            <ShieldCheck className="h-3 w-3 text-success" />
            dono
          </span>
        </span>
        <ChevronDown className={cn("hidden h-3.5 w-3.5 text-muted-foreground transition-transform sm:block", aberto && "rotate-180")} />
      </button>
      {aberto && (
        <div role="menu" className="absolute right-0 top-full z-50 mt-2 w-52 rounded-xl border border-border bg-card p-1.5 shadow-dropdown">
          <button
            role="menuitem"
            onClick={() => sair()}
            className="flex w-full items-center gap-2.5 rounded-md px-2.5 py-2 text-sm text-destructive transition-colors hover:bg-destructive/10"
          >
            <LogOut className="h-4 w-4" />
            Sair
          </button>
        </div>
      )}
    </div>
  );
}

export function Header() {
  const { setMenuAberto, recolhido, alternarRecolhido } = usePainel();
  const { resolvedTheme, setTheme } = useTheme();
  return (
    <header className="sticky top-0 z-30 border-b border-border/80 bg-card/95 px-4 backdrop-blur supports-[backdrop-filter]:bg-card/85 lg:px-5">
      <div className="flex h-[68px] items-center gap-3">
        <button onClick={() => setMenuAberto(true)} className={cn(botaoAcao, "lg:hidden")} aria-label="Abrir menu">
          <Menu className="h-5 w-5" />
        </button>
        <button
          onClick={alternarRecolhido}
          className={cn(botaoAcao, "hidden lg:flex")}
          aria-label={recolhido ? "Expandir menu" : "Recolher menu"}
        >
          {recolhido ? <PanelLeftOpen className="h-4 w-4" /> : <PanelLeftClose className="h-4 w-4" />}
        </button>
        <div className="flex-1">
          <SeletorMes />
        </div>
        <div className="flex items-center gap-2">
          <button
            onClick={() => setTheme(resolvedTheme === "dark" ? "light" : "dark")}
            className={botaoAcao}
            aria-label="Alternar tema"
          >
            <Sun className="hidden h-4 w-4 dark:block" />
            <Moon className="h-4 w-4 dark:hidden" />
          </button>
          <MenuUsuario />
        </div>
      </div>
    </header>
  );
}
