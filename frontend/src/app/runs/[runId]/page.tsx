"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import {
  AlertTriangle,
  ArrowLeft,
  Check,
  Copy,
  FileCheck2,
  Printer,
  RefreshCw,
} from "lucide-react";
import type {
  CiGateResponse,
  RegressionSuiteResponse,
  VerifyEquivalenceResponse,
} from "@/generated/api-types";
import { api } from "@/lib/api";
import { VerificationResultsPanel } from "@/components/results/VerificationResultsPanel";

export default function PermalinkRunPage() {
  const params = useParams<{ runId: string }>();
  const runId = params?.runId || "";
  const [data, setData] = useState<VerifyEquivalenceResponse | null>(null);
  const [regSuite, setRegSuite] = useState<RegressionSuiteResponse | null>(
    null,
  );
  const [ciGate, setCiGate] = useState<CiGateResponse | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);

  const loadRun = useCallback(() => {
    if (!runId) return;
    setErr(null);
    setData(null);
    api
      .getRunById(runId)
      .then((res) => {
        setData(res);
        return api.getRegressionSuite(res.campaign_id);
      })
      .then(setRegSuite)
      .catch((e) =>
        setErr(
          e instanceof Error
            ? e.message
            : "Không tìm thấy biên bản kiểm duyệt này.",
        ),
      );
  }, [runId]);

  useEffect(() => {
    loadRun();
  }, [loadRun]);

  const handleCopyUrl = () => {
    if (typeof window !== "undefined" && typeof navigator !== "undefined") {
      navigator.clipboard.writeText(window.location.href);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    }
  };

  return (
    <div className="mx-auto max-w-[1040px] space-y-5 px-3 py-5 sm:px-6 sm:py-6">
      {/* Top Action Strip */}
      <div className="no-print flex flex-wrap items-center justify-between gap-2">
        <Link
          href="/"
          className="inline-flex h-8 items-center gap-1.5 rounded-lg border border-[#E6E8EC] bg-white px-3 text-xs font-medium text-[#0F172A] transition hover:bg-[#F8F9FB]"
        >
          <ArrowLeft className="h-3.5 w-3.5" /> Quay về Kiểm duyệt (Studio)
        </Link>

        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={handleCopyUrl}
            className="inline-flex h-8 items-center gap-1.5 rounded-lg border border-[#E6E8EC] bg-white px-3 text-xs font-medium text-[#0F172A] hover:bg-[#F8F9FB]"
          >
            {copied ? (
              <>
                <Check className="h-3.5 w-3.5 text-[#047857]" /> Đã chép liên kết
              </>
            ) : (
              <>
                <Copy className="h-3.5 w-3.5 text-[#475569]" /> Sao chép liên kết
              </>
            )}
          </button>
          <button
            type="button"
            onClick={() => {
              if (typeof window !== "undefined") window.print();
            }}
            className="inline-flex h-8 items-center gap-1.5 rounded-lg bg-[#111827] px-3 text-xs font-semibold text-white hover:bg-[#1F2937]"
          >
            <Printer className="h-3.5 w-3.5" /> In / Xuất PDF
          </button>
        </div>
      </div>

      {err && (
        <div
          role="alert"
          className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-[#FECACA] bg-[#FEF2F2] p-4 text-xs font-medium text-[#B91C1C]"
        >
          <span>{err}</span>
          <button
            type="button"
            onClick={loadRun}
            className="inline-flex h-7 items-center gap-1 rounded-md border border-[#FECACA] bg-white px-2.5 text-xs font-semibold text-[#B91C1C] hover:bg-[#FEF2F2]"
          >
            <RefreshCw className="h-3 w-3" /> Thử lại
          </button>
        </div>
      )}

      {!data && !err && (
        <div className="surface-card space-y-3 p-6">
          <div className="h-5 w-56 animate-pulse rounded bg-slate-100" />
          <div className="h-24 w-full animate-pulse rounded-lg bg-[#F8F9FB]" />
        </div>
      )}

      {data && (
        <>
          {data.is_legacy_ungrounded_record && (
            <div
              role="status"
              className="flex flex-wrap items-start justify-between gap-3 rounded-xl border border-[#FDE68A] bg-[#FFFBEB] p-4 text-xs text-[#92400E]"
            >
              <div className="flex items-start gap-2.5">
                <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-[#B45309]" />
                <div>
                  <p className="font-semibold text-[#0F172A]">
                    Bản ghi lưu cũ thiếu căn cứ trích xuất theo trường
                  </p>
                  <p className="mt-1 leading-relaxed">
                    Biên bản này được tạo ở phiên bản trước khi hệ thống ghi dấu nguồn trích xuất cho từng giá trị tiền thưởng (field grounding) hoặc chứa văn bản không có cam kết chi trả rõ ràng. Nếu cần ra quyết định phát hành mới, vui lòng mở Studio và chạy kiểm tra lại.
                  </p>
                </div>
              </div>
              <Link
                href="/"
                className="no-print inline-flex h-8 shrink-0 items-center gap-1.5 rounded-lg bg-[#111827] px-3 text-xs font-semibold text-white hover:bg-[#1F2937]"
              >
                Chạy lại trong Studio
              </Link>
            </div>
          )}
          {/* Clean Financial Audit Certificate Header */}
          <section className="surface-card overflow-hidden">
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[#E6E8EC] bg-[#F8F9FB] px-5 py-4">
              <div className="flex items-center gap-2.5">
                <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-[#111827] text-white">
                  <FileCheck2 className="h-4 w-4 text-[#F472B6]" />
                </span>
                <div>
                  <h1 className="text-sm font-bold text-[#0F172A]">
                    Biên bản kiểm duyệt khuyến mãi
                  </h1>
                  <p className="text-[11px] text-[#475569]">
                    Ảnh chụp cố định phục vụ đối chiếu giữa Vận hành, QA và Pháp chế
                  </p>
                </div>
              </div>
              <span className="rounded-md border border-[#E6E8EC] bg-white px-2.5 py-1 font-mono text-[11px] text-[#475569]">
                ID: {data.run_id.slice(0, 13)}
              </span>
            </div>

            <dl className="grid grid-cols-2 gap-4 border-b border-[#E6E8EC] px-5 py-3.5 text-xs sm:grid-cols-4">
              <div className="min-w-0">
                <dt className="text-[11px] text-[#94A3B8]">Chiến dịch</dt>
                <dd
                  className="mt-0.5 truncate font-mono font-semibold text-[#0F172A]"
                  title={data.campaign_id}
                >
                  {data.campaign_id}
                </dd>
              </div>
              <div className="min-w-0">
                <dt className="text-[11px] text-[#94A3B8]">Thời điểm tạo</dt>
                <dd className="mt-0.5 truncate font-mono tabular-nums text-[#0F172A]">
                  {data.created_at_iso.replace("T", " ").slice(0, 19)}
                </dd>
              </div>
              <div className="min-w-0">
                <dt className="text-[11px] text-[#94A3B8]">Nguồn biên dịch</dt>
                <dd
                  className="mt-0.5 truncate font-medium text-[#0F172A]"
                  title={data.compiler_engine_used || "preset-curated-ir"}
                >
                  {data.compiler_engine_used || "preset-curated-ir"}
                </dd>
              </div>
              <div className="min-w-0">
                <dt className="text-[11px] text-[#94A3B8]">Dấu vân tay SHA-256</dt>
                <dd
                  className="mt-0.5 truncate font-mono text-[11px] text-[#0F172A]"
                  title={`#${data.promise_spec_hash} ↔ #${data.config_spec_hash}`}
                >
                  #{data.promise_spec_hash} ↔ #{data.config_spec_hash}
                </dd>
              </div>
            </dl>

            <div className="grid grid-cols-1 divide-y divide-[#E6E8EC] md:grid-cols-2 md:divide-x md:divide-y-0">
              <div className="p-5">
                <div className="text-[11px] font-semibold uppercase tracking-wide text-[#94A3B8]">
                  Thể lệ đã kiểm chứng
                </div>
                <p className="mt-2 text-[13px] leading-relaxed text-[#0F172A]">
                  {data.promise_spec.source_text ||
                    data.dual_patch.rewritten_promise_text_vi}
                </p>
              </div>
              <div className="p-5">
                <div className="text-[11px] font-semibold uppercase tracking-wide text-[#94A3B8]">
                  Cấu hình tại thời điểm kiểm chứng
                </div>
                <pre className="mt-2 max-h-36 overflow-auto rounded-lg border border-[#1E293B] bg-[#0F172A] p-3 font-mono text-[11px] text-slate-100">
                  {JSON.stringify(
                    {
                      eligibility: data.config_spec.eligibility,
                      reward: data.config_spec.reward,
                      caps_and_lifecycle: data.config_spec.caps_and_lifecycle,
                    },
                    null,
                    2,
                  )}
                </pre>
              </div>
            </div>
          </section>

          <VerificationResultsPanel
            result={data}
            readOnly={true}
            regressionSuite={regSuite}
            onSaveWitnessToRegression={async (w, title) => {
              await api.addRegressionCase(data.campaign_id, {
                title,
                source_direction: w.direction,
                customer: w.customer,
                transactions: w.transactions,
                expected_final_reward_vnd: w.promise_trace.total_final_reward,
              });
              const updated = await api.getRegressionSuite(data.campaign_id);
              setRegSuite(updated);
            }}
            onDeleteRegressionCase={async (tid) => {
              await api.deleteRegressionCase(data.campaign_id, tid);
              const updated = await api.getRegressionSuite(data.campaign_id);
              setRegSuite(updated);
            }}
            onRunCiGate={async (ackUnmodeled, reviewerId) => {
              const g = await api.runCiGate(data.campaign_id, {
                promise_spec: data.promise_spec,
                candidate_config_spec: data.config_spec,
                acknowledged_unmodeled_clauses: ackUnmodeled,
                reviewer_id: reviewerId?.trim() || undefined,
              });
              setCiGate(g);
            }}
            ciGateResult={ciGate}
          />
        </>
      )}
    </div>
  );
}
