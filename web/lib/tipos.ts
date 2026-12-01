// Formato das respostas da API (app/api/main.py). Valores em centavos inteiros.

export interface Mes {
  mes: string;
  nome: string;
}

export interface Resumo {
  mes: string;
  nome_mes: string;
  renda: number;
  renda_prevista: boolean;
  fixos: number;
  fixos_pagos_por_outros: number;
  variavel_previsto: number;
  aporte_planejado: number;
  aporte_realizado: number;
  folga: number;
  pode_investir: number;
  limite_variavel: number;
  gastos_variaveis: number;
  gastos_total: number;
  gastos_va: number;
  dias_restantes: number;
  ritmo_diario: number | null;
  alerta_folga_negativa: boolean;
  meta: {
    nome: string;
    alvo: number;
    data_alvo: string;
    saldo: number;
    falta: number;
    meses_restantes: number;
    previsao: { mes: string; nome_mes: string; ritmo_mensal: number; planejado: boolean } | null;
  } | null;
  va: { saldo: number; gasto_mes: number; recarga: number | null; alerta: number | null; abaixo_do_alerta: boolean };
  distribuicao: { rotulo: string; valor: number }[];
  nomes_fixos: string[];
}

export interface Tendencia {
  limite: number;
  meses: { mes: string; nome: string; valor: number }[];
  categorias: { categoria: string; atual: number; media: number }[];
}

export interface Lancamento {
  id: number;
  data: string;
  tipo: string;
  valor: number;
  categoria: string | null;
  carteira: string;
  descricao: string | null;
  pagador: string;
  origem: string;
  tem_comprovante: boolean;
}

export interface Va {
  saldo: number;
  gasto_mes: number;
  recarga: number | null;
  alerta: number | null;
  abaixo_do_alerta: boolean;
  movimentos: Lancamento[];
}

export interface Posicao {
  nome: string;
  tipo: "cdi" | "tesouro" | "cripto";
  carteira: string;
  investido: number;
  valor_bruto: number;
  ir_estimado: number;
  valor_liquido: number;
  rendimento: number;
  rendimento_pct: string | null;
  referencia: string | null;
  quantidade: string | null;
  percentual_cdi: string | null;
  avisos: string[];
}

export interface Investimentos {
  cdi_anual: { data: string; taxa: string } | null;
  posicoes: Posicao[];
}

export interface FixoDoMes {
  id: number;
  nome: string;
  custo_meu: number;
  valor_total: number;
  parte_empresa: number;
  dia_vencimento: number | null;
  vencimento: string | null;
  status: "pendente" | "pago" | "pago_outro" | "atrasado";
  aguarda_reembolso: boolean;
}

export interface FixoCadastro {
  id: number;
  nome: string;
  valor_total: number;
  parte_empresa: number;
  dia_vencimento: number | null;
  eventual_pagador: string | null;
  ativo: boolean;
}

export interface Fixos {
  mes: string;
  nome_mes: string;
  do_mes: FixoDoMes[];
  cadastro: FixoCadastro[];
}
