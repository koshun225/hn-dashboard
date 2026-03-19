import type { Metadata } from "next";
import { NuqsAdapter } from "nuqs/adapters/next/app";
import { Header } from "@/components/layout/Header";
import { QueryProvider } from "./query-provider";
import "./globals.css";

export const metadata: Metadata = {
  title: "HN Trend Dashboard",
  description: "Hacker News technology trend visualization",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className="dark">
      <body className="min-h-screen bg-[#0d1117] text-[#f0f6fc]">
        <NuqsAdapter>
          <QueryProvider>
            <Header />
            {children}
          </QueryProvider>
        </NuqsAdapter>
      </body>
    </html>
  );
}
