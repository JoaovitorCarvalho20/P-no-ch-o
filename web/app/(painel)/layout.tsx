"use client";

import { Footer } from "@/components/layout/footer";
import { Header } from "@/components/layout/header";
import { PainelProvider } from "@/components/layout/painel-context";
import { Sidebar } from "@/components/layout/sidebar";
import { api, tokenAtual } from "@/lib/api";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { CarregandoPegadas } from "@/components/ui/loader";

export default function PainelLayout({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const pathname = usePathname();
  const [liberado, setLiberado] = useState(false);

  useEffect(() => {
    // Sem token: direto para o login. Com token: confirma com o servidor antes de mostrar dados.
    if (!tokenAtual()) {
      router.replace("/login/");
      return;
    }
    api
      .get("/api/eu")
      .then(() => setLiberado(true))
      .catch(() => router.replace("/login/"));
  }, [router]);

  if (!liberado) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-background">
        <CarregandoPegadas />
      </div>
    );
  }

  return (
    <PainelProvider>
      <div className="flex h-screen overflow-hidden">
        <Sidebar />
        <div className="flex flex-1 flex-col overflow-hidden">
          <Header />
          <main className="flex-1 overflow-y-auto p-4 lg:p-6">
            <div key={pathname} className="animate-fade-in-up">{children}</div>
            <Footer />
          </main>
        </div>
      </div>
    </PainelProvider>
  );
}
