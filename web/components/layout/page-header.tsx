interface Props {
  titulo: string;
  descricao?: string;
  acoes?: React.ReactNode;
}

export function PageHeader({ titulo, descricao, acoes }: Props) {
  return (
    <div className="mb-5 flex flex-col gap-3 animate-fade-in sm:flex-row sm:items-center sm:justify-between">
      <div>
        <h1 className="text-xl font-semibold tracking-tight">{titulo}</h1>
        {descricao && <p className="mt-0.5 text-sm text-muted-foreground">{descricao}</p>}
      </div>
      {acoes && <div className="flex items-center gap-2">{acoes}</div>}
    </div>
  );
}
