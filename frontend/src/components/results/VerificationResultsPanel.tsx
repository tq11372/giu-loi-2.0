"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import {
  AlertOctagon,
  AlertTriangle,
  BookmarkPlus,
  Check,
  CheckCircle2,
  Copy,
  ExternalLink,
  FileCode2,
  Play,
  ShieldAlert,
  ShieldCheck,
  Trash2,
  Wrench,
} from "lucide-react";
import type {
  CampaignSpec,
  CiGateResponse,
  CounterexampleWitness,
  RegressionSuiteResponse,
  VerifyEquivalenceResponse,
} from "@/generated/api-types";
import {
  BANK_STATUS_LABELS,
  CATEGORY_LABELS,
  formatMinuteOfDay,
  formatVnd,
  SEGMENT_LABELS,
  SOURCE_LABELS,
  STATUS_LABELS,
} from "@/lib/api";

interface VerificationResultsPanelProps {
  result: VerifyEquivalenceResponse;
  onApplyConfigPatch?: (patchedConfig: CampaignSpec) => void;
  onApplyPromisePatch?: (rewrittenText: string, patchedPromise: CampaignSpec) => void;
  regressionSuite: RegressionSuiteResponse | null;
  onSaveWitnessToRegression: (witness: CounterexampleWitness, title: string) => void;
  onDeleteRegressionCase: (testId: string) => void;
  onRunCiGate: (ackUnmodeled: boolean, reviewerId?: string) => void;
  ciGateResult: CiGateResponse | null;
  readOnly?: boolean;
}

