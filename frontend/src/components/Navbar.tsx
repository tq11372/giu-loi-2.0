"use client";

import React, { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { Code2, Scale, ShoppingBag } from "lucide-react";
import type { HealthCheckResponse } from "@/generated/api-types";
import { api } from "@/lib/api";

const NAV_ITEMS = [
  {
    href: "/",
    label: "Kiểm duyệt",
    desktopLabel: "Kiểm duyệt (Studio)",
    icon: Scale,
    match: (path: string) => path === "/" || path.startsWith("/runs"),
  },
  {
    href: "/shopper",
    label: "Khách hàng",
    desktopLabel: "Góc khách hàng",
    icon: ShoppingBag,
    match: (path: string) => path.startsWith("/shopper"),
  },
  {
    href: "/api-hub",
    label: "API",
    desktopLabel: "API & Tích hợp",
    icon: Code2,
    match: (path: string) => path.startsWith("/api-hub"),
  },
] as const;

export function Navbar() {
  const pathname = usePathname() || "/";
  const [health, setHealth] = useState<HealthCheckResponse | null>(null);
  const [healthError, setHealthError] = useState(false);
  const [popoverOpen, setPopoverOpen] = useState(false);
  const popoverRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    let active = true;
    const checkHealth = () => {
      api
        .health()
        .then((res) => {
          if (active) {
            setHealth(res);
            setHealthError(false);
          }
        })
        .catch(() => {
          if (active) setHealthError(true);
        });
    };
    checkHealth();
    const onFocus = () => checkHealth();
    window.addEventListener("focus", onFocus);
    const timer = window.setInterval(checkHealth, 20_000);
    return () => {
      active = false;
      window.removeEventListener("focus", onFocus);
      window.clearInterval(timer);
    };
  }, []);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setPopoverOpen(false);
    };
    const onClick = (e: MouseEvent) => {
      if (popoverRef.current && !popoverRef.current.contains(e.target as Node)) {
        setPopoverOpen(false);
      }
    };
    window.addEventListener("keydown", onKey);
    window.addEventListener("mousedown", onClick);
    return () => {
      window.removeEventListener("keydown", onKey);
      window.removeEventListener("mousedown", onClick);
    };
  }, []);

  const providers = health?.configured_llm_providers ?? [];
  const hasLiveAi = providers.some(
    (p) => !/deterministic|grammar/i.test(p),
  );
  const isHealthy = health?.status === "ok" && !healthError;

  return (
    <header className="sticky top-0 z-40 h-14 border-b border-[#E6E8EC] bg-white/85 backdrop-blur-md">
      <div className="mx-auto flex h-full max-w-[1360px] items-center justify-between gap-2 px-3 sm:px-6">
        {/* Left: Minimal Brand Mark */}
        <Link
          href="/"
          className="group flex shrink-0 items-center gap-2 focus:outline-none"
        >
          <span className="relative flex h-7 w-7 items-center justify-center rounded-lg bg-[#111827] text-white shadow-[0_1px_2px_rgba(16,24,40,0.08)] transition group-hover:bg-[#1F2937]">
            <svg
              aria-hidden="true"
              viewBox="0 0 20 20"
              className="h-4 w-4"
              fill="none"
            >
              <path
                d="M4.5 6.5h11M4.5 10h11M4.5 13.5h7"
                stroke="currentColor"
                strokeWidth="1.8"
                strokeLinecap="round"
              />
              <circle cx="14.5" cy="13.5" r="2" fill="#D82D8B" />
            </svg>
          </span>
          <span className="text-[15px] font-semibold tracking-tight text-[#0F172A]">
            Giữ Lời
          </span>
          <span className="hidden rounded-md border border-[#F5D0E6] bg-[#FDF2F8] px-1.5 py-0.5 text-[10px] font-semibold text-[#BE185D] sm:inline-block">
            2.0
          </span>
        </Link>

        {/* Center: 3 Clean Tabs with Refined Active Indicator */}
        <nav
          aria-label="Điều hướng chính"
          className="flex h-full items-center gap-0.5 sm:gap-1"
        >
          {NAV_ITEMS.map((item) => {
            const active = item.match(pathname);
            const Icon = item.icon;
            return (
              <Link
                key={item.href}
                href={item.href}
                aria-current={active ? "page" : undefined}
                className={`relative flex h-full items-center gap-1.5 px-2.5 text-xs font-medium transition sm:px-3.5 sm:text-[13px] ${
                  active
                    ? "font-semibold text-[#0F172A]"
                    : "text-[#475569] hover:text-[#0F172A]"
                }`}
              >
                <Icon
                  aria-hidden="true"
                  className={`hidden h-3.5 w-3.5 shrink-0 md:block ${
                    active ? "text-[#D82D8B]" : "text-[#94A3B8]"
                  }`}
                />
                <span className="sm:hidden">{item.label}</span>
                <span className="hidden sm:inline">{item.desktopLabel}</span>
                {active && (
                  <span className="absolute inset-x-2 bottom-0 h-[2px] rounded-full bg-[#D82D8B]" />
                )}
              </Link>
            );
          })}
        </nav>

        {/* Right: Quiet System Status + Shortcut Hint */}
        <div className="flex shrink-0 items-center gap-2">
          <div ref={popoverRef} className="relative">
            <button
              type="button"
              onClick={() => setPopoverOpen((prev) => !prev)}
              aria-expanded={popoverOpen}
              aria-label="Trạng thái kết nối hệ thống"
              className="inline-flex h-8 items-center gap-1.5 rounded-lg border border-[#E6E8EC] bg-white px-2.5 text-xs font-medium text-[#475569] transition hover:border-slate-300 hover:text-[#0F172A]"
            >
              <span
                className={`h-2 w-2 rounded-full ${
                  healthError
                    ? "bg-[#DC2626]"
                    : isHealthy
                      ? hasLiveAi
                        ? "bg-[#10B981]"
                        : "bg-[#F59E0B]"
                      : "bg-slate-300"
                }`}
              />
              <span className="hidden md:inline">
                {healthError
                  ? "Mất kết nối"
                  : !health
                    ? "Đang kết nối"
                    : hasLiveAi
                      ? "AI trực tiếp"
                      : "Chế độ quy tắc"}
              </span>
            </button>

            {popoverOpen && (
              <div className="absolute right-0 mt-2 w-72 rounded-xl border border-[#E6E8EC] bg-white p-3.5 text-xs shadow-lg">
                <div className="flex items-center justify-between border-b border-slate-100 pb-2">
                  <span className="font-semibold text-[#0F172A]">
                    Trạng thái máy chủ kiểm chứng
                  </span>
                  <span
                    className={`rounded-md px-1.5 py-0.5 text-[11px] font-medium ${
                      isHealthy
                        ? "bg-[#ECFDF5] text-[#047857]"
                        : "bg-[#FEF2F2] text-[#B91C1C]"
                    }`}
                  >
                    {isHealthy ? "Hoạt động" : "Gián đoạn"}
                  </span>
                </div>
                <dl className="mt-2.5 space-y-1.5 text-[11px]">
                  <div className="flex items-center justify-between">
                    <dt className="text-[#475569]">Cơ sở dữ liệu</dt>
                    <dd className="font-medium text-[#0F172A]">
                      {health?.db_ok ? "Sẵn sàng" : "Chưa kết nối"}
                    </dd>
                  </div>
                  <div className="flex items-center justify-between">
                    <dt className="text-[#475569]">Bộ giải đối chiếu</dt>
                    <dd className="font-mono tabular-nums text-[#0F172A]">
                      {health?.z3_ok ? `Z3 ${health.z3_version}` : "Lỗi"}
                    </dd>
                  </div>
                  <div className="flex items-start justify-between gap-3 pt-1">
                    <dt className="shrink-0 text-[#475569]">Nguồn đọc thể lệ</dt>
                    <dd className="text-right font-medium text-[#0F172A]">
                      {hasLiveAi
                        ? providers.slice(0, 2).join(", ")
                        : "Quy tắc tiếng Việt cục bộ"}
                    </dd>
                  </div>
                </dl>
              </div>
            )}
          </div>

          <kbd
            title="Phím tắt chạy kiểm tra nhanh"
            className="hidden items-center gap-0.5 rounded-md border border-[#E6E8EC] bg-[#F8F9FB] px-2 py-1 font-mono text-[11px] text-[#94A3B8] xl:inline-flex"
          >
            Ctrl ↵
          </kbd>
        </div>
      </div>
    </header>
  );
}
