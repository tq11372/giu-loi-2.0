"use client";

import React, { useCallback, useEffect, useRef, useState } from "react";
import {
  AlertCircle,
  AlertTriangle,
  ChevronDown,
  FilePlus2,
  RefreshCw,
  SlidersHorizontal,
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
import { api, createBlankCampaignSpec, formatVnd } from "@/lib/api";
import {
  PolicyEditor3Color,
  type QuickAiSample,
} from "@/components/studio/PolicyEditor3Color";
import { SchemaDrivenRuleBuilder } from "@/components/studio/SchemaDrivenRuleBuilder";
import { EnterprisePowerTools } from "@/components/studio/EnterprisePowerTools";
import { VerificationResultsPanel } from "@/components/results/VerificationResultsPanel";
import { CampaignProof } from "@/components/studio/CampaignProof";
import {
  CompilerComparison,
  type CompileMeasurement,
} from "@/components/studio/CompilerComparison";

const SAMPLE_AI_TEXT = "don tu 145k giam 12%, max 22k, moi kh 1 lan thoi nha";

export default function OpsStudioPage() {
  const [scenarios, setScenarios] = useState<GoldenSeedScenario[]>([]);
  const [measurement, setMeasurement] = useState<CompileMeasurement | null>(
    null,
  );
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
  const [compilerDegradedReason, setCompilerDegradedReason] = useState<
    string | null
  >(null);
  const [hasGroundedPayout, setHasGroundedPayout] = useState<boolean>(true);
  const [clauseCoverage, setClauseCoverage] = useState<ClauseCoverageItem[]>(
    [],
  );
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

  // Mobile-first quick view switcher ("RESULTS" active by default on mobile so verdict shows in <3s!)
  const [mobilePane, setMobilePane] = useState<"INPUTS" | "RESULTS">("RESULTS");
  const [settingsOpen, setSettingsOpen] = useState(false);

  const requestSeqRef = useRef<number>(0);
  const ciReqSeqRef = useRef<number>(0);
  const activeAbortRef = useRef<AbortController | null>(null);
  const lastRetryActionRef = useRef<(() => void) | null>(null);
  const settingsRef = useRef<HTMLDivElement | null>(null);

  const isAbortError = (err: unknown): boolean =>
    err instanceof DOMException
      ? err.name === "AbortError"
      : err instanceof Error && err.name === "AbortError";

  const nextAbortSignal = useCallback((): AbortSignal => {
    activeAbortRef.current?.abort();
    const ctrl = new AbortController();
    activeAbortRef.current = ctrl;
    return ctrl.signal;
  }, []);

  const invalidate = useCallback(() => {
    ++requestSeqRef.current;
    ++ciReqSeqRef.current;
    activeAbortRef.current?.abort();
    activeAbortRef.current = null;
    setIsAnalyzing(false);
    setIsResolving(false);
    setIsVerifying(false);
    setVerifyResult(null);
    setCiGateResult(null);
  }, []);

  const readLiveText = async (
    text: string,
    config: CampaignSpec,
    id: string,
    seq: number,
    signal?: AbortSignal,
  ) => {
    const started = performance.now();
    const body = {
      promise_text_vi: text,
      config_spec: config,
      campaign_id: id,
      include_comparison: true,
    };
    const parsed = await api.parseAndCheckAmbiguity(body, signal);
    if (seq !== requestSeqRef.current) return null;
    const degReason =
      parsed.compiler_degraded_reason ??
      parsed.compiled_promise_spec.compilation_degraded_reason ??
      null;
    const grounded = parsed.has_grounded_payout ?? true;
    setMeasurement({
      spec: parsed.compiled_promise_spec,
      elapsedMs: performance.now() - started,
      providerMs: parsed.provider_latency_ms,
      engine: parsed.compiler_engine,
      grammar: parsed.comparison,
      degradedReason: degReason,
      hasGroundedPayout: grounded,
    });
    setCompiledPromiseSpec(parsed.compiled_promise_spec);
    setCompilerEngine(parsed.compiler_engine);
    setCompilerDegradedReason(degReason);
    setHasGroundedPayout(grounded);
    setClauseCoverage(parsed.clause_coverage);
    setAmbiguityQuestions(parsed.ambiguity_questions);
    setSelectedResolutions({});
    return parsed;
  };

  const loadRegression = useCallback(
    async (cid: string, seq = requestSeqRef.current, signal?: AbortSignal) => {
      try {
        const suite = await api.getRegressionSuite(cid, signal);
        if (seq === requestSeqRef.current) setRegressionSuite(suite);
      } catch (err) {
        if (isAbortError(err)) return;
        if (seq === requestSeqRef.current) setRegressionSuite(null);
      }
    },
    [],
  );

  const loadPresetScenario = useCallback(
    async (sc: GoldenSeedScenario) => {
      const seq = ++requestSeqRef.current;
      ++ciReqSeqRef.current;
      const signal = nextAbortSignal();
      lastRetryActionRef.current = () => void loadPresetScenario(sc);
      setErrorMsg(null);
      setCiGateResult(null);
      setHasUnsavedEdits(false);
      setVerifyResult(null);
      setRegressionSuite(null);
      setMeasurement(null);
      setCompilerDegradedReason(null);
      setHasGroundedPayout(true);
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
      setMobilePane("RESULTS");

      setIsAnalyzing(true);
      setIsVerifying(true);
      try {
        const [parsed, ver] = await Promise.all([
          api.parseAndCheckAmbiguity(
            {
              promise_text_vi: sc.promise_text_vi,
              config_spec: sc.config_spec,
              campaign_id: cid,
              prefer_llm: false,
            },
            signal,
          ),
          api.verifyEquivalence(
            {
              promise_spec: sc.promise_spec,
              config_spec: sc.config_spec,
              campaign_id: cid,
              max_horizon: maxHorizon,
              allow_interleaved_refunds: allowInterleavedRefunds,
              prefer_llm: false,
              input_source_mode: "PRESET_CURATED_IR",
            },
            signal,
          ),
        ]);
        if (seq !== requestSeqRef.current) return;
        setCompiledPromiseSpec(sc.promise_spec);
        setCompilerEngine("preset-curated-ir");
        setCompilerDegradedReason(null);
        setHasGroundedPayout(ver.has_grounded_payout ?? true);
        setClauseCoverage(
          parsed.clause_coverage.map((cl) =>
            cl.tier === "AMBIGUOUS"
              ? { ...cl, tier: "FORMALIZED", warning_note: null }
              : cl,
          ),
        );
        setAmbiguityQuestions([]);
        setVerifyResult(ver);
        await loadRegression(cid, seq, signal);
      } catch (err) {
        if (isAbortError(err) || seq !== requestSeqRef.current) return;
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
    [allowInterleavedRefunds, loadRegression, maxHorizon, nextAbortSignal],
  );

  const loadInitialScenarios = useCallback(() => {
    const seq = requestSeqRef.current;
    setLoadingPresets(true);
    setErrorMsg(null);
    lastRetryActionRef.current = () => loadInitialScenarios();
    api
      .listScenarios()
      .then((list) => {
        setScenarios(list);
        const sig =
          list.find((s) => s.scenario_id.startsWith("S09_")) || list[0];
        if (sig && seq === requestSeqRef.current) {
          void loadPresetScenario(sig);
        }
      })
      .catch((err) => {
        if (isAbortError(err)) return;
        setErrorMsg(
          err instanceof Error
            ? err.message
            : "Chưa kết nối được dịch vụ kiểm chứng.",
        );
      })
      .finally(() => setLoadingPresets(false));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    loadInitialScenarios();
    return () => {
      activeAbortRef.current?.abort();
    };
  }, [loadInitialScenarios]);

  const handleAnalyzeText = async (text = promiseText) => {
    const seq = ++requestSeqRef.current;
    ++ciReqSeqRef.current;
    const signal = nextAbortSignal();
    lastRetryActionRef.current = () => void handleAnalyzeText(text);
    setErrorMsg(null);
    setCiGateResult(null);
    setVerifyResult(null);
    setMeasurement(null);
    setCompiledPromiseSpec(null);
    setCompilerEngine("");
    setCompilerDegradedReason(null);
    setHasGroundedPayout(true);
    setHasUnsavedEdits(false);
    setBypassAmbiguityWarning(false);
    setInputSourceMode("LIVE_TEXT_COMPILER");
    setIsResolving(false);
    setIsVerifying(false);
    setIsAnalyzing(true);
    try {
      await readLiveText(text, configSpec, campaignId, seq, signal);
    } catch (err) {
      if (isAbortError(err) || seq !== requestSeqRef.current) return;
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
    ++ciReqSeqRef.current;
    const signal = nextAbortSignal();
    const nextRes = { ...selectedResolutions, [ambiguityId]: choice };
    lastRetryActionRef.current = () =>
      void handleSelectResolution(ambiguityId, choice);
    setCiGateResult(null);
    setVerifyResult(null);
    setIsResolving(true);

    try {
      const res = await api.resolveAmbiguity(
        {
          base_promise_spec: compiledPromiseSpec,
          ambiguity_questions: ambiguityQuestions,
          resolutions: nextRes,
        },
        signal,
      );
      if (seq !== requestSeqRef.current) return;
      setSelectedResolutions(nextRes);
      setCompiledPromiseSpec(res.resolved_promise_spec);
      if (res.resolved_promise_spec.clause_coverage) {
        setClauseCoverage(res.resolved_promise_spec.clause_coverage);
      }
    } catch (err) {
      if (isAbortError(err) || seq !== requestSeqRef.current) return;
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

  const canRunVerification =
    !isVerifying &&
    !isAnalyzing &&
    !isResolving &&
    promiseText.trim().length >= 5 &&
    (unresolvedCount === 0 || bypassAmbiguityWarning);

  const handleRunVerification = useCallback(
    async (
      overridePromise?: CampaignSpec,
      overrideConfig?: CampaignSpec,
      overrideText?: string,
      overrideMode?: "PRESET_CURATED_IR" | "LIVE_TEXT_COMPILER",
    ) => {
      if (isResolving) return;
      const seq = ++requestSeqRef.current;
      ++ciReqSeqRef.current;
      const signal = nextAbortSignal();
      lastRetryActionRef.current = () =>
        void handleRunVerification(
          overridePromise,
          overrideConfig,
          overrideText,
          overrideMode,
        );
      setErrorMsg(null);
      setCiGateResult(null);
      setVerifyResult(null);
      setHasUnsavedEdits(false);
      setIsVerifying(true);
      setMobilePane("RESULTS");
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
          const parsed = await readLiveText(
            activeText,
            activeCfg,
            campaignId,
            seq,
            signal,
          );
          if (!parsed) return;
          pSpec = parsed.compiled_promise_spec;
          if (parsed.ambiguity_questions.length > 0 && !bypassAmbiguityWarning) {
            setIsVerifying(false);
            return;
          }
        }

        const ver = await api.verifyEquivalence(
          {
            promise_spec: pSpec ?? undefined,
            promise_text_vi:
              activeMode === "LIVE_TEXT_COMPILER" ? activeText : undefined,
            config_spec: activeCfg,
            campaign_id: campaignId,
            max_horizon: maxHorizon,
            allow_interleaved_refunds: allowInterleavedRefunds,
            input_source_mode: activeMode,
          },
          signal,
        );
        if (seq !== requestSeqRef.current) return;
        setVerifyResult(ver);
        setCompilerDegradedReason(
          ver.compiler_degraded_reason ??
            ver.promise_spec.compilation_degraded_reason ??
            null,
        );
        setHasGroundedPayout(ver.has_grounded_payout ?? true);
        await loadRegression(campaignId, seq, signal);
      } catch (err) {
        if (isAbortError(err) || seq !== requestSeqRef.current) return;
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
    },
    [
      allowInterleavedRefunds,
      bypassAmbiguityWarning,
      campaignId,
      compiledPromiseSpec,
      configSpec,
      inputSourceMode,
      isResolving,
      loadRegression,
      maxHorizon,
      nextAbortSignal,
      promiseText,
    ],
  );

  // Power-user keyboard shortcuts: Cmd/Ctrl + Enter to verify, Esc to close popover
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key === "Enter") {
        if (canRunVerification) {
          e.preventDefault();
          void handleRunVerification();
        }
      } else if (e.key === "Escape") {
        setSettingsOpen(false);
      }
    };
    const onMouseDown = (e: MouseEvent) => {
      if (
        settingsRef.current &&
        !settingsRef.current.contains(e.target as Node)
      ) {
        setSettingsOpen(false);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    window.addEventListener("mousedown", onMouseDown);
    return () => {
      window.removeEventListener("keydown", onKeyDown);
      window.removeEventListener("mousedown", onMouseDown);
    };
  }, [canRunVerification, handleRunVerification]);

  const openCustomText = (sample: string, runImmediately: boolean) => {
    invalidate();
    setActiveScenarioId("");
    setCampaignId("camp-custom");
    setPromiseText(sample);
    setInputSourceMode("LIVE_TEXT_COMPILER");
    setCompiledPromiseSpec(null);
    setCompilerEngine("");
    setCompilerDegradedReason(null);
    setHasGroundedPayout(true);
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
    setConfigHint(
      "Cấu hình mặc định — chỉnh lại cho đúng với cấu hình hệ thống của bạn rồi bấm Kiểm tra ngay.",
    );
    if (!runImmediately) {
      setMobilePane("INPUTS");
      return;
    }
    const seq = requestSeqRef.current;
    const signal = nextAbortSignal();
    lastRetryActionRef.current = () => openCustomText(sample, true);
    setIsAnalyzing(true);
    setMobilePane("RESULTS");
    void readLiveText(sample, cfg, "camp-custom", seq, signal)
      .catch((err: unknown) => {
        if (!isAbortError(err) && seq === requestSeqRef.current)
          setErrorMsg(
            err instanceof Error ? err.message : "Không thể đọc thể lệ.",
          );
      })
      .finally(() => {
        if (seq === requestSeqRef.current) setIsAnalyzing(false);
      });
  };

  const handleQuickSample = (sample: QuickAiSample) => {
    openCustomText(sample.text, true);
  };

  // Compact status summary for Mobile Sticky Tab
  const mobileResultPill = (() => {
    if (isAnalyzing || isVerifying || loadingPresets) return "Đang kiểm tra";
    if (hasUnsavedEdits) return "Đã thay đổi";
    if (unresolvedCount > 0) return `${unresolvedCount} cần chốt`;
    if (!verifyResult) return "Chờ kiểm tra";
    if (
      verifyResult.verification.verdict_status ===
        "INSUFFICIENT_POLICY_COMMITMENT" ||
      verifyResult.has_grounded_payout === false
    ) {
      return "Thiếu cam kết";
    }
    const w =
      verifyResult.verification.broken_promise_witness ??
      verifyResult.verification.promo_exploit_witness;
    if (w) return `Lệch ${formatVnd(Math.abs(w.delta_vnd))}`;
    if (verifyResult.verification.is_equivalent) return "Khớp thể lệ";
    return "Cần rà soát";
  })();

  const loadingStage: "READING" | "SOLVING" | "CHECKING" = isAnalyzing
    ? "READING"
    : isVerifying
      ? "SOLVING"
      : "CHECKING";

  return (
    <div className="mx-auto max-w-[1380px] px-3 pb-10 pt-3 sm:px-6 sm:pt-4">
      {/* 1. UNIFIED CAMPAIGN COMMAND BAR (Linear-grade single-row desktop bar) */}
      <div className="cmd-bar mb-4 flex flex-col gap-2.5 p-2 sm:flex-row sm:items-center sm:justify-between sm:px-3 sm:py-2">
        <div className="flex min-w-0 flex-1 items-center gap-2">
          <div className="relative min-w-0 flex-1 sm:max-w-[460px]">
            <select
              aria-label="Chọn kịch bản mẫu"
              value={activeScenarioId}
              onChange={(e) => {
                const scenario = scenarios.find(
                  (sc) => sc.scenario_id === e.target.value,
                );
                if (scenario) void loadPresetScenario(scenario);
              }}
              className="gl-select h-9 w-full min-w-0 truncate whitespace-nowrap rounded-lg border border-slate-200/90 bg-[#F8FAFC] pl-3 pr-9 text-xs font-medium leading-9 text-[#0F172A] transition hover:border-slate-300 hover:bg-white focus:border-[#0F172A] focus:bg-white focus:outline-none"
            >
              <option value="">
                {loadingPresets
                  ? "Đang tải 15 kịch bản mẫu…"
                  : "Nhập tự do bằng AI trực tiếp"}
              </option>
              {scenarios.map((sc) => (
                <option key={sc.scenario_id} value={sc.scenario_id}>
                  {sc.scenario_id.split("_")[0]} · {sc.title_vi}
                </option>
              ))}
            </select>
            <span className="pointer-events-none absolute inset-y-px right-px flex items-center rounded-r-lg bg-gradient-to-l from-[#F8FAFC] via-[#F8FAFC]/95 to-transparent pl-5 pr-2.5">
              <ChevronDown className="h-3.5 w-3.5 text-[#64748B]" />
            </span>
          </div>

          <span
            className={`hidden shrink-0 items-center gap-1.5 rounded-md border px-2 py-1 text-[11px] font-medium md:inline-flex ${
              inputSourceMode === "PRESET_CURATED_IR"
                ? "border-slate-200/90 bg-[#F8FAFC] text-[#475569]"
                : "border-[#F5CFE4] bg-[#FDF2F8] text-[#A50064]"
            }`}
          >
            <span
              className={`h-1.5 w-1.5 rounded-full ${
                inputSourceMode === "PRESET_CURATED_IR"
                  ? "bg-[#64748B]"
                  : "bg-[#A50064]"
              }`}
            />
            {inputSourceMode === "PRESET_CURATED_IR"
              ? "Mẫu chuẩn"
              : "Nhập tự do AI"}
          </span>

          <span
            aria-hidden="true"
            className="hidden h-4 w-px bg-slate-200 sm:inline-block"
          />

          <button
            type="button"
            onClick={() => openCustomText("", false)}
            className="btn-secondary hidden h-9 shrink-0 sm:inline-flex"
          >
            <FilePlus2 className="h-3.5 w-3.5 text-[#64748B]" />
            <span>Nhập mới</span>
          </button>
        </div>

        {/* Right (Desktop) / Row 2 (Mobile): Nhập mới + Horizon Popover + Primary Verify CTA */}
        <div className="flex shrink-0 items-center gap-2">
          <button
            type="button"
            onClick={() => openCustomText("", false)}
            className="btn-secondary h-10 shrink-0 px-2.5 sm:hidden"
          >
            <FilePlus2 className="h-3.5 w-3.5 text-[#64748B]" />
            <span>Nhập mới</span>
          </button>

          <div ref={settingsRef} className="relative">
            <button
              type="button"
              onClick={() => setSettingsOpen((prev) => !prev)}
              aria-expanded={settingsOpen}
              className="btn-secondary h-10 sm:h-9"
              title="Cấu hình phạm vi kiểm tra K & hoàn tiền xen kẽ"
            >
              <SlidersHorizontal className="h-3.5 w-3.5 text-[#64748B]" />
              <span className="font-mono font-semibold tabular-nums">
                K ≤ {maxHorizon}
              </span>
            </button>

            {settingsOpen && (
              <div className="animate-reveal absolute right-0 z-30 mt-2 w-64 space-y-3 rounded-xl border border-slate-200/90 bg-white p-3.5 text-xs shadow-popover">
                <div>
                  <label className="mb-1.5 block font-medium text-[#334155]">
                    Số giao dịch tối đa kiểm tra (K)
                  </label>
                  <select
                    value={maxHorizon}
                    onChange={(e) => {
                      invalidate();
                      setMaxHorizon(Number(e.target.value));
                      setHasUnsavedEdits(true);
                    }}
                    className="h-9 w-full rounded-lg border border-slate-200/90 bg-[#F8FAFC] px-2.5 font-mono text-xs font-semibold tabular-nums text-[#0F172A] focus:border-[#0F172A] focus:bg-white focus:outline-none"
                  >
                    {[1, 2, 3, 4, 5, 6].map((kVal) => (
                      <option key={kVal} value={kVal}>
                        K ≤ {kVal} đơn liên tiếp
                      </option>
                    ))}
                  </select>
                </div>

                <label className="flex cursor-pointer items-start gap-2 rounded-lg border border-slate-100 bg-[#F8FAFC] p-2.5 text-[#475569] transition hover:border-slate-200">
                  <input
                    type="checkbox"
                    checked={allowInterleavedRefunds}
                    onChange={(e) => {
                      invalidate();
                      setAllowInterleavedRefunds(e.target.checked);
                      setHasUnsavedEdits(true);
                    }}
                    className="mt-0.5 rounded border-slate-300 accent-[#A50064]"
                  />
                  <span>
                    <strong className="block font-semibold text-[#0F172A]">
                      Hoàn tiền xen kẽ
                    </strong>
                    Mô phỏng hoàn tiền xảy ra sau khi đơn tiếp theo đã thanh toán
                  </span>
                </label>
              </div>
            )}
          </div>

          <button
            type="button"
            onClick={() => void handleRunVerification()}
            disabled={!canRunVerification}
            className="btn-primary h-10 flex-1 px-4 sm:h-9 sm:flex-none"
          >
            <Zap className="h-3.5 w-3.5 text-[#F472B6]" />
            <span>{isVerifying ? "Đang kiểm tra…" : "Kiểm tra ngay"}</span>
          </button>
        </div>
      </div>

      {/* MOBILE STICKY PANE SWITCHER (390x844 — 40px+ tap targets, Instant Result Visibility) */}
      <div className="sticky top-14 z-30 -mx-3 mb-3.5 border-y border-slate-200/80 bg-white/95 px-3 py-1.5 backdrop-blur-md lg:hidden">
        <div className="grid grid-cols-2 gap-1 rounded-lg border border-slate-200/70 bg-[#F3F5F8] p-1 text-xs">
          <button
            type="button"
            onClick={() => setMobilePane("RESULTS")}
            className={`flex min-h-[38px] items-center justify-center gap-1.5 whitespace-nowrap rounded-md px-2 py-1.5 font-semibold transition ${
              mobilePane === "RESULTS"
                ? "bg-white text-[#0F172A] shadow-[0_1px_2px_rgba(15,23,42,0.08)]"
                : "text-[#475569]"
            }`}
          >
            <span>Kết quả</span>
            <span
              className={`rounded-md px-1.5 py-0.5 font-mono text-[10px] font-semibold tabular-nums ${
                mobileResultPill.startsWith("Lệch")
                  ? "bg-[#FEF2F2] text-[#B91C1C]"
                  : mobileResultPill === "Khớp thể lệ"
                    ? "bg-[#ECFDF5] text-[#065F46]"
                    : "bg-[#FFFBEB] text-[#92400E]"
              }`}
            >
              {mobileResultPill}
            </span>
          </button>
          <button
            type="button"
            onClick={() => setMobilePane("INPUTS")}
            className={`min-h-[38px] whitespace-nowrap rounded-md px-2 py-1.5 font-semibold transition ${
              mobilePane === "INPUTS"
                ? "bg-white text-[#0F172A] shadow-[0_1px_2px_rgba(15,23,42,0.08)]"
                : "text-[#475569]"
            }`}
          >
            Thể lệ & Cấu hình
          </button>
        </div>
      </div>

      {/* Global Error Alert with Retry */}
      {errorMsg && (
        <div
          role="alert"
          className="mb-3 flex flex-wrap items-center justify-between gap-2 rounded-xl border border-[#FECACA] bg-[#FEF2F2] px-4 py-3 text-xs font-medium text-[#B91C1C]"
        >
          <div className="flex items-center gap-2">
            <AlertCircle className="h-4 w-4 shrink-0" />
            <span>{errorMsg}</span>
          </div>
          {lastRetryActionRef.current && (
            <button
              type="button"
              onClick={() => {
                setErrorMsg(null);
                lastRetryActionRef.current?.();
              }}
              className="inline-flex h-7 shrink-0 items-center gap-1 rounded-md border border-[#FECACA] bg-white px-2.5 text-xs font-semibold text-[#B91C1C] transition hover:bg-[#FEF2F2]"
            >
              <RefreshCw className="h-3 w-3" />
              Thử lại
            </button>
          )}
        </div>
      )}

      {/* 2. SPLIT WORKSPACE (12-column grid: 5 Left Inputs : 7 Right Focal Verdict & Receipt Proof) */}
      <div className="grid grid-cols-1 items-start gap-4 lg:grid-cols-12">
        {/* LEFT COLUMN (5 cols): Policy Editor + Clean Rule Builder */}
        <div
          className={`space-y-4 lg:col-span-5 ${
            mobilePane === "INPUTS" ? "block" : "hidden lg:block"
          }`}
        >
          <PolicyEditor3Color
            promiseText={promiseText}
            onPromiseTextChange={(txt) => {
              invalidate();
              setMeasurement(null);
              setCompilerEngine("");
              setCompilerDegradedReason(null);
              setHasGroundedPayout(true);
              setPromiseText(txt);
              setInputSourceMode("LIVE_TEXT_COMPILER");
              setCompiledPromiseSpec(null);
              setClauseCoverage([]);
              setAmbiguityQuestions([]);
              setSelectedResolutions({});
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
            degradedReason={compilerDegradedReason}
            hasGroundedPayout={hasGroundedPayout}
            onSelectQuickSample={handleQuickSample}
          />

          {unresolvedCount > 0 && (
            <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-[#FDE68A] bg-[#FFFBEB] px-3.5 py-2.5 text-xs text-[#B45309]">
              <span className="font-medium">
                Còn {unresolvedCount} câu hỏi mơ hồ chưa chốt.
              </span>
              <label className="flex cursor-pointer items-center gap-1.5 font-medium text-[#0F172A]">
                <input
                  type="checkbox"
                  checked={bypassAmbiguityWarning}
                  onChange={(e) => setBypassAmbiguityWarning(e.target.checked)}
                />
                Chạy thử với mặc định
              </label>
            </div>
          )}

          <SchemaDrivenRuleBuilder
            configSpec={configSpec}
            onConfigSpecChange={(nextCfg) => {
              invalidate();
              setConfigSpec(nextCfg);
              setHasUnsavedEdits(true);
            }}
            configSummaryHint={configHint}
          />
        </div>

        {/* RIGHT COLUMN (7 cols): HERO VERDICT + VISUAL RECEIPT DIFF + DUAL PATCH + ENGINEER DRAWER */}
        <div
          className={`space-y-4 lg:col-span-7 ${
            mobilePane === "RESULTS" ? "block" : "hidden lg:block"
          }`}
        >
          {/* Compact stale warning strip if user is looking at inputs/results */}
          {hasUnsavedEdits && verifyResult && (
            <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-[#FDE68A] bg-[#FFFBEB] px-4 py-2.5 text-xs text-[#B45309]">
              <span className="flex items-center gap-2 font-medium">
                <AlertTriangle className="h-4 w-4 shrink-0" />
                Thể lệ hoặc cấu hình đã thay đổi — bấm Kiểm tra ngay để cập nhật phán quyết.
              </span>
              <button
                type="button"
                onClick={() => void handleRunVerification()}
                disabled={!canRunVerification}
                className="rounded-lg bg-[#111827] px-3 py-1 font-semibold text-white hover:bg-[#1F2937]"
              >
                Kiểm tra lại
              </button>
            </div>
          )}

          {measurement && !verifyResult && !isAnalyzing && !isVerifying && (
            <CompilerComparison measurement={measurement} />
          )}

          {verifyResult && !hasUnsavedEdits ? (
            <VerificationResultsPanel
              result={verifyResult}
              promiseTextFallback={promiseText}
              measurement={measurement}
              onApplyConfigPatch={(patchedCfg) => {
                setConfigSpec(patchedCfg);
                setConfigHint("Đã áp dụng bản vá cấu hình khớp với thể lệ.");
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
                    expected_final_reward_vnd:
                      w.promise_trace.total_final_reward,
                  });
                  await loadRegression(campaignId, seq);
                } catch (err) {
                  setErrorMsg(
                    err instanceof Error
                      ? err.message
                      : "Lỗi lưu kịch bản hồi quy.",
                  );
                }
              }}
              onDeleteRegressionCase={async (testId: string) => {
                const seq = requestSeqRef.current;
                await api.deleteRegressionCase(campaignId, testId);
                await loadRegression(campaignId, seq);
              }}
              onRunCiGate={async (
                ackUnmodeled: boolean,
                reviewerId?: string,
              ) => {
                const seq = requestSeqRef.current;
                const ciSeq = ++ciReqSeqRef.current;
                lastRetryActionRef.current = () => {
                  setErrorMsg(null);
                };
                try {
                  const nfcText = promiseText.normalize("NFC");
                  const specMatchesLiveText =
                    compiledPromiseSpec?.source_text?.normalize("NFC") ===
                    nfcText;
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
                  if (
                    seq === requestSeqRef.current &&
                    ciSeq === ciReqSeqRef.current
                  ) {
                    setCiGateResult(gate);
                  }
                } catch (err) {
                  if (isAbortError(err)) return;
                  if (
                    seq === requestSeqRef.current &&
                    ciSeq === ciReqSeqRef.current
                  ) {
                    setErrorMsg(
                      err instanceof Error
                        ? err.message
                        : "Lỗi chấm cổng phát hành CI.",
                    );
                  }
                }
              }}
              ciGateResult={ciGateResult}
            />
          ) : (
            <CampaignProof
              loading={loadingPresets || isAnalyzing || isVerifying}
              loadingStage={loadingStage}
              hasUnsavedEdits={hasUnsavedEdits}
              unresolvedCount={unresolvedCount}
              isInputEmpty={promiseText.trim().length < 5}
              onRunVerification={() => void handleRunVerification()}
              onTryAiSample={() => openCustomText(SAMPLE_AI_TEXT, true)}
              canRun={canRunVerification}
            />
          )}
        </div>
      </div>

      {/* 3. SECONDARY EXTENDED TOOLS DRAWER (4 Clean Tabs at Bottom) */}
      <div className="mt-5">
        <EnterprisePowerTools
          currentConfigSpec={configSpec}
          currentPromiseText={promiseText}
          blastRadius={verifyResult?.blast_radius ?? null}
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
    </div>
  );
}
