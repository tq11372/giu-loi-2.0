"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import {
  AlertOctagon,
  AlertTriangle,
  BookmarkCheck,
  BookmarkPlus,
  Check,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Copy,
  ExternalLink,
  MessageSquareText,
  Play,
  ShieldCheck,
  Trash2,
  Wrench,
} from "lucide-react";
import type {
  CampaignSpec,
  CiGateResponse,
  CounterexampleWitness,
  FieldPatchDiff,
  PlainViSemanticDiffItem,
  RegressionSuiteResponse,
  VerifyEquivalenceResponse,
} from "@/generated/api-types";
import {
  BANK_STATUS_LABELS,
  CATEGORY_LABELS,
  DEGRADED_REASON_LABELS,
  FIELD_ORIGIN_LABELS,
  formatMinuteOfDay,
  formatVnd,
  SEGMENT_LABELS,
  SOURCE_LABELS,
  STATUS_LABELS,
} from "@/lib/api";
import {
  CompilerComparison,
  type CompileMeasurement,
} from "@/components/studio/CompilerComparison";

interface VerificationResultsPanelProps {
  result: VerifyEquivalenceResponse;
  promiseTextFallback?: string;
  onApplyConfigPatch?: (patchedConfig: CampaignSpec) => void;
  onApplyPromisePatch?: (
    rewrittenText: string,
    patchedPromise: CampaignSpec,
  ) => void;
  regressionSuite: RegressionSuiteResponse | null;
  onSaveWitnessToRegression: (
    witness: CounterexampleWitness,
    title: string,
  ) => Promise<void> | void;
  onDeleteRegressionCase: (testId: string) => Promise<void> | void;
  onRunCiGate: (
    ackUnmodeled: boolean,
    reviewerId?: string,
  ) => Promise<void> | void;
  ciGateResult: CiGateResponse | null;
  measurement?: CompileMeasurement | null;
  readOnly?: boolean;
}

type EngineerTab = "PROOF_IR" | "AI_VS_GRAMMAR" | "REGRESSION_EXPORT" | "AUDIT";

interface TxOrderMeta {
  createdOrder: number;
  createdDay: number;
  createdMinute: number;
  paidDay: number;
  paidMinute: number;
  paidAbs: number;
  paidRank: number | null;
  lagMinutes: number;
}

function computeTxOrderMeta(witness: CounterexampleWitness): {
  items: TxOrderMeta[];
  hasReorder: boolean;
} {
  const raw = witness.transactions.map((tx, idx) => {
    const createdDay = tx.created_day ?? 0;
    const createdMinute = tx.created_minute ?? 720;
    const lagMinutes = tx.payment_lag_minutes ?? 0;
    const createdAbs = createdDay * 1440 + createdMinute;
    const paidAbs = createdAbs + lagMinutes;
    return {
      idx,
      status: tx.status ?? "SUCCESS",
      createdOrder: idx + 1,
      createdDay,
      createdMinute,
      paidDay: Math.floor(paidAbs / 1440),
      paidMinute: paidAbs % 1440,
      paidAbs,
      lagMinutes,
    };
  });

  const paidOrder = raw
    .filter((item) => item.status !== "CANCELLED")
    .sort((a, b) => (a.paidAbs !== b.paidAbs ? a.paidAbs - b.paidAbs : a.idx - b.idx));
  const rankByIdx = new Map<number, number>();
  paidOrder.forEach((item, rankIdx) => {
    rankByIdx.set(item.idx, rankIdx + 1);
  });

  const items: TxOrderMeta[] = raw.map((item) => ({
    createdOrder: item.createdOrder,
    createdDay: item.createdDay,
    createdMinute: item.createdMinute,
    paidDay: item.paidDay,
    paidMinute: item.paidMinute,
    paidAbs: item.paidAbs,
    paidRank: rankByIdx.get(item.idx) ?? null,
    lagMinutes: item.lagMinutes,
  }));

  let hasReorder = false;
  for (let i = 0; i < paidOrder.length - 1; i += 1) {
    if (paidOrder[i].idx > paidOrder[i + 1].idx) {
      hasReorder = true;
      break;
    }
  }
  return { items, hasReorder };
}

function buildMarketingQuestion(witness: CounterexampleWitness): string {
  const txs = witness.transactions;
  const pTot = formatVnd(witness.promise_trace.total_final_reward);
  const cTot = formatVnd(witness.config_trace.total_final_reward);
  const absDelta = formatVnd(Math.abs(witness.delta_vnd));
  const { items: orderMeta, hasReorder } = computeTxOrderMeta(witness);

  if (txs.length === 1) {
    const t = txs[0];
    const parts = [`Đơn #1 trị giá ${formatVnd(t.gross_amount ?? 0)}`];
    if ((t.other_discount ?? 0) > 0) {
      parts.push(`giảm phụ ${formatVnd(t.other_discount ?? 0)}`);
    }
    if (t.status === "REFUNDED_PARTIAL") {
      parts.push(`hoàn một phần ${formatVnd(t.refund_amount ?? 0)}`);
    } else if (t.status === "REFUNDED_FULL") {
      parts.push("hoàn toàn bộ");
    }
    return `Khách đặt ${parts.join(", ")} — theo thể lệ nhận ${pTot} nhưng cấu hình đang tính ${cTot} (lệch ${absDelta}). Nhờ anh/chị Marketing & Pháp chế chốt giúp mức hoàn đúng là ${pTot} hay ${cTot}?`;
  }

  const chain = txs
    .map((t, idx) => {
      const m = orderMeta[idx];
      const statusSuffix =
        t.status === "CANCELLED"
          ? " (đã hủy)"
          : t.status === "REFUNDED_FULL"
            ? " (hoàn toàn bộ)"
            : t.status === "REFUNDED_PARTIAL"
              ? ` (hoàn ${formatVnd(t.refund_amount ?? 0)})`
              : "";
      const orderDetail =
        hasReorder && m?.paidRank
          ? `, tạo #${m.createdOrder} lúc ${formatMinuteOfDay(m.createdMinute)} nhưng thanh toán #${m.paidRank} lúc ${formatMinuteOfDay(m.paidMinute)}`
          : "";
      return `Đơn #${t.tx_index ?? idx + 1} (${formatVnd(t.gross_amount ?? 0)}${statusSuffix}${orderDetail})`;
    })
    .join(" rồi ");

  return `Khách mua ${chain} — theo thể lệ nhận ${pTot} nhưng cấu hình đang trả ${cTot} (lệch ${absDelta}). Theo anh/chị trường hợp này có hoàn ${cTot === "0đ" ? pTot : cTot} không?`;
}

