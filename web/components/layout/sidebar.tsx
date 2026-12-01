"use client";

import { LogoMark } from "@/components/ui/logo";
import { cn } from "@/lib/utils";
import {
  CalendarDays,
  LineChart,
  ListOrdered,
  Pin,
  UtensilsCrossed,
  Wallet,
  X,
  type LucideIcon,
} from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { usePainel } from "./painel-context";

interface Item {
  titulo: string;
  href: string;
  icone: LucideIcon;
}

const navegacao: { grupo: string; itens: Item[] }[] = [
  {
    grupo: "Visão geral",
    itens: [
      { titulo: "Mês", href: "/", icone: CalendarDays },
      { titulo: "Tendência", href: "/tendencia/", icone: LineChart },
    ],
  },
  {
    grupo: "Dinheiro",
    itens: [
      { titulo: "Investimentos", href: "/investimentos/", icone: Wallet },
      { titulo: "VA Swile", href: "/va/", icone: UtensilsCrossed },
      { titulo: "Fixos", href: "/fixos/", icone: Pin },
      { titulo: "Lançamentos", href: "/lancamentos/", icone: ListOrdered },
    ],
  },
];

function ativo(pathname: string, href: string) {
  const p = pathname.endsWith("/") ? pathname : `${pathname}/`;
  return href === "/" ? p === "/" : p.startsWith(href);
}

export function Sidebar() {
  const pathname = usePathname();
  const { menuAberto, setMenuAberto, recolhido } = usePainel();
  const fechar = () => setMenuAberto(false);

  return (
    <>
      {menuAberto && (
        <div className="fixed inset-0 z-40 bg-black/40 lg:hidden" onClick={fechar} aria-hidden="true" />
      )}
      <aside
        className={cn(
          "fixed inset-y-0 left-0 z-50 flex flex-col border-r border-sidebar-border bg-sidebar transition-all duration-200",
          "lg:relative lg:z-auto",
          recolhido ? "w-[60px]" : "w-[252px]",
          menuAberto ? "translate-x-0" : "-translate-x-full lg:translate-x-0",
        )}
      >
        <div className="flex h-[68px] items-center justify-between border-b border-sidebar-border px-4">
          <Link href="/" aria-label="Pé no Chão: início" onClick={fechar} className={cn(recolhido && "mx-auto")}>
            <LogoMark showWordmark={!recolhido} />
          </Link>
          <button
            onClick={fechar}
            className="rounded-md p-1 text-muted-foreground hover:text-foreground lg:hidden"
            aria-label="Fechar menu"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <nav className="flex-1 overflow-y-auto px-3 py-4" aria-label="Navegação principal">
          <div className="space-y-6">
            {navegacao.map((g) => (
              <div key={g.grupo}>
                {!recolhido && (
                  <p className="mb-1.5 px-3 text-2xs font-semibold uppercase tracking-widest text-muted-foreground">
                    {g.grupo}
                  </p>
                )}
                <div className="space-y-0.5">
                  {g.itens.map(({ titulo, href, icone: Icone }) => {
                    const on = ativo(pathname, href);
                    return (
                      <Link
                        key={href}
                        href={href}
                        onClick={fechar}
                        title={recolhido ? titulo : undefined}
                        aria-current={on ? "page" : undefined}
                        className={cn(
                          "flex w-full items-center gap-3 rounded-md px-3 py-[7px] text-[13px] font-medium transition-colors duration-150",
                          on
                            ? "bg-primary/8 text-primary"
                            : "text-sidebar-foreground hover:bg-sidebar-accent hover:text-foreground",
                          recolhido && "justify-center px-2",
                        )}
                      >
                        <Icone className={cn("h-4 w-4 shrink-0", on && "text-primary")} />
                        {!recolhido && <span className="flex-1 truncate">{titulo}</span>}
                      </Link>
                    );
                  })}
                </div>
              </div>
            ))}
          </div>
        </nav>
      </aside>
    </>
  );
}
