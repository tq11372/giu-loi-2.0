"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { CheckCircle2, Code2, Scale, ShoppingBag, Sparkles } from "lucide-react";
import { api } from "@/lib/api";
import type { HealthCheckResponse } from "@/generated/api-types";

export function Navbar() {
  const pathname = usePathname();
  const [health, setHealth] = useState<HealthCheckResponse | null>(null);

  useEffect(() => {
    api
      .health()
      .then(setHealth)
      .catch(() => setHealth(null));
  }, []);

  const navItems = [
    {
      href: "/",
      label: "Fintech Ops Studio",
      sub: "Kiểm chứng Thể lệ ↔ Cấu hình",
      icon: Scale,
    },
    {
      href: "/shopper",
      label: "Trợ lý Người Mua",
      sub: "Soi ưu đãi & Tối ưu giỏ hàng",
      icon: ShoppingBag,
    },
    {
      href: "/api-hub",
      label: "B2B CI/CD & OpenAPI",
      sub: "Tích hợp hệ thống",
      icon: Code2,
    },
  ];

  return (
    <header className="sticky top-0 z-40 border-b border-slate-200 bg-white/95 backdrop-blur">
      <div className="mx-auto flex max-w-[1440px] flex-wrap items-center justify-between gap-4 px-4 py-3 sm:px-6">
        {/* Distinct Original Brand Identity (100% IP-Clean) */}
        <Link href="/" className="flex items-center gap-3 group">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-slate-900 text-emerald-400 shadow-sm ring-1 ring-slate-800 transition group-hover:scale-105">
            <span className="font-mono text-lg font-bold tracking-tighter">[≡]</span>
          </div>
          <div>
            <div className="flex items-center gap-2">
              <span className="text-lg font-bold tracking-tight text-slate-900">
                GIỮ LỜI <span className="text-emerald-600">2.0</span>
              </span>
              <span className="rounded-full bg-emerald-50 px-2 py-0.5 text-[11px] font-semibold text-emerald-700 ring-1 ring-emerald-200">
                Neuro-Symbolic
              </span>
            </div>
            <p className="text-xs text-slate-500">
              Kiểm chứng Tương đương Lời hứa & Thực thi bằng AI + Toán học Z3
            </p>
          </div>
        </Link>

        {/* Role / Mode Switcher */}
        <nav className="flex flex-wrap items-center gap-1.5 rounded-xl bg-slate-100 p-1">
          {navItems.map((item) => {
            const Icon = item.icon;
            const active =
              item.href === "/" ? pathname === "/" : pathname?.startsWith(item.href);
            return (
              <Link
                key={item.href}
                href={item.href}
                className={`flex items-center gap-2 rounded-lg px-3.5 py-2 text-xs font-semibold transition ${
                  active
                    ? "bg-slate-900 text-white shadow-sm"
                    : "text-slate-600 hover:bg-white/70 hover:text-slate-900"
                }`}
              >
                <Icon className="h-4 w-4 shrink-0" />
                <span>{item.label}</span>
              </Link>
            );
          })}
        </nav>

        {/* Live Z3 & Engine Telemetry Badge */}
        <div className="hidden items-center gap-2 lg:flex">
          <div className="flex items-center gap-1.5 rounded-full border border-slate-200 bg-slate-50 px-3 py-1.5 text-xs text-slate-700">
            {health?.z3_ok ? (
              <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600" />
            ) : (
              <Sparkles className="h-3.5 w-3.5 text-amber-500" />
            )}
            <span className="font-mono font-medium">
              {health ? `Z3 v${health.z3_version} · Oracle Active` : "Đang kết nối Engine..."}
            </span>
          </div>
        </div>
      </div>
    </header>
  );
}
