"use client";

import { Badge } from "@/components/ui/badge";
import { tokenAtual } from "@/lib/api";
import type { Lancamento } from "@/lib/tipos";
import { brl, CATEGORIAS, dataBR, nomeCarteira, TIPOS } from "@/lib/utils";
import { Paperclip } from "lucide-react";
import { toast } from "sonner";

async function baixarComprovante(l: Lancamento) {
  // download autenticado: busca com o token e entrega o arquivo ao navegador
  const r = await fetch(`/api/comprovantes/${l.id}`, { headers: { Authorization: `Bearer ${tokenAtual() ?? ""}` } });
  if (!r.ok) {
    toast.error("Comprovante não encontrado.");
    return;
  }
  const url = URL.createObjectURL(await r.blob());
  window.open(url, "_blank", "noopener");
  setTimeout(() => URL.revokeObjectURL(url), 60_000);
}

const corTipo: Record<string, "default" | "success" | "info" | "warning" | "secondary"> = {
  gasto: "secondary",
  renda: "success",
  aporte: "info",
  resgate: "warning",
};

export function TabelaLancamentos({ itens, mostrarCarteira = true }: { itens: Lancamento[]; mostrarCarteira?: boolean }) {
  if (itens.length === 0) return <p className="py-6 text-center text-sm text-muted-foreground">Nenhum lançamento.</p>;
  return (
    <div className="overflow-x-auto">
      <table className="data-table w-full min-w-[640px] text-sm">
        <thead>
          <tr className="border-b border-border text-muted-foreground">
            <th className="py-2 pr-3 text-left">Data</th>
            <th className="py-2 pr-3 text-left">Descrição</th>
            <th className="py-2 pr-3 text-left">Categoria</th>
            {mostrarCarteira && <th className="py-2 pr-3 text-left">Carteira</th>}
            <th className="py-2 pr-3 text-left">Tipo</th>
            <th className="py-2 text-right">Valor</th>
          </tr>
        </thead>
        <tbody>
          {itens.map((l) => (
            <tr key={l.id} className="border-b border-border/70 hover:bg-muted/40">
              <td className="whitespace-nowrap py-2.5 pr-3 tabular-nums text-muted-foreground">{dataBR(l.data)}</td>
              <td className="py-2.5 pr-3">
                <span className="flex items-center gap-2">
                  {l.descricao || "—"}
                  {l.pagador !== "eu" && <Badge variant="outline">pago por {l.pagador}</Badge>}
                  {l.tem_comprovante && (
                    <button onClick={() => baixarComprovante(l)} className="text-primary hover:text-primary-600" aria-label="Abrir comprovante" title="Abrir comprovante">
                      <Paperclip className="h-3.5 w-3.5" />
                    </button>
                  )}
                </span>
              </td>
              <td className="py-2.5 pr-3">{l.categoria ? (CATEGORIAS[l.categoria] ?? l.categoria) : "—"}</td>
              {mostrarCarteira && <td className="py-2.5 pr-3">{nomeCarteira(l.carteira)}</td>}
              <td className="py-2.5 pr-3">
                <Badge variant={corTipo[l.tipo] ?? "secondary"}>{TIPOS[l.tipo] ?? l.tipo}</Badge>
              </td>
              <td className="whitespace-nowrap py-2.5 text-right font-medium tabular-nums">{brl(l.valor)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
