import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "VIDNEX — Discover. Understand. Explore.",
  description: "Search academic lectures, software engineering videos, educational documentaries and research talks."
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}