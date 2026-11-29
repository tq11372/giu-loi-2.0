"use client";

import React, { useCallback, useEffect, useState } from "react";
import {
  AlertCircle,
  FilePlus2,
  HelpCircle,
  Sparkles,
  Zap,
} from "lucide-react";
import type {
  AmbiguityQuestion,
  CampaignSpec,
  CiGateResponse,
  ClauseCoverageItem,
  CounterexampleWitness,
  GoldenSeedScenario,
  RegressionSuiteResponse,
  VerifyEquivalenceResponse,
} from "@/generated/api-types";
import { api, createBlankCampaignSpec } from "@/lib/api";
import { PolicyEditor3Color } from "@/components/studio/PolicyEditor3Color";
import { SchemaDrivenRuleBuilder } from "@/components/studio/SchemaDrivenRuleBuilder";
import { EnterprisePowerTools } from "@/components/studio/EnterprisePowerTools";
import { VerificationResultsPanel } from "@/components/results/VerificationResultsPanel";

type CategoryFilter = "ALL" | "PROMO_EXPLOIT" | "BROKEN_PROMISE" | "BIDIRECTIONAL" | "EQUIVALENT";

export default function OpsStudioPage() {
  const [scenarios, setScenarios] = useState<GoldenSeedScenario[]>([]);
  const [filter, setFilter] = useState<CategoryFilter>("ALL");
  const [activeScenarioId, setActiveScenarioId] = useState<string>("");
  const [campaignId, setCampaignId] = useState<string>("camp-s09");

  const [promiseText, setPromiseText] = useState<string>("");
  const [compiledPromiseSpec, setCompiledPromiseSpec] = useState<CampaignSpec | null>(null);
  const [compilerEngine, setCompilerEngine] = useState<string>("");
  const [clauseCoverage, setClauseCoverage] = useState<ClauseCoverageItem[]>([]);
  const [ambiguityQuestions, setAmbiguityQuestions] = useState<AmbiguityQuestion[]>([]);
  const [selectedResolutions, setSelectedResolutions] = useState<Record<string, "A" | "B">>({});

  const [configSpec, setConfigSpec] = useState<CampaignSpec>(() => createBlankCampaignSpec());
  const [configHint, setConfigHint] = useState<string>("");

  const [verifyResult, setVerifyResult] = useState<VerifyEquivalenceResponse | null>(null);
  const [regressionSuite, setRegressionSuite] = useState<RegressionSuiteResponse | null>(null);
  const [ciGateResult, setCiGateResult] = useState<CiGateResponse | null>(null);

  const [isAnalyzing, setIsAnalyzing] = useState(false);
  const [isVerifying, setIsVerifying] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const loadRegression = useCallback(async (cid: string) => {
    try {
      const suite = await api.getRegressionSuite(cid);
      setRegressionSuite(suite);
    } catch {
      setRegressionSuite(null);
    }
  }, []);

  const loadPresetScenario = useCallback(
    async (sc: GoldenSeedScenario) => {
      setErrorMsg(null);
      setCiGateResult(null);
      setActiveScenarioId(sc.scenario_id);
      const cid = sc.scenario_id.toLowerCase();
      setCampaignId(cid);
      setPromiseText(sc.promise_text_vi);
      setConfigSpec(sc.config_spec);
      setConfigHint(sc.config_summary_vi);
      setSelectedResolutions({});

      setIsAnalyzing(true);
      setIsVerifying(true);
      try {
        const parsed = await api.parseAndCheckAmbiguity({
          promise_text_vi: sc.promise_text_vi,
          config_spec: sc.config_spec,
          campaign_id: cid,
        });
        setCompiledPromiseSpec(sc.promise_spec);
        setCompilerEngine(parsed.compiler_engine);
        setClauseCoverage(parsed.clause_coverage);
        setAmbiguityQuestions(parsed.ambiguity_questions);

        const ver = await api.verifyEquivalence({
          promise_spec: sc.promise_spec,
          config_spec: sc.config_spec,
          campaign_id: cid,
          max_horizon: 4,
        });
        setVerifyResult(ver);
        await loadRegression(cid);
      } catch (err) {
        setErrorMsg(err instanceof Error ? err.message : "Không thể kết nối máy chủ kiểm chứng.");
      } finally {
        setIsAnalyzing(false);
        setIsVerifying(false);
      }
    },
    [loadRegression],
  );

  useEffect(() => {
    api
      .listScenarios()
      .then((list) => {
        setScenarios(list);
        const sig =
          list.find((s) => s.scenario_id.startsWith("S09_")) || list[0];
        if (sig) {
          void loadPresetScenario(sig);
        }
      })
      .catch((err) => {
        setErrorMsg(
          err instanceof Error
            ? err.message
            : "Chưa kết nối được FastAPI Backend tại cổng 8000.",
        );
      });
  }, [loadPresetScenario]);

  const handleAnalyzeText = async () => {
    setErrorMsg(null);
    setIsAnalyzing(true);
    try {
      const parsed = await api.parseAndCheckAmbiguity({
        promise_text_vi: promiseText,
        config_spec: configSpec,
        campaign_id: campaignId,
      });
      setCompiledPromiseSpec(parsed.compiled_promise_spec);
      setCompilerEngine(parsed.compiler_engine);
      setClauseCoverage(parsed.clause_coverage);
      setAmbiguityQuestions(parsed.ambiguity_questions);
      setSelectedResolutions({});
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Lỗi phân tích văn bản thể lệ.");
    } finally {
      setIsAnalyzing(false);
    }
  };

  const handleSelectResolution = async (ambiguityId: string, choice: "A" | "B") => {
    const nextRes = { ...selectedResolutions, [ambiguityId]: choice };
    setSelectedResolutions(nextRes);
    if (!compiledPromiseSpec) return;

    try {
      const res = await api.resolveAmbiguity({
        base_promise_spec: compiledPromiseSpec,
        ambiguity_questions: ambiguityQuestions,
        resolutions: nextRes,
      });
      setCompiledPromiseSpec(res.resolved_promise_spec);
      if (res.resolved_promise_spec.clause_coverage) {
        setClauseCoverage(res.resolved_promise_spec.clause_coverage);
      }
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Lỗi cập nhật lựa chọn làm rõ.");
    }
  };

  const handleRunVerification = async (
    overridePromise?: CampaignSpec,
    overrideConfig?: CampaignSpec,
    overrideText?: string,
  ) => {
    setErrorMsg(null);
    setCiGateResult(null);
    setIsVerifying(true);
    try {
      const activeText = overrideText ?? promiseText;
      const activeCfg = overrideConfig ?? configSpec;

      let pSpec = overridePromise ?? compiledPromiseSpec;
      if (!pSpec || pSpec.source_text !== activeText) {
        const parsed = await api.parseAndCheckAmbiguity({
          promise_text_vi: activeText,
          config_spec: activeCfg,
          campaign_id: campaignId,
        });
        pSpec = parsed.compiled_promise_spec;
        setCompiledPromiseSpec(pSpec);
        setCompilerEngine(parsed.compiler_engine);
        setClauseCoverage(parsed.clause_coverage);
        setAmbiguityQuestions(parsed.ambiguity_questions);
      }

      const ver = await api.verifyEquivalence({
        promise_spec: pSpec,
        config_spec: activeCfg,
        campaign_id: campaignId,
        max_horizon: 4,
      });
      setVerifyResult(ver);
      await loadRegression(campaignId);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Lỗi chạy kiểm chứng tương đương Z3.");
    } finally {
      setIsVerifying(false);
    }
  };

  const handleLoadAmbiguityDemo = async () => {
    setActiveScenarioId("AMBIGUOUS_LIVE_TEST");
    const cid = "camp-ambiguous-live";
    setCampaignId(cid);
    const raw = "Hoàn 20.000đ cho đơn đầu tiên từ 200.000đ.";
    setPromiseText(raw);
    const cfg = createBlankCampaignSpec(cid);
    setConfigSpec(cfg);
    setConfigHint(
      "Phép thử câu chữ mơ hồ: Hệ thống phải tự hỏi lại 'Nếu đơn đầu 150k, đơn hai 200k có được hoàn không?' trước khi phán quyết!",
    );
    setVerifyResult(null);
    setIsAnalyzing(true);
    try {
      const parsed = await api.parseAndCheckAmbiguity({
        promise_text_vi: raw,
        config_spec: cfg,
        campaign_id: cid,
      });
      setCompiledPromiseSpec(parsed.compiled_promise_spec);
      setCompilerEngine(parsed.compiler_engine);
      setClauseCoverage(parsed.clause_coverage);
      setAmbiguityQuestions(parsed.ambiguity_questions);
      setSelectedResolutions({});
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Lỗi chạy phép thử mơ hồ.");
    } finally {
      setIsAnalyzing(false);
    }
  };

  const handleResetBlank = () => {
    setActiveScenarioId("CUSTOM_BLANK");
    const cid = "camp-custom";
    setCampaignId(cid);
    setPromiseText(
      "Hoàn 10% tối đa 30.000đ cho đơn mua sắm từ 200.000đ thanh toán bằng Ví Trả Sau.",
    );
    setCompiledPromiseSpec(null);
    setClauseCoverage([]);
    setAmbiguityQuestions([]);
    setSelectedResolutions({});
    setConfigSpec(createBlankCampaignSpec(cid));
    setConfigHint("Chế độ tự soạn thảo mới — chỉnh sửa bất kỳ tham số nào rồi bấm Kiểm chứng!");
    setVerifyResult(null);
    setCiGateResult(null);
  };

  const filteredScenarios = scenarios.filter((s) =>
    filter === "ALL" ? true : s.category_tag === filter,
  );

  return (
    <div className="mx-auto max-w-[1440px] space-y-6 px-4 py-6 sm:px-6">
      {/* Top Hero Strip & 1-Click Scenario Presets */}
      <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 pb-3">
          <div>
            <h1 className="text-base font-extrabold text-slate-900">
              BÀN LÀM VIỆC KIỂM CHỨNG CHIẾN DỊCH TRƯỚC PHÁT HÀNH (FINTECH OPS STUDIO)
            </h1>
            <p className="text-xs text-slate-500">
              Chọn 1 trong 15 ca lỗi thực chiến bên dưới hoặc tự gõ điều khoản mới để thử thách bộ
              giải Toán học Z3
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={handleLoadAmbiguityDemo}
              className="inline-flex items-center gap-1.5 rounded-lg border-2 border-amber-400 bg-amber-50 px-3 py-1.5 text-xs font-bold text-amber-950 transition hover:bg-amber-100"
            >
              <HelpCircle className="h-3.5 w-3.5 text-amber-600" /> Phép thử Câu Mơ Hồ Chữ Ký
            </button>
            <button
              type="button"
              onClick={handleResetBlank}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-semibold text-slate-800 hover:bg-slate-50"
            >
              <FilePlus2 className="h-3.5 w-3.5" /> Tự viết kịch bản mới
            </button>
          </div>
        </div>

        {/* Category Filter Tabs */}
        <div className="mt-3 flex flex-wrap items-center gap-1.5 text-xs">
          {(
            [
              ["ALL", "Tất cả (15)"],
              ["PROMO_EXPLOIT", "💀 Lỗ hổng Rút ruột (5)"],
              ["BROKEN_PROMISE", "🚨 Thất hứa với khách (5)"],
              ["BIDIRECTIONAL", "⚖️ Lệch 2 chiều (2)"],
              ["EQUIVALENT", "✅ Chuẩn khớp (3)"],
            ] as const
          ).map(([key, label]) => (
            <button
              key={key}
              type="button"
              onClick={() => setFilter(key)}
              className={`rounded-full px-3 py-1 font-semibold transition ${
                filter === key
                  ? "bg-slate-900 text-white"
                  : "bg-slate-100 text-slate-600 hover:bg-slate-200"
              }`}
            >
              {label}
            </button>
          ))}
        </div>

        {/* Scenario Pills */}
        <div className="mt-3 flex gap-2 overflow-x-auto pb-1">
          {filteredScenarios.map((sc) => {
            const selected = activeScenarioId === sc.scenario_id;
            return (
              <button
                key={sc.scenario_id}
                type="button"
                onClick={() => void loadPresetScenario(sc)}
                className={`shrink-0 rounded-xl border px-3 py-2 text-left text-xs transition ${
                  selected
                    ? "border-slate-900 bg-slate-900 text-white shadow-sm"
                    : "border-slate-200 bg-slate-50/70 text-slate-800 hover:border-slate-400 hover:bg-white"
                }`}
              >
                <div className="font-mono text-[10px] opacity-75">{sc.scenario_id}</div>
                <div className="mt-0.5 max-w-[260px] truncate font-bold">{sc.title_vi}</div>
              </button>
            );
          })}
        </div>
      </div>

      {errorMsg && (
        <div className="flex items-center gap-2 rounded-xl border border-rose-300 bg-rose-50 px-4 py-3 text-xs font-semibold text-rose-900">
          <AlertCircle className="h-4 w-4 shrink-0 text-rose-600" />
          <span>{errorMsg}</span>
        </div>
      )}

      {/* Enterprise Real-World Power Tools (Legacy JSON Adapter, 3-Way Banner Vision, Multi-Campaign Stacking) */}
      <EnterprisePowerTools
        currentConfigSpec={configSpec}
        currentPromiseText={promiseText}
        onImportLegacyIntoStudio={(newPromiseText, mappedCfg, note) => {
          setActiveScenarioId("IMPORTED_LEGACY");
          setCampaignId(mappedCfg.campaign_id || "camp-imported");
          setPromiseText(newPromiseText);
          setConfigSpec(mappedCfg);
          setConfigHint(note);
          setCompiledPromiseSpec(null);
          void handleRunVerification(undefined, mappedCfg, newPromiseText);
        }}
      />

      {/* Dual-Column Specification & Configuration Workspace */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <PolicyEditor3Color
          promiseText={promiseText}
          onPromiseTextChange={(txt) => {
            setPromiseText(txt);
            setCompiledPromiseSpec(null);
          }}
          clauseCoverage={clauseCoverage}
          ambiguityQuestions={ambiguityQuestions}
          selectedResolutions={selectedResolutions}
          onSelectResolution={(id, ch) => void handleSelectResolution(id, ch)}
          onAnalyzeText={() => void handleAnalyzeText()}
          isAnalyzing={isAnalyzing}
          compilerEngine={compilerEngine}
        />

        <SchemaDrivenRuleBuilder
          configSpec={configSpec}
          onConfigSpecChange={setConfigSpec}
          configSummaryHint={configHint}
        />
      </div>

      {/* Primary Verification Trigger Bar */}
      <div className="flex flex-wrap items-center justify-between gap-4 rounded-2xl bg-slate-900 px-6 py-4 text-white shadow-md">
        <div className="flex items-center gap-3">
          <Sparkles className="h-5 w-5 text-emerald-400" />
          <div className="text-xs">
            <div className="font-bold text-sm">
              Tìm Khách Hàng Sẽ Nhận Kết Quả Khác Nhau (Equivalence Solver)
            </div>
            <div className="text-slate-300">
              Duyệt toàn bộ không gian trạng thái 12 chiều bằng Z3 SMT + đối chứng độc lập trên
              Python Oracle
            </div>
          </div>
        </div>

        <button
          type="button"
          onClick={() => void handleRunVerification()}
          disabled={isVerifying || promiseText.trim().length < 5}
          className="inline-flex items-center gap-2 rounded-xl bg-emerald-500 px-5 py-2.5 text-sm font-extrabold text-slate-950 shadow-sm transition hover:bg-emerald-400 disabled:opacity-50"
        >
          <Zap className="h-4 w-4 fill-current" />
          {isVerifying
            ? "Đang giải hệ ràng buộc Z3..."
            : "Tìm Giao dịch Gây Lệch Tiền Ngay"}
        </button>
      </div>

      {/* Verification Output, Receipt Counterexample, Auto-Patch & Regression */}
      {verifyResult && (
        <VerificationResultsPanel
          result={verifyResult}
          onApplyConfigPatch={(patchedCfg) => {
            setConfigSpec(patchedCfg);
            setConfigHint("Đã áp dụng bản vá Cấu hình tự động từ Giữ Lời 2.0.");
            void handleRunVerification(verifyResult.promise_spec, patchedCfg);
          }}
          onApplyPromisePatch={(rewrittenText, patchedPromise) => {
            setPromiseText(rewrittenText);
            setCompiledPromiseSpec(patchedPromise);
            void handleRunVerification(patchedPromise, configSpec, rewrittenText);
          }}
          regressionSuite={regressionSuite}
          onSaveWitnessToRegression={async (w: CounterexampleWitness, title: string) => {
            try {
              await api.addRegressionCase(campaignId, {
                title,
                source_direction: w.direction,
                customer: w.customer,
                transactions: w.transactions,
                expected_final_reward_vnd: w.promise_trace.total_final_reward,
              });
              await loadRegression(campaignId);
            } catch (err) {
              setErrorMsg(err instanceof Error ? err.message : "Lỗi lưu bài test hồi quy.");
            }
          }}
          onDeleteRegressionCase={async (testId: string) => {
            await api.deleteRegressionCase(campaignId, testId);
            await loadRegression(campaignId);
          }}
          onRunCiGate={async () => {
            if (!verifyResult) return;
            const gate = await api.runCiGate(campaignId, {
              promise_spec: verifyResult.promise_spec,
              candidate_config_spec: configSpec,
              max_horizon: 4,
            });
            setCiGateResult(gate);
          }}
          ciGateResult={ciGateResult}
        />
      )}
    </div>
  );
}
