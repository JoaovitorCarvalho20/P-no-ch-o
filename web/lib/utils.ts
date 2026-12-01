import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

/** 92000 -> "R$ 920,00" (valores da API sempre em centavos inteiros). */
export function brl(centavos: number | null | undefined, opcoes?: { sinal?: boolean }) {
  if (centavos === null || centavos === undefined) return "—";
  const texto = new Intl.NumberFormat("pt-BR", { style: "currency", currency: "BRL" }).format(
    centavos / 100,
  );
  return opcoes?.sinal && centavos > 0 ? `+${texto}` : texto;
}

/** 92000 -> "920" (cards, como no protótipo: "valores em R$"). */
export function reais(centavos: number | null | undefined) {
  if (centavos === null || centavos === undefined) return "—";
  const temCentavos = centavos % 100 !== 0;
  return new Intl.NumberFormat("pt-BR", {
    minimumFractionDigits: temCentavos ? 2 : 0,
    maximumFractionDigits: 2,
  }).format(centavos / 100);
}

/** "2026-12-01" -> "01/12/2026" sem fuso (a data já é do dia certo). */
export function dataBR(iso: string | null | undefined) {
  if (!iso) return "—";
  const [a, m, d] = iso.slice(0, 10).split("-");
  return `${d}/${m}/${a}`;
}

export function pct(texto: string | null | undefined) {
  if (texto === null || texto === undefined) return "";
  const n = Number(texto);
  return `${n >= 0 ? "+" : ""}${n.toLocaleString("pt-BR", { maximumFractionDigits: 2 })}%`;
}

export function getInitials(name: string): string {
  return name
    .split(/[\s._-]+/)
    .filter(Boolean)
    .map((p) => p[0])
    .join("")
    .toUpperCase()
    .slice(0, 2);
}

export const CATEGORIAS: Record<string, string> = {
  alimentacao: "Alimentação",
  transporte: "Transporte",
  lazer: "Lazer",
  saude: "Saúde",
  casa: "Casa",
  educacao: "Educação",
  vestuario: "Vestuário",
  outros: "Outros",
  fixo: "Fixo",
};

export const TIPOS: Record<string, string> = {
  gasto: "Gasto",
  renda: "Renda",
  aporte: "Aplicação",
  resgate: "Resgate",
  ajuste: "Ajuste",
};

export function nomeCarteira(slug: string) {
  const conhecidas: Record<string, string> = {
    salario: "Salário",
    va_swile: "VA Swile",
    caixinha: "Caixinha",
  };
  return conhecidas[slug] ?? slug.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());
}
