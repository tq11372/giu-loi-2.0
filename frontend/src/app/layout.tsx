import type { Metadata } from "next";
import { Be_Vietnam_Pro, JetBrains_Mono } from "next/font/google";
import "./globals.css";
import { Navbar } from "@/components/Navbar";

const beVietnamPro = Be_Vietnam_Pro({
  subsets: ["latin", "vietnamese"],
  weight: ["400", "500", "600", "700"],
  variable: "--font-sans",
  display: "swap",
});

const jetBrainsMono = JetBrains_Mono({
  subsets: ["latin", "vietnamese"],
  weight: ["400", "500", "600", "700"],
  variable: "--font-mono",
  display: "swap",
});

export const metadata: Metadata = {
  title: "Giữ Lời — Kiểm duyệt thể lệ khuyến mãi trước khi phát hành",
  description:
    "Đối chiếu thể lệ khuyến mãi với cấu hình hệ thống để đội vận hành và QA phát hiện sai lệch tiền trước khi lên sóng.",
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html
      lang="vi"
      className={`${beVietnamPro.variable} ${jetBrainsMono.variable}`}
    >
      <body className="flex min-h-screen flex-col bg-canvas font-sans text-[#0F172A] antialiased selection:bg-[#A50064]/15 selection:text-[#0F172A]">
        <Navbar />
        <main className="flex-1">{children}</main>
        <footer className="mt-10 border-t border-slate-200/80 bg-white/75 py-4 text-xs text-[#64748B]">
          <div className="mx-auto flex max-w-[1380px] flex-wrap items-center justify-between gap-2 px-3 sm:px-6">
            <span className="flex items-center gap-2 font-medium text-[#475569]">
              <span className="h-1.5 w-1.5 rounded-full bg-[#A50064]" />
              Giữ Lời 2.0 · Bàn kiểm duyệt thể lệ khuyến mãi trước khi phát hành
            </span>
            <span className="font-mono text-[11px] tabular-nums text-[#64748B]">
              Z3 SMT + Python Oracle · Đối chiếu chính xác từng đồng VNĐ
            </span>
          </div>
        </footer>
      </body>
    </html>
  );
}
