import { cn } from "@/lib/utils";

/** Marca do Pé no Chão: uma planta de pé em azul sobre fundo branco, sem gradiente. */
export function LogoMark({ className, showWordmark = true }: { className?: string; showWordmark?: boolean }) {
  return (
    <div className={cn("flex items-center gap-2.5", className)}>
      <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-white shadow-card ring-1 ring-black/10">
        <svg viewBox="0 0 32 32" className="h-6 w-6" aria-hidden="true">
          <g fill="#1e3a8a">
            <circle cx="9.6" cy="10.4" r="1.25" />
            <circle cx="12.3" cy="7.7" r="1.4" />
            <circle cx="15.2" cy="6.6" r="1.5" />
            <circle cx="18.1" cy="7.5" r="1.4" />
            <circle cx="20.6" cy="9.8" r="1.2" />
            <path d="M11.2 12.6C9.4 14.8 9.8 21.2 10.9 24.4C11.7 26.6 13.3 27.6 16 27.6C18.7 27.6 20.3 26.6 21.1 24.4C22.2 21.2 22.6 14.8 20.8 12.6C19.4 10.9 12.6 10.9 11.2 12.6Z" />
          </g>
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
