import { cn } from "@/lib/utils";
import type { LucideIcon } from "lucide-react";
import { Card } from "./card";

const tons = {
  primary: "bg-primary/10 text-primary",
  success: "bg-success/10 text-success",
  warning: "bg-warning/10 text-warning",
  danger: "bg-destructive/10 text-destructive",
  info: "bg-info/10 text-info",
  muted: "bg-muted text-muted-foreground",
} as const;

export type Tom = keyof typeof tons;

interface Props {
  rotulo: string;
  valor: string;
  detalhe?: string;
  icone?: LucideIcon;
  tom?: Tom;
  destaque?: Tom; // cor do valor
  children?: React.ReactNode;
}

const corValor: Record<Tom, string> = {
  primary: "text-primary",
  success: "text-success",
  warning: "text-warning",
  danger: "text-destructive",
  info: "text-info",
  muted: "text-foreground",
};

/** Card de indicador no estilo do DropX: rótulo, valor grande, detalhe e ícone em pílula. */
export function StatCard({ rotulo, valor, detalhe, icone: Icone, tom = "primary", destaque, children }: Props) {
  return (
    <Card className="p-5 animate-fade-in-up">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="text-2xs font-semibold uppercase tracking-wider text-muted-foreground">{rotulo}</p>
          <p className={cn("mt-2 text-2xl font-semibold tabular-nums tracking-tight", destaque && corValor[destaque])}>
            {valor}
          </p>
          {detalhe && <p className="mt-1 text-xs text-muted-foreground">{detalhe}</p>}
        </div>
        {Icone && (
          <span className={cn("flex h-10 w-10 shrink-0 items-center justify-center rounded-xl", tons[tom])}>
            <Icone className="h-5 w-5" />
          </span>
        )}
      </div>
      {children}
    </Card>
  );
}

export function Barra({ fracao, tom = "primary" }: { fracao: number; tom?: Tom }) {
  const largura = Math.max(0, Math.min(1, fracao)) * 100;
  const cor = {
    primary: "bg-primary",
    success: "bg-success",
    warning: "bg-warning",
    danger: "bg-destructive",
    info: "bg-info",
    muted: "bg-muted-foreground",
  }[tom];
  return (
    <div className="mt-3 h-2 overflow-hidden rounded-full bg-muted">
      <div className={cn("h-full rounded-full animate-progress", cor)} style={{ width: `${largura}%` }} />
    </div>
  );
}

export function Carregando() {
  return (
    <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
      {Array.from({ length: 4 }).map((_, i) => (
        <div key={i} className="h-[118px] rounded-xl bg-muted bg-[linear-gradient(90deg,transparent,rgba(255,255,255,0.08),transparent)] bg-[length:200%_100%] animate-shimmer" />
      ))}
    </div>
  );
}

export function Falha({ mensagem, tentar }: { mensagem: string; tentar?: () => void }) {
  return (
    <Card className="border-destructive/30 p-5 text-sm">
      <p className="font-medium text-destructive">Não foi possível carregar.</p>
      <p className="mt-1 text-muted-foreground">{mensagem}</p>
      {tentar && (
        <button onClick={tentar} className="mt-3 text-primary hover:underline">
          Tentar de novo
        </button>
      )}
    </Card>
  );
}
