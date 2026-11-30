"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { ArrowLeft } from "lucide-react";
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
  const [regSuite, setRegSuite] = useState<RegressionSuiteResponse | null>(null);
  const [ciGate, setCiGate] = useState<CiGateResponse | null>(null);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    if (!runId) return;
    api
      .getRunById(runId)
      .then((res) => {
        setData(res);
        return api.getRegressionSuite(res.campaign_id);
      })
      .then(setRegSuite)
      .catch((e) => setErr(e instanceof Error ? e.message : "Không tìm thấy phiên."));
  }, [runId]);

  return (
    <div className="mx-auto max-w-[1280px] space-y-5 px-4 py-6 sm:px-6">
      <div className="flex items-center justify-between">
        <Link
          href="/"
          className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-semibold text-slate-800 hover:bg-slate-50"
        >
          <ArrowLeft className="h-3.5 w-3.5" /> Quay về Fintech Ops Studio
        </Link>
        <span className="font-mono text-xs text-slate-500">
          Permalink Snapshot ID: {runId}
        </span>
      </div>

      {err && (
        <div className="rounded-xl border border-rose-300 bg-rose-50 p-4 text-xs font-semibold text-rose-900">
          {err}
        </div>
      )}

      {data && (
        <>
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
            <div className="rounded-2xl border border-slate-200 bg-white p-4 text-xs">
              <div className="font-bold uppercase text-slate-500">
                Thể lệ đã kiểm chứng ({data.campaign_id})
              </div>
              <p className="mt-2 text-sm leading-relaxed text-slate-900">
                {data.promise_spec.source_text || data.dual_patch.rewritten_promise_text_vi}
              </p>
            </div>
            <div className="rounded-2xl border border-slate-200 bg-white p-4 text-xs">
              <div className="font-bold uppercase text-slate-500">
                Cấu hình JSON tại thời điểm kiểm chứng
              </div>
              <pre className="mt-2 max-h-36 overflow-auto rounded-lg bg-slate-950 p-3 font-mono text-[11px] text-emerald-300">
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