function WitnessReceiptCard({
  witness,
  promiseSpec,
  promiseTextFallback,
  fieldDiffs,
  semanticDiffs,
  onSaveRegression,
  savedRecently,
  isPrimary,
}: {
  witness: CounterexampleWitness;
  promiseSpec?: CampaignSpec;
  promiseTextFallback?: string;
  fieldDiffs?: FieldPatchDiff[];
  semanticDiffs?: PlainViSemanticDiffItem[];
  onSaveRegression?: (witness: CounterexampleWitness, title: string) => void;
  savedRecently: boolean;
  isPrimary: boolean;
}) {
  const [copiedQuestion, setCopiedQuestion] = useState(false);
  const isBroken = witness.direction === "BROKEN_PROMISE";
  const absDelta = Math.abs(witness.delta_vnd);
  const defaultTitle = isBroken
    ? `Trả thiếu ${formatVnd(absDelta)} (${witness.transactions.length} đơn)`
    : `Chi vượt ${formatVnd(absDelta)} (${witness.transactions.length} đơn)`;
  const marketingQuestion = buildMarketingQuestion(witness);
  const { items: orderMeta, hasReorder } = computeTxOrderMeta(witness);

  const groundingExcerpts = (promiseSpec?.field_grounding ?? []).filter(
    (g) => g.origin !== "TECHNICAL_DEFAULT" && g.source_excerpt,
  );
  const relevantDiffs = fieldDiffs ?? [];
  const relevantSemanticDiffs = semanticDiffs ?? [];
  const divergingSteps = witness.transactions
    .map((tx, idx) => {
      const pStep = witness.promise_trace.steps[idx];
      const cStep = witness.config_trace.steps[idx];
      const pReward = pStep?.final_net_reward ?? 0;
      const cReward = cStep?.final_net_reward ?? 0;
      const diff = pReward - cReward;
      return { tx, idx, pStep, cStep, pReward, cReward, diff };
    })
    .filter((s) => s.diff !== 0);
  const hasTraceData =
    Boolean(promiseSpec?.source_text || groundingExcerpts.length > 0) ||
    relevantDiffs.length > 0 ||
    relevantSemanticDiffs.length > 0;

  const copyQuestion = () => {
    if (typeof navigator !== "undefined") {
      navigator.clipboard.writeText(marketingQuestion);
      setCopiedQuestion(true);
      setTimeout(() => setCopiedQuestion(false), 2000);
    }
  };

  return (
    <section
      id={isPrimary ? "bang-chung-hoa-don" : undefined}
      aria-label="Bằng chứng hóa đơn đối chiếu"
      className="surface-card animate-reveal overflow-hidden"
    >
      {/* Receipt Header */}
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200/80 bg-[#FAFBFC] px-4 py-3 sm:px-5">
        <div className="flex flex-wrap items-center gap-2">
          <h3 className="text-[13px] font-semibold tracking-[-0.01em] text-[#0F172A]">
            Bằng chứng hóa đơn đối chiếu
          </h3>
          <span
            className={`rounded-md border px-2 py-0.5 text-[11px] font-semibold ${
              isBroken
                ? "border-[#FECACA] bg-[#FEF2F2] text-[#B91C1C]"
                : "border-[#FDE68A] bg-[#FFFBEB] text-[#92400E]"
            }`}
          >
            {isBroken ? "Khách nhận thiếu" : "Hệ thống chi vượt"}
          </span>
        </div>

        <div className="flex items-center gap-2">
          {witness.verified_by_python_oracle && (
            <span className="hidden items-center gap-1 rounded-md border border-[#A7F3D0] bg-[#ECFDF5] px-2 py-0.5 text-[11px] font-semibold text-[#065F46] sm:inline-flex">
              <CheckCircle2 className="h-3.5 w-3.5 text-[#059669]" /> Đã kiểm chéo độc lập
            </span>
          )}
          {!isPrimary && onSaveRegression && (
            <button
              type="button"
              onClick={() => onSaveRegression(witness, defaultTitle)}
              className="btn-secondary h-8 px-2.5"
            >
              {savedRecently ? (
                <>
                  <BookmarkCheck className="h-3.5 w-3.5 text-[#059669]" /> Đã lưu hồi quy
                </>
              ) : (
                <>
                  <BookmarkPlus className="h-3.5 w-3.5 text-[#64748B]" /> Lưu kịch bản hồi quy
                </>
              )}
            </button>
          )}
        </div>
      </div>

      {/* Customer Profile Meta Bar */}
      <div className="flex flex-wrap items-center gap-1.5 border-b border-slate-200/70 bg-white px-4 py-2 text-[11px] text-[#475569] sm:px-5">
        <span className="mr-1 font-semibold text-[#0F172A]">Hồ sơ khách:</span>
        <span className="rounded-md bg-[#F3F5F8] px-2 py-0.5 font-medium text-[#334155]">
          {witness.customer.is_new_user ? "Khách mới" : "Khách hiện hữu"}
        </span>
        <span className="rounded-md bg-[#F3F5F8] px-2 py-0.5 font-medium text-[#334155]">
          {witness.customer.kyc_verified ? "Đã eKYC" : "Chưa eKYC"}
        </span>
        <span className="rounded-md bg-[#F3F5F8] px-2 py-0.5 font-medium text-[#334155]">
          {BANK_STATUS_LABELS[
            witness.customer.linked_bank_status ?? "LINKED_EXISTING"
          ]}
        </span>
        <span className="rounded-md bg-[#F3F5F8] px-2 py-0.5 font-medium text-[#334155]">
          {SEGMENT_LABELS[witness.customer.segment ?? "STANDARD"]}
        </span>
      </div>

      {/* Explicit Creation vs Payment Completion Order Strip for Multi-Tx Witnesses */}
      {witness.transactions.length >= 2 && (
        <div
          className={`flex flex-wrap items-center gap-1.5 border-b border-slate-200/70 px-4 py-2 text-[11.5px] sm:px-5 ${
            hasReorder
              ? "bg-[#FFFBEB] text-[#92400E]"
              : "bg-[#F8FAFC] text-[#334155]"
          }`}
        >
          <span className="font-semibold text-[#0F172A]">
            Thứ tự tạo đơn & thanh toán:
          </span>
          {hasReorder ? (
            <span>
              Đơn tạo trước hoàn tất thanh toán sau — thứ tự tạo đơn khác thứ tự thanh toán thành công (xem mốc Tạo và Thanh toán ở từng dòng).
            </span>
          ) : (
            <span>
              Trùng khớp thứ tự: Tạo #1 → Thanh toán thành công #1 (đơn đầu), tiếp theo Tạo #2 → Thanh toán #2.
            </span>
          )}
        </div>
      )}

      {/* Desktop Visual Receipt Table (`sm+`) — Ramp/Stripe Financial Ledger */}
      <div className="hidden sm:block">
        <table className="w-full text-left text-xs">
          <thead>
            <tr className="border-b border-slate-200/80 bg-[#FAFBFC] text-[11px] font-semibold uppercase tracking-[0.03em] text-[#64748B]">
              <th className="px-5 py-2.5 font-semibold">Chuỗi hóa đơn</th>
              <th className="px-3 py-2.5 text-right font-semibold">
                Theo thể lệ
              </th>
              <th className="px-3 py-2.5 text-right font-semibold">
                Theo cấu hình
              </th>
              <th className="px-5 py-2.5 text-right font-semibold">Chênh lệch</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-200/70">
            {witness.transactions.map((tx, i) => {
              const pStep = witness.promise_trace.steps[i];
              const cStep = witness.config_trace.steps[i];
              const pReward = pStep?.final_net_reward ?? 0;
              const cReward = cStep?.final_net_reward ?? 0;
              const stepDiff = pReward - cReward;
              const meta = orderMeta[i];
              const isDivergingRow = stepDiff !== 0;

              return (
                <tr
                  key={tx.tx_index ?? i}
                  className={`align-top transition ${
                    isDivergingRow
                      ? "bg-[#FFF5F5]/65 hover:bg-[#FFF1F2]/80"
                      : "bg-white hover:bg-[#F8FAFC]/70"
                  }`}
                >
                  <td className="px-5 py-3.5">
                    <div className="flex flex-wrap items-center gap-2">
                      <span
                        className={`inline-flex items-center rounded-md px-1.5 py-0.5 font-mono text-[11px] font-semibold tabular-nums ${
                          isDivergingRow
                            ? "bg-[#FEE2E2] text-[#991B1B]"
                            : "bg-slate-100 text-[#334155]"
                        }`}
                      >
                        Đơn #{tx.tx_index ?? i + 1}
                      </span>
                      <span className="font-mono text-[13px] font-semibold tabular-nums text-[#0F172A]">
                        {formatVnd(tx.gross_amount ?? 0)}
                      </span>
                      <span
                        className={`rounded-md border px-1.5 py-0.5 text-[10.5px] font-semibold ${
                          tx.status === "SUCCESS"
                            ? "border-[#A7F3D0] bg-[#ECFDF5] text-[#065F46]"
                            : "border-[#FDE68A] bg-[#FFFBEB] text-[#92400E]"
                        }`}
                      >
                        {STATUS_LABELS[tx.status ?? "SUCCESS"]}
                        {(tx.refund_amount ?? 0) > 0 &&
                          ` ${formatVnd(tx.refund_amount ?? 0)}`}
                      </span>
                    </div>
                    <div className="mt-1.5 flex flex-wrap items-center gap-x-2 gap-y-0.5 text-[11px] text-[#475569]">
                      <span className="font-mono tabular-nums text-[#334155]">
                        Tạo #{meta.createdOrder} (Ngày {meta.createdDay} ·{" "}
                        {formatMinuteOfDay(meta.createdMinute)})
                      </span>
                      <span className="text-[#94A3B8]">→</span>
                      <span
                        className={`font-mono tabular-nums ${
                          meta.paidRank && meta.paidRank !== meta.createdOrder
                            ? "font-semibold text-[#B45309]"
                            : "text-[#334155]"
                        }`}
                      >
                        {meta.paidRank
                          ? `Thanh toán #${meta.paidRank} (${meta.paidDay !== meta.createdDay ? `Ngày ${meta.paidDay} · ` : ""}${formatMinuteOfDay(meta.paidMinute)}${meta.lagMinutes > 0 ? `, +${meta.lagMinutes}p` : ""})`
                          : "Không thanh toán (Đã hủy)"}
                      </span>
                      {(tx.refund_lag_minutes ?? 0) > 0 && (
                        <span className="tabular-nums">
                          · Hoàn sau +{tx.refund_lag_minutes}p
                        </span>
                      )}
                      {(tx.other_discount ?? 0) > 0 && (
                        <span className="tabular-nums">
                          · Giảm phụ -{formatVnd(tx.other_discount ?? 0)}
                        </span>
                      )}
                      {(tx.shipping_fee ?? 0) > 0 && (
                        <span className="tabular-nums">
                          · Ship +{formatVnd(tx.shipping_fee ?? 0)}
                        </span>
                      )}
                      <span>· {CATEGORY_LABELS[tx.category ?? "ECOMMERCE"]}</span>
                      <span>
                        · {SOURCE_LABELS[tx.payment_source ?? "MOMO_WALLET"]}
                      </span>
                    </div>
                  </td>

                  <td className="px-3 py-3.5 text-right">
                    <div className="font-mono text-[13px] font-semibold tabular-nums text-[#0F172A]">
                      {formatVnd(pReward)}
                    </div>
                    {pStep?.rejection_or_adjustment_reasons?.[0] && (
                      <div className="ml-auto mt-1 max-w-[190px] text-[11px] leading-snug text-[#475569]">
                        {pStep.rejection_or_adjustment_reasons[0]}
                      </div>
                    )}
                  </td>

                  <td className="px-3 py-3.5 text-right">
                    <div className="font-mono text-[13px] font-semibold tabular-nums text-[#0F172A]">
                      {formatVnd(cReward)}
                    </div>
                    {cStep?.rejection_or_adjustment_reasons?.[0] && (
                      <div className="ml-auto mt-1 max-w-[190px] text-[11px] leading-snug text-[#475569]">
                        {cStep.rejection_or_adjustment_reasons[0]}
                      </div>
                    )}
                  </td>

                  <td className="px-5 py-3.5 text-right font-mono text-[13px] font-semibold tabular-nums">
                    {stepDiff === 0 ? (
                      <span className="text-[#64748B]">0đ</span>
                    ) : (
                      <span className="inline-flex items-center rounded-md border border-[#FECACA] bg-[#FEF2F2] px-2 py-0.5 text-[#B91C1C]">
                        {stepDiff > 0 ? "-" : "+"}
                        {formatVnd(Math.abs(stepDiff))}
                      </span>
                    )}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      {/* Mobile Receipt Timeline Cards (Zero Horizontal Overflow on 390px!) */}
      <div className="divide-y divide-slate-200/80 sm:hidden">
        {witness.transactions.map((tx, i) => {
          const pStep = witness.promise_trace.steps[i];
          const cStep = witness.config_trace.steps[i];
          const pReward = pStep?.final_net_reward ?? 0;
          const cReward = cStep?.final_net_reward ?? 0;
          const stepDiff = pReward - cReward;
          const meta = orderMeta[i];
          const isDivergingRow = stepDiff !== 0;

          return (
            <div
              key={tx.tx_index ?? i}
              className={`space-y-2 px-4 py-3 text-xs ${
                isDivergingRow ? "bg-[#FFF5F5]/60" : "bg-white"
              }`}
            >
              <div className="flex items-center justify-between gap-2">
                <div className="flex items-center gap-1.5">
                  <span
                    className={`rounded-md px-1.5 py-0.5 font-mono text-[11px] font-semibold tabular-nums ${
                      isDivergingRow
                        ? "bg-[#FEE2E2] text-[#991B1B]"
                        : "bg-slate-100 text-[#334155]"
                    }`}
                  >
                    Đơn #{tx.tx_index ?? i + 1}
                  </span>
                  <span className="font-mono text-[13px] font-semibold tabular-nums text-[#0F172A]">
                    {formatVnd(tx.gross_amount ?? 0)}
                  </span>
                </div>
                <span
                  className={`rounded-md border px-1.5 py-0.5 text-[10.5px] font-semibold ${
                    tx.status === "SUCCESS"
                      ? "border-[#A7F3D0] bg-[#ECFDF5] text-[#065F46]"
                      : "border-[#FDE68A] bg-[#FFFBEB] text-[#92400E]"
                  }`}
                >
                  {STATUS_LABELS[tx.status ?? "SUCCESS"]}
                </span>
              </div>

              <div className="space-y-0.5 text-[11px] tabular-nums text-[#475569]">
                <div className="font-mono text-[#334155]">
                  Tạo #{meta.createdOrder} (Ngày {meta.createdDay} ·{" "}
                  {formatMinuteOfDay(meta.createdMinute)}) →{" "}
                  <span
                    className={
                      meta.paidRank && meta.paidRank !== meta.createdOrder
                        ? "font-semibold text-[#B45309]"
                        : ""
                    }
                  >
                    {meta.paidRank
                      ? `Thanh toán #${meta.paidRank} (${formatMinuteOfDay(meta.paidMinute)}${meta.lagMinutes > 0 ? `, +${meta.lagMinutes}p` : ""})`
                      : "Không thanh toán"}
                  </span>
                </div>
                <div>
                  {CATEGORY_LABELS[tx.category ?? "ECOMMERCE"]} ·{" "}
                  {SOURCE_LABELS[tx.payment_source ?? "MOMO_WALLET"]}
                  {(tx.other_discount ?? 0) > 0 &&
                    ` · Giảm phụ -${formatVnd(tx.other_discount ?? 0)}`}
                </div>
              </div>

              <div className="grid grid-cols-3 gap-2 rounded-lg border border-slate-200/80 bg-white px-2.5 py-2 text-[11px]">
                <div>
                  <div className="text-[#64748B]">Thể lệ</div>
                  <div className="font-mono font-semibold tabular-nums text-[#0F172A]">
                    {formatVnd(pReward)}
                  </div>
                </div>
                <div className="text-right">
                  <div className="text-[#64748B]">Cấu hình</div>
                  <div className="font-mono font-semibold tabular-nums text-[#0F172A]">
                    {formatVnd(cReward)}
                  </div>
                </div>
                <div className="text-right">
                  <div className="text-[#64748B]">Lệch</div>
                  <div
                    className={`font-mono font-semibold tabular-nums ${
                      stepDiff === 0 ? "text-[#64748B]" : "text-[#B91C1C]"
                    }`}
                  >
                    {stepDiff === 0
                      ? "0đ"
                      : `${stepDiff > 0 ? "-" : "+"}${formatVnd(Math.abs(stepDiff))}`}
                  </div>
                </div>
              </div>
            </div>
          );
        })}
      </div>

      {/* Connected 3-Step Traceability Stepper: Policy Excerpt -> Config Field -> Invoice Calculation */}
      {hasTraceData && (
        <div className="border-t border-slate-200/80 bg-[#FAFBFC] px-4 py-3.5 text-[11.5px] sm:px-5">
          <div className="mb-2.5 flex items-center justify-between gap-2">
            <span className="font-semibold tracking-[-0.01em] text-[#0F172A]">
              Truy vết khoản lệch (Thể lệ → Cấu hình → Phép tính trên hóa đơn)
            </span>
          </div>
          <div className="grid grid-cols-1 gap-2.5 md:grid-cols-3">
            <div className="rounded-lg border border-slate-200/90 bg-white p-3 shadow-[0_1px_2px_rgba(15,23,42,0.02)]">
              <div className="flex items-center gap-1.5 text-[10.5px] font-semibold uppercase tracking-[0.04em] text-[#475569]">
                <span className="inline-flex h-4 w-4 items-center justify-center rounded bg-slate-100 font-mono text-[10px] font-bold text-[#0F172A]">
                  1
                </span>
                <span>1. Đoạn thể lệ</span>
              </div>
              {groundingExcerpts.length > 0 ? (
                <ul className="mt-2 space-y-1.5 text-[#0F172A]">
                  {groundingExcerpts.slice(0, 3).map((g) => (
                    <li key={`${g.field_path}-${g.clause_id ?? ""}`}>
                      <span className="font-mono text-[10.5px] font-semibold">
                        {g.field_path}
                      </span>
                      <span className="ml-1 rounded bg-slate-100 px-1.5 py-0.5 text-[10px] font-medium text-[#475569]">
                        {FIELD_ORIGIN_LABELS[g.origin]}
                      </span>
                      {g.source_excerpt && (
                        <div className="mt-0.5 text-[11px] italic text-[#475569]">
                          &ldquo;{g.source_excerpt}&rdquo;
                        </div>
                      )}
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="mt-2 leading-relaxed text-[#0F172A]">
                  {promiseSpec?.source_text ||
                    promiseTextFallback ||
                    relevantSemanticDiffs[0]?.promise_plain_vi ||
                    "Theo thể lệ mẫu đang đối chiếu."}
                </p>
              )}
            </div>

            <div className="rounded-lg border border-slate-200/90 bg-white p-3 shadow-[0_1px_2px_rgba(15,23,42,0.02)]">
              <div className="flex items-center gap-1.5 text-[10.5px] font-semibold uppercase tracking-[0.04em] text-[#475569]">
                <span className="inline-flex h-4 w-4 items-center justify-center rounded bg-[#FDF2F8] font-mono text-[10px] font-bold text-[#A50064]">
                  2
                </span>
                <span>2. Trường cấu hình gây lệch</span>
              </div>
              {relevantSemanticDiffs.length > 0 ? (
                <ul className="mt-2 space-y-1.5 text-[#0F172A]">
                  {relevantSemanticDiffs.slice(0, 2).map((d) => (
                    <li key={d.dimension_id} className="space-y-0.5">
                      <div className="font-semibold text-[#0F172A]">
                        {d.dimension_title_vi}
                      </div>
                      <div className="text-[11px] text-[#B91C1C]">
                        Cấu hình: {d.config_plain_vi}
                      </div>
                      <div className="text-[11px] text-[#065F46]">
                        Thể lệ: {d.promise_plain_vi}
                      </div>
                    </li>
                  ))}
                </ul>
              ) : relevantDiffs.length > 0 ? (
                <ul className="mt-2 space-y-1 font-mono text-[10.5px]">
                  {relevantDiffs.slice(0, 3).map((d) => (
                    <li key={d.field_path} className="break-all">
                      <span className="font-semibold text-[#0F172A]">{d.field_path}</span>:{" "}
                      <span className="text-[#B91C1C]">{JSON.stringify(d.config_value)}</span> →{" "}
                      <span className="text-[#065F46]">{JSON.stringify(d.promise_value)}</span>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="mt-2 text-[#475569]">Xem bảng sai khác IR ở lớp kỹ thuật.</p>
              )}
            </div>

            <div className="rounded-lg border border-slate-200/90 bg-white p-3 shadow-[0_1px_2px_rgba(15,23,42,0.02)]">
              <div className="flex items-center gap-1.5 text-[10.5px] font-semibold uppercase tracking-[0.04em] text-[#475569]">
                <span className="inline-flex h-4 w-4 items-center justify-center rounded bg-[#FEF2F2] font-mono text-[10px] font-bold text-[#B91C1C]">
                  3
                </span>
                <span>3. Phép tính trên hóa đơn</span>
              </div>
              <ul className="mt-2 space-y-1.5 text-[#0F172A]">
                {(divergingSteps.length > 0
                  ? divergingSteps
                  : witness.transactions.map((tx, idx) => ({
                      tx,
                      idx,
                      pStep: witness.promise_trace.steps[idx],
                      cStep: witness.config_trace.steps[idx],
                      pReward: witness.promise_trace.steps[idx]?.final_net_reward ?? 0,
                      cReward: witness.config_trace.steps[idx]?.final_net_reward ?? 0,
                      diff:
                        (witness.promise_trace.steps[idx]?.final_net_reward ?? 0) -
                        (witness.config_trace.steps[idx]?.final_net_reward ?? 0),
                    }))
                ).map((s) => (
                  <li key={s.tx.tx_index ?? s.idx} className="leading-snug">
                    <span className="font-semibold">
                      Đơn #{s.tx.tx_index ?? s.idx + 1} ({formatVnd(s.tx.gross_amount ?? 0)}):
                    </span>{" "}
                    Thể lệ{" "}
                    <span className="font-mono font-semibold tabular-nums">{formatVnd(s.pReward)}</span> vs Cấu hình{" "}
                    <span className="font-mono font-semibold tabular-nums">{formatVnd(s.cReward)}</span> →{" "}
                    <span className="font-mono font-semibold tabular-nums text-[#B91C1C]">
                      lệch {s.diff > 0 ? "-" : "+"}
                      {formatVnd(Math.abs(s.diff))}
                    </span>
                    {(s.pStep?.rejection_or_adjustment_reasons?.[0] ||
                      s.cStep?.rejection_or_adjustment_reasons?.[0]) && (
                      <div className="mt-0.5 text-[10.5px] text-[#475569]">
                        {[
                          s.pStep?.rejection_or_adjustment_reasons?.[0]
                            ? `Thể lệ: ${s.pStep.rejection_or_adjustment_reasons[0]}`
                            : null,
                          s.cStep?.rejection_or_adjustment_reasons?.[0]
                            ? `Cấu hình: ${s.cStep.rejection_or_adjustment_reasons[0]}`
                            : null,
                        ]
                          .filter(Boolean)
                          .join(" · ")}
                      </div>
                    )}
                  </li>
                ))}
              </ul>
            </div>
          </div>
        </div>
      )}

      {/* Bottom Financial Settlement Summary — Largest Focal Figure */}
      <div className="flex flex-wrap items-center justify-between gap-3 border-t border-slate-200/80 bg-[#F8FAFC] px-4 py-3.5 sm:px-5">
        <div className="flex flex-wrap items-center gap-x-6 gap-y-1 text-xs">
          <div>
            <span className="text-[#475569]">Theo thể lệ: </span>
            <strong className="font-mono text-sm font-semibold tabular-nums text-[#0F172A]">
              {formatVnd(witness.promise_trace.total_final_reward)}
            </strong>
          </div>
          <div>
            <span className="text-[#475569]">Theo cấu hình: </span>
            <strong className="font-mono text-sm font-semibold tabular-nums text-[#0F172A]">
              {formatVnd(witness.config_trace.total_final_reward)}
            </strong>
          </div>
        </div>

        <div className="flex items-baseline gap-2.5">
          <span className="text-xs font-semibold uppercase tracking-[0.03em] text-[#64748B]">
            Chênh lệch
          </span>
          <span className="font-mono text-xl font-bold tracking-[-0.025em] tabular-nums text-[#B91C1C] sm:text-2xl">
            {witness.delta_vnd > 0 ? "-" : "+"}
            {formatVnd(absDelta)}
          </span>
        </div>
      </div>

      {/* Ready-to-Copy Question for Marketing / Legal */}
      <div className="flex flex-wrap items-center justify-between gap-2.5 border-t border-slate-200/80 bg-white px-4 py-3 sm:px-5">
        <div className="flex min-w-0 flex-1 items-start gap-2 text-xs text-[#475569]">
          <MessageSquareText className="mt-0.5 h-3.5 w-3.5 shrink-0 text-[#64748B]" />
          <p className="leading-relaxed">
            <span className="font-semibold text-[#0F172A]">Hỏi nhanh Marketing/Pháp chế:</span>{" "}
            &ldquo;{marketingQuestion}&rdquo;
          </p>
        </div>
        <button
          type="button"
          onClick={copyQuestion}
          className="btn-secondary h-8 shrink-0 px-2.5"
        >
          {copiedQuestion ? (
            <>
              <Check className="h-3.5 w-3.5 text-[#059669]" /> Đã chép
            </>
          ) : (
            <>
              <Copy className="h-3.5 w-3.5 text-[#64748B]" /> Chép câu hỏi
            </>
          )}
        </button>
      </div>
    </section>
  );
}

export function VerificationResultsPanel({
  result,
  promiseTextFallback,
  onApplyConfigPatch,
  onApplyPromisePatch,
  regressionSuite,
  onSaveWitnessToRegression,
  onDeleteRegressionCase,
  onRunCiGate,
  ciGateResult,
  measurement,
  readOnly = false,
}: VerificationResultsPanelProps) {
  const [patchTab, setPatchTab] = useState<"CONFIG_FIX" | "PROMISE_REWRITE">(
    "CONFIG_FIX",
  );
  const [copiedLink, setCopiedLink] = useState(false);
  const [copiedCode, setCopiedCode] = useState(false);
  const [savedNotice, setSavedNotice] = useState(false);
  const [runningCi, setRunningCi] = useState(false);
  const [engineerOpen, setEngineerOpen] = useState(false);
  const [engineerTab, setEngineerTab] = useState<EngineerTab>("PROOF_IR");
  const [exportLang, setExportLang] = useState<
    "PYTEST" | "JUNIT5" | "GOTEST" | "POSTMAN"
  >("PYTEST");
  const [ackUnmodeled, setAckUnmodeled] = useState(false);
  const [reviewerId, setReviewerId] = useState("");

  useEffect(() => {
    setAckUnmodeled(false);
    setSavedNotice(false);
  }, [result.run_id]);

  const {
    verification,
    dual_patch,
    orphan_findings,
    roundtrip_translation,
  } = result;

  const verdictStatus =
    verification.verdict_status ??
    (verification.is_equivalent
      ? "EQUIVALENT_WITHIN_K"
      : "COUNTEREXAMPLE_FOUND");
  const isInsufficientCommitment =
    verdictStatus === "INSUFFICIENT_POLICY_COMMITMENT" ||
    result.has_grounded_payout === false;
  const isInconclusive =
    verdictStatus === "INCONCLUSIVE_HORIZON_EXCEEDED" ||
    verdictStatus === "SOLVER_TIMEOUT_UNKNOWN";
  const hasUnmodeledWarning =
    (result.promise_spec.unmodeled_clauses?.length ?? 0) > 0 ||
    (result.promise_spec.clause_coverage ?? []).some(
      (c) => c.tier === "UNMODELED",
    );
  const usedFallback = Boolean(
    result.promise_spec.compilation_degraded ||
      result.config_spec.compilation_degraded,
  );
  const degradedReason =
    result.compiler_degraded_reason ??
    result.promise_spec.compilation_degraded_reason ??
    null;
  const requiresPolicyReview =
    isInsufficientCommitment ||
    hasUnmodeledWarning ||
    usedFallback ||
    (result.promise_spec.clause_coverage ?? []).some(
      (c) => c.tier === "AMBIGUOUS",
    );

  // Strictly match CI gate result to the currently displayed spec hashes (never show stale CI!)
  const matchedCiGate =
    ciGateResult &&
    ciGateResult.promise_spec_hash === result.promise_spec_hash &&
    ciGateResult.config_spec_hash === result.config_spec_hash
      ? ciGateResult
      : null;

  const backendGateDecision: "PASS" | "REVIEW_REQUIRED" | "BLOCK_RELEASE" =
    matchedCiGate?.gate_decision ??
    result.recommended_gate_decision ??
    (isInsufficientCommitment || isInconclusive || requiresPolicyReview
      ? "REVIEW_REQUIRED"
      : verification.is_equivalent
        ? "PASS"
        : "BLOCK_RELEASE");

  const backendGateReason =
    matchedCiGate?.gate_reason_vi ?? result.recommended_gate_reason_vi ?? null;

  const primaryWitness = isInsufficientCommitment
    ? null
    : (verification.broken_promise_witness ?? verification.promo_exploit_witness);
  const maxAbsDelta = isInsufficientCommitment
    ? 0
    : Math.max(
        Math.abs(verification.broken_promise_witness?.delta_vnd ?? 0),
        Math.abs(verification.promo_exploit_witness?.delta_vnd ?? 0),
      );

  const horizonK = verification.max_tx_horizon_checked;
  const comparisonLabel = isInsufficientCommitment
    ? "Chưa có cam kết chi trả để đối chiếu"
    : verdictStatus === "COUNTEREXAMPLE_FOUND"
      ? maxAbsDelta > 0
        ? `Lệch ${formatVnd(maxAbsDelta)} trên hóa đơn mô phỏng`
        : "Phát hiện sai lệch trên hóa đơn mô phỏng"
      : verdictStatus === "INCONCLUSIVE_HORIZON_EXCEEDED"
        ? `Chưa kết luận — phạm vi K = ${horizonK} nhỏ hơn mức cần thiết (K ≥ ${verification.required_min_horizon ?? horizonK + 1})`
        : verdictStatus === "SOLVER_TIMEOUT_UNKNOWN"
          ? "Chưa kết luận — bộ giải quá thời gian chờ"
          : `Khớp trong ${horizonK} giao dịch đã kiểm tra`;

  const gateDecisionBadgeText =
    backendGateDecision === "PASS"
      ? "PASS"
      : backendGateDecision === "REVIEW_REQUIRED"
        ? "REVIEW_REQUIRED"
        : "BLOCK_RELEASE";

  const nextStepOwnerVi = isInsufficientCommitment
    ? "Marketing / Vận hành: bổ sung mức hoàn/giảm cụ thể vào thể lệ (hoặc xác nhận thủ công) rồi đối chiếu lại."
    : backendGateDecision === "BLOCK_RELEASE"
      ? "Kỹ thuật & Ops/QA: đối chiếu hóa đơn lệch bên dưới, áp dụng bản vá cấu hình hoặc chốt lại với Marketing/Pháp chế trước khi phát hành."
      : backendGateDecision === "REVIEW_REQUIRED"
        ? isInconclusive
          ? "QA / Kỹ thuật: tăng phạm vi K (hoặc chạy lại đối chiếu) trước khi chốt phát hành."
          : usedFallback
            ? `Ops / QA: AI chưa phản hồi (${degradedReason ? DEGRADED_REASON_LABELS[degradedReason] : "chế độ dự phòng"}) — rà soát thủ công hoặc bấm Đọc bằng AI lại.`
            : "Người duyệt phát hành (Ops/QA/Pháp chế): rà soát các điều khoản ngoài mô hình (màu cam), tích xác nhận thủ công và chạy cổng CI."
        : `Ops / QA: sẵn sàng phát hành trong phạm vi đã kiểm tra (K ≤ ${horizonK} giao dịch liên tiếp, các điều khoản đã mô hình hóa).`;

  const isBlocked = backendGateDecision === "BLOCK_RELEASE";
  const isReview = backendGateDecision === "REVIEW_REQUIRED";

  const verdictTheme = isBlocked
    ? {
        card: "surface-card relative overflow-hidden bg-gradient-to-br from-[#FFF5F5]/80 via-white to-white",
        rail: "bg-[#DC2626]",
        dot: "bg-[#DC2626] animate-pulse",
        badge: "border-[#FECACA] bg-[#FEF2F2] text-[#B91C1C]",
        title: comparisonLabel,
        subtitle: isInsufficientCommitment
          ? "Văn bản hiện tại chưa chứa cam kết chi trả / hoàn tiền có nghĩa nghiệp vụ."
          : verification.risk_type === "BROKEN_PROMISE"
            ? "Khách hàng nhận ít tiền hoàn hơn cam kết trên thể lệ. Cần vá cấu hình hoặc sửa thể lệ trước khi lên sóng."
            : verification.risk_type === "PROMO_EXPLOIT"
              ? "Cấu hình chi vượt mức cam kết trên thể lệ, có rủi ro rò rỉ ngân sách khuyến mãi."
              : verification.risk_type === "BIDIRECTIONAL_MISMATCH"
                ? "Tồn tại cả trường hợp khách nhận thiếu và trường hợp hệ thống chi vượt thể lệ."
                : "Cấu hình trượt bài kiểm thử hồi quy đã xác nhận — cần đối chiếu lại trước khi phát hành.",
      }
    : isReview
      ? {
          card: "surface-card relative overflow-hidden bg-gradient-to-br from-[#FFFBEB]/85 via-white to-white",
          rail: "bg-[#D97706]",
          dot: "bg-[#D97706]",
          badge: "border-[#FDE68A] bg-[#FFFBEB] text-[#92400E]",
          title: comparisonLabel,
          subtitle: isInsufficientCommitment
            ? "Văn bản hiện tại chưa chứa cam kết chi trả / hoàn tiền có nghĩa nghiệp vụ (như lời chúc, thủ tục hoặc con số không kèm quyền lợi). Hệ thống không suy diễn giá trị mặc định thành thiệt hại hay quyết định chặn."
            : isInconclusive
              ? verification.soundness_notice_vi ||
                "Giới hạn lượt của chiến dịch vượt phạm vi kiểm tra hiện tại hoặc bộ giải hết thời gian chờ. Hãy tăng số đơn kiểm tra (K) để khẳng định chắc chắn."
              : usedFallback
                ? `AI chưa phản hồi ở lượt đọc này (${degradedReason ? DEGRADED_REASON_LABELS[degradedReason] : "chế độ dự phòng"}). Vui lòng rà soát lại điều kiện quy tắc dự phòng trước khi phát hành.`
                : "Phần công thức đã mô hình hóa khớp nhau, nhưng thể lệ vẫn còn điều khoản ngoài cấu hình hoặc mâu thuẫn có thể làm đổi kết quả — cần người duyệt chốt.",
        }
      : {
          card: "surface-card relative overflow-hidden bg-gradient-to-br from-[#ECFDF5]/80 via-white to-white",
          rail: "bg-[#059669]",
          dot: "bg-[#059669]",
          badge: "border-[#A7F3D0] bg-[#ECFDF5] text-[#065F46]",
          title: comparisonLabel,
          subtitle: `Phạm vi PASS: chỉ khẳng định không có sai lệch tiền giữa thể lệ và cấu hình cho các điều khoản đã mô hình hóa trong tối đa ${horizonK} giao dịch liên tiếp.`,
        };

  const shareUrl =
    typeof window !== "undefined"
      ? `${window.location.origin}/runs/${result.run_id}`
      : `/runs/${result.run_id}`;

  const copyPermalink = () => {
    if (typeof navigator !== "undefined") {
      navigator.clipboard.writeText(shareUrl);
      setCopiedLink(true);
      setTimeout(() => setCopiedLink(false), 2000);
    }
  };

  const handleSaveWitness = async (w: CounterexampleWitness, title: string) => {
    await onSaveWitnessToRegression(w, title);
    setSavedNotice(true);
    setTimeout(() => setSavedNotice(false), 2500);
  };

  const handleTriggerCi = async () => {
    setRunningCi(true);
    try {
      await onRunCiGate(ackUnmodeled, reviewerId.trim() || undefined);
    } finally {
      setRunningCi(false);
    }
  };

  const savedCaseCount = regressionSuite?.cases.length ?? 0;

  return (
    <div className="space-y-4">
      {/* 1. HERO VERDICT CARD — 3-Tier Stripe Radar Architecture */}
      <section
        id="the-phan-quyet"
        aria-live="polite"
        className={`animate-reveal py-4 pl-5 pr-4 sm:py-5 sm:pl-6 sm:pr-5 ${verdictTheme.card}`}
      >
        <span
          aria-hidden="true"
          className={`absolute inset-y-0 left-0 w-1 ${verdictTheme.rail}`}
        />
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="min-w-0 flex-1">
            {/* Tier 1: Status Bar (Comparison + Backend Gate + Version Hash) */}
            <div className="flex flex-wrap items-center gap-2">
              <span
                className={`inline-flex items-center gap-1.5 rounded-md border px-2.5 py-0.5 text-[11px] font-semibold ${verdictTheme.badge}`}
              >
                <span className={`h-2 w-2 rounded-full ${verdictTheme.dot}`} />
                Đối chiếu:{" "}
                {isInsufficientCommitment
                  ? "Thiếu cam kết chi trả"
                  : verdictStatus === "COUNTEREXAMPLE_FOUND"
                    ? "Có hóa đơn lệch"
                    : isInconclusive
                      ? "Chưa đủ căn cứ"
                      : `Khớp (K ≤ ${horizonK})`}
              </span>
              <span
                className={`inline-flex items-center gap-1 rounded-md border px-2.5 py-0.5 font-mono text-[11px] font-semibold ${
                  backendGateDecision === "PASS"
                    ? "border-[#A7F3D0] bg-white text-[#065F46]"
                    : backendGateDecision === "REVIEW_REQUIRED"
                      ? "border-[#FDE68A] bg-white text-[#92400E]"
                      : "border-[#FECACA] bg-white text-[#B91C1C]"
                }`}
              >
                {matchedCiGate ? "Cổng CI:" : "Quyết định phát hành:"}{" "}
                {gateDecisionBadgeText}
              </span>
              <span
                title="Mã băm SHA-256 phiên bản Thể lệ ↔ Cấu hình đang hiển thị"
                className="rounded-md border border-slate-200/90 bg-white/90 px-2 py-0.5 font-mono text-[10.5px] font-medium text-[#475569]"
              >
                #{result.promise_spec_hash} ↔ #{result.config_spec_hash}
              </span>
            </div>

            {/* Tier 2: Focal Verdict Headline + Precision Scope Subtitle */}
            <h2 className="mt-2.5 text-xl font-bold tracking-[-0.02em] tabular-nums text-[#0F172A] sm:text-[22px]">
              {verdictTheme.title}
            </h2>
            <p className="mt-1 text-xs leading-relaxed text-[#334155] sm:text-[13px]">
              {verdictTheme.subtitle}
            </p>

            {/* Tier 3: Structured Next-Step Owner + Backend Basis */}
            <div className="mt-3 rounded-lg border border-slate-200/80 bg-white/90 px-3.5 py-2.5 text-xs text-[#0F172A] shadow-[0_1px_2px_rgba(15,23,42,0.02)]">
              <div className="leading-relaxed">
                <span className="font-semibold text-[#0F172A]">Bước tiếp theo:</span>{" "}
                <span className="text-[#334155]">{nextStepOwnerVi}</span>
              </div>
              {backendGateReason && (
                <div className="mt-1.5 border-t border-slate-100 pt-1.5 text-[11.5px] leading-relaxed text-[#475569]">
                  <span className="font-semibold text-[#334155]">
                    Căn cứ từ backend:
                  </span>{" "}
                  {backendGateReason}
                </div>
              )}
            </div>
          </div>

          <div className="flex shrink-0 items-center gap-1.5">
            <button
              type="button"
              onClick={copyPermalink}
              className="btn-secondary h-8 px-2.5"
              title="Sao chép liên kết biên bản kiểm duyệt"
            >
              {copiedLink ? (
                <>
                  <Check className="h-3.5 w-3.5 text-[#059669]" /> Đã chép
                </>
              ) : (
                <>
                  <Copy className="h-3.5 w-3.5 text-[#64748B]" />
                  <span className="hidden sm:inline">Chia sẻ</span>
                </>
              )}
            </button>
            {!readOnly && (
              <Link
                href={`/runs/${result.run_id}`}
                className="btn-secondary h-8 w-8 px-0"
                title="Mở biên bản kiểm duyệt độc lập"
              >
                <ExternalLink className="h-3.5 w-3.5 text-[#64748B]" />
              </Link>
            )}
          </div>
        </div>

        {/* Inline Orange-Clause Sign-Off when relevant */}
        {hasUnmodeledWarning && (
          <label className="mt-3 flex cursor-pointer items-center gap-2 rounded-lg border border-[#FDE68A] bg-[#FFFBEB]/80 px-3.5 py-2.5 text-xs font-medium text-[#92400E] transition hover:bg-[#FFFBEB]">
            <input
              type="checkbox"
              checked={ackUnmodeled}
              onChange={(e) => setAckUnmodeled(e.target.checked)}
              className="rounded border-amber-400 accent-[#A50064]"
            />
            <span>
              Tôi đã rà soát thủ công các điều khoản ngoài phạm vi cấu hình (màu cam)
            </span>
          </label>
        )}

        {/* Primary Action Bar — Single Clear Primary CTA */}
        <div className="mt-4 flex flex-wrap items-center gap-2">
          {!verification.is_equivalent &&
            !isInconclusive &&
            !isInsufficientCommitment &&
            dual_patch.field_diffs.length > 0 &&
            !readOnly &&
            onApplyConfigPatch && (
              <button
                type="button"
                onClick={() => onApplyConfigPatch(dual_patch.patched_config_spec)}
                className="btn-primary h-10 px-4 sm:h-9"
              >
                <Wrench className="h-3.5 w-3.5 text-[#F472B6]" />
                Áp dụng bản vá cấu hình
              </button>
            )}

          {primaryWitness && (
            <button
              type="button"
              onClick={() =>
                void handleSaveWitness(
                  primaryWitness,
                  `${primaryWitness.direction === "BROKEN_PROMISE" ? "Trả thiếu" : "Chi vượt"} ${formatVnd(Math.abs(primaryWitness.delta_vnd))} (${primaryWitness.transactions.length} đơn)`,
                )
              }
              className="btn-secondary h-10 px-3.5 sm:h-9"
            >
              {savedNotice ? (
                <>
                  <BookmarkCheck className="h-3.5 w-3.5 text-[#059669]" />
                  Đã lưu hồi quy ({savedCaseCount})
                </>
              ) : (
                <>
                  <BookmarkPlus className="h-3.5 w-3.5 text-[#64748B]" />
                  Lưu kịch bản hồi quy
                  {savedCaseCount > 0 ? ` (${savedCaseCount})` : ""}
                </>
              )}
            </button>
          )}

          <button
            type="button"
            onClick={() => void handleTriggerCi()}
            disabled={runningCi}
            className={
              verification.is_equivalent || readOnly
                ? "btn-primary h-10 px-4 sm:h-9"
                : "btn-secondary h-10 px-3.5 font-semibold sm:h-9"
            }
          >
            <Play className="h-3.5 w-3.5" />
            {runningCi ? "Đang chấm CI…" : "Chạy cổng CI"}
          </button>
        </div>

        {/* Inline CI Gate Result Strip (strictly version-matched!) */}
        {matchedCiGate && (
          <div
            role="status"
            className={`animate-reveal mt-3.5 flex flex-wrap items-center justify-between gap-2 rounded-lg border px-3.5 py-2.5 text-xs ${
              matchedCiGate.gate_decision === "PASS"
                ? "border-[#A7F3D0] bg-[#ECFDF5]/80 text-[#065F46]"
                : matchedCiGate.gate_decision === "REVIEW_REQUIRED"
                  ? "border-[#FDE68A] bg-[#FFFBEB]/90 text-[#92400E]"
                  : "border-[#FECACA] bg-[#FEF2F2]/90 text-[#B91C1C]"
            }`}
          >
            <div className="flex items-center gap-2 font-semibold">
              {matchedCiGate.gate_decision === "PASS" ? (
                <ShieldCheck className="h-4 w-4 shrink-0 text-[#059669]" />
              ) : matchedCiGate.gate_decision === "REVIEW_REQUIRED" ? (
                <AlertTriangle className="h-4 w-4 shrink-0 text-[#D97706]" />
              ) : (
                <AlertOctagon className="h-4 w-4 shrink-0 text-[#DC2626]" />
              )}
              <span>
                {matchedCiGate.gate_decision === "PASS"
                  ? `Đạt cổng phát hành (PASS · K ≤ ${horizonK})`
                  : matchedCiGate.gate_decision === "REVIEW_REQUIRED"
                    ? "Yêu cầu duyệt thủ công (REVIEW_REQUIRED)"
                    : "Chặn phát hành (BLOCK_RELEASE)"}
              </span>
            </div>
            <div className="flex items-center gap-3 text-[11px] font-medium tabular-nums text-[#334155]">
              <span>
                Hồi quy: {matchedCiGate.regression_passed_count} đạt ·{" "}
                {matchedCiGate.regression_failed_count} trượt
              </span>
              {matchedCiGate.audit_id && (
                <span className="hidden rounded bg-white/80 px-1.5 py-0.5 font-mono text-[10.5px] text-[#475569] sm:inline">
                  {matchedCiGate.audit_id}
                </span>
              )}
            </div>
          </div>
        )}
      </section>

      {/* 2. THE SIGNATURE PROOF — VISUAL RECEIPT DIFF */}
      {!isInsufficientCommitment && verification.broken_promise_witness && (
        <WitnessReceiptCard
          witness={verification.broken_promise_witness}
          promiseSpec={result.promise_spec}
          promiseTextFallback={promiseTextFallback}
          fieldDiffs={dual_patch.field_diffs}
          semanticDiffs={roundtrip_translation?.semantic_diffs}
          onSaveRegression={(w, t) => void handleSaveWitness(w, t)}
          savedRecently={savedNotice}
          isPrimary={true}
        />
      )}
      {!isInsufficientCommitment && verification.promo_exploit_witness && (
        <WitnessReceiptCard
          witness={verification.promo_exploit_witness}
          promiseSpec={result.promise_spec}
          promiseTextFallback={promiseTextFallback}
          fieldDiffs={dual_patch.field_diffs}
          semanticDiffs={roundtrip_translation?.semantic_diffs}
          onSaveRegression={(w, t) => void handleSaveWitness(w, t)}
          savedRecently={savedNotice}
          isPrimary={!verification.broken_promise_witness}
        />
      )}

      {/* 3. DUAL PATCH PROPOSAL — GitHub-Style Diff */}
      {!verification.is_equivalent &&
        !isInconclusive &&
        !isInsufficientCommitment &&
        dual_patch.field_diffs.length > 0 && (
        <section className="surface-card overflow-hidden">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#E6E8EC] px-4 py-3 sm:px-5">
            <div className="flex items-center gap-2">
              <Wrench className="h-3.5 w-3.5 text-[#475569]" />
              <h3 className="text-[13px] font-semibold text-[#0F172A]">
                Đề xuất vá 2 chiều
              </h3>
            </div>
            <div className="inline-flex rounded-lg border border-[#E6E8EC] bg-[#F8F9FB] p-0.5 text-xs">
              <button
                type="button"
                onClick={() => setPatchTab("CONFIG_FIX")}
                className={`rounded-md px-2.5 py-1 font-medium transition ${
                  patchTab === "CONFIG_FIX"
                    ? "bg-white text-[#0F172A] shadow-sm"
                    : "text-[#475569] hover:text-[#0F172A]"
                }`}
              >
                Sửa cấu hình
              </button>
              <button
                type="button"
                onClick={() => setPatchTab("PROMISE_REWRITE")}
                className={`rounded-md px-2.5 py-1 font-medium transition ${
                  patchTab === "PROMISE_REWRITE"
                    ? "bg-white text-[#0F172A] shadow-sm"
                    : "text-[#475569] hover:text-[#0F172A]"
                }`}
              >
                Viết lại thể lệ
              </button>
            </div>
          </div>

          <div className="p-4 sm:px-5">
            {patchTab === "CONFIG_FIX" ? (
              <div className="space-y-2.5">
                {roundtrip_translation &&
                roundtrip_translation.semantic_diffs.length > 0 ? (
                  roundtrip_translation.semantic_diffs.map((diff) => (
                    <div
                      key={diff.dimension_id}
                      className="overflow-hidden rounded-lg border border-[#E6E8EC] text-xs"
                    >
                      <div className="border-b border-[#E6E8EC] bg-[#F8F9FB] px-3 py-1.5 text-[11px] font-semibold text-[#475569]">
                        {diff.dimension_title_vi}
                      </div>
                      <div className="bg-[#FEF2F2]/80 px-3 py-2 text-[#B91C1C]">
                        <span className="mr-2 font-mono font-bold">-</span>
                        {diff.config_plain_vi}
                      </div>
                      <div className="border-t border-[#E6E8EC]/60 bg-[#ECFDF5]/80 px-3 py-2 text-[#047857]">
                        <span className="mr-2 font-mono font-bold">+</span>
                        {diff.promise_plain_vi}
                      </div>
                    </div>
                  ))
                ) : (
                  <div className="space-y-1.5 font-mono text-xs">
                    {dual_patch.field_diffs.map((d) => (
                      <div
                        key={d.field_path}
                        className="overflow-hidden rounded-lg border border-[#E6E8EC]"
                      >
                        <div className="border-b border-[#E6E8EC] bg-[#F8F9FB] px-3 py-1 text-[11px] text-[#475569]">
                          {d.field_path}
                        </div>
                        <div className="bg-[#FEF2F2]/80 px-3 py-1.5 text-[#B91C1C]">
                          - {JSON.stringify(d.config_value)}
                        </div>
                        <div className="bg-[#ECFDF5]/80 px-3 py-1.5 text-[#047857]">
                          + {JSON.stringify(d.promise_value)}
                        </div>
                      </div>
                    ))}
                  </div>
                )}

                <div className="flex flex-wrap items-center justify-between gap-2 pt-1.5">
                  <span className="text-xs font-medium text-[#047857]">
                    {dual_patch.config_patch_verified_equivalent
                      ? `Đã đối chiếu lại — bản vá khớp thể lệ (K ≤ ${verification.max_tx_horizon_checked})`
                      : "Cần mở rộng phạm vi kiểm tra để xác nhận hoàn toàn bản vá."}
                  </span>
                  {!readOnly && onApplyConfigPatch && (
                    <button
                      type="button"
                      onClick={() =>
                        onApplyConfigPatch(dual_patch.patched_config_spec)
                      }
                      className="inline-flex h-8 items-center gap-1.5 rounded-lg bg-[#111827] px-3 text-xs font-semibold text-white transition hover:bg-[#1F2937]"
                    >
                      <CheckCircle2 className="h-3.5 w-3.5" />
                      Áp dụng & kiểm tra lại
                    </button>
                  )}
                </div>
              </div>
            ) : (
              <div className="space-y-3">
                <p className="text-xs text-[#475569]">
                  Nếu cấu hình hệ thống hiện tại mới là chủ đích ngân sách, dùng câu thể lệ đề xuất sau để cập nhật cho Marketing:
                </p>
                <div className="rounded-lg border border-[#A7F3D0] bg-[#ECFDF5]/60 p-3.5 text-[13px] leading-relaxed text-[#0F172A]">
                  {dual_patch.rewritten_promise_text_vi}
                </div>
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span
                    className={`text-xs font-medium ${
                      dual_patch.promise_patch_verified_equivalent
                        ? "text-[#047857]"
                        : "text-[#B45309]"
                    }`}
                  >
                    {dual_patch.promise_patch_verified_equivalent
                      ? "Đã biên dịch ngược lại từ đầu và xác nhận khớp cấu hình."
                      : "Còn điều khoản cần rà soát thủ công trước khi thay thế nguyên văn."}
                  </span>
                  {!readOnly &&
                    onApplyPromisePatch &&
                    dual_patch.promise_patch_verified_equivalent && (
                      <button
                        type="button"
                        onClick={() =>
                          onApplyPromisePatch(
                            dual_patch.rewritten_promise_text_vi,
                            dual_patch.patched_promise_spec,
                          )
                        }
                        className="inline-flex h-8 items-center gap-1.5 rounded-lg bg-[#111827] px-3 text-xs font-semibold text-white transition hover:bg-[#1F2937]"
                      >
                        Cập nhật thể lệ & kiểm tra lại
                      </button>
                    )}
                </div>
              </div>
            )}
          </div>
        </section>
      )}

      {/* 4. ORPHAN CLAUSES & HIDDEN CONFIG GUARDS (only when present) */}
      {orphan_findings.length > 0 && (
        <section className="rounded-xl border border-[#FDE68A] bg-[#FFFBEB]/70 p-4">
          <div className="mb-2.5 flex items-center gap-1.5 text-xs font-semibold text-[#B45309]">
            <AlertTriangle className="h-3.5 w-3.5 shrink-0" />
            <span>
              Điều khoản ngoài cấu hình & điều kiện ẩn ({orphan_findings.length})
            </span>
          </div>
          <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
            {orphan_findings.map((f, idx) => (
              <div
                key={`${f.field_path}-${idx}`}
                className="rounded-lg border border-[#FDE68A]/80 bg-white p-3 text-xs"
              >
                <span
                  className={`inline-block rounded px-1.5 py-0.5 text-[10.5px] font-semibold ${
                    f.direction === "HIDDEN_GUARD_IN_CONFIG"
                      ? "bg-[#FEF2F2] text-[#B91C1C]"
                      : "bg-[#FFFBEB] text-[#B45309]"
                  }`}
                >
                  {f.direction === "HIDDEN_GUARD_IN_CONFIG"
                    ? "Cấu hình âm thầm chặn"
                    : "Ngoài phạm vi mô hình"}
                </span>
                <p className="mt-1.5 font-medium text-[#0F172A]">
                  {f.message_vi}
                </p>
                <p className="mt-0.5 text-[11px] text-[#475569]">
                  {f.action_recommendation_vi}
                </p>
              </div>
            ))}
          </div>
        </section>
      )}

      {/* 5. PROGRESSIVE DISCLOSURE — ENGINEER & AUDIT LAYER (CLOSED BY DEFAULT) */}
      <section className="surface-card overflow-hidden">
        <button
          type="button"
          onClick={() => setEngineerOpen((prev) => !prev)}
          aria-expanded={engineerOpen}
          className="flex w-full items-center justify-between gap-2 px-4 py-3 text-left transition hover:bg-[#F8F9FB] sm:px-5"
        >
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-[13px] font-semibold text-[#0F172A]">
              Lớp kỹ thuật chuyên sâu & xuất kiểm thử
            </span>
            <span className="rounded-md border border-[#E6E8EC] bg-[#F8F9FB] px-2 py-0.5 font-mono text-[11px] tabular-nums text-[#475569]">
              {verification.solve_time_ms} ms · {savedCaseCount} ca hồi quy
            </span>
          </div>
          {engineerOpen ? (
            <ChevronUp className="h-4 w-4 shrink-0 text-[#94A3B8]" />
          ) : (
            <ChevronDown className="h-4 w-4 shrink-0 text-[#94A3B8]" />
          )}
        </button>

        {engineerOpen && (
          <div className="border-t border-[#E6E8EC] p-4 sm:px-5">
            {/* 4 Clean Sub-tabs */}
            <div className="flex flex-wrap gap-1 border-b border-[#E6E8EC] pb-3 text-xs">
              {(
                [
                  ["PROOF_IR", "Chứng minh toán học & IR"],
                  ["AI_VS_GRAMMAR", "So sánh AI vs Grammar"],
                  [
                    "REGRESSION_EXPORT",
                    `Xuất test hồi quy (${savedCaseCount})`,
                  ],
                  ["AUDIT", "Dấu vết kiểm toán"],
                ] as const
              ).map(([key, label]) => (
                <button
                  key={key}
                  type="button"
                  onClick={() => setEngineerTab(key)}
                  className={`rounded-lg px-3 py-1.5 font-medium transition ${
                    engineerTab === key
                      ? "bg-[#111827] text-white"
                      : "text-[#475569] hover:bg-[#F8F9FB] hover:text-[#0F172A]"
                  }`}
                >
                  {label}
                </button>
              ))}
            </div>

            {/* Tab 1: Proof & IR */}
            {engineerTab === "PROOF_IR" && (
              <div className="mt-3.5 space-y-3 text-xs">
                <dl className="grid grid-cols-2 gap-2.5 sm:grid-cols-4">
                  <div className="rounded-lg border border-[#E6E8EC] bg-[#F8F9FB] p-2.5">
                    <dt className="text-[11px] text-[#94A3B8]">Trạng thái solver</dt>
                    <dd className="mt-0.5 font-mono font-semibold text-[#0F172A]">
                      {verdictStatus}
                    </dd>
                  </div>
                  <div className="rounded-lg border border-[#E6E8EC] bg-[#F8F9FB] p-2.5">
                    <dt className="text-[11px] text-[#94A3B8]">Phạm vi kiểm tra</dt>
                    <dd className="mt-0.5 font-mono font-semibold tabular-nums text-[#0F172A]">
                      K ≤ {verification.max_tx_horizon_checked}
                    </dd>
                  </div>
                  <div className="rounded-lg border border-[#E6E8EC] bg-[#F8F9FB] p-2.5">
                    <dt className="text-[11px] text-[#94A3B8]">Thời gian Z3</dt>
                    <dd className="mt-0.5 font-mono font-semibold tabular-nums text-[#0F172A]">
                      {verification.solve_time_ms} ms
                    </dd>
                  </div>
                  <div className="rounded-lg border border-[#E6E8EC] bg-[#F8F9FB] p-2.5">
                    <dt className="text-[11px] text-[#94A3B8]">Mã băm IR</dt>
                    <dd className="mt-0.5 truncate font-mono text-[11px] font-semibold text-[#0F172A]">
                      #{result.promise_spec_hash} ↔ #{result.config_spec_hash}
                    </dd>
                  </div>
                </dl>

                {verification.soundness_notice_vi && (
                  <p className="rounded-lg border border-[#E6E8EC] bg-[#F8F9FB] p-3 leading-relaxed text-[#475569]">
                    {verification.soundness_notice_vi}
                  </p>
                )}

                {dual_patch.field_diffs.length > 0 && (
                  <div>
                    <div className="mb-1.5 text-[11px] font-semibold text-[#475569]">
                      Sai khác trường PromoIR ({dual_patch.field_diffs.length})
                    </div>
                    <ul className="space-y-1 font-mono text-[11px] text-[#0F172A]">
                      {dual_patch.field_diffs.map((d) => (
                        <li
                          key={d.field_path}
                          className="rounded-md border border-[#E6E8EC] bg-[#F8F9FB] px-2.5 py-1.5 break-all"
                        >
                          <span className="font-semibold">{d.field_path}</span>:{" "}
                          <span className="text-[#B91C1C]">
                            {JSON.stringify(d.config_value)}
                          </span>{" "}
                          →{" "}
                          <span className="text-[#047857]">
                            {JSON.stringify(d.promise_value)}
                          </span>
                        </li>
                      ))}
                    </ul>
                  </div>
                )}

                {roundtrip_translation && (
                  <div>
                    <div className="mb-1.5 text-[11px] font-semibold text-[#475569]">
                      Diễn giải 7 chiều từ PromoIR
                    </div>
                    <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                      {roundtrip_translation.promise_bullets.map((b) => (
                        <div
                          key={b.dimension_id}
                          className="rounded-lg border border-[#E6E8EC] bg-[#F8F9FB] p-2.5"
                        >
                          <div className="font-semibold text-[#0F172A]">
                            {b.dimension_title_vi}
                          </div>
                          <div className="mt-0.5 text-[#475569]">
                            {b.plain_vi}
                          </div>
                        </div>
                      ))}
                    </div>
                  </div>
                )}
              </div>
            )}

            {/* Tab 2: AI vs Grammar Comparison */}
            {engineerTab === "AI_VS_GRAMMAR" && (
              <div className="mt-3.5 text-xs">
                {measurement ? (
                  <CompilerComparison measurement={measurement} />
                ) : (
                  <div className="rounded-lg border border-[#E6E8EC] bg-[#F8F9FB] p-4 text-[#475569]">
                    <p className="font-medium text-[#0F172A]">
                      Nguồn biên dịch hiện tại:{" "}
                      <span className="font-mono">
                        {result.compiler_engine_used || "preset-curated-ir"}
                      </span>
                    </p>
                    <p className="mt-1">
                      Bấm <strong>Đọc bằng AI</strong> hoặc chọn một chip thử nhanh ở thẻ Thể lệ bên trái để xem bảng đối chiếu chi tiết từng trường giữa AI trực tiếp và bộ quy tắc tiếng Việt.
                    </p>
                  </div>
                )}
              </div>
            )}

            {/* Tab 3: Regression Suite & Code Export */}
            {engineerTab === "REGRESSION_EXPORT" && (
              <div className="mt-3.5 space-y-3 text-xs">
                {regressionSuite && regressionSuite.cases.length > 0 ? (
                  <>
                    <div className="space-y-1.5">
                      {regressionSuite.cases.map((c) => {
                        const outcome = result.regression_outcomes.find(
                          (o) => o.test_id === c.test_id,
                        );
                        return (
                          <div
                            key={c.test_id}
                            className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-[#E6E8EC] bg-[#F8F9FB] px-3 py-2"
                          >
                            <div className="flex flex-wrap items-center gap-2">
                              <code className="font-mono text-[11px] text-[#94A3B8]">
                                {c.test_id}
                              </code>
                              <span className="font-medium text-[#0F172A]">
                                {c.title}
                              </span>
                              <span className="font-mono tabular-nums text-[#475569]">
                                Kỳ vọng: {formatVnd(c.expected_final_reward_vnd)}
                              </span>
                            </div>
                            <div className="flex items-center gap-2">
                              {outcome && (
                                <span
                                  className={`rounded-md px-2 py-0.5 font-mono text-[11px] font-semibold ${
                                    outcome.passed
                                      ? "bg-[#ECFDF5] text-[#047857]"
                                      : "bg-[#FEF2F2] text-[#B91C1C]"
                                  }`}
                                >
                                  {outcome.passed
                                    ? "PASS"
                                    : `FAIL (${formatVnd(outcome.actual_final_reward_vnd)})`}
                                </span>
                              )}
                              <button
                                type="button"
                                onClick={() => void onDeleteRegressionCase(c.test_id)}
                                className="text-[#94A3B8] hover:text-[#B91C1C]"
                                title="Xóa bài test hồi quy"
                              >
                                <Trash2 className="h-3.5 w-3.5" />
                              </button>
                            </div>
                          </div>
                        );
                      })}
                    </div>

                    <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
                      <div className="inline-flex flex-wrap gap-1 rounded-lg border border-[#E6E8EC] bg-[#F8F9FB] p-0.5">
                        {(
                          [
                            ["PYTEST", "Pytest"],
                            ["JUNIT5", "Java 21"],
                            ["GOTEST", "Go test"],
                            ["POSTMAN", "Postman"],
                          ] as const
                        ).map(([k, label]) => (
                          <button
                            key={k}
                            type="button"
                            onClick={() => setExportLang(k)}
                            className={`rounded-md px-2.5 py-1 text-xs font-medium transition ${
                              exportLang === k
                                ? "bg-[#111827] text-white"
                                : "text-[#475569] hover:text-[#0F172A]"
                            }`}
                          >
                            {label}
                          </button>
                        ))}
                      </div>
                      <button
                        type="button"
                        onClick={() => {
                          const activeCode =
                            exportLang === "PYTEST"
                              ? regressionSuite.pytest_code
                              : exportLang === "JUNIT5"
                                ? (regressionSuite.junit5_java_code ?? "")
                                : exportLang === "GOTEST"
                                  ? (regressionSuite.go_test_code ?? "")
                                  : (regressionSuite.postman_collection_json ??
                                    "");
                          if (typeof navigator !== "undefined") {
                            navigator.clipboard.writeText(activeCode);
                            setCopiedCode(true);
                            setTimeout(() => setCopiedCode(false), 2000);
                          }
                        }}
                        className="inline-flex h-8 items-center gap-1.5 rounded-lg border border-[#E6E8EC] bg-white px-2.5 text-xs font-medium text-[#0F172A] hover:bg-[#F8F9FB]"
                      >
                        {copiedCode ? (
                          <>
                            <Check className="h-3.5 w-3.5 text-[#047857]" /> Đã chép mã
                          </>
                        ) : (
                          <>
                            <Copy className="h-3.5 w-3.5" /> Chép mã kiểm thử
                          </>
                        )}
                      </button>
                    </div>

                    <pre className="max-h-72 overflow-auto rounded-lg border border-[#1E293B] bg-[#0F172A] p-3.5 font-mono text-[11px] leading-relaxed text-slate-100">
                      {exportLang === "PYTEST"
                        ? regressionSuite.pytest_code
                        : exportLang === "JUNIT5"
                          ? regressionSuite.junit5_java_code
                          : exportLang === "GOTEST"
                            ? regressionSuite.go_test_code
                            : regressionSuite.postman_collection_json}
                    </pre>
                  </>
                ) : (
                  <p className="rounded-lg border border-[#E6E8EC] bg-[#F8F9FB] p-4 text-[#475569]">
                    Chưa có kịch bản hồi quy nào được khóa cho chiến dịch này. Bấm{" "}
                    <strong>Lưu kịch bản hồi quy</strong> trên hóa đơn phản ví dụ để tạo bộ test tự động.
                  </p>
                )}
              </div>
            )}

            {/* Tab 4: Audit Trail & Reviewer Sign-Off */}
            {engineerTab === "AUDIT" && (
              <div className="mt-3.5 space-y-3 text-xs">
                <div className="flex flex-wrap items-center gap-2">
                  <input
                    type="text"
                    value={reviewerId}
                    onChange={(e) => setReviewerId(e.target.value)}
                    placeholder="Email / Mã người duyệt (tùy chọn)"
                    aria-label="Mã người duyệt"
                    className="h-9 flex-1 min-w-[200px] rounded-lg border border-[#E6E8EC] bg-white px-3 text-xs text-[#0F172A] placeholder:text-[#94A3B8] focus:border-[#111827] focus:outline-none"
                  />
                  <button
                    type="button"
                    onClick={() => void handleTriggerCi()}
                    disabled={runningCi}
                    className="inline-flex h-9 items-center gap-1.5 rounded-lg bg-[#111827] px-3.5 text-xs font-semibold text-white hover:bg-[#1F2937] disabled:opacity-50"
                  >
                    <Play className="h-3.5 w-3.5" />
                    Chấm cổng CI & ghi nhật ký
                  </button>
                </div>

                {matchedCiGate ? (
                  <dl className="space-y-2 rounded-lg border border-[#E6E8EC] bg-[#F8F9FB] p-3.5">
                    <div className="flex flex-wrap justify-between gap-2">
                      <dt className="text-[#94A3B8]">Mã kiểm toán (Audit ID)</dt>
                      <dd className="font-mono font-semibold text-[#0F172A]">
                        {matchedCiGate.audit_id || "—"}
                      </dd>
                    </div>
                    <div className="flex flex-wrap justify-between gap-2">
                      <dt className="text-[#94A3B8]">Người duyệt xác nhận</dt>
                      <dd className="font-medium text-[#0F172A]">
                        {matchedCiGate.verified_reviewer || "Chưa gắn định danh"}
                      </dd>
                    </div>
                    <div className="flex flex-wrap justify-between gap-2">
                      <dt className="text-[#94A3B8]">Cặp băm phiên bản</dt>
                      <dd className="font-mono text-[11px] text-[#0F172A]">
                        #{matchedCiGate.promise_spec_hash} ↔ #
                        {matchedCiGate.config_spec_hash}
                      </dd>
                    </div>
                    <div className="border-t border-[#E6E8EC] pt-2">
                      <dt className="text-[#94A3B8]">Lý do cổng CI</dt>
                      <dd className="mt-1 leading-relaxed text-[#0F172A]">
                        {matchedCiGate.gate_reason_vi}
                      </dd>
                    </div>
                  </dl>
                ) : (
                  <p className="rounded-lg border border-[#E6E8EC] bg-[#F8F9FB] p-3.5 text-[#475569]">
                    Chưa có bản ghi kiểm toán cho phiên này. Bấm{" "}
                    <strong>Chạy cổng CI</strong> để tạo nhật ký phát hành kèm mã băm SHA-256.
                  </p>
                )}
              </div>
            )}
          </div>
        )}
      </section>
    </div>
  );
}
