import type { Metadata, Viewport } from "next";
import { Geist, Geist_Mono } from "next/font/google";

import { AuthProvider } from "@/components/auth-provider";
import { Backdrop } from "@/components/backdrop";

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
  title: "ClaimPilot AI",
  description: "Human-in-the-loop auto claims assistant. The AI drafts; a human decides.",
  applicationName: "ClaimPilot AI",
};

// Phone browsers tint their toolbar with this; content scales on narrow screens.
export const viewport: Viewport = {
  themeColor: "#0e7490",
  width: "device-width",
  initialScale: 1,
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en" className={`${geistSans.variable} ${geistMono.variable} h-full antialiased`}>
      <body className="app-bg relative isolate flex min-h-full flex-col text-slate-900">
        <Backdrop />
        <AuthProvider>{children}</AuthProvider>
      </body>
    </html>
  );
}
