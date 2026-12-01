import type { NextConfig } from "next";

// Publicação: site 100% estático (pasta out/) para o Cloudflare Pages; as chamadas /api são
// repassadas ao servidor pela função em functions/api/[[path]].ts.
// Desenvolvimento: `npm run dev` repassa /api para a API local (python -m app.api).
const emDesenvolvimento = process.env.NODE_ENV === "development";

const nextConfig: NextConfig = {
  productionBrowserSourceMaps: false,
  images: { unoptimized: true },
  trailingSlash: true,
  ...(emDesenvolvimento
    ? {
        // sem isto o Next redireciona /api/resumo -> /api/resumo/ antes de repassar à API
        skipTrailingSlashRedirect: true,
        async rewrites() {
          return [
            {
              source: "/api/:caminho*",
              destination: `${process.env.API_LOCAL ?? "http://127.0.0.1:8601"}/api/:caminho*`,
            },
          ];
        },
      }
    : { output: "export" as const }),
};

export default nextConfig;
