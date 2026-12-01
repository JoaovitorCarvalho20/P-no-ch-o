"use client";

import { PageHeader } from "@/components/layout/page-header";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Carregando, Falha, StatCard } from "@/components/ui/stat-card";
import { api, ErroApi } from "@/lib/api";
import type { FixoCadastro, FixoDoMes, Fixos } from "@/lib/tipos";
import { useDados } from "@/lib/use-dados";
import { brl, dataBR, reais } from "@/lib/utils";
import { CheckCircle2, Mail, Pencil, Plus, Receipt, Timer, X } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

const STATUS: Record<FixoDoMes["status"], { rotulo: string; variante: "warning" | "success" | "info" | "danger" }> = {
  pendente: { rotulo: "pendente", variante: "warning" },
  pago: { rotulo: "pago", variante: "success" },
  pago_outro: { rotulo: "pago por outro", variante: "info" },
  atrasado: { rotulo: "atrasado", variante: "danger" },
};

function paraReais(centavos: number) {
  return (centavos / 100).toFixed(2).replace(".", ",");
}

function Formulario({ fixo, aoSalvar, aoCancelar }: { fixo?: FixoCadastro; aoSalvar: () => void; aoCancelar: () => void }) {
  const [nome, setNome] = useState(fixo?.nome ?? "");
  const [total, setTotal] = useState(fixo ? paraReais(fixo.valor_total) : "");
  const [empresa, setEmpresa] = useState(fixo ? paraReais(fixo.parte_empresa) : "0");
  const [dia, setDia] = useState(fixo?.dia_vencimento?.toString() ?? "1");
  const [pagador, setPagador] = useState(fixo?.eventual_pagador ?? "");
  const [ativo, setAtivo] = useState(fixo?.ativo ?? true);
  const [salvando, setSalvando] = useState(false);

  async function salvar(e: React.FormEvent) {
    e.preventDefault();
    setSalvando(true);
    const corpo = {
      nome,
      valor_total: total,
      parte_empresa: empresa || "0",
      dia_vencimento: dia ? Number(dia) : null,
      eventual_pagador: pagador || null,
      ativo,
    };
    try {
      if (fixo) await api.put(`/api/fixos/${fixo.id}`, corpo);
      else await api.post("/api/fixos", corpo);
      toast.success("Fixo salvo");
      aoSalvar();
    } catch (err) {
      toast.error(err instanceof ErroApi ? err.message : "Falha ao salvar");
    } finally {
      setSalvando(false);
    }
  }

  return (
    <form onSubmit={salvar} className="grid gap-3 rounded-lg border border-border bg-muted/30 p-4 sm:grid-cols-2 lg:grid-cols-6">
      <div className="lg:col-span-2"><Input label="Nome" required value={nome} onChange={(e) => setNome(e.target.value)} /></div>
      <Input label="Valor total (R$)" required inputMode="decimal" placeholder="120,00" value={total} onChange={(e) => setTotal(e.target.value)} />
      <Input label="Parte da empresa" inputMode="decimal" value={empresa} onChange={(e) => setEmpresa(e.target.value)} />
      <Input label="Vencimento (dia)" type="number" min={1} max={31} value={dia} onChange={(e) => setDia(e.target.value)} hint="vazio = sem vencimento" />
      <Input label="Pagador eventual" placeholder="ex.: pai" value={pagador} onChange={(e) => setPagador(e.target.value)} />
      <label className="flex items-center gap-2 text-sm sm:col-span-2 lg:col-span-6">
        <input type="checkbox" checked={ativo} onChange={(e) => setAtivo(e.target.checked)} /> Ativo
      </label>
      <div className="flex gap-2 sm:col-span-2 lg:col-span-6">
        <Button type="submit" isLoading={salvando}>Salvar</Button>
        <Button type="button" variant="outline" onClick={aoCancelar}><X className="h-4 w-4" />Cancelar</Button>
      </div>
    </form>
  );
}

