import { cn } from "@/lib/utils";

/**
 * Crédito exigido pela licença do DropX Admin (cláusula 2): deve ficar visível, legível e com
 * link para https://datadropx.net. Ver LICENSE-DROPX.txt.
 */
export function BrandCredit({ className }: { className?: string }) {
  return (
    <p className={cn("text-xs text-muted-foreground", className)}>
      Designed &amp; developed by{" "}
      <a
        href="https://datadropx.net"
        target="_blank"
        rel="noopener"
        className="font-semibold text-brand transition-colors hover:text-brand/80 hover:underline"
      >
        DataDropX
      </a>
    </p>
  );
}

export function Footer() {
  return (
    <footer className="mt-8 flex flex-col gap-2 border-t border-border/80 pt-4 text-xs text-muted-foreground sm:flex-row sm:items-center sm:justify-between">
      <span>&copy; {new Date().getFullYear()} Pé no Chão</span>
      <BrandCredit />
    </footer>
  );
}
