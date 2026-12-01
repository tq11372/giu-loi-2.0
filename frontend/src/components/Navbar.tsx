"use client";

import React from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { ChevronDown, Code2, Scale, ShoppingBag } from "lucide-react";
export function Navbar() {
  const pathname = usePathname();
  const tools = [
    {
      href: "/shopper",
      label: "Labs QA/CSKH",
      icon: ShoppingBag,
    },
    {
      href: "/api-hub",
      label: "Tích hợp",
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

        <nav aria-label="Điều hướng chính" className="flex items-center gap-1.5 sm:gap-2">
          <Link href="/" aria-current={pathname === "/" ? "page" : undefined} className={`flex items-center gap-1.5 rounded-lg px-2 py-2 text-xs font-semibold sm:px-3 ${
            pathname === "/" ? "bg-slate-900 text-white" : "text-slate-700 hover:bg-slate-100"
          }`}>
            <Scale aria-hidden="true" className="hidden h-4 w-4 shrink-0 sm:block" />
            Duyệt chiến dịch
          </Link>
          <details className="group relative">
            <summary className="flex cursor-pointer list-none items-center gap-1 rounded-lg px-2 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-100 [&::-webkit-details-marker]:hidden">
              Công cụ <ChevronDown aria-hidden="true" className="h-3.5 w-3.5 group-open:rotate-180" />
            </summary>
            <ul className="absolute right-0 z-10 mt-1 w-36 rounded-lg border border-slate-200 bg-white p-1 shadow-md">
              {tools.map((item) => (
                <li key={item.href}>
                  <Link href={item.href} aria-current={pathname?.startsWith(item.href) ? "page" : undefined}
                    onClick={(event) => event.currentTarget.closest("details")?.removeAttribute("open")}
                    className="flex items-center gap-2 rounded-md px-2 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-100 aria-[current=page]:bg-slate-100">
                    <item.icon aria-hidden="true" className="h-4 w-4 shrink-0" />
                    {item.label}
                  </Link>
                </li>
              ))}
            </ul>
          </details>
        </nav>

      </div>
    </header>
  );
}
