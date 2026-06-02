import type { Metadata } from "next";
import { Geist, Geist_Mono } from "next/font/google";
import "./globals.css";

const geistSans = Geist({
  variable: "--font-geist-sans",
  subsets: ["latin"],
});

const geistMono = Geist_Mono({
  variable: "--font-geist-mono",
  subsets: ["latin"],
});

export const metadata: Metadata = {
  title: "Algomer — Crypto Trading Intelligence",
  description: "Market data, signals, and rigorous backtesting for crypto strategies.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html
      lang="en"
      className={`${geistSans.variable} ${geistMono.variable} h-full antialiased`}
    >
      <body className="min-h-full flex flex-col">
        <div className="flex-1">{children}</div>
        <footer className="border-t border-neutral-800 px-4 py-3 text-center text-xs text-neutral-500">
          Algomer is educational software. Backtests use historical data and do
          not guarantee future results. Trading crypto is high-risk; nothing here
          is financial advice.
        </footer>
      </body>
    </html>
  );
}
