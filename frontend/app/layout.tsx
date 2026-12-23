import type { Metadata } from "next";
import { Onest } from "next/font/google";
import FluidBackground from "@/components/FluidBackground";
import "./globals.css";

const onest = Onest({ subsets: ["latin"], weight: ["400", "500"], display: "swap" });

const title = "Haya — AI voice mock interviews";
const description = "Upload your CV, talk to an AI interviewer, and get a graded report on every answer.";

// The pictures are files in this folder: icon.svg, favicon.ico, apple-icon.png (phones) and
// opengraph-image.png (the preview shown when someone shares the link).
export const metadata: Metadata = {
  metadataBase: new URL("https://www.tryhaya.site"),
  title,
  description,
  openGraph: { title, description, url: "/", siteName: "Haya", type: "website" },
  twitter: { card: "summary_large_image", title, description },
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en">
      <body className={onest.className}>
        <FluidBackground />
        {children}
      </body>
    </html>
  );
}