export default function FixosPage() {
  const { dados: f, erro, carregando, recarregar } = useDados<Fixos>("/api/fixos");
  const [editando, setEditando] = useState<number | "novo" | null>(null);
  const [ocupado, setOcupado] = useState<number | null>(null);

  async function acao(fixo: FixoDoMes, tipo: "pagar" | "reembolso") {
    setOcupado(fixo.id);
    try {
      await api.post(`/api/fixos/${fixo.id}/${tipo}`);
      toast.success(tipo === "pagar" ? `${fixo.nome} pago` : "Comprovante marcado como enviado");
      recarregar();
    } catch (err) {
      toast.error(err instanceof ErroApi ? err.message : "Falha");
    } finally {
      setOcupado(null);
    }
  }

  const doMes = f?.do_mes ?? [];
  const suaParte = doMes.filter((x) => x.status !== "pago_outro").reduce((s, x) => s + x.custo_meu, 0);
  const falta = doMes.filter((x) => x.status === "pendente" || x.status === "atrasado").reduce((s, x) => s + x.custo_meu, 0);

  return (
    <>
      <PageHeader titulo="Fixos" descricao={f ? `${f.nome_mes} · valores em R$` : undefined} />
      {erro && <Falha mensagem={erro} tentar={recarregar} />}
      {carregando && !f && <Carregando />}
      {f && (
        <div className="space-y-4">
          <div className="grid gap-4 sm:grid-cols-2">
            <StatCard rotulo="Sua parte no mês" valor={reais(suaParte)} icone={Receipt} />
            <StatCard rotulo="Falta pagar" valor={reais(falta)} icone={falta ? Timer : CheckCircle2} tom={falta ? "warning" : "success"} destaque={falta ? "warning" : "success"} />
          </div>

          <Card>
            <CardHeader>
              <CardTitle>Status do mês</CardTitle>
            </CardHeader>
            <CardContent className="divide-y divide-border">
              {doMes.map((x) => (
                <div key={x.id} className="flex flex-wrap items-center gap-3 py-3">
                  <div className="min-w-0 flex-1">
                    <p className="font-medium">
                      {x.nome} <span className="tabular-nums text-muted-foreground">· {brl(x.custo_meu)}</span>
                    </p>
                    <p className="text-xs text-muted-foreground">
                      {x.parte_empresa > 0 && `empresa paga ${brl(x.parte_empresa)} · `}
                      {x.vencimento ? `vence ${dataBR(x.vencimento)}` : "sem vencimento"}
                    </p>
                  </div>
                  <Badge variant={STATUS[x.status].variante}>{STATUS[x.status].rotulo}</Badge>
                  {(x.status === "pendente" || x.status === "atrasado") && (
                    <Button size="sm" onClick={() => acao(x, "pagar")} isLoading={ocupado === x.id}>Paguei</Button>
                  )}
                  {x.aguarda_reembolso && (
                    <Button size="sm" variant="outline" onClick={() => acao(x, "reembolso")} isLoading={ocupado === x.id}>
                      <Mail className="h-3.5 w-3.5" />Enviei
                    </Button>
                  )}
                </div>
              ))}
            </CardContent>
          </Card>

          <Card>
            <CardHeader className="flex flex-row items-center justify-between">
              <div>
                <CardTitle>Cadastro</CardTitle>
                <CardDescription>valor, parte da empresa, vencimento e pagador eventual</CardDescription>
              </div>
              {editando !== "novo" && (
                <Button size="sm" variant="outline" onClick={() => setEditando("novo")}><Plus className="h-4 w-4" />Novo fixo</Button>
              )}
            </CardHeader>
            <CardContent className="space-y-3">
              {editando === "novo" && <Formulario aoSalvar={() => { setEditando(null); recarregar(); }} aoCancelar={() => setEditando(null)} />}
              <div className="divide-y divide-border">
                {f.cadastro.map((c) =>
                  editando === c.id ? (
                    <div key={c.id} className="py-3">
                      <Formulario fixo={c} aoSalvar={() => { setEditando(null); recarregar(); }} aoCancelar={() => setEditando(null)} />
                    </div>
                  ) : (
                    <div key={c.id} className="flex items-center gap-3 py-3">
                      <div className="min-w-0 flex-1">
                        <p className="font-medium">
                          {c.nome} {!c.ativo && <Badge variant="outline">inativo</Badge>}
                        </p>
                        <p className="text-xs text-muted-foreground">
                          {brl(c.valor_total)}
                          {c.parte_empresa > 0 && ` · empresa ${brl(c.parte_empresa)}`}
                          {c.dia_vencimento && ` · dia ${c.dia_vencimento}`}
                          {c.eventual_pagador && ` · às vezes ${c.eventual_pagador}`}
                        </p>
                      </div>
                      <Button size="icon-sm" variant="ghost" onClick={() => setEditando(c.id)} aria-label={`Editar ${c.nome}`}>
                        <Pencil className="h-4 w-4" />
                      </Button>
                    </div>
                  ),
                )}
              </div>
            </CardContent>
          </Card>
        </div>
      )}
    </>
  );
}
