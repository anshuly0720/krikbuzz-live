import type { Metadata, Viewport } from "next";
import localFont from "next/font/local";

import ServiceWorker from "@/components/ServiceWorker";
import SiteHeader from "@/components/SiteHeader";

import "./globals.css";

// The font files come from npm and are served from our own address, so neither the build nor
// the visitor depends on another website
const text = localFont({
  src: "../node_modules/@fontsource-variable/sofia-sans/files/sofia-sans-latin-wght-normal.woff2",
  weight: "1 1000",
  variable: "--font-text",
});

const numbers = localFont({
  src: "../node_modules/@fontsource-variable/sofia-sans-extra-condensed/files/sofia-sans-extra-condensed-latin-wght-normal.woff2",
  weight: "1 1000",
  variable: "--font-numbers",
});

export const metadata: Metadata = {
  title: { default: "Krikbuzz Live", template: "%s | Krikbuzz Live" },
  description:
    "A live cricket match centre: every ball as it happens, over predictions and fan chat.",
  appleWebApp: { title: "Krikbuzz" }, // the name below the icon on an iPhone's Home Screen
};

export const viewport: Viewport = { themeColor: "#0e3b2b" };

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en" className={`${text.variable} ${numbers.variable}`}>
      <body className="min-h-dvh antialiased">
        <a
          href="#content"
          className="sr-only z-20 rounded bg-panel p-3 font-semibold focus:not-sr-only focus:fixed focus:left-2 focus:top-2"
        >
          Skip to content
        </a>
        <SiteHeader />
        {children}
        <ServiceWorker />
      </body>
    </html>
  );
}
