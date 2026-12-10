import type { Metadata } from "next";
import "./globals.css";
import { Providers } from "./providers";
import { Nav } from "@/components/nav";

export const metadata: Metadata = {
  title: "MediSentry — Clinical Medication Safety Intelligence Platform",
  description: "Every medication. Every change. Every risk. Accounted for.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" data-theme="dark">
      <body>
        <Providers>
          <Nav />
          <main className="mx-auto max-w-7xl p-6">{children}</main>
        </Providers>
      </body>
    </html>
  );
}
