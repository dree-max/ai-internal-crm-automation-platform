import type { Metadata, Viewport } from "next";
import { ToastProvider } from "@/components/Toast";
import "./globals.css";

export const metadata: Metadata = {
  title: {
    default: "AI CRM · Automation workspace",
    template: "%s · AI CRM",
  },
  description:
    "Pipeline, AI document processing, proposal drafting and follow-up automation in one workspace.",
  applicationName: "AI CRM",
  // Internal workspace: keep it out of search engines and link previews.
  robots: { index: false, follow: false, nocache: true },
  formatDetection: { email: false, address: false, telephone: false },
};

export const viewport: Viewport = {
  themeColor: "#09090b",
  colorScheme: "dark",
  width: "device-width",
  initialScale: 1,
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body className="min-h-screen antialiased">
        <a
          href="#workspace"
          className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-[200] focus:rounded-lg focus:bg-indigo-600 focus:px-3 focus:py-2 focus:text-xs focus:font-medium focus:text-white"
        >
          Skip to workspace
        </a>
        <ToastProvider>{children}</ToastProvider>
      </body>
    </html>
  );
}
