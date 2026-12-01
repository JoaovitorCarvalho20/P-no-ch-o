"use client";

import { usePainel } from "@/components/layout/painel-context";
import { PageHeader } from "@/components/layout/page-header";
import { TabelaLancamentos } from "@/components/tabela-lancamentos";
import { Card, CardContent } from "@/components/ui/card";
import { fieldClass } from "@/components/ui/input";
import { Carregando, Falha, StatCard } from "@/components/ui/stat-card";
import type { Lancamento } from "@/lib/tipos";
import { useDados } from "@/lib/use-dados";
import { CATEGORIAS, cn, nomeCarteira, reais, TIPOS } from "@/lib/utils";
import { Search } from "lucide-react";
import { useMemo, useState } from "react";

function limitesDoMes(mes: string | null) {
  const base = mes ? new Date(`${mes}-01T12:00:00`) : new Date();
  const ano = base.getFullYear();
  const m = base.getMonth();
  const fim = new Date(ano, m + 1, 0).getDate();
  const mm = String(m + 1).padStart(2, "0");
  return { inicio: `${ano}-${mm}-01`, fim: `${ano}-${mm}-${String(fim).padStart(2, "0")}` };
}

function Filtro({ rotulo, valor, opcoes, mudar }: { rotulo: string; valor: string; opcoes: Record<string, string>; mudar: (v: string) => void }) {
  return (
    <label className="space-y-1.5 text-sm">
      <span className="block font-medium">{rotulo}</span>
      <select value={valor} onChange={(e) => mudar(e.target.value)} className={cn(fieldClass, "h-9 px-2")}>
        <option value="" className="bg-card">Todos</option>
        {Object.entries(opcoes).map(([k, v]) => (
          <option key={k} value={k} className="bg-card">{v}</option>
        ))}
      </select>
    </label>
  );
}

export default function LancamentosPage() {
  const { mes } = usePainel();
  const { inicio, fim } = limitesDoMes(mes);
  const { dados, erro, carregando, recarregar } = useDados<Lancamento[]>(`/api/lancamentos?inicio=${inicio}&fim=${fim}`);
  const [busca, setBusca] = useState("");
  const [tipo, setTipo] = useState("");
  const [categoria, setCategoria] = useState("");
  const [carteira, setCarteira] = useState("");

  const carteiras = useMemo(
    () => Object.fromEntries([...new Set((dados ?? []).map((l) => l.carteira))].map((c) => [c, nomeCarteira(c)])),
    [dados],
  );
  const filtrados = (dados ?? []).filter(
    (l) =>
      (!tipo || l.tipo === tipo) &&
      (!categoria || l.categoria === categoria) &&
      (!carteira || l.carteira === carteira) &&
      (!busca || (l.descricao ?? "").toLowerCase().includes(busca.toLowerCase())),
  );
  const gastosSeus = filtrados.filter((l) => l.tipo === "gasto" && l.pagador === "eu").reduce((s, l) => s + l.valor, 0);
  const porOutros = filtrados.filter((l) => l.tipo === "gasto" && l.pagador !== "eu").reduce((s, l) => s + l.valor, 0);
  const rendas = filtrados.filter((l) => l.tipo === "renda").reduce((s, l) => s + l.valor, 0);

  return (
    <>
      <PageHeader titulo="Lançamentos" descricao="tudo que o bot registrou no mês selecionado" />
      {erro && <Falha mensagem={erro} tentar={recarregar} />}
      {carregando && !dados && <Carregando />}
      {dados && (
        <div className="space-y-4">
          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <StatCard rotulo="Lançamentos" valor={String(filtrados.length)} tom="muted" />
            <StatCard rotulo="Gastos seus" valor={reais(gastosSeus)} tom="danger" />
            <StatCard rotulo="Pagos por outros" valor={reais(porOutros)} tom="info" />
            <StatCard rotulo="Rendas" valor={reais(rendas)} tom="success" />
          </div>
          <Card>
            <CardContent className="space-y-4 pt-5">
              <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
                <label className="space-y-1.5 text-sm">
                  <span className="block font-medium">Buscar</span>
                  <span className="relative block">
                    <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground" />
                    <input value={busca} onChange={(e) => setBusca(e.target.value)} placeholder="ex.: mercado" className={cn(fieldClass, "h-9 pl-9 pr-3")} />
                  </span>
                </label>
                <Filtro rotulo="Tipo" valor={tipo} opcoes={TIPOS} mudar={setTipo} />
                <Filtro rotulo="Categoria" valor={categoria} opcoes={CATEGORIAS} mudar={setCategoria} />
                <Filtro rotulo="Carteira" valor={carteira} opcoes={carteiras} mudar={setCarteira} />
              </div>
              <TabelaLancamentos itens={filtrados} />
            </CardContent>
          </Card>
        </div>
      )}
    </>
  );
}
