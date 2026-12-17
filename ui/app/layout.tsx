import type { Metadata } from "next";
import Link from "next/link";

import { RunningModel } from "@/components/RunningModel";

import "./globals.css";

export const metadata: Metadata = {
  title: "Chartside",
  description: "Local chart assistant over synthetic patient records",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en">
      <body>
        <nav className="topbar">
          <strong>Chartside</strong>
          <Link href="/">Patients</Link>
          <Link href="/drafts">Approval queue</Link>
          <Link href="/models">Models</Link>
          <span className="notice">Synthetic data only, with invented names. Not for clinical use.</span>
          <RunningModel />
        </nav>
        <main>{children}</main>
      </body>
    </html>
  );
}
