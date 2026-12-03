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
  { id: "READING", label: "Đang đọc thể lệ tiếng Việt" },
  { id: "SOLVING", label: "Đang tìm kịch bản gây lệch" },
  { id: "CHECKING", label: "Đang đối chiếu số tiền" },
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
          <div className="flex items-center gap-2.5 text-sm font-semibold text-[#0F172A]">
            <Loader2 className="h-4 w-4 animate-spin text-[#D82D8B]" />
            <span>Đang kiểm duyệt chiến dịch…</span>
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
                      ? "border-[#111827]/20 bg-[#F8F9FB] font-medium text-[#0F172A]"
                      : done
                        ? "border-[#A7F3D0] bg-[#ECFDF5]/60 text-[#047857]"
                        : "border-[#E6E8EC] bg-white text-[#94A3B8]"
                  }`}
                >
                  {done ? (
                    <Check className="h-3.5 w-3.5 shrink-0 text-[#047857]" />
                  ) : (
                    <span
                      className={`h-2 w-2 shrink-0 rounded-full ${
                        current ? "animate-pulse bg-[#D82D8B]" : "bg-slate-200"
                      }`}
                    />
                  )}
                  <span className="truncate">{step.label}</span>
                </li>
              );
            })}
          </ol>
        </div>

        {/* Calm Skeleton matching Receipt Diff Card */}
        <div className="surface-card space-y-3 p-5">
          <div className="h-4 w-48 animate-pulse rounded bg-slate-100" />
          <div className="space-y-2 pt-1">
            <div className="h-12 w-full animate-pulse rounded-lg bg-[#F8F9FB]" />
            <div className="h-12 w-full animate-pulse rounded-lg bg-[#F8F9FB]" />
          </div>
          <div className="flex items-center justify-between border-t border-[#E6E8EC] pt-3">
            <div className="h-4 w-36 animate-pulse rounded bg-slate-100" />
            <div className="h-6 w-28 animate-pulse rounded bg-slate-100" />
          </div>
        </div>
      </div>
    );
  }

  if (isInputEmpty) {
    return (
      <div className="surface-card p-6">
        <h2 className="text-base font-semibold text-[#0F172A]">
          Chưa có nội dung thể lệ để đối chiếu
        </h2>
        <p className="mt-1.5 text-xs leading-relaxed text-[#475569]">
          Nhập thể lệ khuyến mãi bằng tiếng Việt ở cột bên trái (tối thiểu 5 ký tự), chọn một kịch bản mẫu ở thanh trên, hoặc thử nhanh câu không dấu bằng AI.
        </p>
        <div className="mt-4 flex flex-wrap items-center gap-2.5">
          <button
            type="button"
            onClick={onTryAiSample}
            className="inline-flex h-9 items-center gap-1.5 rounded-lg bg-[#111827] px-4 text-xs font-semibold text-white transition hover:bg-[#1F2937]"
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
        className="rounded-xl border border-[#FDE68A] bg-[#FFFBEB] p-5 shadow-[0_1px_2px_rgba(16,24,40,0.04)]"
      >
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="flex items-start gap-3">
            <span className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border border-[#FDE68A] bg-white text-[#B45309]">
              <AlertTriangle className="h-4 w-4" />
            </span>
            <div>
              <h2 className="text-[15px] font-semibold text-[#0F172A]">
                Thể lệ, cấu hình hoặc phạm vi kiểm tra đã thay đổi
              </h2>
              <p className="mt-1 text-xs leading-relaxed text-[#B45309]">
                Kết quả đối chiếu và quyết định phát hành cũ đã bị vô hiệu hóa để tránh dùng nhầm kết luận của phiên bản trước. Bấm kiểm tra lại để cập nhật bằng chứng mới.
              </p>
            </div>
          </div>

          <button
            type="button"
            onClick={onRunVerification}
            disabled={!canRun}
            className="inline-flex h-9 shrink-0 items-center gap-1.5 rounded-lg bg-[#111827] px-4 text-xs font-semibold text-white transition hover:bg-[#1F2937] disabled:opacity-50"
          >
            <Zap className="h-3.5 w-3.5" />
            Kiểm tra lại ngay
          </button>
        </div>
      </div>
    );
  }

  if (unresolvedCount > 0) {
    return (
      <div className="rounded-xl border border-[#FDE68A] bg-[#FFFBEB] p-5 shadow-[0_1px_2px_rgba(16,24,40,0.04)]">
        <div className="flex items-start gap-3">
          <span className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border border-[#FDE68A] bg-white text-[#B45309]">
            <AlertTriangle className="h-4 w-4" />
          </span>
          <div>
            <h2 className="text-[15px] font-semibold text-[#0F172A]">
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
    <div className="surface-card p-6">
      <h2 className="text-base font-semibold text-[#0F172A]">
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
          className="inline-flex h-9 items-center gap-1.5 rounded-lg bg-[#111827] px-4 text-xs font-semibold text-white transition hover:bg-[#1F2937] disabled:opacity-50"
        >
          <Zap className="h-3.5 w-3.5" />
          Kiểm tra ngay
        </button>
        <button
          type="button"
          onClick={onTryAiSample}
          className="inline-flex h-9 items-center gap-1.5 rounded-lg border border-[#E6E8EC] bg-white px-3.5 text-xs font-medium text-[#0F172A] transition hover:bg-[#F8F9FB]"
        >
          <Sparkles className="h-3.5 w-3.5 text-[#D82D8B]" />
          Thử câu không dấu bằng AI
        </button>
      </div>
    </div>
  );
}
