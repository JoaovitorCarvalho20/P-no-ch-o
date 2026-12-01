"use client";

import { createContext, useContext, useMemo, useState } from "react";

// Estado compartilhado do painel: menu lateral (aberto no celular / recolhido no desktop) e
// o mês selecionado. Substitui o Redux do template, que só guardava o estado do menu.
interface PainelEstado {
  menuAberto: boolean;
  setMenuAberto: (v: boolean) => void;
  recolhido: boolean;
  alternarRecolhido: () => void;
  mes: string | null; // null = mês atual (o servidor decide)
  setMes: (m: string | null) => void;
}

const Contexto = createContext<PainelEstado | null>(null);

export function PainelProvider({ children }: { children: React.ReactNode }) {
  const [menuAberto, setMenuAberto] = useState(false);
  const [recolhido, setRecolhido] = useState(false);
  const [mes, setMes] = useState<string | null>(null);
  const valor = useMemo(
    () => ({
      menuAberto,
      setMenuAberto,
      recolhido,
      alternarRecolhido: () => setRecolhido((r) => !r),
      mes,
      setMes,
    }),
    [menuAberto, recolhido, mes],
  );
  return <Contexto.Provider value={valor}>{children}</Contexto.Provider>;
}

export function usePainel() {
  const ctx = useContext(Contexto);
  if (!ctx) throw new Error("usePainel fora do PainelProvider");
  return ctx;
}

/** "?mes=AAAA-MM" para as rotas que aceitam mês (vazio = mês atual). */
export function consultaMes(mes: string | null, extra = "") {
  const partes = [mes ? `mes=${mes}` : "", extra].filter(Boolean);
  return partes.length ? `?${partes.join("&")}` : "";
}
