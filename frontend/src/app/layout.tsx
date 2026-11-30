import type { Metadata } from "next";
import "./globals.css";
import { Navbar } from "@/components/Navbar";

export const metadata: Metadata = {
  title: "Giữ Lời 2.0 — Kiểm chứng Tương đương Thể lệ & Cấu hình Fintech",
  description:
    "Đối chiếu thể lệ khuyến mãi với cấu hình trả thưởng để đội vận hành và QA kiểm tra trước khi phát hành.",
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="vi">
      <body className="min-h-screen flex flex-col font-sans">
        <Navbar />
        <main className="flex-1">{children}</main>
        <footer className="mt-16 border-t border-slate-200 bg-white py-5 text-center text-xs text-slate-500">
          <div className="mx-auto max-w-[1440px] px-4">
            Giữ Lời · Kiểm tra thể lệ khuyến mãi trước khi phát hành
          </div>
        </footer>
      </body>
    </html>
  );
}
