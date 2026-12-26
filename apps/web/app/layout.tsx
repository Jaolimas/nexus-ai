import type { Metadata } from "next";
import { connection } from "next/server";
import "@fontsource-variable/inter/opsz.css";
import "@fontsource-variable/source-serif-4/opsz.css";
import "./globals.css";

export const metadata: Metadata = {
  title: { default: "NEXUS AI", template: "%s | NEXUS AI" },
  description:
    "Uma corporação operada por agentes de IA, sob aprovação humana.",
  robots: { index: false, follow: false },
};

export default async function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  // A política de segurança tem um número por resposta, então nenhuma página é pré-gerada.
  await connection();
  return (
    <html lang="pt-BR">
      <body>{children}</body>
    </html>
  );
}
