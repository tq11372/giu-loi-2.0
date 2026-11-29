"use client";

import React, { useCallback, useEffect, useState } from "react";
import {
  AlertCircle,
  AlertTriangle,
  FilePlus2,
  HelpCircle,
  RefreshCw,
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

type CategoryFilter =
  | "ALL"
  | "PROMO_EXPLOIT"
  | "BROKEN_PROMISE"
  | "BIDIRECTIONAL"
  | "EQUIVALENT";

export default function OpsStudioPage() {
  const [scenarios, setScenarios] = useState<GoldenSeedScenario[]>([]);
  const [filter, setFilter] = useState<CategoryFilter>("ALL");
  const [activeScenarioId, setActiveScenarioId] = useState<string>("");
  const [campaignId, setCampaignId] = useState<string>("camp-s09");

  const [promiseText, setPromiseText] = useState<string>("");
  const [compiledPromiseSpec, setCompiledPromiseSpec] =
    useState<CampaignSpec | null>(null);
  const [inputSourceMode, setInputSourceMode] = useState<
    "PRESET_CURATED_IR" | "LIVE_TEXT_COMPILER"
  >("PRESET_CURATED_IR");
  const [compilerEngine, setCompilerEngine] = useState<string>("");
  const [clauseCoverage, setClauseCoverage] = useState<ClauseCoverageItem[]>([]);
  const [ambiguityQuestions, setAmbiguityQuestions] = useState<
    AmbiguityQuestion[]
  >([]);
  const [selectedResolutions, setSelectedResolutions] = useState<
    Record<string, "A" | "B">
  >({});
  const [bypassAmbiguityWarning, setBypassAmbiguityWarning] =
    useState<boolean>(false);

  const [configSpec, setConfigSpec] = useState<CampaignSpec>(() =>
    createBlankCampaignSpec(),
  );
  const [configHint, setConfigHint] = useState<string>("");
  const [maxHorizon, setMaxHorizon] = useState<number>(4);

  const [verifyResult, setVerifyResult] =
    useState<VerifyEquivalenceResponse | null>(null);
  const [hasUnsavedEdits, setHasUnsavedEdits] = useState<boolean>(false);
  const [regressionSuite, setRegressionSuite] =
    useState<RegressionSuiteResponse | null>(null);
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
      setHasUnsavedEdits(false);
      setBypassAmbiguityWarning(false);
      setActiveScenarioId(sc.scenario_id);
      const cid = sc.scenario_id.toLowerCase();
      setCampaignId(cid);
      setPromiseText(sc.promise_text_vi);
      setConfigSpec(sc.config_spec);
      setConfigHint(sc.config_summary_vi);
      setSelectedResolutions({});
      setInputSourceMode("PRESET_CURATED_IR");

      setIsAnalyzing(true);
      setIsVerifying(true);
      try {
        const parsed = await api.parseAndCheckAmbiguity({
          promise_text_vi: sc.promise_text_vi,
          config_spec: sc.config_spec,
          campaign_id: cid,
        });
        setCompiledPromiseSpec(sc.promise_spec);
        setCompilerEngine("preset-curated-ir");
        setClauseCoverage(parsed.clause_coverage);
        setAmbiguityQuestions([]);

        const ver = await api.verifyEquivalence({
          promise_spec: sc.promise_spec,
          config_spec: sc.config_spec,
          campaign_id: cid,
          max_horizon: maxHorizon,
          input_source_mode: "PRESET_CURATED_IR",
        });
        setVerifyResult(ver);
        await loadRegression(cid);
      } catch (err) {
        setErrorMsg(
          err instanceof Error
            ? err.message
            : "Không thể kết nối máy chủ kiểm chứng.",
        );
      } finally {
        setIsAnalyzing(false);
        setIsVerifying(false);
      }
    },
    [loadRegression, maxHorizon],
  );

  useEffect(() => {
    api
      .listScenarios()
      .then((list) => {
        setScenarios(list);
        const sig = list.find((s) => s.scenario_id.startsWith("S09_")) || list[0];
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
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const handleAnalyzeText = async (forceLive = true) => {
    setErrorMsg(null);
    setCiGateResult(null);
    setVerifyResult(null);
    setHasUnsavedEdits(false);
    setBypassAmbiguityWarning(false);
    if (forceLive) {
      setInputSourceMode("LIVE_TEXT_COMPILER");
    }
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
      setErrorMsg(
        err instanceof Error ? err.message : "Lỗi phân tích văn bản thể lệ.",
      );
    } finally {
      setIsAnalyzing(false);
    }
  };

  const handleSelectResolution = async (
    ambiguityId: string,
    choice: "A" | "B",
  ) => {
    const nextRes = { ...selectedResolutions, [ambiguityId]: choice };
    setSelectedResolutions(nextRes);
    setCiGateResult(null);
    setVerifyResult(null);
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
      setErrorMsg(
        err instanceof Error ? err.message : "Lỗi cập nhật lựa chọn làm rõ.",
      );
    }
  };

  const unresolvedCount = ambiguityQuestions.filter(
    (q) => !selectedResolutions[q.ambiguity_id],
  ).length;

  const handleRunVerification = async (
    overridePromise?: CampaignSpec,
    overrideConfig?: CampaignSpec,
    overrideText?: string,
    overrideMode?: "PRESET_CURATED_IR" | "LIVE_TEXT_COMPILER",
  ) => {
    setErrorMsg(null);
    setCiGateResult(null);
    setHasUnsavedEdits(false);
    setIsVerifying(true);
    try {
      const activeText = overrideText ?? promiseText;
      const activeCfg = overrideConfig ?? configSpec;
      const activeMode = overrideMode ?? inputSourceMode;

      let pSpec = overridePromise ?? compiledPromiseSpec;
      if (
        activeMode === "LIVE_TEXT_COMPILER" &&
        (!pSpec || pSpec.source_text !== activeText)
      ) {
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
        setSelectedResolutions({});

        if (parsed.ambiguity_questions.length > 0 && !bypassAmbiguityWarning) {
          setIsVerifying(false);
          return;
        }
      }

      const ver = await api.verifyEquivalence({
        promise_spec: pSpec ?? undefined,
        promise_text_vi:
          activeMode === "LIVE_TEXT_COMPILER" ? activeText : undefined,
        config_spec: activeCfg,
        campaign_id: campaignId,
        max_horizon: maxHorizon,
        input_source_mode: activeMode,
      });
      setVerifyResult(ver);
      setCompilerEngine(ver.compiler_engine_used ?? compilerEngine);
      await loadRegression(campaignId);
    } catch (err) {
      setErrorMsg(
        err instanceof Error
          ? err.message
          : "Lỗi chạy kiểm chứng tương đương Z3.",
      );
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
    setInputSourceMode("LIVE_TEXT_COMPILER");
    setBypassAmbiguityWarning(false);
    const cfg = createBlankCampaignSpec(cid);
    setConfigSpec(cfg);
    setConfigHint(
      "Phép thử câu chữ mơ hồ: Hệ thống dừng lại hỏi làm rõ câu mơ hồ kèm ví dụ lệch tiền từ Z3 trước khi cho phép phán quyết!",
    );
    setVerifyResult(null);
    setCiGateResult(null);
    setHasUnsavedEdits(false);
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
      setErrorMsg(
        err instanceof Error ? err.message : "Lỗi chạy phép thử mơ hồ.",
      );
    } finally {
      setIsAnalyzing(false);
    }
  };

  const handleResetBlank = () => {
    setActiveScenarioId("CUSTOM_BLANK");
    const cid = "camp-custom";
    setCampaignId(cid);
    setPromiseText(
      "Người vừa đăng ký tài khoản, mua đơn online đầu tiên từ 200.000đ bằng Ví MoMo được giảm 10% tối đa 30.000đ.",
    );
    setInputSourceMode("LIVE_TEXT_COMPILER");
    setCompiledPromiseSpec(null);
    setCompilerEngine("");
    setClauseCoverage([]);
    setAmbiguityQuestions([]);
    setSelectedResolutions({});
    setBypassAmbiguityWarning(false);
    setConfigSpec(createBlankCampaignSpec(cid));
    setConfigHint(
      "Chế độ nhập câu mới đi trọn đường ống (Live Text → Compiler → Z3 → Oracle).",
    );
    setVerifyResult(null);
    setCiGateResult(null);
    setHasUnsavedEdits(false);
  };

  const filteredScenarios = scenarios.filter((s) =>
    filter === "ALL" ? true : s.category_tag === filter,
  );

  return (
    <div className="mx-auto max-w-[1440px] space-y-5 px-4 py-6 sm:px-6">
      {/* Compact Header & Scenario Selector */}
      <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 pb-3">
          <div>
            <h1 className="text-base font-extrabold text-slate-900">
              BÀN LÀM VIỆC KIỂM CHỨNG CHIẾN DỊCH TRƯỚC PHÁT HÀNH (FINTECH OPS STUDIO)
            </h1>
            <p className="text-xs text-slate-500">
              Đối chiếu văn bản Thể lệ tiếng Việt và Cấu hình hệ thống bằng Z3 SMT + Python Oracle
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={() => void handleLoadAmbiguityDemo()}
              className="inline-flex items-center gap-1.5 rounded-lg border-2 border-amber-400 bg-amber-50 px-3 py-1.5 text-xs font-bold text-amber-950 transition hover:bg-amber-100"
            >
              <HelpCircle className="h-3.5 w-3.5 text-amber-600" /> Phép thử Câu Mơ Hồ
            </button>
            <button
              type="button"
              onClick={handleResetBlank}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-900 bg-slate-900 px-3 py-1.5 text-xs font-semibold text-white hover:bg-slate-800"
            >
              <FilePlus2 className="h-3.5 w-3.5 text-emerald-400" /> Nhập câu mới (Live Pipeline)
            </button>
          </div>
        </div>

        {/*Provenance Strip */}
        <div className="mt-3 flex flex-wrap items-center justify-between gap-2 rounded-xl bg-slate-50 px-3 py-2 text-xs">
          <div className="flex flex-wrap items-center gap-2">
            <span className="font-bold text-slate-700">Nguồn đầu vào Z3 hiện tại:</span>
            {inputSourceMode === "PRESET_CURATED_IR" ? (
              <span className="rounded-full bg-indigo-100 px-2.5 py-0.5 font-semibold text-indigo-900">
                Preset mẫu (IR chuẩn hóa sẵn để tái lập nhanh)
              </span>
            ) : (
              <span className="rounded-full bg-emerald-100 px-2.5 py-0.5 font-semibold text-emerald-900">
                Biên dịch trực tiếp từ văn bản ({compilerEngine || "sẵn sàng"})
              </span>
            )}
          </div>
          {inputSourceMode === "PRESET_CURATED_IR" && (
            <button
              type="button"
              onClick={() => {
                setInputSourceMode("LIVE_TEXT_COMPILER");
                setCompiledPromiseSpec(null);
                void handleAnalyzeText(true);
              }}
              className="inline-flex items-center gap-1 font-bold text-emerald-700 hover:underline"
            >
              <RefreshCw className="h-3 w-3" /> Chuyển sang biên dịch trực tiếp từ văn bản này
            </button>
          )}
        </div>

        {/* Category Filter Tabs */}
        <div className="mt-2.5 flex flex-wrap items-center gap-1.5 text-xs">
          {(
            [
              ["ALL", "Tất cả mẫu (15)"],
              ["PROMO_EXPLOIT", "💀 Rò rỉ ngân sách (5)"],
              ["BROKEN_PROMISE", "🚨 Thất hứa (5)"],
              ["BIDIRECTIONAL", "⚖️ Lệch 2 chiều (2)"],
              ["EQUIVALENT", "✅ Tương đương (3)"],
            ] as const
          ).map(([key, label]) => (
            <button
              key={key}
              type="button"
              onClick={() => setFilter(key)}
              className={`rounded-full px-2.5 py-1 font-semibold transition ${
                filter === key
                  ? "bg-slate-900 text-white"
                  : "bg-slate-100 text-slate-600 hover:bg-slate-200"
              }`}
            >
              {label}
            </button>
          ))}
        </div>

        <div className="mt-2.5 flex gap-2 overflow-x-auto pb-1">
          {filteredScenarios.map((sc) => {
            const selected = activeScenarioId === sc.scenario_id;
            return (
              <button
                key={sc.scenario_id}
                type="button"
                onClick={() => void loadPresetScenario(sc)}
                className={`shrink-0 rounded-xl border px-3 py-1.5 text-left text-xs transition ${
                  selected
                    ? "border-slate-900 bg-slate-900 text-white shadow-sm"
                    : "border-slate-200 bg-slate-50/70 text-slate-800 hover:border-slate-400 hover:bg-white"
                }`}
              >
                <div className="font-mono text-[10px] opacity-75">
                  {sc.scenario_id}
                </div>
                <div className="mt-0.5 max-w-[240px] truncate font-bold">
                  {sc.title_vi}
                </div>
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

      {/* Unsaved Edits Invalidation Banner (Prevents Stale Verdict / Stale CI Confusion!) */}
      {hasUnsavedEdits && (
        <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border-2 border-amber-400 bg-amber-50 px-4 py-2.5 text-xs font-bold text-amber-950">
          <div className="flex items-center gap-2">
            <AlertTriangle className="h-4 w-4 text-amber-600" />
            <span>
              Văn bản Thể lệ hoặc Cấu hình vừa thay đổi — Kết quả & trạng thái Cổng CI cũ đã được hủy để tránh duyệt nhầm phiên bản cũ!
            </span>
          </div>
          <button
            type="button"
            onClick={() => void handleRunVerification()}
            className="rounded-lg bg-amber-600 px-3 py-1 text-white hover:bg-amber-700"
          >
            Kiểm chứng phiên bản mới ngay
          </button>
        </div>
      )}

      {/* Primary Dual-Column Specification & Configuration Workspace */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <PolicyEditor3Color
          promiseText={promiseText}
          onPromiseTextChange={(txt) => {
            setPromiseText(txt);
            setInputSourceMode("LIVE_TEXT_COMPILER");
            setCompiledPromiseSpec(null);
            setClauseCoverage([]);
            setAmbiguityQuestions([]);
            setSelectedResolutions({});
            setVerifyResult(null);
            setCiGateResult(null);
            setHasUnsavedEdits(true);
          }}
          clauseCoverage={clauseCoverage}
          ambiguityQuestions={ambiguityQuestions}
          selectedResolutions={selectedResolutions}
          onSelectResolution={(id, ch) => void handleSelectResolution(id, ch)}
          onAnalyzeText={() => void handleAnalyzeText(true)}
          isAnalyzing={isAnalyzing}
          compilerEngine={
            inputSourceMode === "PRESET_CURATED_IR"
              ? "preset-curated-ir"
              : compilerEngine
          }
        />

        <SchemaDrivenRuleBuilder
          configSpec={configSpec}
          onConfigSpecChange={(nextCfg) => {
            setConfigSpec(nextCfg);
            setVerifyResult(null);
            setCiGateResult(null);
            setHasUnsavedEdits(true);
          }}
          configSummaryHint={configHint}
        />
      </div>

      {/* Unresolved Ambiguity Guard */}
      {unresolvedCount > 0 && (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border-2 border-amber-400 bg-amber-50 px-4 py-3 text-xs text-amber-950">
          <div className="font-bold">
            ⚠ Phát hiện {unresolvedCount} câu hỏi mơ hồ ngữ nghĩa ở cột trái chưa được chốt (có bằng chứng lệch tiền từ Z3). Vui lòng chọn Phương án A hoặc B trước khi chạy phán quyết!
          </div>
          <label className="flex items-center gap-1.5 font-semibold">
            <input
              type="checkbox"
              checked={bypassAmbiguityWarning}
              onChange={(e) => setBypassAmbiguityWarning(e.target.checked)}
            />
            Chạy thử với giả định mặc định
          </label>
        </div>
      )}

      {/* Primary Verification Trigger Bar with Explicit Horizon K Control */}
      <div className="flex flex-wrap items-center justify-between gap-4 rounded-2xl bg-slate-900 px-6 py-4 text-white shadow-md">
        <div className="flex items-center gap-3">
          <Sparkles className="h-5 w-5 text-emerald-400" />
          <div className="text-xs">
            <div className="text-sm font-bold">
              Tìm Chuỗi Giao Dịch Gây Lệch Tiền (Z3 Bounded Equivalence Solver)
            </div>
            <div className="text-slate-300">
              Kiểm tra trên 12 chiều PromoIR với độ dài lịch sử tối đa K giao dịch + đối chứng Python Oracle
            </div>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-3">
          <div className="flex items-center gap-1.5 rounded-xl bg-slate-800 px-3 py-1.5 text-xs">
            <span className="text-slate-300">Phạm vi K:</span>
            <select
              value={maxHorizon}
              onChange={(e) => {
                setMaxHorizon(Number(e.target.value));
                setVerifyResult(null);
                setCiGateResult(null);
              }}
              className="rounded bg-slate-900 px-2 py-0.5 font-mono font-bold text-emerald-400"
            >
              {[1, 2, 3, 4, 5, 6].map((kVal) => (
                <option key={kVal} value={kVal}>
                  K ≤ {kVal} đơn
                </option>
              ))}
            </select>
          </div>

          <button
            type="button"
            onClick={() => void handleRunVerification()}
            disabled={
              isVerifying ||
              promiseText.trim().length < 5 ||
              (unresolvedCount > 0 && !bypassAmbiguityWarning)
            }
            className="inline-flex items-center gap-2 rounded-xl bg-emerald-500 px-5 py-2.5 text-sm font-extrabold text-slate-950 shadow-sm transition hover:bg-emerald-400 disabled:opacity-50"
          >
            <Zap className="h-4 w-4 fill-current" />
            {isVerifying
              ? "Đang giải hệ ràng buộc Z3..."
              : "Tìm Giao dịch Gây Lệch Tiền Ngay"}
          </button>
        </div>
      </div>

      {/* Verification Output, Receipt Counterexample, Auto-Patch & Regression */}
      {verifyResult && (
        <VerificationResultsPanel
          result={verifyResult}
          onApplyConfigPatch={(patchedCfg) => {
            setConfigSpec(patchedCfg);
            setConfigHint("Đã áp dụng bản vá Cấu hình tự động từ Giữ Lời 2.0.");
            void handleRunVerification(
              verifyResult.promise_spec,
              patchedCfg,
              promiseText,
              inputSourceMode,
            );
          }}
          onApplyPromisePatch={(rewrittenText) => {
            setPromiseText(rewrittenText);
            setInputSourceMode("LIVE_TEXT_COMPILER");
            setCompiledPromiseSpec(null);
            void handleRunVerification(
              undefined,
              configSpec,
              rewrittenText,
              "LIVE_TEXT_COMPILER",
            );
          }}
          regressionSuite={regressionSuite}
          onSaveWitnessToRegression={async (
            w: CounterexampleWitness,
            title: string,
          ) => {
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
              setErrorMsg(
                err instanceof Error ? err.message : "Lỗi lưu bài test hồi quy.",
              );
            }
          }}
          onDeleteRegressionCase={async (testId: string) => {
            await api.deleteRegressionCase(campaignId, testId);
            await loadRegression(campaignId);
          }}
          onRunCiGate={async (ackUnmodeled: boolean) => {
            try {
              // ALWAYS bind CI Gate to LIVE current `promiseText` & `configSpec`!
              const gate = await api.runCiGate(campaignId, {
                promise_spec:
                  inputSourceMode === "PRESET_CURATED_IR"
                    ? (compiledPromiseSpec ?? undefined)
                    : (compiledPromiseSpec?.source_text === promiseText
                        ? compiledPromiseSpec
                        : undefined),
                promise_text_vi:
                  inputSourceMode === "LIVE_TEXT_COMPILER"
                    ? promiseText
                    : undefined,
                candidate_config_spec: configSpec,
                max_horizon: maxHorizon,
                acknowledged_unmodeled_clauses: ackUnmodeled,
              });
              setCiGateResult(gate);
            } catch (err) {
              setErrorMsg(
                err instanceof Error ? err.message : "Lỗi chạy Cổng CI/CD.",
              );
            }
          }}
          ciGateResult={ciGateResult}
        />
      )}

      {/* Secondary Expandable Tools (Placed below primary workflow to keep Ops focus sharp) */}
      <EnterprisePowerTools
        currentConfigSpec={configSpec}
        currentPromiseText={promiseText}
        onImportLegacyIntoStudio={(newPromiseText, mappedCfg, note) => {
          setActiveScenarioId("IMPORTED_LEGACY");
          setCampaignId(mappedCfg.campaign_id || "camp-imported");
          setPromiseText(newPromiseText);
          setInputSourceMode("LIVE_TEXT_COMPILER");
          setConfigSpec(mappedCfg);
          setConfigHint(note);
          setCompiledPromiseSpec(null);
          void handleRunVerification(
            undefined,
            mappedCfg,
            newPromiseText,
            "LIVE_TEXT_COMPILER",
          );
        }}
      />
    </div>
  );
}
