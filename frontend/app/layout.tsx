import type { Metadata, Viewport } from "next";
import { DM_Sans, Instrument_Sans, Playfair_Display, Wix_Madefor_Display } from "next/font/google";
import { PwaRegistrar } from "@/components/PwaRegistrar";
import "./globals.css";

const dmSans = DM_Sans({ subsets: ["latin"], variable: "--font-dm-sans", display: "swap" });
const playfairDisplay = Playfair_Display({
  subsets: ["latin"],
  variable: "--font-playfair-display",
  display: "swap",
});
const wixMadeforDisplay = Wix_Madefor_Display({
  subsets: ["latin"],
  weight: ["700", "800"],
  variable: "--font-display",
  display: "swap",
});
const instrumentSans = Instrument_Sans({
  subsets: ["latin"],
  weight: ["400", "500", "600", "700"],
  variable: "--font-instrument",
  display: "swap",
});

export const viewport: Viewport = {
  themeColor: "#17221e",
  width: "device-width",
  initialScale: 1,
};

export const metadata: Metadata = {
  title: "IGNITE.HYD — New Year's Eve Experience",
  description:
    "Discover the IGNITE.HYD New Year's Eve event in Hyderabad. Confirmed event details and ticket availability are published here.",
  manifest: "/manifest.json",
  icons: {
    icon: [
      { url: "/icon-192.png", sizes: "192x192", type: "image/png" },
      { url: "/icon-512.png", sizes: "512x512", type: "image/png" },
    ],
    apple: "/apple-icon.png",
  },
  appleWebApp: {
    capable: true,
    statusBarStyle: "black-translucent",
    title: "IGNITE Staff",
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
      data-scroll-behavior="smooth"
      className={`${dmSans.variable} ${playfairDisplay.variable} ${wixMadeforDisplay.variable} ${instrumentSans.variable}`}
    >
      <body className="min-h-screen antialiased selection:bg-amber-200 selection:text-slate-950">
        <PwaRegistrar />
        {children}
      </body>
    </html>
  );
}
