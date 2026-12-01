"use client";

import { PageHeader } from "@/components/layout/page-header";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Barra, Carregando, Falha, StatCard } from "@/components/ui/stat-card";
import { chartColors, tooltipProps } from "@/lib/chart-theme";
import type { Investimentos, Posicao, Resumo } from "@/lib/tipos";
import { useDados } from "@/lib/use-dados";
import { brl, cn, dataBR, pct, reais } from "@/lib/utils";
import { Bitcoin, Landmark, LineChart as IconeLinha, PiggyBank, TrendingUp, Wallet } from "lucide-react";
import { Cell, Pie, PieChart, ResponsiveContainer, Tooltip } from "recharts";

const ICONE = { cdi: PiggyBank, tesouro: Landmark, cripto: Bitcoin };
const CORES = [chartColors.primary, chartColors.success, chartColors.warning, chartColors.violet, chartColors.pink, chartColors.info];

function detalhe(p: Posicao) {
  if (p.tipo === "cdi" && p.percentual_cdi) return `${p.percentual_cdi}% do CDI`;
  if (p.quantidade) return `${Number(p.quantidade).toLocaleString("pt-BR", { maximumFractionDigits: 8 })} un.`;
  return "";
}

export default function InvestimentosPage() {
  const { dados: inv, erro, carregando, recarregar } = useDados<Investimentos>("/api/investimentos");
  const { dados: r } = useDados<Resumo>("/api/resumo");
  const posicoes = inv?.posicoes ?? [];
  const bruto = posicoes.reduce((s, p) => s + p.valor_bruto, 0);
  const aplicado = posicoes.reduce((s, p) => s + p.investido, 0);
  const liquido = posicoes.reduce((s, p) => s + p.valor_liquido, 0);

  return (
    <>
      <PageHeader titulo="Investimentos" descricao="rendimento calculado com índices e cotações oficiais" />
      {erro && <Falha mensagem={erro} tentar={recarregar} />}
      {carregando && !inv && <Carregando />}
      {inv && (
        <div className="space-y-4">
          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <StatCard rotulo="Patrimônio" valor={reais(bruto)} detalhe={`líquido estimado ${reais(liquido)}`} icone={Wallet} />
            <StatCard rotulo="Aplicado" valor={reais(aplicado)} icone={IconeLinha} tom="info" />
            <StatCard rotulo="Rendimento" valor={reais(bruto - aplicado)} icone={TrendingUp} tom={bruto >= aplicado ? "success" : "danger"} destaque={bruto >= aplicado ? "success" : "danger"} />
            <StatCard
              rotulo="CDI"
              valor={inv.cdi_anual ? `${Number(inv.cdi_anual.taxa).toLocaleString("pt-BR")}% a.a.` : "—"}
              detalhe={inv.cdi_anual ? `dado de ${dataBR(inv.cdi_anual.data)}` : "aguardando o Banco Central"}
              icone={Landmark}
              tom="warning"
            />
          </div>

          <div className="grid gap-4 lg:grid-cols-3">
            {r?.meta && (
              <Card className="lg:col-span-2">
                <CardHeader>
                  <CardTitle>{r.meta.nome}</CardTitle>
                  <CardDescription>até {dataBR(r.meta.data_alvo)} · inclui o rendimento</CardDescription>
                </CardHeader>
                <CardContent>
                  <div className="flex flex-wrap items-baseline justify-between gap-2">
                    <p>
                      <span className="text-3xl font-semibold tabular-nums">{reais(r.meta.saldo)}</span>{" "}
                      <span className="text-sm text-muted-foreground">de {reais(r.meta.alvo)}</span>
                    </p>
                    <p className="text-sm font-medium">{Math.floor((r.meta.saldo * 100) / r.meta.alvo)}%</p>
                  </div>
                  <Barra fracao={r.meta.saldo / r.meta.alvo} tom="success" />
                  <div className="mt-4 grid grid-cols-2 gap-3 text-sm sm:grid-cols-4">
                    <div><p className="text-xs text-muted-foreground">Falta</p><p className="font-medium tabular-nums">{reais(r.meta.falta)}</p></div>
                    <div><p className="text-xs text-muted-foreground">Aporte do mês</p><p className="font-medium tabular-nums">{reais(r.aporte_planejado)}</p></div>
                    <div><p className="text-xs text-muted-foreground">Aportado</p><p className="font-medium tabular-nums">{reais(r.aporte_realizado)}</p></div>
                    <div><p className="text-xs text-muted-foreground">Previsão</p><p className="font-medium">{r.meta.previsao?.nome_mes ?? "batida"}</p></div>
                  </div>
                </CardContent>
              </Card>
            )}
            <Card>
              <CardHeader>
                <CardTitle>Divisão da carteira</CardTitle>
              </CardHeader>
              <CardContent>
                {bruto > 0 ? (
                  <>
                    <ResponsiveContainer width="100%" height={180}>
                      <PieChart>
                        <Pie data={posicoes.map((p) => ({ nome: p.nome, valor: p.valor_bruto }))} dataKey="valor" nameKey="nome" innerRadius={50} outerRadius={80} paddingAngle={2} stroke="none">
                          {posicoes.map((p, i) => (
                            <Cell key={p.carteira} fill={CORES[i % CORES.length]} />
                          ))}
                        </Pie>
                        <Tooltip {...tooltipProps} formatter={(v, nome) => [brl(Number(v)), String(nome)]} />
                      </PieChart>
                    </ResponsiveContainer>
                    <ul className="mt-2 space-y-1.5 text-sm">
                      {posicoes.map((p, i) => (
                        <li key={p.carteira} className="flex items-center justify-between gap-2">
                          <span className="flex items-center gap-2"><span className="h-2.5 w-2.5 rounded-full" style={{ background: CORES[i % CORES.length] }} />{p.nome}</span>
                          <span className="tabular-nums text-muted-foreground">{Math.round((p.valor_bruto * 100) / bruto)}%</span>
                        </li>
                      ))}
                    </ul>
                  </>
                ) : (
                  <p className="text-sm text-muted-foreground">Sem saldo investido.</p>
                )}
              </CardContent>
            </Card>
          </div>

          <Card>
            <CardHeader>
              <CardTitle>Posição por ativo</CardTitle>
              <CardDescription>IR estimado pela tabela regressiva (22,5% a 15%); cripto sem IR estimado</CardDescription>
            </CardHeader>
            <CardContent className="space-y-3">
              {posicoes.length === 0 && (
                <p className="text-sm text-muted-foreground">Nenhum investimento. Pelo bot: /investi caixinha 500 · /investi tesouro selic 2029 1000 · /investi btc 200</p>
              )}
              {posicoes.map((p) => {
                const Icone = ICONE[p.tipo];
                return (
                  <div key={p.carteira} className="flex flex-col gap-3 rounded-lg border border-border p-4 sm:flex-row sm:items-center">
                    <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-primary/10 text-primary">
                      <Icone className="h-5 w-5" />
                    </span>
                    <div className="min-w-0 flex-1">
                      <p className="font-medium">{p.nome} <span className="text-xs font-normal text-muted-foreground">{detalhe(p)}</span></p>
                      <p className="text-xs text-muted-foreground">
                        aplicado {brl(p.investido)}
                        {p.ir_estimado > 0 && ` · IR estimado ${brl(p.ir_estimado)}`}
                        {p.referencia && p.tipo !== "cdi" && ` · cotação de ${dataBR(p.referencia)}`}
                      </p>
                      {p.avisos.map((a) => <Badge key={a} variant="warning" className="mt-1">{a}</Badge>)}
                    </div>
                    <div className="text-left sm:text-right">
                      <p className="text-lg font-semibold tabular-nums">{brl(p.valor_bruto)}</p>
                      <p className={cn("text-xs tabular-nums", p.rendimento >= 0 ? "text-success" : "text-destructive")}>
                        {brl(p.rendimento, { sinal: true })} {pct(p.rendimento_pct)}
                      </p>
                    </div>
                  </div>
                );
              })}
            </CardContent>
          </Card>
        </div>
      )}
    </>
  );
}
