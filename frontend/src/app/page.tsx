"use client";

import React, { useCallback, useEffect, useRef, useState } from "react";
import {
  AlertCircle,
  AlertTriangle,
  FilePlus2,
  RefreshCw,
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

import { CampaignProof } from "@/components/studio/CampaignProof";
import { CompilerComparison, type CompileMeasurement } from "@/components/studio/CompilerComparison";

const SAMPLE_TEXT = "don tu 145k giam 12%, max 22k, moi kh 1 lan thoi nha";
const PRODUCT_PROMISE = "Giữ Lời tìm ra giao dịch mà QA chưa nghĩ đến, để người duyệt quyết định trước khi khách bị trả sai tiền.";

export default function OpsStudioPage() {
  const [scenarios, setScenarios] = useState<GoldenSeedScenario[]>([]);
  const [measurement, setMeasurement] = useState<CompileMeasurement | null>(null);
  const [loadingPresets, setLoadingPresets] = useState(true);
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
  const [allowInterleavedRefunds, setAllowInterleavedRefunds] =
    useState<boolean>(false);

  const [verifyResult, setVerifyResult] =
    useState<VerifyEquivalenceResponse | null>(null);
  const [hasUnsavedEdits, setHasUnsavedEdits] = useState<boolean>(false);
  const [regressionSuite, setRegressionSuite] =
    useState<RegressionSuiteResponse | null>(null);
  const [ciGateResult, setCiGateResult] = useState<CiGateResponse | null>(null);

  const [isAnalyzing, setIsAnalyzing] = useState(false);
  const [isResolving, setIsResolving] = useState(false);
  const [isVerifying, setIsVerifying] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  // Monotonic request counter prevents out-of-order slow async responses overwriting newer edits
  const requestSeqRef = useRef<number>(0);
  const liveEditor = useRef<HTMLDivElement | null>(null);
  const scrollToText = () => {
    requestAnimationFrame(() => {
      liveEditor.current?.scrollIntoView({ block: "start" });
      liveEditor.current?.querySelector("textarea")?.focus({ preventScroll: true });
    });
  };

  const invalidate = () => {
    ++requestSeqRef.current;
    setIsAnalyzing(false);
    setIsResolving(false);
    setIsVerifying(false);
    setVerifyResult(null);
    setCiGateResult(null);
  };

  const readLiveText = async (text: string, config: CampaignSpec, id: string, seq: number) => {
    const started = performance.now();
    const body = { promise_text_vi: text, config_spec: config, campaign_id: id, include_comparison: true };
    const parsed = await api.parseAndCheckAmbiguity(body);
    if (seq !== requestSeqRef.current) return null;
    setMeasurement({
      spec: parsed.compiled_promise_spec,
      elapsedMs: performance.now() - started,
      providerMs: parsed.provider_latency_ms,
      engine: parsed.compiler_engine,
      grammar: parsed.comparison,
    });
    setCompiledPromiseSpec(parsed.compiled_promise_spec);
    setCompilerEngine(parsed.compiler_engine);
    setClauseCoverage(parsed.clause_coverage);
    setAmbiguityQuestions(parsed.ambiguity_questions);
    setSelectedResolutions({});
    return parsed;
  };

  const loadRegression = useCallback(async (cid: string, seq = requestSeqRef.current) => {
    try {
      const suite = await api.getRegressionSuite(cid);
      if (seq === requestSeqRef.current) setRegressionSuite(suite);
    } catch {
      if (seq === requestSeqRef.current) setRegressionSuite(null);
    }
  }, []);

  const loadPresetScenario = useCallback(
    async (sc: GoldenSeedScenario) => {
      const seq = ++requestSeqRef.current;
      setErrorMsg(null);
      setCiGateResult(null);
      setHasUnsavedEdits(false);
      setVerifyResult(null);
      setRegressionSuite(null);
      setMeasurement(null);
      setBypassAmbiguityWarning(false);
      setIsResolving(false);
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
        // Use deterministic grammar (`prefer_llm: false`) for curated presets so browsing presets
        // NEVER wastes live Gemini/OpenAI quota!
        const [parsed, ver] = await Promise.all([
          api.parseAndCheckAmbiguity({
            promise_text_vi: sc.promise_text_vi,
            config_spec: sc.config_spec,
            campaign_id: cid,
            prefer_llm: false,
          }),
          api.verifyEquivalence({
            promise_spec: sc.promise_spec,
            config_spec: sc.config_spec,
            campaign_id: cid,
            max_horizon: maxHorizon,
            allow_interleaved_refunds: allowInterleavedRefunds,
            prefer_llm: false,
            input_source_mode: "PRESET_CURATED_IR",
          }),
        ]);
        if (seq !== requestSeqRef.current) return;
        setCompiledPromiseSpec(sc.promise_spec);
        setCompilerEngine("preset-curated-ir");
        setClauseCoverage(parsed.clause_coverage);
        setAmbiguityQuestions([]);
        setVerifyResult(ver);
        await loadRegression(cid, seq);
      } catch (err) {
        if (seq !== requestSeqRef.current) return;
        setErrorMsg(
          err instanceof Error
            ? err.message
            : "Không thể kết nối máy chủ kiểm chứng.",
        );
      } finally {
        if (seq === requestSeqRef.current) {
          setIsAnalyzing(false);
          setIsVerifying(false);
        }
      }
    },
    [allowInterleavedRefunds, loadRegression, maxHorizon],
  );

  useEffect(() => {
    const seq = requestSeqRef.current;
    api
      .listScenarios()
      .then((list) => {
        setScenarios(list);
        const sig = list.find((s) => s.scenario_id.startsWith("S09_")) || list[0];
        if (sig && seq === requestSeqRef.current) {
          void loadPresetScenario(sig);
        }
      })
      .catch((err) => {
        setErrorMsg(
          err instanceof Error
            ? err.message
            : "Chưa kết nối được dịch vụ kiểm chứng.",
        );
      }).finally(() => setLoadingPresets(false));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const handleAnalyzeText = async (text = promiseText) => {
    const seq = ++requestSeqRef.current;
    setErrorMsg(null);
    setCiGateResult(null);
    setVerifyResult(null);
    setMeasurement(null);
    setCompiledPromiseSpec(null);
    setCompilerEngine("");
    setHasUnsavedEdits(false);
    setBypassAmbiguityWarning(false);
    setInputSourceMode("LIVE_TEXT_COMPILER");
    setIsResolving(false);
    setIsVerifying(false);
    setIsAnalyzing(true);
    try {
      await readLiveText(text, configSpec, campaignId, seq);
    } catch (err) {
      if (seq !== requestSeqRef.current) return;
      setErrorMsg(
        err instanceof Error ? err.message : "Lỗi phân tích văn bản thể lệ.",
      );
    } finally {
      if (seq === requestSeqRef.current) {
        setIsAnalyzing(false);
      }
    }
  };

  const handleSelectResolution = async (
    ambiguityId: string,
    choice: "A" | "B",
  ) => {
    if (!compiledPromiseSpec || isResolving) return;
    const seq = ++requestSeqRef.current;
    const nextRes = { ...selectedResolutions, [ambiguityId]: choice };
    setCiGateResult(null);
    setVerifyResult(null);
    setIsResolving(true);

    try {
      const res = await api.resolveAmbiguity({
        base_promise_spec: compiledPromiseSpec,
        ambiguity_questions: ambiguityQuestions,
        resolutions: nextRes,
      });
      if (seq !== requestSeqRef.current) return;
      setSelectedResolutions(nextRes);
      setCompiledPromiseSpec(res.resolved_promise_spec);
      if (res.resolved_promise_spec.clause_coverage) {
        setClauseCoverage(res.resolved_promise_spec.clause_coverage);
      }
    } catch (err) {
      if (seq !== requestSeqRef.current) return;
      setErrorMsg(
        err instanceof Error ? err.message : "Lỗi cập nhật lựa chọn làm rõ.",
      );
    } finally {
      if (seq === requestSeqRef.current) setIsResolving(false);
    }
  };

  const unresolvedCount = ambiguityQuestions.filter(
    (q) => !selectedResolutions[q.ambiguity_id],
  ).length;
  const showSignaturePreview = !verifyResult && !errorMsg && !hasUnsavedEdits &&
    inputSourceMode === "PRESET_CURATED_IR" &&
    (loadingPresets || (isAnalyzing && isVerifying && activeScenarioId.startsWith("S09_")));

  const handleRunVerification = async (
    overridePromise?: CampaignSpec,
    overrideConfig?: CampaignSpec,
    overrideText?: string,
    overrideMode?: "PRESET_CURATED_IR" | "LIVE_TEXT_COMPILER",
  ) => {
    if (isResolving) return;
    const seq = ++requestSeqRef.current;
    setErrorMsg(null);
    setCiGateResult(null);
    setVerifyResult(null);
    setHasUnsavedEdits(false);
    setIsVerifying(true);
    try {
      const activeText = (overrideText ?? promiseText).normalize("NFC");
      const activeCfg = overrideConfig ?? configSpec;
      const activeMode = overrideMode ?? inputSourceMode;

      let pSpec = overridePromise ?? compiledPromiseSpec;
      const specTextNfc = pSpec?.source_text?.normalize("NFC");
      if (
        activeMode === "LIVE_TEXT_COMPILER" &&
        (!pSpec || specTextNfc !== activeText)
      ) {
        const parsed = await readLiveText(activeText, activeCfg, campaignId, seq);
        if (!parsed) return;
        pSpec = parsed.compiled_promise_spec;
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
        allow_interleaved_refunds: allowInterleavedRefunds,
        input_source_mode: activeMode,
      });
      if (seq !== requestSeqRef.current) return;
      setVerifyResult(ver);
      await loadRegression(campaignId, seq);
    } catch (err) {
      if (seq !== requestSeqRef.current) return;
      setErrorMsg(
        err instanceof Error
          ? err.message
          : "Không thể đối chiếu số tiền của chiến dịch.",
      );
    } finally {
      if (seq === requestSeqRef.current) {
        setIsVerifying(false);
      }
    }
  };

  const openText = (sample: string, run: boolean) => {
    invalidate();
    setActiveScenarioId("");
    setCampaignId("camp-custom");
    setPromiseText(sample);
    setInputSourceMode("LIVE_TEXT_COMPILER");
    setCompiledPromiseSpec(null);
    setCompilerEngine("");
    setMeasurement(null);
    setClauseCoverage([]);
    setAmbiguityQuestions([]);
    setSelectedResolutions({});
    setBypassAmbiguityWarning(false);
    setHasUnsavedEdits(false);
    setErrorMsg(null);
    setRegressionSuite(null);
    const cfg = createBlankCampaignSpec("camp-custom");
    setConfigSpec(cfg);
    setConfigHint("Cấu hình khởi đầu. Hãy thay bằng điều kiện mà hệ thống của bạn đang dùng.");
    scrollToText();
    if (run) {
      const seq = requestSeqRef.current;
      setIsAnalyzing(true);
      void readLiveText(sample, cfg, "camp-custom", seq)
        .then(parsed => {
          if (parsed) requestAnimationFrame(() => document.getElementById("doi-chieu-cach-doc")?.scrollIntoView({ block: "start" }));
        })
        .catch((err: unknown) => {
          if (seq === requestSeqRef.current) setErrorMsg(err instanceof Error ? err.message : "Không thể đọc thể lệ.");
        })
        .finally(() => { if (seq === requestSeqRef.current) setIsAnalyzing(false); });
    }
  };

  return (
    <div className="mx-auto max-w-[1280px] space-y-4 px-3 py-3 sm:px-6 sm:py-5">
      <CampaignProof
        result={verifyResult}
        preview={showSignaturePreview}
        loading={(loadingPresets && inputSourceMode === "PRESET_CURATED_IR") || isAnalyzing || isVerifying}
        message={unresolvedCount ? "Hãy chốt các điều kiện còn mơ hồ trước khi đối chiếu." : PRODUCT_PROMISE}
        productPromise={PRODUCT_PROMISE}
        onTryText={() => openText(SAMPLE_TEXT, true)}
      />
      <section aria-label="Chọn thể lệ" className="flex flex-wrap items-center gap-2">
        <label className="flex min-w-0 flex-1 flex-col text-xs font-semibold sm:max-w-lg">
          Chọn kịch bản mẫu ({scenarios.length || 15})
          <select className="mt-1 w-full min-w-0 truncate rounded-lg border border-slate-300 bg-white p-2.5 text-sm" value={activeScenarioId}
            onChange={e => {
              const scenario = scenarios.find(sc => sc.scenario_id === e.target.value);
              if (scenario) void loadPresetScenario(scenario);
            }}>
            <option value="">{loadingPresets ? "Đang tải kịch bản…" : "Chọn một tình huống"}</option>
            {scenarios.map(sc => <option key={sc.scenario_id} value={sc.scenario_id}>{sc.scenario_id.split("_")[0]} · {sc.title_vi}</option>)}
          </select>
        </label>
        <button type="button" onClick={() => openText("", false)} className="mt-4 inline-flex items-center gap-1 rounded-lg border border-slate-300 bg-white px-3 py-2.5 text-xs font-bold"><FilePlus2 className="h-4 w-4" /> Nhập câu mới</button>
      </section>
      {inputSourceMode === "PRESET_CURATED_IR" && activeScenarioId && <div className="flex flex-wrap items-center gap-2 text-xs">
        <span>Kịch bản mẫu sử dụng điều kiện được chuẩn bị sẵn.</span>
        <button type="button" onClick={() => { void handleAnalyzeText(); scrollToText(); }} className="inline-flex items-center gap-1 font-bold text-emerald-800 underline">
          <RefreshCw className="h-3.5 w-3.5" /> Đọc trực tiếp thể lệ này
        </button>
      </div>}
      {errorMsg && <div role="alert" className="flex gap-2 rounded-xl border border-rose-300 bg-rose-50 p-3 text-sm text-rose-900"><AlertCircle className="h-4 w-4 shrink-0" />{errorMsg}</div>}
      {measurement && <div id="doi-chieu-cach-doc" className="scroll-mt-4"><CompilerComparison measurement={measurement} /></div>}
      {/* Unsaved Edits Invalidation Banner (Prevents Stale Verdict / Stale CI Confusion!) */}
      {hasUnsavedEdits && (
        <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border-2 border-amber-400 bg-amber-50 px-4 py-2.5 text-xs font-bold text-amber-950">
          <div className="flex items-center gap-2">
            <AlertTriangle className="h-4 w-4 text-amber-600" />
            <span>
              Đầu vào vừa thay đổi. Hãy đối chiếu phiên bản mới trước khi phát hành.
            </span>
          </div>
          <button
            type="button"
            onClick={() => void handleRunVerification()}
            disabled={isResolving}
            className="rounded-lg bg-amber-600 px-3 py-1 text-white hover:bg-amber-700"
          >
            Kiểm chứng phiên bản mới ngay
          </button>
        </div>
      )}

      {/* Primary Dual-Column Specification & Configuration Workspace */}
      <div ref={liveEditor} className="grid scroll-mt-20 grid-cols-1 gap-4 lg:grid-cols-2">
        <PolicyEditor3Color
          promiseText={promiseText}
          onPromiseTextChange={(txt) => {
            invalidate();
            setMeasurement(null);
            setCompilerEngine("");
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
          isResolving={isResolving}
          onAnalyzeText={() => void handleAnalyzeText()}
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
            invalidate();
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
            Còn {unresolvedCount} điều kiện có thể làm thay đổi số tiền. Chọn cách hiểu phù hợp trước khi đối chiếu.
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
        <h2 className="text-sm font-bold">Đối chiếu số tiền khách sẽ nhận</h2>
        <div className="flex flex-wrap items-center gap-3">
          <details className="min-w-0 rounded-lg bg-slate-800 px-3 py-2 text-xs">
            <summary className="cursor-pointer">Chi tiết kỹ thuật cho Kỹ sư</summary>
            <p className="my-2">PromoIR · Z3 SMT · Python Oracle · Phạm vi lịch sử giao dịch</p>
          <div className="flex items-center gap-1.5 rounded-xl bg-slate-800 px-3 py-1.5 text-xs">
            <span className="text-slate-300">Phạm vi K:</span>
            <select
              value={maxHorizon}
              onChange={(e) => {
                invalidate();
                setMaxHorizon(Number(e.target.value));
                setHasUnsavedEdits(true);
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

          <label
            className="flex cursor-pointer items-center gap-1.5 rounded-xl bg-slate-800 px-3 py-1.5 text-xs text-slate-200 hover:bg-slate-700"
            title="Bật để Z3 mô phỏng cả trường hợp hoàn tiền xảy ra xen kẽ sau khi đơn tiếp theo đã thanh toán"
          >
            <input
              type="checkbox"
              checked={allowInterleavedRefunds}
              onChange={(e) => {
                invalidate();
                setAllowInterleavedRefunds(e.target.checked);
                setHasUnsavedEdits(true);
              }}
            />
            <span>Hoàn tiền xen kẽ</span>
          </label>
          </details>

          <button
            type="button"
            onClick={() => void handleRunVerification()}
            disabled={
              isVerifying ||
              isAnalyzing ||
              isResolving ||
              promiseText.trim().length < 5 ||
              (unresolvedCount > 0 && !bypassAmbiguityWarning)
            }
            className="inline-flex items-center gap-2 rounded-xl bg-emerald-500 px-5 py-2.5 text-sm font-extrabold text-slate-950 shadow-sm transition hover:bg-emerald-400 disabled:opacity-50"
          >
            <Zap className="h-4 w-4 fill-current" />
            {isVerifying
              ? "Đang kiểm tra…"
              : "Tìm giao dịch lệch tiền"}
          </button>
        </div>
      </div>

      {/* Verification Output, Receipt Counterexample, Auto-Patch & Regression */}
      {showSignaturePreview && (
        <div id="hoa-don" className="scroll-mt-16 rounded-xl border border-slate-200 bg-white p-4 text-sm text-slate-700" role="status">
          Đang lấy hóa đơn và bản vá từ máy chủ…
        </div>
      )}
      {verifyResult && (
        <div id="hoa-don" className="scroll-mt-16"><VerificationResultsPanel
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
            setMeasurement(null);
            setCompilerEngine("");
            setClauseCoverage([]);
            setAmbiguityQuestions([]);
            setSelectedResolutions({});
            setBypassAmbiguityWarning(false);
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
              const seq = requestSeqRef.current;
              await api.addRegressionCase(campaignId, {
                title,
                source_direction: w.direction,
                customer: w.customer,
                transactions: w.transactions,
                expected_final_reward_vnd: w.promise_trace.total_final_reward,
              });
              await loadRegression(campaignId, seq);
            } catch (err) {
              setErrorMsg(
                err instanceof Error ? err.message : "Lỗi lưu bài test hồi quy.",
              );
            }
          }}
          onDeleteRegressionCase={async (testId: string) => {
            const seq = requestSeqRef.current;
            await api.deleteRegressionCase(campaignId, testId);
            await loadRegression(campaignId, seq);
          }}
          onRunCiGate={async (ackUnmodeled: boolean, reviewerId?: string) => {
            const seq = requestSeqRef.current;
            try {
              const nfcText = promiseText.normalize("NFC");
              const specMatchesLiveText =
                compiledPromiseSpec?.source_text?.normalize("NFC") === nfcText;
              // ALWAYS bind CI Gate to LIVE current `promiseText` & `configSpec`!
              const gate = await api.runCiGate(campaignId, {
                promise_spec:
                  inputSourceMode === "PRESET_CURATED_IR"
                    ? (compiledPromiseSpec ?? undefined)
                    : specMatchesLiveText
                      ? (compiledPromiseSpec ?? undefined)
                      : undefined,
                promise_text_vi:
                  inputSourceMode === "LIVE_TEXT_COMPILER"
                    ? nfcText
                    : undefined,
                candidate_config_spec: configSpec,
                max_horizon: maxHorizon,
                allow_interleaved_refunds: allowInterleavedRefunds,
                acknowledged_unmodeled_clauses: ackUnmodeled,
                reviewer_id: reviewerId?.trim() || undefined,
              });
              if (seq === requestSeqRef.current) setCiGateResult(gate);
            } catch (err) {
              setErrorMsg(
                err instanceof Error ? err.message : "Lỗi chạy Cổng CI/CD.",
              );
            }
          }}
          ciGateResult={ciGateResult}
        /></div>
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
