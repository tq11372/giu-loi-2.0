"use client";

import React, { useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  ChevronRight,
  HelpCircle,
  Sparkles,
} from "lucide-react";
import type {
  AmbiguityQuestion,
  ClauseCoverageItem,
} from "@/generated/api-types";
import { DEGRADED_REASON_LABELS, formatVnd } from "@/lib/api";

export interface QuickAiSample {
  id: string;
  label: string;
  text: string;
}

export const QUICK_AI_SAMPLES: QuickAiSample[] = [
  {
    id: "unaccented-ai",
    label: "Câu không dấu (AI)",
    text: "don tu 145k giam 12%, max 22k, moi kh 1 lan thoi nha",
  },
  {
    id: "food-order-ai",
    label: "Đồ ăn 187k (AI)",
    text: "Mỗi khách chỉ được hoàn một lần. Hóa đơn đồ ăn từ 187.000 đồng sau khi trừ mã của quán được hoàn 13%, tối đa 24.000 đồng. Chỉ áp dụng cho 37 khách đầu tiên mỗi tối.",
  },
  {
    id: "contradiction-cap",
    label: "Thưởng > trần",
    text: "Hoàn ngay 50.000đ cho mỗi đơn hàng từ 200.000đ tính trên số tiền thực trả chưa gồm phí giao hàng. Mức hoàn tối đa cho mỗi giao dịch không vượt quá 20.000đ.",
  },
  {
    id: "ambiguous-first",
    label: "Câu mơ hồ đơn đầu",
    text: "Hoàn 10% tối đa 20.000đ cho đơn đầu tiên từ 100.000đ. Tối đa 1 lượt/toàn chương trình.",
  },
];

interface PolicyEditor3ColorProps {
  promiseText: string;
  onPromiseTextChange: (next: string) => void;
  clauseCoverage: ClauseCoverageItem[];
  ambiguityQuestions: AmbiguityQuestion[];
  selectedResolutions: Record<string, "A" | "B">;
  onSelectResolution: (ambiguityId: string, choice: "A" | "B") => void;
  isResolving: boolean;
  onAnalyzeText: () => void;
  isAnalyzing: boolean;
  compilerEngine?: string;
  degradedReason?: string | null;
  hasGroundedPayout?: boolean;
  onSelectQuickSample?: (sample: QuickAiSample) => void;
}

function getEngineBadge(
  engine?: string,
  degradedReason?: string | null,
): {
  label: string;
  tone: string;
  detail?: string;
} {
  if (!engine) {
    return {
      label: "Chưa phân tích",
      tone: "border-[#E6E8EC] bg-[#F8F9FB] text-[#475569]",
    };
  }
  if (engine === "preset-curated-ir") {
    return {
      label: "Kịch bản mẫu",
      tone: "border-[#E6E8EC] bg-[#F8F9FB] text-[#475569]",
    };
  }
  if (/fallback|degraded/i.test(engine)) {
    const reasonText = degradedReason
      ? DEGRADED_REASON_LABELS[degradedReason]
      : undefined;
    return {
      label: "Chế độ dự phòng (Quy tắc)",
      tone: "border-[#FDE68A] bg-[#FFFBEB] text-[#B45309]",
      detail: reasonText,
    };
  }
  if (/deterministic|grammar/i.test(engine)) {
    return {
      label: "Bộ quy tắc tiếng Việt",
      tone: "border-[#E6E8EC] bg-[#F8F9FB] text-[#475569]",
    };
  }
  const cleanName = engine.replace(/^(?:db-cache|cache):/i, "");
  const isCache = /^(?:db-cache|cache):/i.test(engine);
  return {
    label: isCache ? `AI (cache · ${cleanName})` : `AI trực tiếp (${cleanName})`,
    tone: "border-[#F5D0E6] bg-[#FDF2F8] text-[#BE185D]",
  };
}

