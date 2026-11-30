"use client";

import React, { useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Database,
  Image as ImageIcon,
  Layers,
  ShieldCheck,
  Sparkles,
  Upload,
  X,
} from "lucide-react";
import type {
  CampaignSpec,
  EquivalenceVerificationResult,
  LegacyConfigImportResult,
  LegacyConfigSample,
  MultiCampaignStackingResult,
  StackableCampaignEntry,
  ThreeWayBannerVerifyResponse,
} from "@/generated/api-types";
import {
  api,
  CATEGORY_LABELS,
  formatVnd,
  SOURCE_LABELS,
  STATUS_LABELS,
} from "@/lib/api";

interface EnterprisePowerToolsProps {
  currentConfigSpec: CampaignSpec;
  currentPromiseText: string;
  onImportLegacyIntoStudio: (
    promiseTextVi: string,
    mappedSpec: CampaignSpec,
    summaryNote: string,
  ) => void;
}

type ToolMode = "NONE" | "LEGACY_JSON" | "BANNER_3WAY" | "STACKING";

function generateSampleBannerDataUrl(): string {
  const canvas = document.createElement("canvas");
  canvas.width = 920;
  canvas.height = 300;
  const ctx = canvas.getContext("2d");
  if (!ctx) return "";

  const grad = ctx.createLinearGradient(0, 0, 920, 300);
  grad.addColorStop(0, "#0f172a");
  grad.addColorStop(1, "#064e3b");
  ctx.fillStyle = grad;
  ctx.fillRect(0, 0, 920, 300);

  ctx.fillStyle = "#34d399";
  ctx.font = "bold 20px sans-serif";
  ctx.fillText("SIÊU HỘI VÍ ĐIỆN TỬ · ĐẶC QUYỀN BẠN MỚI", 40, 58);

  ctx.fillStyle = "#ffffff";
  ctx.font = "bold 46px sans-serif";
  ctx.fillText("HOÀN NGAY 20% MỌI ĐƠN MUA SẮM*", 40, 130);

  ctx.fillStyle = "#fde68a";
  ctx.font = "bold 24px sans-serif";
  ctx.fillText("Áp dụng đơn từ 200.000đ thanh toán bằng Ví MoMo", 40, 185);

  ctx.fillStyle = "#cbd5e1";
  ctx.font = "16px sans-serif";
  ctx.fillText(
    "*Dành cho khách hàng mới đã xác thực eKYC. Tối đa 1 lần/chiến dịch.",
    40,
    255,
  );
  return canvas.toDataURL("image/png");
}

function renderVerificationSummary(
  ver: EquivalenceVerificationResult,
  leftLabel: string,
  rightLabel: string,
) {
  if (
    ver.verdict_status === "INCONCLUSIVE_HORIZON_EXCEEDED" ||
    ver.verdict_status === "SOLVER_TIMEOUT_UNKNOWN"
  ) {
    return (
      <span className="font-bold text-amber-900">
        ⚠ Không thể khẳng định tương đương ({ver.verdict_status}):{" "}
        {ver.soundness_notice_vi || "Vượt ngưỡng K hoặc hết thời gian giải Z3."}
      </span>
    );
  }
  if (ver.is_equivalent) {
    return (
      <span className="font-bold text-emerald-800">
        ✓ Khớp toán học trong phạm vi K ≤ {ver.max_tx_horizon_checked}
      </span>
    );
  }
  const bp = ver.broken_promise_witness;
  const pe = ver.promo_exploit_witness;
  return (
    <div className="space-y-1">
      {bp && (
        <div className="font-bold text-rose-800">
          ✗ {leftLabel} hứa cao hơn {rightLabel}{" "}
          {formatVnd(Math.abs(bp.delta_vnd))} (Đơn mẫu{" "}
          {formatVnd(bp.transactions[0]?.gross_amount ?? 0)})
        </div>
      )}
      {pe && (
        <div className="font-bold text-purple-900">
          ✗ {rightLabel} trả cao hơn {leftLabel}{" "}
          {formatVnd(Math.abs(pe.delta_vnd))} (Đơn mẫu{" "}
          {formatVnd(pe.transactions[0]?.gross_amount ?? 0)})
        </div>
      )}
    </div>
  );
}

