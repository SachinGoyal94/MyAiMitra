import type { Metadata } from "next";
import { Geist, Geist_Mono } from "next/font/google";
import "./globals.css";
import { Toaster } from "@/components/ui/toaster";

const geistSans = Geist({
  variable: "--font-geist-sans",
  subsets: ["latin"],
});

const geistMono = Geist_Mono({
  variable: "--font-geist-mono",
  subsets: ["latin"],
});

export const metadata: Metadata = {
  title: "AI Mitra — Unified AI Workspace",
  description:
    "Chat with live AI models, build custom characters, generate full courses, summarize web & YouTube content, query MySQL databases, and draw flowcharts.",
  keywords: [
    "AI Mitra",
    "AI Workspace",
    "Course Generator",
    "Summarizer",
    "Character Chat",
    "Database Chat",
    "Flowchart Generator",
  ],
  authors: [{ name: "AI Mitra" }],
  icons: {
    icon: "/favicon.svg",
  },
  openGraph: {
    title: "AI Mitra — Unified AI Workspace",
    description:
      "One fast workspace for AI chat, characters, courses, summaries, SQL queries, and flowcharts.",
    siteName: "AI Mitra",
    type: "website",
  },
  twitter: {
    card: "summary_large_image",
    title: "AI Mitra — Unified AI Workspace",
    description:
      "One fast workspace for AI chat, characters, courses, summaries, SQL queries, and flowcharts.",
  },
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en" className="dark" suppressHydrationWarning>
      <body
        className={`${geistSans.variable} ${geistMono.variable} antialiased bg-background text-foreground`}
      >
        {children}
        <Toaster />
      </body>
    </html>
  );
}
