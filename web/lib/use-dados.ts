"use client";

import { useCallback, useEffect, useState } from "react";
import { api, ErroApi } from "./api";

/** Busca um recurso da API e devolve { dados, erro, carregando, recarregar }. */
export function useDados<T>(caminho: string | null) {
  const [dados, setDados] = useState<T | null>(null);
  const [erro, setErro] = useState<string | null>(null);
  const [carregando, setCarregando] = useState(true);
  const [versao, setVersao] = useState(0);

  useEffect(() => {
    if (!caminho) return;
    let cancelado = false;
    setCarregando(true);
    api
      .get<T>(caminho)
      .then((d) => {
        if (!cancelado) {
          setDados(d);
          setErro(null);
        }
      })
      .catch((e: unknown) => {
        if (!cancelado) setErro(e instanceof ErroApi ? e.message : "falha de conexão com o servidor");
      })
      .finally(() => {
        if (!cancelado) setCarregando(false);
      });
    return () => {
      cancelado = true;
    };
  }, [caminho, versao]);

  const recarregar = useCallback(() => setVersao((v) => v + 1), []);
  return { dados, erro, carregando, recarregar };
}