function WitnessReceiptCard({
  witness,
  onSaveRegression,
}: {
  witness: CounterexampleWitness;
  onSaveRegression: (witness: CounterexampleWitness, title: string) => void;
}) {
  const isBroken = witness.direction === "BROKEN_PROMISE";
  const headerBg = isBroken
    ? "border-rose-200 bg-rose-50/80 text-rose-950"
    : "border-purple-200 bg-purple-50/80 text-purple-950";
  const badgeStyle = isBroken ? "bg-rose-600 text-white" : "bg-purple-700 text-white";

  const defaultTitle = isBroken
    ? `Thất hứa ${formatVnd(Math.abs(witness.delta_vnd))} (${witness.transactions.length} đơn)`
    : `Lỗ hổng chi lố ${formatVnd(Math.abs(witness.delta_vnd))} (${witness.transactions.length} đơn)`;

  return (
    <div className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm">
      <div
        className={`flex flex-wrap items-center justify-between gap-3 border-b px-5 py-3.5 ${headerBg}`}
      >
        <div className="flex flex-wrap items-center gap-2.5">
          <span className={`rounded-md px-2.5 py-1 text-xs font-bold ${badgeStyle}`}>
            {isBroken
              ? "Khách nhận ít hơn thể lệ"
              : "Cấu hình chi vượt thể lệ"}
          </span>
          <span className="text-xs font-semibold">
            Chuỗi phản ví dụ ngắn nhất: {witness.transactions.length} giao dịch · Lệch{" "}
            <strong className="font-mono text-sm">
              {formatVnd(Math.abs(witness.delta_vnd))}
            </strong>
          </span>
          {witness.verified_by_python_oracle && (
            <span className="inline-flex items-center gap-1 rounded-full bg-white/90 px-2.5 py-0.5 text-[11px] font-semibold text-emerald-800 ring-1 ring-emerald-300">
              <CheckCircle2 className="h-3 w-3 text-emerald-600" /> Đã tính lại số tiền
            </span>
          )}
        </div>

        <button
          type="button"
          onClick={() => onSaveRegression(witness, defaultTitle)}
          className="inline-flex items-center gap-1.5 rounded-lg bg-slate-900 px-3 py-1.5 text-xs font-semibold text-white transition hover:bg-slate-800"
        >
          <BookmarkPlus className="h-3.5 w-3.5 text-emerald-400" /> Lưu thành Bài Test Hồi Quy
        </button>
      </div>

      <div className="flex flex-wrap items-center gap-3 border-b border-slate-100 bg-slate-50 px-5 py-2 text-xs text-slate-600">
        <strong className="text-slate-800">Cùng một khách hàng:</strong>
        <span>
          {witness.customer.is_new_user ? "Khách hàng mới" : "Khách hàng hiện hữu"}
        </span>
        <span>·</span>
        <span>{witness.customer.kyc_verified ? "Đã eKYC" : "Chưa eKYC"}</span>
        <span>·</span>
        <span>
          Liên kết NH:{" "}
          {BANK_STATUS_LABELS[witness.customer.linked_bank_status ?? "LINKED_EXISTING"]}
        </span>
        <span>·</span>
        <span>
          Phân khúc: {SEGMENT_LABELS[witness.customer.segment ?? "STANDARD"]}
        </span>
      </div>

      <div className="overflow-x-auto">
        <table className="w-full text-left text-xs">
          <thead>
            <tr className="border-b border-slate-200 bg-slate-50/50 text-[11px] font-bold uppercase tracking-wider text-slate-500">
              <th className="px-5 py-3">Lịch sử giao dịch của khách</th>
              <th className="px-4 py-3">Chi tiết đơn & Vòng đời</th>
              <th className="px-4 py-3 text-right">Theo Thể lệ (Lời hứa)</th>
              <th className="px-4 py-3 text-right">Theo Cấu hình (Hệ thống)</th>
              <th className="px-5 py-3 text-right">Chênh lệch</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {witness.transactions.map((tx, i) => {
              const pStep = witness.promise_trace.steps[i];
              const cStep = witness.config_trace.steps[i];
              const stepDiff =
                (pStep?.final_net_reward ?? 0) - (cStep?.final_net_reward ?? 0);

              return (
                <tr key={tx.tx_index ?? i} className="hover:bg-slate-50/70">
                  <td className="px-5 py-3.5 font-bold text-slate-900">
                    <div>Đơn #{tx.tx_index ?? i + 1}</div>
                    <div className="mt-0.5 font-mono text-[11px] font-normal text-slate-500">
                      Ngày {tx.created_day ?? 0} · Đặt{" "}
                      {formatMinuteOfDay(tx.created_minute ?? 720)}
                      {(tx.payment_lag_minutes ?? 0) > 0 &&
                        ` (+${tx.payment_lag_minutes}p trễ thanh toán)`}
                      {(tx.refund_lag_minutes ?? 0) > 0 &&
                        ` (+${tx.refund_lag_minutes}p hoàn tiền xen kẽ)`}
                    </div>
                  </td>

                  <td className="px-4 py-3.5 text-slate-700">
                    <div className="font-mono font-semibold text-slate-900">
                      Giá gốc: {formatVnd(tx.gross_amount ?? 0)}
                      {(tx.other_discount ?? 0) > 0 &&
                        ` | Giảm phụ: -${formatVnd(tx.other_discount ?? 0)}`}
                      {(tx.shipping_fee ?? 0) > 0 &&
                        ` | Ship: +${formatVnd(tx.shipping_fee ?? 0)}`}
                    </div>
                    <div className="mt-1 flex flex-wrap items-center gap-1.5 text-[11px]">
                      <span className="rounded bg-slate-100 px-1.5 py-0.5 font-medium text-slate-700">
                        {CATEGORY_LABELS[tx.category ?? "ECOMMERCE"]}
                      </span>
                      <span className="rounded bg-slate-100 px-1.5 py-0.5 font-medium text-slate-700">
                        {SOURCE_LABELS[tx.payment_source ?? "MOMO_WALLET"]}
                      </span>
                      <span
                        className={`rounded px-1.5 py-0.5 font-semibold ${
                          tx.status === "SUCCESS"
                            ? "bg-emerald-50 text-emerald-700"
                            : "bg-amber-100 text-amber-900"
                        }`}
                      >
                        {STATUS_LABELS[tx.status ?? "SUCCESS"]}
                        {(tx.refund_amount ?? 0) > 0 &&
                          ` (${formatVnd(tx.refund_amount ?? 0)})`}
                      </span>
                    </div>
                  </td>

                  <td className="px-4 py-3.5 text-right">
                    <div className="font-mono text-sm font-bold text-slate-900">
                      {formatVnd(pStep?.final_net_reward ?? 0)}
                    </div>
                    {pStep?.rejection_or_adjustment_reasons?.[0] && (
                      <div className="ml-auto mt-0.5 max-w-[240px] text-[11px] text-slate-500">
                        {pStep.rejection_or_adjustment_reasons[0]}
                      </div>
                    )}
                  </td>

                  <td className="px-4 py-3.5 text-right">
                    <div className="font-mono text-sm font-bold text-slate-900">
                      {formatVnd(cStep?.final_net_reward ?? 0)}
                    </div>
                    {cStep?.rejection_or_adjustment_reasons?.[0] && (
                      <div className="ml-auto mt-0.5 max-w-[240px] text-[11px] text-slate-500">
                        {cStep.rejection_or_adjustment_reasons[0]}
                      </div>
                    )}
                  </td>

                  <td className="px-5 py-3.5 text-right font-mono text-sm font-bold">
                    {stepDiff === 0 ? (
                      <span className="text-slate-400">0đ</span>
                    ) : stepDiff > 0 ? (
                      <span className="text-rose-600">Thiếu {formatVnd(stepDiff)}</span>
                    ) : (
                      <span className="text-purple-700">
                        Chi dư {formatVnd(Math.abs(stepDiff))}
                      </span>
                    )}
                  </td>
                </tr>
              );
            })}
          </tbody>
          <tfoot>
            <tr className="border-t-2 border-slate-200 bg-slate-50 font-bold text-slate-900">
              <td colSpan={2} className="px-5 py-3 text-right uppercase text-slate-600">
                Tổng tiền hoàn sau cùng:
              </td>
              <td className="px-4 py-3 text-right font-mono text-sm">
                {formatVnd(witness.promise_trace.total_final_reward)}
              </td>
              <td className="px-4 py-3 text-right font-mono text-sm">
                {formatVnd(witness.config_trace.total_final_reward)}
              </td>
              <td className="px-5 py-3 text-right font-mono text-sm">
                <span className={isBroken ? "text-rose-600" : "text-purple-700"}>
                  Lệch {formatVnd(Math.abs(witness.delta_vnd))}
                </span>
              </td>
            </tr>
          </tfoot>
        </table>
      </div>
    </div>
  );
}

