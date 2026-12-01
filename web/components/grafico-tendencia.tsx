"use client";

import { axisTick, chartColors, tooltipProps } from "@/lib/chart-theme";
import { brl, reais } from "@/lib/utils";
import { Bar, BarChart, CartesianGrid, Cell, LabelList, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

interface Props {
  meses: { mes: string; nome: string; valor: number }[];
  limite: number;
  altura?: number;
}

/** Gasto variável por mês com a linha tracejada do limite (barras acima do limite em vermelho). */
export function GraficoTendencia({ meses, limite, altura = 240 }: Props) {
  const dados = meses.map((m) => ({
    rotulo: `${m.nome.slice(0, 3)}/${m.mes.slice(2, 4)}`,
    valor: m.valor / 100,
    centavos: m.valor,
  }));
  return (
    <ResponsiveContainer width="100%" height={altura}>
      <BarChart data={dados} margin={{ top: 20, right: 8, left: -8, bottom: 0 }}>
        <CartesianGrid vertical={false} stroke="var(--border)" strokeDasharray="3 3" />
        <XAxis dataKey="rotulo" tick={axisTick} axisLine={false} tickLine={false} />
        {/* o eixo sempre inclui o limite, senão a linha tracejada some acima do gráfico */}
        <YAxis
          tick={axisTick}
          axisLine={false}
          tickLine={false}
          width={48}
          domain={[0, (maximo: number) => Math.ceil(Math.max(maximo, limite / 100) * 1.15)]}
        />
        <Tooltip {...tooltipProps} formatter={(_, __, item) => [brl(item.payload.centavos), "Gasto variável"]} />
        <ReferenceLine
          y={limite / 100}
          stroke={chartColors.warning}
          strokeDasharray="5 4"
          label={{ value: `limite ${reais(limite)}`, position: "insideTopRight", fill: chartColors.warning, fontSize: 11 }}
        />
        <Bar dataKey="valor" radius={[6, 6, 0, 0]} maxBarSize={56}>
          {dados.map((d) => (
            <Cell key={d.rotulo} fill={d.centavos > limite ? chartColors.danger : chartColors.primary} />
          ))}
          <LabelList dataKey="centavos" position="top" formatter={(v) => reais(Number(v))} style={{ fill: "var(--foreground)", fontSize: 11 }} />
        </Bar>
      </BarChart>
    </ResponsiveContainer>
  );
}
