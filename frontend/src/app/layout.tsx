import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "AI Internal CRM & Automation Platform",
  description: "Kanban pipeline, AI document processing, proposal generation, and automated follow-ups.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body className="min-h-screen antialiased">{children}</body>
    </html>
  );
}
