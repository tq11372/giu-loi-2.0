import type { Metadata } from "next";
import { Be_Vietnam_Pro, JetBrains_Mono } from "next/font/google";
import "./globals.css";
import { Navbar } from "@/components/Navbar";

const beVietnam = Be_Vietnam_Pro({
  subsets: ["latin", "vietnamese"],
  weight: ["400", "500", "600", "700", "800"],
  variable: "--font-be-vietnam",
});

const jetbrainsMono = JetBrains_Mono({
  subsets: ["latin", "vietnamese"],
  weight: ["400", "500", "600", "700"],
  variable: "--font-jetbrains-mono",
});

export const metadata: Metadata = {
  title: "Giữ Lời 2.0 — Kiểm chứng Tương đương Thể lệ & Cấu hình Fintech",
  description:
    "Nền tảng Trợ lý AI Kiểm chứng Tương đương Ngữ nghĩa – Toán học (Structured LLM + Z3 SMT Solver) cho Đội ngũ Fintech & Người mua sắm.",
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html
      lang="vi"
      className={`${beVietnam.variable} ${jetbrainsMono.variable}`}
    >
      <body className="min-h-screen flex flex-col font-sans">
        <Navbar />
        <main className="flex-1">{children}</main>
        <footer className="mt-16 border-t border-slate-200 bg-white py-5 text-center text-xs text-slate-500">
          <div className="mx-auto max-w-[1440px] px-4">
            <strong>Giữ Lời 2.0</strong> · Kiến trúc Neuro-Symbolic (Structured LLM + Z3 SMT
            Solver + Independent Python Oracle) · 100% IP-Clean Open Source (MIT / BSD)
          </div>
        </footer>
      </body>
    </html>
  );
}
