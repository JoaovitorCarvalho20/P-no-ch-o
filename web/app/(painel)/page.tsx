"use client";

import { GraficoTendencia } from "@/components/grafico-tendencia";
import { consultaMes, usePainel } from "@/components/layout/painel-context";
import { PageHeader } from "@/components/layout/page-header";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Barra, Carregando, Falha, StatCard, type Tom } from "@/components/ui/stat-card";
import type { Resumo, Tendencia } from "@/lib/tipos";
import { useDados } from "@/lib/use-dados";
import { reais } from "@/lib/utils";
import { AlertTriangle, Banknote, Gauge, PiggyBank, Receipt, Sparkles } from "lucide-react";

function tomFolga(folga: number, renda: number): Tom {
  if (folga < 0) return "danger";
  return folga < renda / 5 ? "warning" : "success";
}

export default function MesPage() {
  const { mes } = usePainel();
  const { dados: r, erro, carregando, recarregar } = useDados<Resumo>(`/api/resumo${consultaMes(mes)}`);
  const { dados: t } = useDados<Tendencia>(`/api/tendencia${consultaMes(mes, "n=4")}`);

  return (
    <>
      <PageHeader titulo="Meu mês" descricao={r ? `${r.nome_mes} · valores em R$` : "valores em R$"} />
      {erro && <Falha mensagem={erro} tentar={recarregar} />}
      {carregando && !r && <Carregando />}
      {r && (
        <div className="space-y-4">
          {r.alerta_folga_negativa && (
            <Card className="flex items-center gap-3 border-destructive/30 bg-destructive/5 p-4 text-sm">
              <AlertTriangle className="h-5 w-5 text-destructive" />
              A folga ficou negativa: o aporte possível foi reduzido.
            </Card>
          )}

          <div className="grid gap-4 stagger sm:grid-cols-2 xl:grid-cols-5">
            <StatCard rotulo="Salário líquido" valor={reais(r.renda)} detalhe={r.renda_prevista ? "previsto" : "recebido"} icone={Banknote} />
            <StatCard rotulo="Gastos fixos" valor={reais(r.fixos)} detalhe={r.nomes_fixos.join(", ")} icone={Receipt} tom="info" />
            <StatCard rotulo="Pode investir" valor={reais(r.pode_investir)} detalhe="meta de aporte do mês" icone={PiggyBank} tom="success" destaque="success" />
            <StatCard
              rotulo="Folga do mês"
              valor={reais(r.folga)}
              detalhe="para lazer e imprevistos"
              icone={Sparkles}
              tom={tomFolga(r.folga, r.renda)}
              destaque={tomFolga(r.folga, r.renda)}
            />
            {r.ritmo_diario !== null && (
              <StatCard
                rotulo="Ritmo diário"
                valor={reais(r.ritmo_diario)}
                detalhe={`${r.dias_restantes} dias restantes`}
                icone={Gauge}
                tom={r.ritmo_diario < 0 ? "danger" : "primary"}
                destaque={r.ritmo_diario < 0 ? "danger" : undefined}
              />
            )}
          </div>

          <div className="grid gap-4 lg:grid-cols-3">
            {r.meta && (
              <Card className="lg:col-span-2">
                <CardHeader>
                  <CardTitle>Meta da caixinha</CardTitle>
                  <CardDescription>até {r.meta.data_alvo.split("-").reverse().join("/")} · inclui o rendimento do CDI</CardDescription>
                </CardHeader>
                <CardContent>
                  <div className="flex flex-wrap items-baseline justify-between gap-2">
                    <p>
                      <span className="text-3xl font-semibold tabular-nums">{reais(r.meta.saldo)}</span>{" "}
                      <span className="text-sm text-muted-foreground">de {reais(r.meta.alvo)}</span>
                    </p>
                    <p className="text-sm text-muted-foreground">
                      faltam {reais(r.meta.falta)} · ~{reais(r.aporte_planejado)} por mês
                    </p>
                  </div>
                  <Barra fracao={r.meta.saldo / r.meta.alvo} />
                  <p className="mt-3 text-xs text-muted-foreground">
                    {r.meta.previsao
                      ? `Aportando ${reais(r.meta.previsao.ritmo_mensal)} por mês, a meta fecha em ${r.meta.previsao.nome_mes.toLowerCase()}.`
                      : "Meta atingida. 🎉"}
                  </p>
                </CardContent>
              </Card>
            )}
            <StatCard
              rotulo="VA Swile"
              valor={reais(r.va.saldo)}
              detalhe={r.va.recarga ? `saldo atual · de ${reais(r.va.recarga)} mensais` : "saldo atual"}
              tom={r.va.abaixo_do_alerta ? "danger" : "success"}
            >
              <Barra fracao={r.va.recarga ? r.va.saldo / r.va.recarga : 1} tom={r.va.abaixo_do_alerta ? "danger" : "success"} />
              <p className="mt-3 text-xs text-muted-foreground">
                {r.va.abaixo_do_alerta ? "Saldo abaixo do alerta: segure os gastos no VA." : "Use no mercado e restaurante para não tirar do salário."}
              </p>
            </StatCard>
          </div>

          <div className="grid gap-4 lg:grid-cols-3">
            <Card>
              <CardHeader>
                <CardTitle>Como o salário é distribuído</CardTitle>
              </CardHeader>
              <CardContent>
                <table className="w-full text-sm">
                  <tbody>
                    {r.distribuicao.map((l) => (
                      <tr key={l.rotulo} className="border-b border-border/70">
                        <td className="py-2">{l.rotulo}</td>
                        <td className="py-2 text-right tabular-nums">{l.valor >= 0 ? reais(l.valor) : `− ${reais(-l.valor)}`}</td>
                      </tr>
                    ))}
                    <tr>
                      <td className="pt-3 font-semibold">Sobra para lazer e imprevistos</td>
                      <td className={`pt-3 text-right font-semibold tabular-nums ${r.folga < 0 ? "text-destructive" : "text-success"}`}>{reais(r.folga)}</td>
                    </tr>
                  </tbody>
                </table>
              </CardContent>
            </Card>
            <Card className="lg:col-span-2">
              <CardHeader>
                <CardTitle>Gasto variável</CardTitle>
                <CardDescription>
                  {reais(r.gastos_variaveis)} no mês · previsto {reais(r.variavel_previsto)} · limite {reais(r.limite_variavel)}
                </CardDescription>
              </CardHeader>
              <CardContent>{t && <GraficoTendencia meses={t.meses} limite={t.limite} />}</CardContent>
            </Card>
          </div>
        </div>
      )}
    </>
  );
}