export function VerificationResultsPanel({
  result,
  onApplyConfigPatch,
  onApplyPromisePatch,
  regressionSuite,
  onSaveWitnessToRegression,
  onDeleteRegressionCase,
  onRunCiGate,
  ciGateResult,
  readOnly = false,
}: VerificationResultsPanelProps) {
  const [patchTab, setPatchTab] = useState<"CONFIG_FIX" | "PROMISE_REWRITE">(
    "CONFIG_FIX",
  );
  const [copiedLink, setCopiedLink] = useState(false);
  const [showPytestModal, setShowPytestModal] = useState(false);
  const [exportLang, setExportLang] = useState<
    "PYTEST" | "JUNIT5" | "GOTEST" | "POSTMAN"
  >("PYTEST");
  const [showRoundTrip, setShowRoundTrip] = useState(false);
  const [showImpactSim, setShowImpactSim] = useState(false);
  const [ackUnmodeled, setAckUnmodeled] = useState(false);
  const [reviewerId, setReviewerId] = useState("");

  // Reset manual orange-clause acknowledgement whenever the verified snapshot changes!
  useEffect(() => {
    setAckUnmodeled(false);
  }, [result.run_id]);

  const {
    verification,
    dual_patch,
    orphan_findings,
    roundtrip_translation,
    blast_radius,
  } = result;

  const verdictStatus =
    verification.verdict_status ??
    (verification.is_equivalent ? "EQUIVALENT_WITHIN_K" : "COUNTEREXAMPLE_FOUND");
  const isInconclusive =
    verdictStatus === "INCONCLUSIVE_HORIZON_EXCEEDED" ||
    verdictStatus === "SOLVER_TIMEOUT_UNKNOWN";
  const hasUnmodeledWarning =
    (result.promise_spec.unmodeled_clauses?.length ?? 0) > 0 ||
    (result.promise_spec.clause_coverage ?? []).some((c) => c.tier === "UNMODELED");
  const requiresPolicyReview = hasUnmodeledWarning ||
    result.promise_spec.compilation_degraded || result.config_spec.compilation_degraded ||
    result.promise_spec.clause_coverage?.some(c => c.tier === "AMBIGUOUS");
  const usedFallback = result.promise_spec.compilation_degraded || result.config_spec.compilation_degraded;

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

  const bannerStyle = isInconclusive
    ? "border-amber-400 bg-amber-50/90"
    : verification.is_equivalent
      ? requiresPolicyReview
        ? "border-amber-400 bg-amber-50/90"
        : "border-emerald-400 bg-emerald-50/80"
      : verification.risk_type === "BROKEN_PROMISE"
        ? "border-rose-400 bg-rose-50/80"
        : verification.risk_type === "PROMO_EXPLOIT"
          ? "border-purple-400 bg-purple-50/80"
          : "border-amber-400 bg-amber-50/80";

  return (
    <div className="space-y-5">
      {/* Top Verdict Banner (Bounded-K Honest Framing) */}
      <div className={`rounded-2xl border-2 p-5 shadow-sm ${bannerStyle}`}>
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="flex items-start gap-3.5">
            {isInconclusive || (verification.is_equivalent && requiresPolicyReview) ? (
              <AlertTriangle className="h-8 w-8 shrink-0 text-amber-600" />
            ) : verification.is_equivalent ? (
              <ShieldCheck className="h-8 w-8 shrink-0 text-emerald-600" />
            ) : (
              <ShieldAlert className="h-8 w-8 shrink-0 text-rose-600" />
            )}
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <h3 className="text-base font-extrabold text-slate-900">
                  {isInconclusive
                    ? `Chưa thể kết luận trong phạm vi đã kiểm tra`
                    : verification.is_equivalent
                      ? requiresPolicyReview
                        ? "Còn điều kiện cần người duyệt"
                        : `Cùng số tiền trong phạm vi ${verification.max_tx_horizon_checked} giao dịch`
                      : verification.risk_type === "BROKEN_PROMISE"
                        ? "Khách nhận ít hơn thể lệ"
                        : verification.risk_type === "PROMO_EXPLOIT"
                          ? "Cấu hình chi vượt thể lệ"
                          : "Có trường hợp khách nhận thiếu và trường hợp hệ thống chi thừa"}
                </h3>
              </div>
              <p className="mt-1.5 text-sm leading-relaxed text-slate-800">
                {isInconclusive
                  ? "Cần người duyệt kiểm tra thêm trước khi phát hành."
                  : verification.is_equivalent && requiresPolicyReview
                    ? "Hai cấu hình cho cùng số tiền trong phần đã mô hình hóa. Hãy xem các điều kiện cần xác nhận trước khi phát hành."
                    : verification.is_equivalent
                      ? "Thể lệ và cấu hình cho cùng số tiền trong phạm vi đã kiểm tra."
                      : "Xem từng hóa đơn bên dưới để biết số tiền thay đổi ở đơn nào."}
              </p>
              {usedFallback && <p className="mt-2 rounded-md bg-amber-100 px-2.5 py-1.5 text-xs font-semibold text-amber-950">
                Lượt đọc AI chưa hoàn tất. Hệ thống dùng bộ quy tắc dự phòng và yêu cầu người duyệt trước khi phát hành.
              </p>}
              <details className="mt-2 text-xs text-slate-600">
                <summary className="cursor-pointer">Chi tiết kỹ thuật cho Kỹ sư</summary>
                <p className="my-2">Z3 {verification.solve_time_ms} ms · K ≤ {verification.max_tx_horizon_checked} · đối chứng Python Oracle trên phản ví dụ.</p>
                {verification.soundness_notice_vi && <p className="my-2">{verification.soundness_notice_vi}</p>}
                {dual_patch.executive_summary_vi && <p className="my-2">{dual_patch.executive_summary_vi}</p>}
                <p className="mt-2">Đầu vào {result.input_source_mode === "PRESET_CURATED_IR"
                    ? "IR chuẩn hóa của Preset mẫu"
                    : `biên dịch từ văn bản (${result.compiler_engine_used ?? "compiler"})`}</p>
                {result.promise_spec_hash && (
                  <p className="break-all">
                    Phiên bản IR: #{result.promise_spec_hash} ↔ #{result.config_spec_hash}
                  </p>
                )}
              </details>
            </div>
          </div>

          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={copyPermalink}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-semibold text-slate-800 hover:bg-slate-50"
            >
              {copiedLink ? (
                <>
                  <Check className="h-3.5 w-3.5 text-emerald-600" /> Đã chép Permalink
                </>
              ) : (
                <>
                  <Copy className="h-3.5 w-3.5" /> Chép Link Phiên
                </>
              )}
            </button>
            <Link
              href={`/runs/${result.run_id}`}
              className="inline-flex items-center gap-1 rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50"
              title="Mở trang Permalink độc lập"
            >
              <ExternalLink className="h-3.5 w-3.5" />
            </Link>
          </div>
        </div>
      </div>

      {/* Counterexample Receipt Tables (Primary Evidence First!) */}
      {verification.broken_promise_witness && (
        <WitnessReceiptCard
          witness={verification.broken_promise_witness}
          onSaveRegression={onSaveWitnessToRegression}
        />
      )}
      {verification.promo_exploit_witness && (
        <WitnessReceiptCard
          witness={verification.promo_exploit_witness}
          onSaveRegression={onSaveWitnessToRegression}
        />
      )}

      {/* Round-Trip Plain-Vietnamese Back-Translation & Semantic Diff */}
      {roundtrip_translation && (
        <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h4 className="text-xs font-extrabold uppercase tracking-wider text-slate-800">
                🔍 Kiểm chứng Dịch Ngược Tiếng Việt Bình Dân (
                {roundtrip_translation.semantic_diffs.length} chiều khác biệt)
              </h4>
              <p className="text-xs text-slate-500">
                Đối chiếu trực tiếp cách hệ thống đang hiểu Thể lệ và Cấu hình bằng ngôn ngữ nghiệp vụ
              </p>
            </div>
            <div className="flex flex-wrap gap-2">
              {blast_radius && !verification.is_equivalent && (
                <button
                  type="button"
                  onClick={() => setShowImpactSim(!showImpactSim)}
                  className="rounded-lg border border-slate-300 bg-slate-50 px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-100"
                >
                  {showImpactSim
                    ? "Ẩn ước tính tác động giả định"
                    : "Ước tính tác động giả định (What-If)"}
                </button>
              )}
              <button
                type="button"
                onClick={() => setShowRoundTrip(!showRoundTrip)}
                className="rounded-lg border border-slate-300 bg-slate-50 px-3 py-1.5 text-xs font-semibold text-slate-800 hover:bg-slate-100"
              >
                {showRoundTrip
                  ? "Thu gọn 7 chiều diễn giải"
                  : "Xem đầy đủ 7 chiều diễn giải"}
              </button>
            </div>
          </div>

          {roundtrip_translation.semantic_diffs.length > 0 && (
            <div className="mt-3 space-y-2">
              {roundtrip_translation.semantic_diffs.map((d) => (
                <div
                  key={d.dimension_id}
                  className="grid grid-cols-1 gap-2 rounded-xl border border-amber-200 bg-amber-50/50 p-3 text-xs md:grid-cols-12"
                >
                  <div className="font-bold text-slate-900 md:col-span-2">
                    {d.dimension_title_vi}
                  </div>
                  <div className="text-emerald-900 md:col-span-5">
                    <span className="font-bold">Thể lệ đang hiểu:</span> {d.promise_plain_vi}
                  </div>
                  <div className="text-rose-900 md:col-span-5">
                    <span className="font-bold">Cấu hình đang cài:</span> {d.config_plain_vi}
                  </div>
                </div>
              ))}
            </div>
          )}

          {showRoundTrip && (
            <div className="mt-3 grid grid-cols-1 gap-2 border-t border-slate-100 pt-3 text-xs sm:grid-cols-2">
              {roundtrip_translation.promise_bullets.map((b) => (
                <div
                  key={b.dimension_id}
                  className="rounded-lg border border-slate-200 bg-slate-50 p-2.5"
                >
                  <div className="font-bold text-slate-800">{b.dimension_title_vi}</div>
                  <div className="mt-0.5 text-slate-700">{b.plain_vi}</div>
                </div>
              ))}
            </div>
          )}

          {showImpactSim && blast_radius && (
            <div className="mt-3 rounded-xl border border-slate-200 bg-slate-900 p-3.5 text-xs text-white">
              <div className="text-[11px] text-slate-400">
                *Mô phỏng What-If trên tham số giả định (Quỹ mẫu{" "}
                {formatVnd(blast_radius.assumptions.campaign_budget_vnd ?? 200000000)}, lưu lượng{" "}
                {blast_radius.assumptions.expected_orders_per_hour ?? 3000} đơn/giờ — chỉ dùng tham khảo độ nhạy):
              </div>
              <div className="mt-1 font-bold text-emerald-300">
                {blast_radius.executive_headline_vi}
              </div>
            </div>
          )}
        </div>
      )}

      {/* Bidirectional Orphan Clauses & Hidden Config Guards */}
      {orphan_findings.length > 0 && (
        <div className="rounded-2xl border border-orange-200 bg-orange-50/60 p-4">
          <div className="mb-2.5 flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-orange-900">
            <AlertTriangle className="h-4 w-4 text-orange-600" />
            <span>
              Điều khoản Ngoài Mô Hình (Màu Cam) & Điều kiện Ẩn Cần Người Duyệt (
              {orphan_findings.length})
            </span>
          </div>
          <div className="grid grid-cols-1 gap-2.5 md:grid-cols-2">
            {orphan_findings.map((f, idx) => (
              <div
                key={`${f.field_path}-${idx}`}
                className="rounded-xl border border-orange-200 bg-white p-3 text-xs"
              >
                <div className="flex items-center justify-between gap-2">
                  <span
                    className={`rounded px-2 py-0.5 text-[10px] font-bold ${
                      f.direction === "HIDDEN_GUARD_IN_CONFIG"
                        ? "bg-rose-100 text-rose-800"
                        : "bg-orange-100 text-orange-800"
                    }`}
                  >
                    {f.direction === "HIDDEN_GUARD_IN_CONFIG"
                      ? "CẤU HÌNH ÂM THẦM CHẶN (Thể lệ không ghi)"
                      : "ĐIỀU KHOẢN NGOÀI MÔ HÌNH / CHƯA CÀI"}
                  </span>
                </div>
                <p className="mt-1.5 font-semibold text-slate-900">{f.message_vi}</p>
                <p className="mt-1 text-slate-600">→ {f.action_recommendation_vi}</p>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Closed-Loop Verified Dual Auto-Patch Viewer (`P2.5`) */}
      {!verification.is_equivalent && !isInconclusive && (
        <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 pb-3.5">
            <div className="flex items-center gap-2">
              <Wrench className="h-4 w-4 text-emerald-600" />
              <h3 className="text-sm font-bold text-slate-900">
                Cách sửa đã kiểm tra trên tối đa {verification.max_tx_horizon_checked} giao dịch
              </h3>
            </div>
            <div className="flex rounded-lg bg-slate-100 p-1 text-xs font-semibold">
              <button
                type="button"
                onClick={() => setPatchTab("CONFIG_FIX")}
                className={`rounded-md px-3 py-1 transition ${
                  patchTab === "CONFIG_FIX"
                    ? "bg-white text-slate-900 shadow-sm"
                    : "text-slate-600"
                }`}
              >
                Cách 1: Vá Cấu hình theo Thể lệ
              </button>
              <button
                type="button"
                onClick={() => setPatchTab("PROMISE_REWRITE")}
                className={`rounded-md px-3 py-1 transition ${
                  patchTab === "PROMISE_REWRITE"
                    ? "bg-white text-slate-900 shadow-sm"
                    : "text-slate-600"
                }`}
              >
                Cách 2: Viết lại Thể lệ khớp Cấu hình
              </button>
            </div>
          </div>

          {patchTab === "CONFIG_FIX" ? (
            <div className="mt-4 space-y-3">
              {roundtrip_translation?.semantic_diffs.map((diff) => (
                <div key={diff.dimension_id} className="space-y-1 rounded-lg border border-slate-200 bg-slate-50 px-3.5 py-2 text-xs">
                  <p className="font-bold text-slate-900">{diff.dimension_title_vi}</p>
                  <p className="text-slate-700">Đang cài {diff.config_plain_vi}</p>
                  <p className="text-emerald-900">Sửa thành {diff.promise_plain_vi}</p>
                </div>
              ))}
              <details className="text-xs text-slate-600">
                <summary className="cursor-pointer">Chi tiết kỹ thuật cho Kỹ sư</summary>
                <ul className="mt-2 space-y-1">
                  {dual_patch.field_diffs.map((diff) => (
                    <li key={diff.field_path}>
                      <code className="break-all">{diff.field_path} · {JSON.stringify(diff.config_value)} → {JSON.stringify(diff.promise_value)}</code>
                    </li>
                  ))}
                </ul>
              </details>
              <div className="flex flex-wrap items-center justify-between gap-2 pt-2">
                <span className="text-xs font-medium text-emerald-700">
                  {dual_patch.config_patch_verified_equivalent
                    ? `✓ Đã đối chiếu lại với thể lệ (số giao dịch ≤ ${verification.max_tx_horizon_checked})`
                    : "Chưa xác nhận được bản vá trong phạm vi đang kiểm tra. Hãy mở rộng lịch sử đối chiếu."}
                </span>
                {!readOnly && onApplyConfigPatch ? (
                  <button
                    type="button"
                    onClick={() => onApplyConfigPatch(dual_patch.patched_config_spec)}
                    className="inline-flex items-center gap-2 rounded-xl bg-emerald-600 px-4 py-2 text-xs font-bold text-white shadow-sm transition hover:bg-emerald-700"
                  >
                    <CheckCircle2 className="h-4 w-4" /> Áp dụng Bản vá Cấu hình & Chạy lại
                  </button>
                ) : (
                  <span className="text-[11px] font-semibold text-slate-500">
                    Chế độ xem ảnh chụp cố định (Permalink) — quay về Ops Studio để chỉnh sửa
                  </span>
                )}
              </div>
            </div>
          ) : (
            <div className="mt-4 space-y-3">
              <p className="text-xs text-slate-600">
                Nếu Cấu hình hiện tại mới đúng là chủ đích ngân sách của công ty, dưới đây là
                bản dự thảo Thể lệ tiếng Việt viết lại theo Cấu hình:
              </p>
              <div className="rounded-xl border border-emerald-200 bg-emerald-50/50 p-3.5 text-sm leading-relaxed text-slate-900">
                {dual_patch.rewritten_promise_text_vi}
              </div>
              <div className="flex flex-wrap items-center justify-between gap-2">
                {dual_patch.promise_patch_verified_equivalent ? (
                  <span className="text-xs font-semibold text-emerald-700">
                    ✓ Đã biên dịch ngược lại câu văn này từ đầu & xác nhận khớp cấu hình
                  </span>
                ) : (
                  <span className="text-xs font-semibold text-amber-800">
                    Cần người duyệt kiểm tra câu chữ. Thể lệ gốc được giữ cho đến khi xác nhận được bản thay thế.
                  </span>
                )}
                {!readOnly && onApplyPromisePatch && dual_patch.promise_patch_verified_equivalent && (
                  <button
                    type="button"
                    onClick={() =>
                      onApplyPromisePatch(
                        dual_patch.rewritten_promise_text_vi,
                        dual_patch.patched_promise_spec,
                      )
                    }
                    className="inline-flex items-center gap-2 rounded-xl bg-slate-900 px-4 py-2 text-xs font-bold text-white shadow-sm transition hover:bg-slate-800"
                  >
                    Cập nhật Thể lệ theo bản viết lại & Biên dịch lại
                  </button>
                )}
              </div>
            </div>
          )}
        </div>
      )}

      {/* Regression Test Suite & CI/CD Pre-Publish Gate (`P3.2` & `P4.4`) */}
      <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 pb-3.5">
          <div>
            <h3 className="text-sm font-bold text-slate-900">
              Bài kiểm thử hồi quy và kiểm tra phát hành ({regressionSuite?.cases.length ?? 0}{" "}
              ca đã khóa)
            </h3>
            <p className="text-xs text-slate-500">
              Đối chiếu thể lệ và cấu hình hiện tại, rồi chạy lại những tình huống đã lưu.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            {hasUnmodeledWarning && (
              <>
                <label className="flex items-center gap-1.5 rounded-lg border border-orange-300 bg-orange-50 px-2.5 py-1.5 text-xs font-semibold text-orange-950">
                  <input
                    type="checkbox"
                    checked={ackUnmodeled}
                    onChange={(e) => setAckUnmodeled(e.target.checked)}
                  />
                  Đã duyệt thủ công mệnh đề màu cam
                </label>
              </>
            )}
            {regressionSuite && regressionSuite.cases.length > 0 && (
              <button
                type="button"
                onClick={() => setShowPytestModal(!showPytestModal)}
                className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50"
              >
                <FileCode2 className="h-3.5 w-3.5" />{" "}
                {showPytestModal
                  ? "Ẩn mã Test xuất ra"
                  : "Xuất Test Độc Lập (Pytest / Java / Go / Postman)"}
              </button>
            )}
            <input
              type="text"
              value={reviewerId}
              onChange={(e) => setReviewerId(e.target.value)}
              placeholder="Mã người duyệt (tùy chọn)"
              aria-label="Mã người duyệt"
              className="w-48 rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs text-slate-800 placeholder:text-slate-400 focus:border-slate-900 focus:outline-none"
            />
            <button
              type="button"
              onClick={() => onRunCiGate(ackUnmodeled, reviewerId.trim() || undefined)}
              className="inline-flex items-center gap-1.5 rounded-lg bg-slate-900 px-3.5 py-1.5 text-xs font-semibold text-white hover:bg-slate-800"
            >
              <Play className="h-3.5 w-3.5 text-emerald-400" /> Kiểm tra trước khi phát hành
            </button>
          </div>
        </div>

        {ciGateResult && (
          <div role="status"
            className={`mt-3.5 rounded-xl border p-3 text-xs font-semibold ${
              ciGateResult.gate_decision === "PASS"
                ? "border-emerald-300 bg-emerald-50 text-emerald-950"
                : ciGateResult.gate_decision === "REVIEW_REQUIRED"
                  ? "border-amber-400 bg-amber-50 text-amber-950"
                  : "border-rose-300 bg-rose-50 text-rose-950"
            }`}
          >
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                {ciGateResult.gate_decision === "PASS" ? (
                  <CheckCircle2 className="h-4 w-4 text-emerald-600" />
                ) : ciGateResult.gate_decision === "REVIEW_REQUIRED" ? (
                  <AlertTriangle className="h-4 w-4 text-amber-600" />
                ) : (
                  <AlertOctagon className="h-4 w-4 text-rose-600" />
                )}
                <strong>
                  {ciGateResult.gate_decision === "PASS" ? "Đạt phạm vi đã kiểm tra"
                    : ciGateResult.gate_decision === "REVIEW_REQUIRED" ? "Cần người duyệt" : "Chặn phát hành"}
                  {" · "}{ciGateResult.gate_decision}
                </strong>
              </div>
              <span className="text-[11px] opacity-80">
                Hồi quy{" "}
                {ciGateResult.regression_passed_count} đạt /{" "}
                {ciGateResult.regression_failed_count} trượt
              </span>
            </div>
            <details className="mt-2">
              <summary className="cursor-pointer">Chi tiết kỹ thuật cho Kỹ sư</summary>
              <p className="mt-2">{ciGateResult.gate_reason_vi}</p>
              {ciGateResult.audit_id && <p className="mt-1">Nhật ký {ciGateResult.audit_id}</p>}
              {ciGateResult.verified_reviewer && <p className="mt-1">Người duyệt {ciGateResult.verified_reviewer}</p>}
              <p className="mt-1 break-all">Mã phiên bản #{ciGateResult.promise_spec_hash} ↔ #{ciGateResult.config_spec_hash}</p>
            </details>
          </div>
        )}

        {regressionSuite && regressionSuite.cases.length > 0 ? (
          <div className="mt-3 space-y-2">
            {regressionSuite.cases.map((c) => {
              const outcome = result.regression_outcomes.find(
                (o) => o.test_id === c.test_id,
              );
              return (
                <div
                  key={c.test_id}
                  className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-200 bg-slate-50 px-3.5 py-2 text-xs"
                >
                  <div className="flex items-center gap-2">
                    <code className="font-mono text-[11px] text-slate-500">
                      {c.test_id}
                    </code>
                    <span className="font-semibold text-slate-800">{c.title}</span>
                    <span className="font-mono text-slate-600">
                      (Kỳ vọng theo Thể lệ: {formatVnd(c.expected_final_reward_vnd)})
                    </span>
                  </div>
                  <div className="flex items-center gap-2">
                    {outcome && (
                      <span
                        className={`rounded-full px-2 py-0.5 text-[11px] font-bold ${
                          outcome.passed
                            ? "bg-emerald-100 text-emerald-800"
                            : "bg-rose-100 text-rose-800"
                        }`}
                      >
                        {outcome.passed
                          ? "PASS"
                          : `FAIL (Hệ thống trả ${formatVnd(outcome.actual_final_reward_vnd)})`}
                      </span>
                    )}
                    <button
                      type="button"
                      onClick={() => onDeleteRegressionCase(c.test_id)}
                      className="text-slate-400 hover:text-rose-600"
                      title="Xóa bài test"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>
                </div>
              );
            })}
          </div>
        ) : (
          <p className="mt-3 text-xs text-slate-400">
            Chưa có bài kiểm thử hồi quy nào cho chiến dịch này. Khi phát hiện phản ví dụ ở trên, bấm
            &ldquo;Lưu thành Bài Test Hồi Quy&rdquo; để khóa kịch bản đó lại.
          </p>
        )}

        {showPytestModal && regressionSuite && (
          <div className="mt-3 space-y-2">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex flex-wrap gap-1 rounded-lg bg-slate-100 p-1 text-xs font-semibold">
                {(
                  [
                    ["PYTEST", "Python (pytest độc lập)"],
                    ["JUNIT5", "Java 21 (JUnit 5 độc lập)"],
                    ["GOTEST", "Golang (go test độc lập)"],
                    ["POSTMAN", "Postman Collection v2.1"],
                  ] as const
                ).map(([k, label]) => (
                  <button
                    key={k}
                    type="button"
                    onClick={() => setExportLang(k)}
                    className={`rounded-md px-2.5 py-1 transition ${
                      exportLang === k
                        ? "bg-slate-900 text-white"
                        : "text-slate-600 hover:text-slate-900"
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
                          : (regressionSuite.postman_collection_json ?? "");
                  if (typeof navigator !== "undefined") {
                    navigator.clipboard.writeText(activeCode);
                  }
                }}
                className="inline-flex items-center gap-1 rounded-lg border border-slate-300 bg-white px-2.5 py-1 text-xs font-semibold text-slate-700 hover:bg-slate-50"
              >
                <Copy className="h-3.5 w-3.5" /> Sao chép mã
              </button>
            </div>
            <pre className="max-h-72 overflow-auto rounded-xl bg-slate-950 p-4 font-mono text-[11px] text-emerald-300">
              {exportLang === "PYTEST"
                ? regressionSuite.pytest_code
                : exportLang === "JUNIT5"
                  ? regressionSuite.junit5_java_code
                  : exportLang === "GOTEST"
                    ? regressionSuite.go_test_code
                    : regressionSuite.postman_collection_json}
            </pre>
          </div>
        )}
      </div>
    </div>
  );
}
