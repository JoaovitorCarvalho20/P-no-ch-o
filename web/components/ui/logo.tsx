import { cn } from "@/lib/utils";

/** Marca do Pé no Chão: um "pé" estilizado sobre a linha do chão, no tom primário do tema. */
export function LogoMark({ className, showWordmark = true }: { className?: string; showWordmark?: boolean }) {
  return (
    <div className={cn("flex items-center gap-2.5", className)}>
      <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-gradient-to-br from-primary to-teal-500 text-white shadow-card">
        <svg viewBox="0 0 24 24" className="h-5 w-5" fill="none" aria-hidden="true">
          <path
            d="M9.5 3.5c1.9 0 3 1.7 3 4.2 0 2.2-.8 3.8-.8 5.6 0 1.4.9 2.3.9 3.6 0 1.6-1.3 2.6-3.1 2.6S6.4 18.4 6.4 16c0-2.6 1.1-4.6 1.1-7.4 0-3.1.4-5.1 2-5.1Z"
            fill="currentColor"
          />
          <circle cx="15.4" cy="4.6" r="1.3" fill="currentColor" />
          <circle cx="17.6" cy="7.2" r="1.1" fill="currentColor" />
          <path d="M3 21h18" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" />
        </svg>
      </span>
      {showWordmark && (
        <div className="min-w-0">
          <p className="truncate text-[15px] font-bold leading-none text-foreground">Pé no Chão</p>
          <p className="mt-1 truncate text-2xs font-semibold uppercase tracking-[0.18em] text-muted-foreground">
            finanças pessoais
          </p>
        </div>
      )}
    </div>
  );
}
