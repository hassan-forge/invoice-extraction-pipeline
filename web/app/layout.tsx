import type { Metadata } from "next";
import Link from "next/link";
import "./globals.css";

export const metadata: Metadata = {
  title: "Invoice Review",
  description: "AI invoice extraction with checks and a human review queue.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>
        <header className="topbar">
          <Link href="/" className="brand">
            <span className="logo">✓</span> Invoice Review
          </Link>
          <span className="muted">extract · check · review · export</span>
        </header>
        <main className="page">{children}</main>
      </body>
    </html>
  );
}