export function EnterprisePowerTools({
  currentConfigSpec,
  currentPromiseText,
  onImportLegacyIntoStudio,
}: EnterprisePowerToolsProps) {
  const [labsOpen, setLabsOpen] = useState(false);
  const [mode, setMode] = useState<ToolMode>("NONE");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  // 1. Legacy JSON Adapter State
  const [samples, setSamples] = useState<LegacyConfigSample[]>([]);
  const [rawJsonInput, setRawJsonInput] = useState<string>("");
  const [pairedPromise, setPairedPromise] = useState<string>("");
  const [importRes, setImportRes] = useState<LegacyConfigImportResult | null>(null);

  // 2. Banner 3-Way Vision State
  const [bannerPreview, setBannerPreview] = useState<string>("");
  const [bannerRes, setBannerRes] = useState<ThreeWayBannerVerifyResponse | null>(
    null,
  );

  // 3. Multi-Campaign Stacking State
  const [stackEntries, setStackEntries] = useState<StackableCampaignEntry[]>([]);
  const [maxSubsidyPct, setMaxSubsidyPct] = useState<number>(30);
  const [stackRes, setStackRes] = useState<MultiCampaignStackingResult | null>(null);

  const openLegacy = async () => {
    setMode("LEGACY_JSON");
    setErr(null);
    if (samples.length === 0) {
      try {
        const list = await api.listLegacySamples();
        setSamples(list);
        if (list[0]) {
          setRawJsonInput(JSON.stringify(list[0].raw_json, null, 2));
          setPairedPromise(list[0].paired_promise_text_vi);
        }
      } catch (e) {
        setErr(e instanceof Error ? e.message : "Không tải được mẫu JSON.");
      }
    }
  };

  const handleConvertLegacy = async () => {
    setBusy(true);
    setErr(null);
    try {
      const parsedObj = JSON.parse(rawJsonInput) as Record<string, unknown>;
      const res = await api.importLegacyConfig({ raw_json: parsedObj });
      setImportRes(res);
    } catch (e) {
      setErr(
        e instanceof Error
          ? e.message
          : "JSON không hợp lệ hoặc lỗi ánh xạ cấu hình.",
      );
    } finally {
      setBusy(false);
    }
  };

  const openStacking = async () => {
    setMode("STACKING");
    setErr(null);
    if (stackEntries.length === 0) {
      try {
        setBusy(true);
        const preset = await api.getStackingPreset();
        setStackEntries(preset);
        const ver = await api.verifyStacking({
          campaigns: preset,
          max_subsidy_bps: maxSubsidyPct * 100,
          max_horizon: 2,
        });
        setStackRes(ver);
      } catch (e) {
        setErr(e instanceof Error ? e.message : "Lỗi kiểm tra chồng chéo chiến dịch.");
      } finally {
        setBusy(false);
      }
    }
  };

  const runStackingCheck = async (entriesOverride?: StackableCampaignEntry[]) => {
    setBusy(true);
    setErr(null);
    try {
      const activeList = entriesOverride ?? stackEntries;
      const ver = await api.verifyStacking({
        campaigns: activeList,
        max_subsidy_bps: maxSubsidyPct * 100,
        max_horizon: 2,
      });
      setStackRes(ver);
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Lỗi chạy Z3 Stacking.");
    } finally {
      setBusy(false);
    }
  };

  const applyMutexFixAndRecheck = async () => {
    const fixed = stackEntries.map((entry) => ({
      ...entry,
      mutex_group: "CORE_CASHBACK_POOL",
      spec: {
        ...entry.spec,
        caps_and_lifecycle: {
          ...(entry.spec.caps_and_lifecycle ?? {}),
          clawback_policy: "RECOMPUTE_ON_REMAINING" as const,
        },
      },
    }));
    setStackEntries(fixed);
    await runStackingCheck(fixed);
  };

  const runBannerSampleCheck = async () => {
    setBusy(true);
    setErr(null);
    try {
      const dataUrl = generateSampleBannerDataUrl();
      setBannerPreview(dataUrl);
      const fallbackText =
        "HOÀN NGAY 20% MỌI ĐƠN MUA SẮM. Áp dụng đơn từ 200.000đ thanh toán bằng Ví MoMo. Dành cho khách hàng mới đã xác thực eKYC. Tối đa 1 lần/chiến dịch.";
      const res = await api.verifyBanner3Way({
        image_base64: dataUrl,
        mime_type: "image/png",
        config_spec: {
          ...currentConfigSpec,
          eligibility: {
            ...(currentConfigSpec.eligibility ?? {}),
            require_new_user: true,
            require_kyc: true,
            min_amount: 200000,
            allowed_payment_sources: ["MOMO_WALLET"],
          },
          reward: {
            ...(currentConfigSpec.reward ?? {}),
            reward_type: "PERCENTAGE",
            rate_bps: 2000,
            per_tx_cap: 30000,
          },
        },
        detailed_terms_text_vi:
          "Hoàn 20% tối đa 30.000đ cho khách hàng mới đã xác thực eKYC với đơn từ 200.000đ thanh toán bằng Ví MoMo. Tối đa 1 lần/chiến dịch.",
        fallback_ocr_text_vi: fallbackText,
        max_horizon: 2,
      });
      setBannerRes(res);
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Lỗi phân tích ảnh Banner.");
    } finally {
      setBusy(false);
    }
  };

  const handleUploadBannerFile = async (file: File) => {
    setBusy(true);
    setErr(null);
    try {
      const dataUrl = await new Promise<string>((resolve, reject) => {
        const reader = new FileReader();
        reader.onload = () => resolve(String(reader.result || ""));
        reader.onerror = () => reject(new Error("Không đọc được file ảnh."));
        reader.readAsDataURL(file);
      });
      setBannerPreview(dataUrl);
      const res = await api.verifyBanner3Way({
        image_base64: dataUrl,
        mime_type: file.type || "image/png",
        config_spec: currentConfigSpec,
        detailed_terms_text_vi: currentPromiseText,
        max_horizon: 3,
      });
      setBannerRes(res);
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Lỗi đọc ảnh Banner bằng Gemini Vision.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <button
          type="button"
          onClick={() => {
            const next = !labsOpen;
            setLabsOpen(next);
            if (!next) setMode("NONE");
          }}
          className="inline-flex items-center gap-2 text-left text-xs font-extrabold uppercase tracking-wider text-slate-700 hover:text-slate-950"
          aria-expanded={labsOpen}
        >
          <span>
            Công cụ thử nghiệm cho đội kỹ thuật
          </span>
          <span className="inline-flex items-center gap-1 rounded-full bg-slate-100 px-2.5 py-0.5 text-[11px] font-bold normal-case text-slate-600">
            {labsOpen ? (
              <>
                Thu gọn <ChevronUp className="h-3.5 w-3.5" />
              </>
            ) : (
              <>
                Mở rộng <ChevronDown className="h-3.5 w-3.5" />
              </>
            )}
          </span>
        </button>

        {labsOpen && (
        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            onClick={() =>
              mode === "LEGACY_JSON" ? setMode("NONE") : void openLegacy()
            }
            className={`inline-flex items-center gap-1.5 rounded-xl border px-3 py-1.5 text-xs font-bold transition ${
              mode === "LEGACY_JSON"
                ? "border-slate-900 bg-slate-900 text-white"
                : "border-slate-300 bg-slate-50 text-slate-800 hover:bg-white"
            }`}
          >
            <Database className="h-3.5 w-3.5 text-emerald-500" /> Nhập JSON Thực Tế
            (MoMo / Talon.One)
          </button>

          <button
            type="button"
            onClick={() => {
              if (mode === "BANNER_3WAY") {
                setMode("NONE");
              } else {
                setMode("BANNER_3WAY");
                setErr(null);
              }
            }}
            className={`inline-flex items-center gap-1.5 rounded-xl border px-3 py-1.5 text-xs font-bold transition ${
              mode === "BANNER_3WAY"
                ? "border-slate-900 bg-slate-900 text-white"
                : "border-slate-300 bg-slate-50 text-slate-800 hover:bg-white"
            }`}
          >
            <ImageIcon className="h-3.5 w-3.5 text-sky-500" /> Soi Ảnh Banner 3 Chiều
            (Gemini Vision)
          </button>

          <button
            type="button"
            onClick={() =>
              mode === "STACKING" ? setMode("NONE") : void openStacking()
            }
            className={`inline-flex items-center gap-1.5 rounded-xl border px-3 py-1.5 text-xs font-bold transition ${
              mode === "STACKING"
                ? "border-slate-900 bg-slate-900 text-white"
                : "border-slate-300 bg-slate-50 text-slate-800 hover:bg-white"
            }`}
          >
            <Layers className="h-3.5 w-3.5 text-purple-500" /> Quét Chồng Chéo Đa Chiến
            Dịch (Z3 Stacking)
          </button>
        </div>
        )}
      </div>

      {labsOpen && mode !== "NONE" && (
        <div className="mt-4 border-t border-slate-200 pt-4">
          <div className="mb-3 flex items-center justify-between">
            <span className="text-xs font-bold text-slate-600">
              {mode === "LEGACY_JSON" &&
                "Chuyển đổi tự động JSON cấu hình CMS thực tế (camelCase / Talon.One) sang PromoIR"}
              {mode === "BANNER_3WAY" &&
                "Kiểm chứng Tam giác 3 chiều: Ảnh Banner Quảng cáo ↔ Thể lệ chi tiết ↔ Cấu hình JSON"}
              {mode === "STACKING" &&
                "Phát hiện lỗ hổng cộng dồn nhiều chiến dịch vượt trần trợ giá / mua hàng âm tiền"}
            </span>
            <button
              type="button"
              onClick={() => setMode("NONE")}
              className="rounded-lg p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-700"
            >
              <X className="h-4 w-4" />
            </button>
          </div>

          {err && (
            <div className="mb-3 rounded-xl border border-rose-300 bg-rose-50 p-2.5 text-xs font-semibold text-rose-900">
              {err}
            </div>
          )}

          {/* PANEL 1: LEGACY JSON ADAPTER */}
          {mode === "LEGACY_JSON" && (
            <div className="grid grid-cols-1 gap-4 lg:grid-cols-12 text-xs">
              <div className="space-y-2.5 lg:col-span-6">
                <div className="flex flex-wrap gap-1.5">
                  {samples.map((s) => (
                    <button
                      key={s.sample_id}
                      type="button"
                      onClick={() => {
                        setRawJsonInput(JSON.stringify(s.raw_json, null, 2));
                        setPairedPromise(s.paired_promise_text_vi);
                        setImportRes(null);
                      }}
                      className="rounded-lg border border-slate-300 bg-slate-50 px-2.5 py-1 font-semibold text-slate-800 hover:bg-white"
                    >
                      Mẫu: {s.title_vi}
                    </button>
                  ))}
                </div>
                <textarea
                  rows={9}
                  value={rawJsonInput}
                  onChange={(e) => setRawJsonInput(e.target.value)}
                  className="w-full rounded-xl bg-slate-950 p-3 font-mono text-[11px] text-emerald-300"
                />
                <button
                  type="button"
                  onClick={() => void handleConvertLegacy()}
                  disabled={busy}
                  className="rounded-xl bg-slate-900 px-4 py-2 font-bold text-white hover:bg-slate-800 disabled:opacity-50"
                >
                  {busy
                    ? "Đang phân tích ánh xạ..."
                    : "Chuyển đổi sang PromoIR & Kiểm tra Ánh xạ"}
                </button>
              </div>

              <div className="space-y-2.5 lg:col-span-6">
                {importRes ? (
                  <div className="rounded-xl border border-emerald-200 bg-emerald-50/50 p-3.5 space-y-2.5">
                    <div className="flex items-center justify-between">
                      <span className="font-bold text-emerald-950">
                        Nhận diện chuẩn: {importRes.detected_format} (
                        {importRes.field_mappings.length} trường đã ánh xạ)
                      </span>
                      <button
                        type="button"
                        onClick={() => {
                          onImportLegacyIntoStudio(
                            pairedPromise || currentPromiseText,
                            importRes.mapped_spec,
                            `Đã nhập tự động từ ${importRes.detected_format}`,
                          );
                          setMode("NONE");
                        }}
                        className="rounded-lg bg-emerald-600 px-3 py-1.5 font-bold text-white hover:bg-emerald-700"
                      >
                        Đẩy vào Bàn Kiểm Chứng Z3 Ngay →
                      </button>
                    </div>
                    <div className="max-h-48 overflow-auto divide-y divide-slate-200 rounded-lg border border-slate-200 bg-white">
                      {importRes.field_mappings.map((m, idx) => (
                        <div
                          key={`${m.source_key}-${idx}`}
                          className="flex flex-wrap items-center justify-between gap-2 px-3 py-1.5"
                        >
                          <code className="font-mono font-bold text-slate-800">
                            {m.source_key}: {m.raw_value_repr}
                          </code>
                          <span className="text-slate-600">
                            → <code className="text-emerald-700">{m.target_promo_ir_path}</code>{" "}
                            ({m.note_vi})
                          </span>
                        </div>
                      ))}
                    </div>
                  </div>
                ) : (
                  <div className="flex h-full items-center justify-center rounded-xl border border-dashed border-slate-300 p-6 text-slate-500">
                    Bấm &ldquo;Chuyển đổi sang PromoIR&rdquo; để xem bảng đối chiếu từng biến nội bộ sang mô hình toán học Z3.
                  </div>
                )}
              </div>
            </div>
          )}

          {/* PANEL 2: BANNER VISION 3-WAY CHECK */}
          {mode === "BANNER_3WAY" && (
            <div className="space-y-3 text-xs">
              <div className="flex flex-wrap items-center gap-3">
                <button
                  type="button"
                  onClick={() => void runBannerSampleCheck()}
                  disabled={busy}
                  className="inline-flex items-center gap-1.5 rounded-xl bg-slate-900 px-4 py-2 font-bold text-white hover:bg-slate-800 disabled:opacity-50"
                >
                  <Sparkles className="h-3.5 w-3.5 text-emerald-400" />
                  {busy
                    ? "Gemini Vision đang đọc ảnh & chạy Z3..."
                    : "Chạy thử Banner Mẫu (Quên ghi chữ 'Tối đa 30K' trên ảnh!)"}
                </button>

                <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-xl border border-slate-300 bg-white px-3.5 py-2 font-bold text-slate-800 hover:bg-slate-50">
                  <Upload className="h-3.5 w-3.5" /> Tải ảnh chụp Banner thật (PNG/JPG)
                  <input
                    type="file"
                    accept="image/png,image/jpeg,image/webp"
                    className="hidden"
                    onChange={(e) => {
                      const f = e.target.files?.[0];
                      if (f) void handleUploadBannerFile(f);
                    }}
                  />
                </label>
              </div>

              {bannerPreview && (
                <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
                  <div className="lg:col-span-5">
                    {/* eslint-disable-next-line @next/next/no-img-element */}
                    <img
                      src={bannerPreview}
                      alt="Promo Banner Preview"
                      className="w-full rounded-xl border border-slate-200 shadow-sm"
                    />
                  </div>
                  {bannerRes && (
                    <div className="space-y-2.5 lg:col-span-7">
                      <div className="rounded-xl border border-slate-200 bg-slate-50 p-3">
                        <div className="font-bold text-slate-900">
                          Nội dung Gemini Vision đọc từ ảnh ({bannerRes.extraction_engine}):
                        </div>
                        <div className="mt-1 font-semibold text-emerald-900">
                          &ldquo;{bannerRes.banner_extraction.synthesized_promise_vi}&rdquo;
                        </div>
                        {(
                          bannerRes.banner_extraction.visual_bait_warnings_vi ??
                          []
                        ).map((w, idx) => (
                            <div
                              key={idx}
                              className="mt-1.5 flex items-center gap-1.5 font-semibold text-amber-800"
                            >
                              <AlertTriangle className="h-3.5 w-3.5 shrink-0" /> {w}
                            </div>
                          ),
                        )}
                      </div>

                      <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
                        <div
                          className={`rounded-xl border p-3 ${
                            bannerRes.banner_vs_config.is_equivalent
                              ? "border-emerald-300 bg-emerald-50"
                              : bannerRes.banner_vs_config.verdict_status ===
                                    "INCONCLUSIVE_HORIZON_EXCEEDED" ||
                                  bannerRes.banner_vs_config.verdict_status ===
                                    "SOLVER_TIMEOUT_UNKNOWN"
                                ? "border-amber-300 bg-amber-50"
                                : "border-rose-300 bg-rose-50"
                          }`}
                        >
                          <div className="font-extrabold text-slate-900">
                            1. Ảnh Banner ↔ Cấu hình JSON:
                          </div>
                          <div className="mt-1">
                            {renderVerificationSummary(
                              bannerRes.banner_vs_config,
                              "Ảnh Banner",
                              "Cấu hình JSON",
                            )}
                          </div>
                        </div>

                        {bannerRes.banner_vs_terms && (
                          <div
                            className={`rounded-xl border p-3 ${
                              bannerRes.banner_vs_terms.is_equivalent
                                ? "border-emerald-300 bg-emerald-50"
                                : "border-amber-300 bg-amber-50"
                            }`}
                          >
                            <div className="font-extrabold text-slate-900">
                              2. Ảnh Banner ↔ Thể lệ chi tiết:
                            </div>
                            <div className="mt-1">
                              {renderVerificationSummary(
                                bannerRes.banner_vs_terms,
                                "Ảnh Banner",
                                "Thể lệ chi tiết",
                              )}
                            </div>
                          </div>
                        )}
                      </div>
                      <div className="rounded-lg border border-slate-200 bg-white px-3 py-2 text-[11px] text-slate-600">
                        <span className="font-bold text-slate-800">
                          3. Thể lệ chi tiết ↔ Cấu hình JSON:
                        </span>{" "}
                        Được đối chiếu trực tiếp tại bàn làm việc Ops Studio phía trên (kèm bóc tách câu mơ hồ &amp; bản vá kép).
                      </div>
                    </div>
                  )}
                </div>
              )}
            </div>
          )}

          {/* PANEL 3: MULTI-CAMPAIGN STACKING DETECTOR */}
          {mode === "STACKING" && (
            <div className="space-y-3 text-xs">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div className="flex flex-wrap items-center gap-3">
                  <label className="font-bold text-slate-800">
                    Trần tổng trợ giá cho phép (% doanh thu giữ lại):
                  </label>
                  <input
                    type="number"
                    min={5}
                    max={100}
                    value={maxSubsidyPct}
                    onChange={(e) =>
                      setMaxSubsidyPct(Math.max(5, Math.min(100, Number(e.target.value) || 30)))
                    }
                    className="w-20 rounded-lg border border-slate-300 px-2.5 py-1 font-mono font-bold"
                  />
                  <button
                    type="button"
                    onClick={() => void runStackingCheck()}
                    disabled={busy}
                    className="rounded-xl bg-slate-900 px-3.5 py-1.5 font-bold text-white hover:bg-slate-800"
                  >
                    {busy ? "Đang giải Z3..." : "Quét Xung Đột Chồng Mã"}
                  </button>
                </div>

                {stackRes && !stackRes.is_safe_within_ceiling && (
                  <button
                    type="button"
                    onClick={() => void applyMutexFixAndRecheck()}
                    className="inline-flex items-center gap-1.5 rounded-xl bg-emerald-600 px-3.5 py-1.5 font-bold text-white hover:bg-emerald-700"
                  >
                    <ShieldCheck className="h-4 w-4" /> Gắn Mutex Loại Trừ & Khóa Hoàn 1 Phần (1 Chạm)
                  </button>
                )}
              </div>

              <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
                {stackEntries.map((ent) => (
                  <div
                    key={ent.spec.campaign_id}
                    className="rounded-xl border border-slate-200 bg-slate-50 p-3"
                  >
                    <div className="flex items-center justify-between">
                      <span className="font-bold text-purple-800">
                        {ent.owner_team_vi}
                      </span>
                      <code className="rounded bg-white px-1.5 py-0.5 font-mono text-[10px] ring-1 ring-slate-200">
                        mutex: {ent.mutex_group || "NONE (Chưa khóa!)"}
                      </code>
                    </div>
                    <div className="mt-1 font-bold text-slate-900">
                      {ent.spec.campaign_name}
                    </div>
                  </div>
                ))}
              </div>

              {stackRes && (
                <div
                  className={`rounded-xl border-2 p-4 ${
                    stackRes.verdict_status === "SOLVER_TIMEOUT_UNKNOWN"
                      ? "border-amber-400 bg-amber-50"
                      : stackRes.is_safe_within_ceiling
                        ? "border-emerald-400 bg-emerald-50"
                        : "border-purple-400 bg-purple-50"
                  }`}
                >
                  {stackRes.verdict_status === "SOLVER_TIMEOUT_UNKNOWN" ? (
                    <div className="flex items-start gap-2 font-bold text-amber-950">
                      <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0 text-amber-600" />
                      <span>
                        CHƯA THỂ KẾT LUẬN AN TOÀN ({stackRes.solve_time_ms} ms):{" "}
                        {stackRes.remediation_vi}
                      </span>
                    </div>
                  ) : stackRes.is_safe_within_ceiling ? (
                    <div className="flex items-center gap-2 font-bold text-emerald-900">
                      <CheckCircle2 className="h-5 w-5 text-emerald-600" />
                      <span>
                        AN TOÀN ({stackRes.solve_time_ms} ms): {stackRes.remediation_vi}
                      </span>
                    </div>
                  ) : (
                    <div className="space-y-2.5">
                      <div className="font-extrabold text-purple-950 text-sm">
                        💀 PHÁT HIỆN LỖ HỔNG CHỒNG VOUCHER ({stackRes.solve_time_ms} ms): Tổng hoàn{" "}
                        {formatVnd(stackRes.combined_final_reward_vnd ?? 0)} trên{" "}
                        {formatVnd(stackRes.retained_merchandise_vnd ?? 0)} tiền hàng giữ lại (Trợ giá vọt lên{" "}
                        {stackRes.effective_subsidy_rate_pct}% &gt; trần {maxSubsidyPct}%!
                        {stackRes.is_negative_margin_exploit
                          ? " · MUA HÀNG ÂM TIỀN / LỜI TIỀN MẶT!"
                          : ""}
                        )
                      </div>
                      <div className="flex flex-wrap gap-2">
                        {stackRes.per_campaign_breakdown?.map((b) => (
                          <span
                            key={b.campaign_id}
                            className="rounded-lg bg-white px-2.5 py-1 font-mono font-bold text-purple-900 ring-1 ring-purple-200"
                          >
                            {b.owner_team_vi}: +{formatVnd(b.final_reward_vnd)}
                          </span>
                        ))}
                      </div>
                      {stackRes.witness_transactions &&
                        stackRes.witness_transactions.length > 0 && (
                          <div className="rounded-lg border border-purple-200 bg-white p-2.5 space-y-1">
                            <div className="text-[11px] font-bold uppercase tracking-wider text-purple-800">
                              Kịch bản giao dịch phản ví dụ từ Z3 (đã kiểm chéo Python Oracle):
                            </div>
                            {stackRes.witness_transactions.map((tx, idx) => (
                              <div
                                key={idx}
                                className="flex flex-wrap items-center gap-2 text-[11px] text-slate-700"
                              >
                                <span className="font-mono font-bold text-slate-900">
                                  Đơn #{idx + 1}:
                                </span>
                                <span>
                                  Tiền hàng{" "}
                                  <strong>{formatVnd(tx.gross_amount ?? 0)}</strong>
                                </span>
                                {(tx.other_discount ?? 0) > 0 && (
                                  <span>
                                    · Giảm Shop{" "}
                                    <strong>{formatVnd(tx.other_discount ?? 0)}</strong>
                                  </span>
                                )}
                                {(tx.refund_amount ?? 0) > 0 && (
                                  <span className="text-rose-700 font-semibold">
                                    · Hoàn trả{" "}
                                    <strong>{formatVnd(tx.refund_amount ?? 0)}</strong>
                                  </span>
                                )}
                                <span>
                                  · {STATUS_LABELS[tx.status ?? "SUCCESS"]} ·{" "}
                                  {SOURCE_LABELS[tx.payment_source ?? "MOMO_WALLET"]} ·{" "}
                                  {CATEGORY_LABELS[tx.category ?? "ECOMMERCE"]}
                                </span>
                              </div>
                            ))}
                          </div>
                        )}
                      <p className="text-slate-800 font-medium">
                        → Khuyến nghị: {stackRes.remediation_vi}
                      </p>
                    </div>
                  )}
                </div>
              )}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
