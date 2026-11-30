"use client";

import React from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { Code2, Scale, ShoppingBag } from "lucide-react";
export function Navbar() {
  const pathname = usePathname();
  const navItems = [
    {
      href: "/",
      label: "Duyệt chiến dịch",
      sub: "Kiểm chứng Thể lệ ↔ Cấu hình",
      icon: Scale,
    },
    {
      href: "/shopper",
      label: "Labs QA/CSKH",
      sub: "Thử nghiệm B2C",
      icon: ShoppingBag,
    },
    {
      href: "/api-hub",
      label: "Tích hợp",
      sub: "Tích hợp hệ thống",
      icon: Code2,
    },
  ];

  return (
    <header className="relative border-b border-slate-200 bg-white/95 backdrop-blur">
      <div className="mx-auto flex max-w-[1280px] flex-wrap items-center justify-between gap-1 px-3 py-2 sm:px-6">
        {/* Distinct Original Brand Identity (100% IP-Clean) */}
        <Link href="/" className="flex items-center gap-1.5 group">
          <div className="flex h-7 w-7 items-center justify-center rounded-xl bg-slate-900 text-emerald-400 shadow-sm ring-1 ring-slate-800 transition group-hover:scale-105">
            <span className="font-mono text-lg font-bold tracking-tighter">[≡]</span>
          </div>
          <div>
            <div className="flex items-center gap-2">
              <span className="text-lg font-bold tracking-tight text-slate-900">
                GIỮ LỜI <span className="text-emerald-600">2.0</span>
              </span>
            </div>
          </div>
        </Link>

        {/* Role / Mode Switcher */}
        <nav className="flex flex-wrap items-center gap-0.5 rounded-lg bg-slate-100 p-0.5">
          {navItems.map((item) => {
            const Icon = item.icon;
            const active =
              item.href === "/" ? pathname === "/" : pathname?.startsWith(item.href);
            return (
              <Link
                key={item.href}
                href={item.href}
                className={`flex items-center gap-1 rounded-md px-1.5 py-2 sm:px-3 text-xs font-semibold transition ${
                  active
                    ? "bg-slate-900 text-white shadow-sm"
                    : "text-slate-600 hover:bg-white/70 hover:text-slate-900"
                }`}
              >
                <Icon className="hidden h-4 w-4 shrink-0 sm:block" />
                <span>{item.label}</span>
              </Link>
            );
          })}
        </nav>

      </div>
    </header>
  );
}
