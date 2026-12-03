"use client";

import React from "react";
import { AlertTriangle, Check, Loader2, Sparkles, Zap } from "lucide-react";

interface CampaignProofProps {
  loading: boolean;
  loadingStage?: "READING" | "SOLVING" | "CHECKING";
  hasUnsavedEdits: boolean;
  unresolvedCount: number;
  isInputEmpty?: boolean;
  onRunVerification: () => void;
  onTryAiSample: () => void;
  canRun: boolean;
}

const PROGRESS_STEPS = [
  { id: "READING", label: "Đọc thể lệ tiếng Việt" },
  { id: "SOLVING", label: "Tìm hóa đơn gây lệch" },
  { id: "CHECKING", label: "Đối chiếu Python Oracle" },
] as const;

export function CampaignProof({
  loading,
  loadingStage = "SOLVING",
  hasUnsavedEdits,
  unresolvedCount,
  isInputEmpty = false,
  onRunVerification,
  onTryAiSample,
  canRun,
}: CampaignProofProps) {
  if (loading) {
    const activeIdx = PROGRESS_STEPS.findIndex((s) => s.id === loadingStage);
    return (
      <div className="space-y-4" role="status" aria-live="polite">
        <div className="surface-card p-5">
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-2.5 text-[13.5px] font-semibold text-[#0F172A]">
              <Loader2 className="h-4 w-4 animate-spin text-[#A50064]" />
              <span>Đang kiểm duyệt chiến dịch…</span>
            </div>
            <span className="font-mono text-[11px] text-[#64748B]">
              Z3 SMT + Oracle
            </span>
          </div>
          <ol className="mt-3.5 grid grid-cols-1 gap-2 sm:grid-cols-3">
            {PROGRESS_STEPS.map((step, idx) => {
              const done = idx < activeIdx;
              const current = idx === activeIdx;
              return (
                <li
                  key={step.id}
                  className={`flex items-center gap-2 rounded-lg border px-3 py-2 text-xs transition ${
                    current
                      ? "border-[#F5CFE4] bg-[#FDF2F8]/60 font-semibold text-[#0F172A]"
                      : done
                        ? "border-[#A7F3D0] bg-[#ECFDF5]/70 font-medium text-[#065F46]"
                        : "border-slate-200/80 bg-[#F8FAFC] text-[#64748B]"
                  }`}
                >
                  {done ? (
                    <Check className="h-3.5 w-3.5 shrink-0 text-[#059669]" />
                  ) : (
                    <span
                      className={`h-2 w-2 shrink-0 rounded-full ${
                        current ? "animate-pulse bg-[#A50064]" : "bg-slate-300"
                      }`}
                    />
                  )}
                  <span className="truncate">{step.label}</span>
                </li>
              );
            })}
          </ol>
        </div>

        {/* CLS-0 Shimmer Skeleton matching Hero Verdict + Receipt Table */}
        <div className="surface-card overflow-hidden">
          <div className="border-b border-slate-100 p-5">
            <div className="flex items-center gap-2">
              <div className="skeleton-shimmer h-5 w-32 rounded-md" />
              <div className="skeleton-shimmer h-5 w-36 rounded-md" />
            </div>
            <div className="skeleton-shimmer mt-3 h-7 w-72 rounded-md" />
            <div className="skeleton-shimmer mt-2 h-4 w-full max-w-md rounded-md" />
          </div>
          <div className="space-y-2.5 p-5">
            <div className="skeleton-shimmer h-14 w-full rounded-lg" />
            <div className="skeleton-shimmer h-14 w-full rounded-lg" />
          </div>
          <div className="flex items-center justify-between border-t border-slate-100 bg-[#F8FAFC] px-5 py-3.5">
            <div className="skeleton-shimmer h-4 w-40 rounded-md" />
            <div className="skeleton-shimmer h-6 w-28 rounded-md" />
          </div>
        </div>
      </div>
    );
  }

  if (isInputEmpty) {
    return (
      <div className="surface-card animate-reveal p-6">
        <span className="inline-flex items-center gap-1.5 rounded-md border border-slate-200/90 bg-[#F8FAFC] px-2 py-0.5 text-[11px] font-medium text-[#475569]">
          Bắt đầu đối chiếu
        </span>
        <h2 className="mt-2.5 text-base font-semibold tracking-[-0.015em] text-[#0F172A]">
          Chưa có nội dung thể lệ để đối chiếu
        </h2>
        <p className="mt-1.5 max-w-xl text-xs leading-relaxed text-[#475569]">
          Nhập thể lệ khuyến mãi bằng tiếng Việt ở cột bên trái (tối thiểu 5 ký tự), chọn một kịch bản mẫu ở thanh trên, hoặc thử nhanh câu không dấu bằng AI.
        </p>
        <div className="mt-4 flex flex-wrap items-center gap-2.5">
          <button
            type="button"
            onClick={onTryAiSample}
            className="btn-primary h-9 px-4"
          >
            <Sparkles className="h-3.5 w-3.5 text-[#F472B6]" />
            Thử câu không dấu bằng AI
          </button>
        </div>
      </div>
    );
  }

  if (hasUnsavedEdits) {
    return (
      <div
        role="status"
        className="surface-card animate-reveal border-l-4 border-l-[#D97706] bg-gradient-to-r from-[#FFFBEB]/80 via-white to-white p-5"
      >
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="flex items-start gap-3">
            <span className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border border-[#FDE68A] bg-[#FFFBEB] text-[#B45309]">
              <AlertTriangle className="h-4 w-4" />
            </span>
            <div>
              <h2 className="text-[14.5px] font-semibold tracking-[-0.01em] text-[#0F172A]">
                Thể lệ, cấu hình hoặc phạm vi kiểm tra đã thay đổi
              </h2>
              <p className="mt-1 text-xs leading-relaxed text-[#78350F]">
                Kết quả đối chiếu và quyết định phát hành cũ đã bị vô hiệu hóa để tránh dùng nhầm kết luận của phiên bản trước. Bấm kiểm tra lại để cập nhật bằng chứng mới.
              </p>
            </div>
          </div>

          <button
            type="button"
            onClick={onRunVerification}
            disabled={!canRun}
            className="btn-primary h-9 shrink-0 px-4"
          >
            <Zap className="h-3.5 w-3.5 text-[#F472B6]" />
            Kiểm tra lại ngay
          </button>
        </div>
      </div>
    );
  }

  if (unresolvedCount > 0) {
    return (
      <div className="surface-card animate-reveal border-l-4 border-l-[#D97706] bg-gradient-to-r from-[#FFFBEB]/80 via-white to-white p-5">
        <div className="flex items-start gap-3">
          <span className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border border-[#FDE68A] bg-[#FFFBEB] text-[#B45309]">
            <AlertTriangle className="h-4 w-4" />
          </span>
          <div>
            <h2 className="text-[14.5px] font-semibold tracking-[-0.01em] text-[#0F172A]">
              Còn {unresolvedCount} điều kiện mơ hồ cần chốt trước khi đối chiếu
            </h2>
            <p className="mt-1 text-xs leading-relaxed text-[#475569]">
              Chọn Cách A hoặc Cách B ở cột Thể lệ bên trái để khóa cách hiểu thống nhất giữa Marketing và Kỹ thuật, sau đó bấm <strong>Kiểm tra ngay</strong>.
            </p>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="surface-card animate-reveal p-6">
      <h2 className="text-base font-semibold tracking-[-0.015em] text-[#0F172A]">
        Sẵn sàng đối chiếu thể lệ và cấu hình
      </h2>
      <p className="mt-1.5 text-xs leading-relaxed text-[#475569]">
        Bấm <strong>Kiểm tra ngay</strong> để tìm hóa đơn gây lệch tiền (nếu có) và nhận đề xuất vá trước khi phát hành.
      </p>
      <div className="mt-4 flex flex-wrap items-center gap-2.5">
        <button
          type="button"
          onClick={onRunVerification}
          disabled={!canRun}
          className="btn-primary h-9 px-4"
        >
          <Zap className="h-3.5 w-3.5 text-[#F472B6]" />
          Kiểm tra ngay
        </button>
        <button
          type="button"
          onClick={onTryAiSample}
          className="btn-secondary h-9 px-3.5"
        >
          <Sparkles className="h-3.5 w-3.5 text-[#A50064]" />
          Thử câu không dấu bằng AI
        </button>
      </div>
    </div>
  );
}
