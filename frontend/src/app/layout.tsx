import type { Metadata } from "next";

import { AuthProvider } from "@/lib/auth";

import "./globals.css";

export const metadata: Metadata = {
  title: "On-Orbit Collision Predictor",
  description:
    "Conjunction assessment for satellite operators: ingest CCSDS CDMs, compute collision "
    + "probability, and forecast how the risk will evolve before closest approach.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>
        <AuthProvider>{children}</AuthProvider>
      </body>
    </html>
  );
}
