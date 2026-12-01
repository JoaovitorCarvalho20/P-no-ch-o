"use client";

import { consultaMes, usePainel } from "@/components/layout/painel-context";
import { PageHeader } from "@/components/layout/page-header";
import { TabelaLancamentos } from "@/components/tabela-lancamentos";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Barra, Carregando, Falha, StatCard } from "@/components/ui/stat-card";
import type { Va } from "@/lib/tipos";
import { useDados } from "@/lib/use-dados";
import { brl, reais } from "@/lib/utils";
import { AlertTriangle, BellRing, ShoppingBasket, UtensilsCrossed } from "lucide-react";

export default function VaPage() {
  const { mes } = usePainel();
  const { dados: v, erro, carregando, recarregar } = useDados<Va>(`/api/va${consultaMes(mes)}`);
  return (
    <>
      <PageHeader titulo="VA Swile" descricao="saldo, uso no mês e alerta" />
      {erro && <Falha mensagem={erro} tentar={recarregar} />}
      {carregando && !v && <Carregando />}
      {v && (
        <div className="space-y-4">
          {v.abaixo_do_alerta && (
            <Card className="flex items-center gap-3 border-destructive/30 bg-destructive/5 p-4 text-sm">
              <AlertTriangle className="h-5 w-5 text-destructive" />
              Saldo do VA abaixo do alerta de {brl(v.alerta)}.
            </Card>
          )}
          <div className="grid gap-4 sm:grid-cols-3">
            <StatCard rotulo="Saldo" valor={reais(v.saldo)} detalhe="disponível agora" icone={UtensilsCrossed} tom={v.abaixo_do_alerta ? "danger" : "success"} destaque={v.abaixo_do_alerta ? "danger" : "success"}>
              <Barra fracao={v.recarga ? v.saldo / v.recarga : 1} tom={v.abaixo_do_alerta ? "danger" : "success"} />
            </StatCard>
            <StatCard rotulo="Usado no mês" valor={reais(v.gasto_mes)} detalhe={v.recarga ? `de ${reais(v.recarga)} de recarga` : undefined} icone={ShoppingBasket} tom="info" />
            <StatCard rotulo="Alerta" valor={reais(v.alerta ?? 0)} detalhe="avisa abaixo deste saldo" icone={BellRing} tom="warning" />
          </div>
          <p className="text-xs text-muted-foreground">Regras de validade e saque do VA não são assumidas pelo sistema: confira no app da Swile.</p>
          <Card>
            <CardHeader>
              <CardTitle>Últimos movimentos</CardTitle>
            </CardHeader>
            <CardContent>
              <TabelaLancamentos itens={v.movimentos} mostrarCarteira={false} />
            </CardContent>
          </Card>
        </div>
      )}
    </>
  );
}
