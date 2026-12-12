import type { Metadata, Viewport } from "next";
import { Geist, Geist_Mono } from "next/font/google";
import "./globals.css";
import { ThemeProvider } from "@/components/providers/theme-provider";
import { AppLayout } from "@/components/layout/app-layout";
import { CommandPalette } from "@/components/command-palette";
import { PwaProvider } from "@/components/providers/pwa-provider";
import {
  ObservabilityProvider,
  UiErrorBoundary,
} from "@/components/observability/observability-provider";

const geistSans = Geist({
  variable: "--font-geist-sans",
  subsets: ["latin"],
});

const geistMono = Geist_Mono({
  variable: "--font-geist-mono",
  subsets: ["latin"],
});

export const viewport: Viewport = {
  themeColor: "#050505",
  colorScheme: "dark",
};

export const metadata: Metadata = {
  title: "QNA | Command Console",
  description:
    "Quant Nanggroe Algorithmic operator console. Capital is NO-GO; this interface does not authorize trading.",
  applicationName: "QNA",
  manifest: "/manifest.json",
  appleWebApp: {
    capable: true,
    title: "QNA",
    statusBarStyle: "black-translucent",
  },
  icons: {
    icon: [
      { url: "/favicon.png", sizes: "32x32", type: "image/png" },
      { url: "/icon-192.png", sizes: "192x192", type: "image/png" },
    ],
    apple: "/icon-512.png",
  },
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html
      lang="en"
      className={`${geistSans.variable} ${geistMono.variable} dark antialiased`}
      suppressHydrationWarning
    >
      <body className="min-h-full flex flex-col">
        <ThemeProvider>
          {/* First focusable element on the page. Off-screen until focused,
              then pinned to the top-left. The target is the <main> landmark in
              app-layout.tsx, which carries id="main-content" and
              tabIndex={-1} so focus can actually land on it. Without this, a
              keyboard user tabs through every sidebar link on each page load
              before reaching any content. */}
          <a
            href="#main-content"
            className="sr-only focus:not-sr-only focus:fixed focus:top-2 focus:left-2 focus:z-[10000] focus:px-4 focus:py-2 focus:rounded-lg focus:bg-emerald-500 focus:text-black focus:text-xs focus:font-semibold focus:outline-none"
          >
            Skip to main content
          </a>
          <ObservabilityProvider>
            <UiErrorBoundary>
              <AppLayout>{children}</AppLayout>
            </UiErrorBoundary>
            <CommandPalette />
            <PwaProvider />
          </ObservabilityProvider>
        </ThemeProvider>
      </body>
    </html>
  );
}
