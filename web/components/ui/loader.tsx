/** Carregamento da marca: três pegadas que se acendem em sequência. */
export function CarregandoPegadas({ texto = "Carregando" }: { texto?: string }) {
  return (
    <div role="status" className="flex flex-col items-center gap-4">
      <div className="flex gap-3">
        {[0, 1, 2].map((i) => (
          <svg
            key={i}
            viewBox="0 0 32 32"
            aria-hidden="true"
            className="h-7 w-7 animate-pegada text-primary dark:text-blue-400"
            style={{ animationDelay: `${i * 0.2}s` }}
          >
            <g fill="currentColor">
              <circle cx="9.6" cy="10.4" r="1.25" />
              <circle cx="12.3" cy="7.7" r="1.4" />
              <circle cx="15.2" cy="6.6" r="1.5" />
              <circle cx="18.1" cy="7.5" r="1.4" />
              <circle cx="20.6" cy="9.8" r="1.2" />
              <path d="M11.2 12.6C9.4 14.8 9.8 21.2 10.9 24.4C11.7 26.6 13.3 27.6 16 27.6C18.7 27.6 20.3 26.6 21.1 24.4C22.2 21.2 22.6 14.8 20.8 12.6C19.4 10.9 12.6 10.9 11.2 12.6Z" />
            </g>
          </svg>
        ))}
      </div>
      <span className="text-xs text-muted-foreground">{texto}</span>
    </div>
  );
}
