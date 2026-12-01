"use client";

import { GraficoTendencia } from "@/components/grafico-tendencia";
import { consultaMes, usePainel } from "@/components/layout/painel-context";
import { PageHeader } from "@/components/layout/page-header";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Carregando, Falha, StatCard } from "@/components/ui/stat-card";
import { axisTick, chartColors, tooltipProps } from "@/lib/chart-theme";
import type { Tendencia } from "@/lib/tipos";
import { useDados } from "@/lib/use-dados";
import { brl, CATEGORIAS, cn, reais } from "@/lib/utils";
import { useState } from "react";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

export default function TendenciaPage() {
  const { mes } = usePainel();
  const [n, setN] = useState(6);
  const { dados: t, erro, carregando, recarregar } = useDados<Tendencia>(`/api/tendencia${consultaMes(mes, `n=${n}`)}`);
  const comGasto = t?.meses.filter((m) => m.valor > 0) ?? [];
  const media = comGasto.length ? Math.floor(comGasto.reduce((s, m) => s + m.valor, 0) / comGasto.length) : 0;
  const atual = t?.meses.at(-1)?.valor ?? 0;
  const categorias = (t?.categorias ?? []).map((c) => ({ ...c, nome: CATEGORIAS[c.categoria] ?? c.categoria, valor: c.atual / 100 }));

  return (
    <>
      <PageHeader
        titulo="Tendência"
        descricao="gastos variáveis do salário e por categoria"
        acoes={
          <div className="flex rounded-lg border border-border bg-background p-0.5 shadow-card">
            {[3, 6, 12].map((op) => (
              <button
                key={op}
                onClick={() => setN(op)}
                className={cn("rounded-md px-3 py-1 text-xs font-medium transition-colors", n === op ? "bg-primary text-primary-foreground" : "text-muted-foreground hover:text-foreground")}
              >
                {op} meses
              </button>
            ))}
          </div>
        }
      />
      {erro && <Falha mensagem={erro} tentar={recarregar} />}
      {carregando && !t && <Carregando />}
      {t && (
        <div className="space-y-4">
          <div className="grid gap-4 sm:grid-cols-3">
            <StatCard rotulo="Este mês" valor={reais(atual)} destaque={atual > t.limite ? "danger" : undefined} />
            <StatCard rotulo="Média do período" valor={reais(media)} detalhe="meses com gastos" tom="info" />
            <StatCard rotulo="Limite" valor={reais(t.limite)} detalhe="sem comprometer o aporte" tom="warning" />
          </div>
          <Card>
            <CardHeader>
              <CardTitle>Gasto variável por mês</CardTitle>
              <CardDescription>barras vermelhas passaram do limite</CardDescription>
            </CardHeader>
            <CardContent>
              <GraficoTendencia meses={t.meses} limite={t.limite} altura={280} />
            </CardContent>
          </Card>
          <div className="grid gap-4 lg:grid-cols-2">
            <Card>
              <CardHeader>
                <CardTitle>Por categoria (salário + VA)</CardTitle>
              </CardHeader>
              <CardContent>
                {categorias.length === 0 ? (
                  <p className="text-sm text-muted-foreground">Sem gastos variáveis neste mês.</p>
                ) : (
                  <ResponsiveContainer width="100%" height={Math.max(160, categorias.length * 40)}>
                    <BarChart data={categorias} layout="vertical" margin={{ left: 8, right: 16 }}>
                      <CartesianGrid horizontal={false} stroke="var(--border)" strokeDasharray="3 3" />
                      <XAxis type="number" tick={axisTick} axisLine={false} tickLine={false} />
                      <YAxis type="category" dataKey="nome" tick={axisTick} axisLine={false} tickLine={false} width={90} />
                      <Tooltip {...tooltipProps} formatter={(_, __, item) => [brl(item.payload.atual), "Este mês"]} />
                      <Bar dataKey="valor" fill={chartColors.primary} radius={[0, 6, 6, 0]} maxBarSize={22} />
                    </BarChart>
                  </ResponsiveContainer>
                )}
              </CardContent>
            </Card>
            <Card>
              <CardHeader>
                <CardTitle>Comparação com a média de 3 meses</CardTitle>
              </CardHeader>
              <CardContent>
                <table className="data-table w-full text-sm">
                  <thead>
                    <tr className="border-b border-border text-muted-foreground">
                      <th className="py-2 text-left">Categoria</th>
                      <th className="py-2 text-right">Este mês</th>
                      <th className="py-2 text-right">Média</th>
                      <th className="py-2 text-right">Diferença</th>
                    </tr>
                  </thead>
                  <tbody>
                    {t.categorias.map((c) => {
                      const d = c.atual - c.media;
                      return (
                        <tr key={c.categoria} className="border-b border-border/70">
                          <td className="py-2">{CATEGORIAS[c.categoria] ?? c.categoria}</td>
                          <td className="py-2 text-right tabular-nums">{reais(c.atual)}</td>
                          <td className="py-2 text-right tabular-nums">{reais(c.media)}</td>
                          <td className={cn("py-2 text-right tabular-nums", d > 0 ? "text-destructive" : d < 0 ? "text-success" : "text-muted-foreground")}>
                            {d === 0 ? "=" : `${d > 0 ? "+" : ""}${reais(d)}`}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </CardContent>
            </Card>
          </div>
        </div>
      )}
    </>
  );
}
