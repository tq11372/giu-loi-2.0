"use client";

import React, { useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  HelpCircle,
  Sparkles,
  Wand2,
} from "lucide-react";
import type {
  AmbiguityQuestion,
  ClauseCoverageItem,
} from "@/generated/api-types";
import { formatVnd } from "@/lib/api";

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
}: PolicyEditor3ColorProps) {
  const [activeClauseId, setActiveClauseId] = useState<string | null>(null);
  const activeClause = clauseCoverage.find((c) => c.clause_id === activeClauseId) || null;

  // Normalize to Unicode NFC BEFORE slicing UTF-16 offsets so macOS NFD paste never drifts!
  const renderHighlightedText = () => {
    if (!clauseCoverage.length) return null;
    const nfcText = promiseText.normalize("NFC");
    const segments: React.ReactNode[] = [];
    let cursor = 0;

    const sorted = [...clauseCoverage].sort(
      (a, b) => (a.utf16_start ?? a.char_start) - (b.utf16_start ?? b.char_start),
    );

    for (const cl of sorted) {
      const s = cl.utf16_start ?? cl.char_start;
      const e = cl.utf16_end ?? cl.char_end;
      if (s > cursor) {
        segments.push(
          <span key={`gap-${cursor}`} className="text-slate-500">
            {nfcText.slice(cursor, s)}
          </span>,
        );
      }

      const sliceText = nfcText.slice(s, e) || cl.text;
      let styleClass =
        "bg-emerald-50 text-emerald-950 ring-1 ring-emerald-300 hover:bg-emerald-100";
      let badgeDot = "bg-emerald-500";
      if (cl.tier === "AMBIGUOUS") {
        styleClass =
          "bg-amber-50 text-amber-950 ring-2 ring-amber-400 hover:bg-amber-100 font-medium";
        badgeDot = "bg-amber-500 animate-pulse";
      } else if (cl.tier === "UNMODELED") {
        styleClass =
          "bg-orange-50 text-orange-950 ring-1 ring-orange-300 hover:bg-orange-100";
        badgeDot = "bg-orange-500";
      }

      segments.push(
        <button
          key={cl.clause_id}
          type="button"
          onClick={() =>
            setActiveClauseId(activeClauseId === cl.clause_id ? null : cl.clause_id)
          }
          className={`inline rounded-md px-1.5 py-0.5 text-left text-sm leading-relaxed transition ${styleClass}`}
          title={cl.formal_summary || cl.warning_note || "Nhấn để xem chi tiết ánh xạ quy tắc"}
        >
          <span className={`mr-1.5 inline-block h-2 w-2 rounded-full ${badgeDot}`} />
          {sliceText}
        </button>,
      );
      cursor = Math.max(cursor, e);
    }

    if (cursor < nfcText.length) {
      segments.push(
        <span key="tail" className="text-slate-500">
          {nfcText.slice(cursor)}
        </span>,
      );
    }
    return segments;
  };

  return (
    <div className="flex flex-col rounded-2xl border border-slate-200 bg-white shadow-sm">
      {/* Header */}
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 px-5 py-3.5">
        <div>
          <div className="flex items-center gap-2">
            <span className="inline-flex h-6 w-6 items-center justify-center rounded-md bg-slate-900 text-xs font-bold text-white">
              1
            </span>
            <h2 className="text-sm font-bold text-slate-900">
              Thể lệ khách hàng đọc
            </h2>
          </div>
        </div>
        <button
          type="button"
          onClick={onAnalyzeText}
          disabled={isAnalyzing || promiseText.trim().length < 5}
          className="inline-flex items-center gap-1.5 rounded-lg bg-slate-900 px-3 py-1.5 text-xs font-semibold text-white shadow-sm transition hover:bg-slate-800 disabled:opacity-50"
        >
          <Wand2 className="h-3.5 w-3.5 text-emerald-400" />
          {isAnalyzing ? "Đang phân tích..." : "Đọc thể lệ và tìm chỗ cần làm rõ"}
        </button>
      </div>

      {/* Editable Vietnamese T&C Box */}
      <div className="p-4">
        <textarea
          aria-label="Thể lệ khách hàng đọc"
          aria-describedby="policy-data-notice"
          value={promiseText}
          onChange={(e) => onPromiseTextChange(e.target.value)}
          rows={4}
          placeholder="Ví dụ: Hoàn 20.000đ cho đơn đầu tiên từ 200.000đ..."
          className="w-full rounded-xl border border-slate-200 bg-slate-50/70 p-3.5 text-sm leading-relaxed text-slate-900 placeholder:text-slate-400 focus:border-slate-900 focus:bg-white focus:outline-none focus:ring-2 focus:ring-slate-900/10"
        />
        <p id="policy-data-notice" className="mt-1 text-xs text-slate-600">
          Chỉ nhập nội dung công khai hoặc giả lập. Khi bật AI, văn bản có thể được gửi đến nhà cung cấp AI.
        </p>

        {/* 3-Color Semantic Coverage Map */}
        {clauseCoverage.length > 0 && (
          <div className="mt-3.5 rounded-xl border border-slate-200 bg-slate-50/50 p-3.5">
            <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
              <span className="text-xs font-bold uppercase tracking-wider text-slate-600">
                Cách hệ thống đọc từng điều khoản
              </span>
              <div className="flex flex-wrap items-center gap-2.5 text-[11px] font-medium">
                <span className="inline-flex items-center gap-1 text-emerald-800">
                  <span className="h-2 w-2 rounded-full bg-emerald-500" /> Đã ghi nhận điều kiện
                </span>
                <span className="inline-flex items-center gap-1 text-amber-800">
                  <span className="h-2 w-2 rounded-full bg-amber-500" /> Mơ hồ cần chốt
                </span>
                <span className="inline-flex items-center gap-1 text-orange-800">
                  <span className="h-2 w-2 rounded-full bg-orange-500" /> Điều khoản ngoài cấu hình
                </span>
              </div>
            </div>

            <div className="space-y-1 text-sm leading-7">{renderHighlightedText()}</div>

            {activeClause && (
              <div className="mt-3 space-y-2 rounded-lg border border-slate-200 bg-white p-3 text-xs">
                {activeClause.warning_note && <p className="text-orange-800">{activeClause.warning_note}</p>}
                <details>
                  <summary className="cursor-pointer font-semibold text-slate-700">Chi tiết kỹ thuật cho Kỹ sư</summary>
                  <p className="mt-2 font-mono text-slate-700">
                    {activeClause.clause_id} · {activeClause.tier}{compilerEngine ? ` · ${compilerEngine}` : ""}
                  </p>
                {activeClause.formal_summary && (
                  <p className="mt-1 font-mono text-emerald-700">
                    Quy tắc đối chiếu: {activeClause.formal_summary}
                  </p>
                )}
                {activeClause.mapped_paths && activeClause.mapped_paths.length > 0 && (
                  <p className="mt-1 text-slate-500">
                    Ánh xạ trường: <code className="font-mono">{activeClause.mapped_paths.join(", ")}</code>
                  </p>
                )}
                </details>
              </div>
            )}
          </div>
        )}

        {/* Interactive Solver-Backed Ambiguity Cards (`P4.3`) */}
        {ambiguityQuestions.length > 0 && (
          <div className="mt-4 space-y-3">
            <div className="flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-amber-800">
              <HelpCircle className="h-4 w-4 text-amber-600" />
              <span>
                Phát hiện {ambiguityQuestions.length} điều kiện cần làm rõ để tính đúng tiền
              </span>
            </div>

            {ambiguityQuestions.map((q) => {
              const currentChoice = selectedResolutions[q.ambiguity_id];
              return (
                <div
                  key={q.ambiguity_id}
                  className="rounded-xl border-2 border-amber-300 bg-amber-50/70 p-3.5 transition"
                >
                  <div className="flex items-start justify-between gap-2">
                    <p className="text-xs font-bold text-slate-900">{q.question_vi}</p>
                    {currentChoice ? (
                      <span className="inline-flex shrink-0 items-center gap-1 rounded-full bg-emerald-100 px-2 py-0.5 text-[11px] font-bold text-emerald-800">
                        <CheckCircle2 className="h-3 w-3" /> Đã chốt {currentChoice}
                      </span>
                    ) : (
                      <span className="inline-flex shrink-0 items-center gap-1 rounded-full bg-amber-200 px-2 py-0.5 text-[11px] font-bold text-amber-900">
                        <AlertTriangle className="h-3 w-3" /> Cần xác nhận
                      </span>
                    )}
                  </div>

                  <p className="mt-1.5 rounded-md bg-white/80 px-2.5 py-1.5 font-mono text-[11px] text-slate-700 ring-1 ring-amber-200">
                    <Sparkles className="mr-1 inline h-3 w-3 text-amber-600" />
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
                          className={`flex flex-col justify-between rounded-lg border p-2.5 text-left text-xs transition disabled:opacity-60 ${
                            chosen
                              ? "border-slate-900 bg-slate-900 text-white shadow-sm"
                              : "border-amber-300 bg-white text-slate-800 hover:border-slate-500"
                          }`}
                        >
                          <span className="font-semibold">
                            Phương án {optKey}: {opt.label_vi}
                          </span>
                          {opt.payout_in_example_vnd != null && <span
                            className={`mt-1.5 inline-block font-mono text-[11px] font-bold ${
                              chosen ? "text-emerald-300" : "text-emerald-700"
                            }`}
                          >
                            Ví dụ trên nhận {formatVnd(opt.payout_in_example_vnd)}
                          </span>}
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
    </div>
  );
}