export function PolicyEditor3Color({
  promiseText,
  onPromiseTextChange,
  clauseCoverage,
  ambiguityQuestions,
  selectedResolutions,
  onSelectResolution,
  isResolving,
  onAnalyzeText,
  isAnalyzing,
  compilerEngine,
  degradedReason,
  hasGroundedPayout = true,
  onSelectQuickSample,
}: PolicyEditor3ColorProps) {
  const [activeClauseId, setActiveClauseId] = useState<string | null>(null);
  const isPresetCurated =
    compilerEngine === "preset-curated-ir" && ambiguityQuestions.length === 0;
  const activeClause =
    clauseCoverage.find((c) => c.clause_id === activeClauseId) || null;
  const activeClauseEffectiveTier =
    activeClause && isPresetCurated && activeClause.tier === "AMBIGUOUS"
      ? "FORMALIZED"
      : activeClause?.tier;
  const showAmbiguousLegend =
    !isPresetCurated &&
    (ambiguityQuestions.length > 0 ||
      clauseCoverage.some((c) => c.tier === "AMBIGUOUS"));
  const badge = getEngineBadge(compilerEngine, degradedReason);
  const trimmedLen = promiseText.trim().length;

  // Normalize to Unicode NFC BEFORE slicing UTF-16 offsets so macOS NFD paste never drifts!
  const renderHighlightedText = () => {
    if (!clauseCoverage.length) return null;
    const nfcText = promiseText.normalize("NFC");
    const segments: React.ReactNode[] = [];
    let cursor = 0;

    const sorted = [...clauseCoverage].sort(
      (a, b) =>
        (a.utf16_start ?? a.char_start) - (b.utf16_start ?? b.char_start),
    );

    for (const cl of sorted) {
      const s = cl.utf16_start ?? cl.char_start;
      const e = cl.utf16_end ?? cl.char_end;
      if (s > cursor) {
        segments.push(
          <span key={`gap-${cursor}`} className="text-[#475569]">
            {nfcText.slice(cursor, s)}
          </span>,
        );
      }

      const sliceText = nfcText.slice(s, e) || cl.text;
      const isActive = activeClauseId === cl.clause_id;
      const effectiveTier =
        isPresetCurated && cl.tier === "AMBIGUOUS" ? "FORMALIZED" : cl.tier;

      let styleClass =
        "bg-[#ECFDF5]/70 text-[#065F46] border-b border-[#6EE7B7] hover:bg-[#ECFDF5]";
      if (effectiveTier === "AMBIGUOUS") {
        styleClass =
          "bg-[#FFFBEB] text-[#92400E] border-b-2 border-[#F59E0B] hover:bg-[#FEF3C7]";
      } else if (effectiveTier === "UNMODELED") {
        styleClass =
          "bg-[#FFF7ED] text-[#9A3412] border-b-2 border-[#FB923C] hover:bg-[#FFEDD5]";
      }

      segments.push(
        <button
          key={cl.clause_id}
          type="button"
          onClick={() => setActiveClauseId(isActive ? null : cl.clause_id)}
          className={`inline rounded-sm px-1 py-0.5 text-left text-[13px] leading-6 transition ${styleClass} ${
            isActive ? "ring-1 ring-[#0F172A]/25" : ""
          }`}
          title={
            (effectiveTier === "FORMALIZED" ? undefined : cl.warning_note) ||
            cl.formal_summary ||
            "Nhấn để xem cách hệ thống đọc mệnh đề này"
          }
        >
          {sliceText}
        </button>,
      );
      cursor = Math.max(cursor, e);
    }

    if (cursor < nfcText.length) {
      segments.push(
        <span key="tail" className="text-[#475569]">
          {nfcText.slice(cursor)}
        </span>,
      );
    }
    return segments;
  };

  return (
    <section className="surface-card flex flex-col overflow-hidden">
      {/* Header */}
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200/80 bg-[#FAFBFC] px-4 py-3 sm:px-5">
        <div className="flex min-w-0 items-center gap-2">
          <h2 className="text-[13px] font-semibold tracking-[-0.01em] text-[#0F172A]">
            Thể lệ khuyến mãi
          </h2>
          <span
            className={`max-w-[200px] truncate rounded-md border px-2 py-0.5 text-[11px] font-medium ${badge.tone}`}
            title={badge.label}
          >
            {badge.label}
          </span>
        </div>

        <button
          type="button"
          onClick={onAnalyzeText}
          disabled={isAnalyzing || promiseText.trim().length < 5}
          className="inline-flex h-8 items-center gap-1.5 rounded-lg border border-[#F5CFE4] bg-[#FDF2F8]/70 px-3 text-xs font-semibold text-[#A50064] shadow-[0_1px_2px_rgba(165,0,100,0.05)] transition hover:border-[#E5A6CB] hover:bg-[#FDF2F8] disabled:cursor-not-allowed disabled:opacity-50"
        >
          <Sparkles className="h-3.5 w-3.5 text-[#A50064]" />
          {isAnalyzing ? "Đang đọc…" : "Đọc bằng AI"}
        </button>
      </div>

      {/* Editor Body */}
      <div className="space-y-3.5 p-4 sm:px-5">
        <div>
          <textarea
            aria-label="Thể lệ khuyến mãi bằng tiếng Việt"
            aria-describedby="policy-data-notice"
            value={promiseText}
            onChange={(e) => onPromiseTextChange(e.target.value)}
            rows={3}
            placeholder="Dán hoặc nhập thể lệ khuyến mãi bằng tiếng Việt…"
            className="w-full resize-y rounded-lg border border-slate-200/90 bg-[#F8FAFC] px-3.5 py-2.5 text-[13.5px] leading-relaxed text-[#0F172A] placeholder:text-[#64748B] transition focus:border-[#0F172A] focus:bg-white focus:outline-none focus:ring-2 focus:ring-[#A50064]/15"
          />

          {/* Quick AI Sample Chips */}
          {onSelectQuickSample && (
            <div className="mt-2.5 flex flex-wrap items-center gap-1.5">
              <span className="text-[11px] font-medium text-[#64748B]">
                Thử nhanh:
              </span>
              {QUICK_AI_SAMPLES.map((sample) => (
                <button
                  key={sample.id}
                  type="button"
                  onClick={() => onSelectQuickSample(sample)}
                  className="inline-flex min-h-[28px] items-center gap-1 rounded-md border border-slate-200/90 bg-white px-2.5 py-1 text-[11px] font-medium text-[#334155] shadow-[0_1px_1px_rgba(15,23,42,0.03)] transition hover:border-[#A50064]/40 hover:bg-[#FDF2F8]/50 hover:text-[#A50064]"
                >
                  {sample.label}
                </button>
              ))}
            </div>
          )}

          <p id="policy-data-notice" className="mt-2 text-[11px] text-[#64748B]">
            Chỉ nhập thể lệ công khai hoặc dữ liệu giả lập (không nhập dữ liệu cá nhân).
          </p>

          {trimmedLen < 5 && (
            <p className="surface-inset mt-2 px-3 py-2 text-[11.5px] text-[#475569]">
              Nhập tối thiểu 5 ký tự thể lệ khuyến mãi (hoặc bấm một chip thử nhanh phía trên) để đọc và đối chiếu.
            </p>
          )}

          {badge.detail && (
            <div className="mt-2 flex items-start gap-2 rounded-lg border border-[#FDE68A] bg-[#FFFBEB] px-3 py-2 text-[11.5px] text-[#92400E]">
              <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-[#D97706]" />
              <span>
                <strong>Nguyên nhân dự phòng:</strong> {badge.detail}
              </span>
            </div>
          )}

          {!hasGroundedPayout && compilerEngine && (
            <div className="mt-2 flex items-start gap-2 rounded-lg border border-[#FDE68A] bg-[#FFFBEB] px-3 py-2 text-[11.5px] text-[#92400E]">
              <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-[#D97706]" />
              <span>
                Chưa thấy cam kết hoàn/giảm cụ thể trong văn bản — hệ thống sẽ không suy diễn mặc định thành quyết định chặn phát hành.
              </span>
            </div>
          )}
        </div>

        {/* 3-Color Legal-Annotation Semantic Coverage Map */}
        {clauseCoverage.length > 0 && (
          <div className="surface-inset p-3">
            <div className="mb-2 flex flex-wrap items-center justify-between gap-2 border-b border-slate-200/70 pb-2 text-[11px]">
              <span className="font-semibold text-[#334155]">
                Mức độ phủ ngữ nghĩa
              </span>
              <div className="flex items-center gap-3 text-[#475569]">
                <span className="inline-flex items-center gap-1">
                  <span className="h-2 w-2 rounded-full bg-[#10B981]" />
                  Đã hiểu
                </span>
                {showAmbiguousLegend && (
                  <span className="inline-flex items-center gap-1">
                    <span className="h-2 w-2 rounded-full bg-[#F59E0B]" />
                    Cần chốt
                  </span>
                )}
                <span className="inline-flex items-center gap-1">
                  <span className="h-2 w-2 rounded-full bg-[#F97316]" />
                  Ngoài cấu hình
                </span>
              </div>
            </div>

            <div className="leading-7">{renderHighlightedText()}</div>

            {activeClause && (
              <div className="animate-reveal mt-2.5 rounded-lg border border-slate-200/90 bg-white p-3 text-xs shadow-[0_1px_2px_rgba(15,23,42,0.03)]">
                {activeClauseEffectiveTier !== "FORMALIZED" &&
                activeClause.warning_note ? (
                  <p className="font-medium text-[#92400E]">
                    {activeClause.warning_note}
                  </p>
                ) : (
                  <p className="text-[#475569]">
                    Mệnh đề này đã được ánh xạ vào bộ kiểm chứng.
                  </p>
                )}
                <details className="mt-1.5 text-[11px] text-[#475569]">
                  <summary className="inline-flex cursor-pointer items-center gap-1 font-medium text-[#475569] hover:text-[#0F172A]">
                    <ChevronRight className="h-3 w-3" />
                    Chi tiết ánh xạ kỹ thuật
                  </summary>
                  <div className="mt-1.5 space-y-1 font-mono text-[11px] text-[#475569]">
                    <div>
                      {activeClause.clause_id} · {activeClauseEffectiveTier}
                    </div>
                    {activeClause.formal_summary && (
                      <div className="text-[#065F46]">
                        {activeClause.formal_summary}
                      </div>
                    )}
                    {activeClause.mapped_paths &&
                      activeClause.mapped_paths.length > 0 && (
                        <div>{activeClause.mapped_paths.join(", ")}</div>
                      )}
                  </div>
                </details>
              </div>
            )}
          </div>
        )}

        {/* Interactive Solver-Backed Ambiguity Cards */}
        {ambiguityQuestions.length > 0 && (
          <div className="space-y-2.5 pt-1">
            <div className="flex items-center gap-1.5 text-xs font-semibold text-[#92400E]">
              <HelpCircle className="h-3.5 w-3.5 shrink-0 text-[#D97706]" />
              <span>
                Cần chốt {ambiguityQuestions.length} điều kiện mơ hồ để tính đúng tiền
              </span>
            </div>

            {ambiguityQuestions.map((q) => {
              const currentChoice = selectedResolutions[q.ambiguity_id];
              return (
                <div
                  key={q.ambiguity_id}
                  className="rounded-xl border border-[#FDE68A] bg-[#FFFBEB]/80 p-3.5"
                >
                  <div className="flex items-start justify-between gap-2">
                    <p className="text-xs font-semibold leading-relaxed text-[#0F172A]">
                      {q.question_vi}
                    </p>
                    {currentChoice ? (
                      <span className="inline-flex shrink-0 items-center gap-1 rounded-md border border-[#A7F3D0] bg-[#ECFDF5] px-2 py-0.5 text-[11px] font-semibold text-[#065F46]">
                        <CheckCircle2 className="h-3 w-3" /> Đã chốt {currentChoice}
                      </span>
                    ) : (
                      <span className="inline-flex shrink-0 items-center gap-1 rounded-md border border-[#FDE68A] bg-white px-2 py-0.5 text-[11px] font-semibold text-[#92400E]">
                        <AlertTriangle className="h-3 w-3 text-[#D97706]" /> Chưa chốt
                      </span>
                    )}
                  </div>

                  <p className="mt-2 rounded-lg border border-[#FDE68A]/80 bg-white/90 px-2.5 py-1.5 font-mono text-[11px] tabular-nums text-[#334155]">
                    {q.concrete_scenario_vi}
                  </p>

                  <div className="mt-2.5 grid grid-cols-1 gap-2 sm:grid-cols-2">
                    {(["A", "B"] as const).map((optKey) => {
                      const opt = optKey === "A" ? q.option_a : q.option_b;
                      const chosen = currentChoice === optKey;
                      return (
                        <button
                          key={optKey}
                          type="button"
                          onClick={() => onSelectResolution(q.ambiguity_id, optKey)}
                          disabled={isResolving}
                          className={`flex flex-col justify-between rounded-lg border p-3 text-left text-xs transition disabled:opacity-60 ${
                            chosen
                              ? "border-[#0F172A] bg-[#0F172A] text-white shadow-[0_2px_6px_rgba(15,23,42,0.16)]"
                              : "border-slate-200/90 bg-white text-[#0F172A] hover:border-[#0F172A]/40 hover:bg-[#F8FAFC]"
                          }`}
                        >
                          <span className="font-medium leading-snug">
                            <span className="font-semibold">Cách {optKey}:</span>{" "}
                            {opt.label_vi}
                          </span>
                          {opt.payout_in_example_vnd != null && (
                            <span
                              className={`mt-2 inline-flex items-center font-mono text-[11.5px] font-semibold tabular-nums ${
                                chosen ? "text-emerald-300" : "text-[#065F46]"
                              }`}
                            >
                              Ví dụ nhận {formatVnd(opt.payout_in_example_vnd)}
                            </span>
                          )}
                        </button>
                      );
                    })}
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </div>
    </section>
  );
}
