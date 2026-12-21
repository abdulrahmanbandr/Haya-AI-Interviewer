import type { Metadata } from "next";
import { Onest } from "next/font/google";
import FluidBackground from "@/components/FluidBackground";
import "./globals.css";

const onest = Onest({ subsets: ["latin"], weight: ["400", "500"], display: "swap" });

export const metadata: Metadata = {
  title: "Haya — AI voice mock interviews",
  description: "Upload your CV, talk to an AI interviewer, and get a graded report on every answer.",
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
