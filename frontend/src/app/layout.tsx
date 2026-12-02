import type { Metadata } from "next";
import "./globals.css";
import { Navbar } from "@/components/Navbar";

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
    <html lang="vi">
      <body className="min-h-screen flex flex-col bg-[#F8F9FB] font-sans text-[#0F172A] antialiased">
        <Navbar />
        <main className="flex-1">{children}</main>
        <footer className="mt-12 border-t border-[#E6E8EC] bg-white/70 py-4 text-center text-xs text-[#94A3B8]">
          <div className="mx-auto flex max-w-[1360px] flex-wrap items-center justify-between gap-2 px-4 sm:px-6">
            <span>Giữ Lời · Kiểm duyệt thể lệ khuyến mãi trước khi phát hành</span>
            <span className="tabular-nums">Đối chiếu toán học chính xác đến từng đồng VNĐ</span>
          </div>
        </footer>
      </body>
    </html>
  );
}
