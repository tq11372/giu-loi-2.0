"use client";

import React, { useEffect, useState } from "react";
import {
  Activity,
  AlertTriangle,
  CheckCircle2,
  Database,
  Image as ImageIcon,
  Layers,
  ShieldCheck,
  Sparkles,
  Upload,
  X,
} from "lucide-react";
import type {
  BlastRadiusReport,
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
  blastRadius?: BlastRadiusReport | null;
  onImportLegacyIntoStudio: (
    promiseTextVi: string,
    mappedSpec: CampaignSpec,
    summaryNote: string,
  ) => void;
}

type ToolMode =
  | "NONE"
  | "BANNER_3WAY"
  | "STACKING"
  | "LEGACY_JSON"
  | "BLAST_RADIUS";

function generateSampleBannerDataUrl(): string {
  const canvas = document.createElement("canvas");
  canvas.width = 920;
  canvas.height = 300;
  const ctx = canvas.getContext("2d");
  if (!ctx) return "";

  const grad = ctx.createLinearGradient(0, 0, 920, 300);
  grad.addColorStop(0, "#111827");
  grad.addColorStop(1, "#3B0764");
  ctx.fillStyle = grad;
  ctx.fillRect(0, 0, 920, 300);

  ctx.fillStyle = "#F472B6";
  ctx.font = "bold 20px sans-serif";
  ctx.fillText("SIÊU HỘI VÍ ĐIỆN TỬ · ĐẶC QUYỀN BẠN MỚI", 40, 58);

  ctx.fillStyle = "#FFFFFF";
  ctx.font = "bold 46px sans-serif";
  ctx.fillText("HOÀN NGAY 20% MỌI ĐƠN MUA SẮM*", 40, 130);

  ctx.fillStyle = "#FDE68A";
  ctx.font = "bold 24px sans-serif";
  ctx.fillText("Áp dụng đơn từ 200.000đ thanh toán bằng Ví MoMo", 40, 185);

  ctx.fillStyle = "#CBD5E1";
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
      <span className="font-medium text-[#B45309]">
        Chưa đủ phạm vi kết luận:{" "}
        {ver.soundness_notice_vi || "Vượt phạm vi K kiểm tra."}
      </span>
    );
  }
  if (ver.is_equivalent) {
    return (
      <span className="font-medium text-[#047857]">
        Khớp hoàn toàn trong phạm vi K ≤ {ver.max_tx_horizon_checked}
      </span>
    );
  }
  const bp = ver.broken_promise_witness;
  const pe = ver.promo_exploit_witness;
  return (
    <div className="space-y-1">
      {bp && (
        <div className="font-semibold tabular-nums text-[#B91C1C]">
          {leftLabel} hứa cao hơn {rightLabel}{" "}
          {formatVnd(Math.abs(bp.delta_vnd))} (đơn{" "}
          {formatVnd(bp.transactions[0]?.gross_amount ?? 0)})
        </div>
      )}
      {pe && (
        <div className="font-semibold tabular-nums text-[#B45309]">
          {rightLabel} trả cao hơn {leftLabel}{" "}
          {formatVnd(Math.abs(pe.delta_vnd))} (đơn{" "}
          {formatVnd(pe.transactions[0]?.gross_amount ?? 0)})
        </div>
      )}
    </div>
  );
}

const TABS: {
  id: Exclude<ToolMode, "NONE">;
  label: string;
  shortLabel: string;
  icon: typeof ImageIcon;
}[] = [
  {
    id: "BANNER_3WAY",
    label: "Kiểm tra Banner (Vision)",
    shortLabel: "Banner",
    icon: ImageIcon,
  },
  {
    id: "STACKING",
    label: "Chồng khuyến mãi (Stacking)",
    shortLabel: "Chồng mã",
    icon: Layers,
  },
  {
    id: "LEGACY_JSON",
    label: "Nhập từ CMS / Talon.One",
    shortLabel: "Nhập CMS",
    icon: Database,
  },
  {
    id: "BLAST_RADIUS",
    label: "Ước tính phạm vi ảnh hưởng",
    shortLabel: "Ảnh hưởng",
    icon: Activity,
  },
];

export function EnterprisePowerTools({
  currentConfigSpec,
  currentPromiseText,
  blastRadius,
  onImportLegacyIntoStudio,
}: EnterprisePowerToolsProps) {
  const [mode, setMode] = useState<ToolMode>("NONE");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  // 1. Legacy JSON Adapter State
  const [samples, setSamples] = useState<LegacyConfigSample[]>([]);
  const [rawJsonInput, setRawJsonInput] = useState<string>("");
  const [pairedPromise, setPairedPromise] = useState<string>("");
  const [importRes, setImportRes] = useState<LegacyConfigImportResult | null>(
    null,
  );

  // 2. Banner 3-Way Vision State
  const [bannerPreview, setBannerPreview] = useState<string>("");
  const [bannerRes, setBannerRes] =
    useState<ThreeWayBannerVerifyResponse | null>(null);

  // 3. Multi-Campaign Stacking State
  const [stackEntries, setStackEntries] = useState<StackableCampaignEntry[]>(
    [],
  );
  const [maxSubsidyPct, setMaxSubsidyPct] = useState<number>(30);
  const [stackRes, setStackRes] = useState<MultiCampaignStackingResult | null>(
    null,
  );

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape" && mode !== "NONE") {
        setMode("NONE");
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [mode]);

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
          : "JSON không hợp lệ hoặc không ánh xạ được cấu hình.",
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
        setErr(
          e instanceof Error
            ? e.message
            : "Lỗi kiểm tra chồng chéo chiến dịch.",
        );
      } finally {
        setBusy(false);
      }
    }
  };

  const runStackingCheck = async (
    entriesOverride?: StackableCampaignEntry[],
  ) => {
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
      setErr(e instanceof Error ? e.message : "Lỗi quét chồng khuyến mãi.");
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
      setErr(
        e instanceof Error
          ? e.message
          : "Lỗi đọc ảnh Banner bằng AI thị giác.",
      );
    } finally {
      setBusy(false);
    }
  };

  const handleSelectTab = (tabId: Exclude<ToolMode, "NONE">) => {
    if (mode === tabId) {
      setMode("NONE");
      return;
    }
    if (tabId === "LEGACY_JSON") {
      void openLegacy();
    } else if (tabId === "STACKING") {
      void openStacking();
    } else {
      setErr(null);
      setMode(tabId);
    }
  };

  return (
    <section
      aria-label="Công cụ mở rộng cho đội vận hành"
      className="surface-card overflow-hidden"
    >
      {/* Clean Single-Row Tab Bar */}
      <div className="flex flex-wrap items-center justify-between gap-2 px-4 py-3 sm:px-5">
        <div className="flex items-center gap-2">
          <span className="text-xs font-semibold text-[#0F172A]">
            Công cụ mở rộng
          </span>
          <span className="hidden text-[11px] text-[#94A3B8] md:inline">
            Chọn công cụ để mở — nhấn Esc để đóng
          </span>
        </div>

        <div className="flex flex-wrap items-center gap-1.5">
          {TABS.map((t) => {
            const Icon = t.icon;
            const active = mode === t.id;
            return (
              <button
                key={t.id}
                type="button"
                onClick={() => handleSelectTab(t.id)}
                aria-expanded={active}
                className={`inline-flex h-8 items-center gap-1.5 rounded-lg border px-2.5 text-xs font-medium transition ${
                  active
                    ? "border-[#111827] bg-[#111827] text-white"
                    : "border-[#E6E8EC] bg-white text-[#475569] hover:border-slate-300 hover:bg-[#F8F9FB] hover:text-[#0F172A]"
                }`}
              >
                <Icon
                  className={`h-3.5 w-3.5 shrink-0 ${
                    active ? "text-[#F472B6]" : "text-[#94A3B8]"
                  }`}
                />
                <span className="sm:hidden">{t.shortLabel}</span>
                <span className="hidden sm:inline">{t.label}</span>
              </button>
            );
          })}
        </div>
      </div>

      {/* Render ONLY Active Tab Body */}
      {mode !== "NONE" && (
        <div className="border-t border-[#E6E8EC] bg-[#F8F9FB]/50 p-4 sm:p-5">
          <div className="mb-3 flex items-center justify-between gap-2">
            <span className="text-xs font-medium text-[#475569]">
              {mode === "BANNER_3WAY" &&
                "Đối chiếu tam giác 3 chiều: Ảnh Banner quảng cáo ↔ Thể lệ chi tiết ↔ Cấu hình hệ thống"}
              {mode === "STACKING" &&
                "Phát hiện cộng dồn nhiều chiến dịch gây vượt trần trợ giá hoặc mua hàng âm tiền"}
              {mode === "LEGACY_JSON" &&
                "Ánh xạ tự động cấu hình JSON từ CMS nội bộ hoặc Talon.One vào không gian kiểm duyệt"}
              {mode === "BLAST_RADIUS" &&
                "Mô phỏng tác động tài chính giả định nếu phát hành cấu hình đang có sai lệch"}
            </span>
            <button
              type="button"
              onClick={() => setMode("NONE")}
              aria-label="Đóng công cụ mở rộng"
              className="rounded-lg p-1 text-[#94A3B8] hover:bg-white hover:text-[#0F172A]"
            >
              <X className="h-4 w-4" />
            </button>
          </div>

          {err && (
            <div className="mb-3 rounded-lg border border-[#FECACA] bg-[#FEF2F2] px-3 py-2 text-xs font-medium text-[#B91C1C]">
              {err}
            </div>
          )}

          {/* TAB 1: BANNER 3-WAY */}
          {mode === "BANNER_3WAY" && (
            <div className="space-y-3 text-xs">
              <div className="flex flex-wrap items-center gap-2">
                <button
                  type="button"
                  onClick={() => void runBannerSampleCheck()}
                  disabled={busy}
                  className="inline-flex h-9 items-center gap-1.5 rounded-lg bg-[#111827] px-3.5 font-semibold text-white transition hover:bg-[#1F2937] disabled:opacity-50"
                >
                  <Sparkles className="h-3.5 w-3.5 text-[#F472B6]" />
                  {busy
                    ? "Đang đọc ảnh & đối chiếu…"
                    : "Chạy thử Banner mẫu (thiếu trần 30K)"}
                </button>

                <label className="inline-flex h-9 cursor-pointer items-center gap-1.5 rounded-lg border border-[#E6E8EC] bg-white px-3.5 font-medium text-[#0F172A] transition hover:bg-slate-50">
                  <Upload className="h-3.5 w-3.5 text-[#475569]" />
                  Tải ảnh Banner thật (PNG/JPG)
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
                      alt="Xem trước ảnh Banner khuyến mãi"
                      className="w-full rounded-lg border border-[#E6E8EC]"
                    />
                  </div>
                  {bannerRes && (
                    <div className="space-y-2.5 lg:col-span-7">
                      <div className="rounded-lg border border-[#E6E8EC] bg-white p-3">
                        <div className="text-[11px] font-medium text-[#94A3B8]">
                          Nội dung đọc từ ảnh ({bannerRes.extraction_engine})
                        </div>
                        <div className="mt-1 font-medium text-[#0F172A]">
                          &ldquo;
                          {bannerRes.banner_extraction.synthesized_promise_vi}
                          &rdquo;
                        </div>
                        {(
                          bannerRes.banner_extraction.visual_bait_warnings_vi ??
                          []
                        ).map((w, idx) => (
                          <div
                            key={idx}
                            className="mt-1.5 flex items-start gap-1.5 text-[#B45309]"
                          >
                            <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                            <span>{w}</span>
                          </div>
                        ))}
                      </div>

                      <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
                        <div
                          className={`rounded-lg border p-3 ${
                            bannerRes.banner_vs_config.is_equivalent
                              ? "border-[#A7F3D0] bg-[#ECFDF5]"
                              : "border-[#FECACA] bg-[#FEF2F2]"
                          }`}
                        >
                          <div className="font-semibold text-[#0F172A]">
                            1. Ảnh Banner ↔ Cấu hình
                          </div>
                          <div className="mt-1">
                            {renderVerificationSummary(
                              bannerRes.banner_vs_config,
                              "Ảnh Banner",
                              "Cấu hình",
                            )}
                          </div>
                        </div>

                        {bannerRes.banner_vs_terms && (
                          <div
                            className={`rounded-lg border p-3 ${
                              bannerRes.banner_vs_terms.is_equivalent
                                ? "border-[#A7F3D0] bg-[#ECFDF5]"
                                : "border-[#FDE68A] bg-[#FFFBEB]"
                            }`}
                          >
                            <div className="font-semibold text-[#0F172A]">
                              2. Ảnh Banner ↔ Thể lệ chi tiết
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
                    </div>
                  )}
                </div>
              )}
            </div>
          )}

          {/* TAB 2: STACKING */}
          {mode === "STACKING" && (
            <div className="space-y-3 text-xs">
              <div className="flex flex-wrap items-center justify-between gap-2.5">
                <div className="flex flex-wrap items-center gap-2">
                  <label className="font-medium text-[#475569]">
                    Trần trợ giá tối đa (%):
                  </label>
                  <input
                    type="number"
                    min={5}
                    max={100}
                    value={maxSubsidyPct}
                    onChange={(e) =>
                      setMaxSubsidyPct(
                        Math.max(5, Math.min(100, Number(e.target.value) || 30)),
                      )
                    }
                    className="h-8 w-20 rounded-lg border border-[#E6E8EC] bg-white px-2 text-right font-mono font-semibold tabular-nums"
                  />
                  <button
                    type="button"
                    onClick={() => void runStackingCheck()}
                    disabled={busy}
                    className="inline-flex h-8 items-center rounded-lg bg-[#111827] px-3 font-semibold text-white hover:bg-[#1F2937] disabled:opacity-50"
                  >
                    {busy ? "Đang quét…" : "Quét chồng mã"}
                  </button>
                </div>

                {stackRes && !stackRes.is_safe_within_ceiling && (
                  <button
                    type="button"
                    onClick={() => void applyMutexFixAndRecheck()}
                    className="inline-flex h-8 items-center gap-1.5 rounded-lg border border-[#A7F3D0] bg-[#ECFDF5] px-3 font-semibold text-[#047857] hover:bg-emerald-100"
                  >
                    <ShieldCheck className="h-3.5 w-3.5" />
                    Gắn nhóm loại trừ (Mutex) & kiểm tra lại
                  </button>
                )}
              </div>

              <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
                {stackEntries.map((ent) => (
                  <div
                    key={ent.spec.campaign_id}
                    className="rounded-lg border border-[#E6E8EC] bg-white p-3"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-[11px] font-medium text-[#475569]">
                        {ent.owner_team_vi}
                      </span>
                      <code className="rounded bg-[#F8F9FB] px-1.5 py-0.5 font-mono text-[10px] text-[#475569]">
                        {ent.mutex_group || "Chưa khóa nhóm"}
                      </code>
                    </div>
                    <div className="mt-1 font-semibold text-[#0F172A]">
                      {ent.spec.campaign_name}
                    </div>
                  </div>
                ))}
              </div>

              {stackRes && (
                <div
                  className={`rounded-lg border p-3.5 ${
                    stackRes.verdict_status === "SOLVER_TIMEOUT_UNKNOWN"
                      ? "border-[#FDE68A] bg-[#FFFBEB]"
                      : stackRes.is_safe_within_ceiling
                        ? "border-[#A7F3D0] bg-[#ECFDF5]"
                        : "border-[#FECACA] bg-[#FEF2F2]"
                  }`}
                >
                  {stackRes.is_safe_within_ceiling ? (
                    <div className="flex items-center gap-2 font-semibold text-[#047857]">
                      <CheckCircle2 className="h-4 w-4 shrink-0" />
                      <span>
                        An toàn ({stackRes.solve_time_ms} ms):{" "}
                        {stackRes.remediation_vi}
                      </span>
                    </div>
                  ) : (
                    <div className="space-y-2.5">
                      <div className="font-semibold tabular-nums text-[#B91C1C]">
                        Vượt trần trợ giá: tổng hoàn{" "}
                        {formatVnd(stackRes.combined_final_reward_vnd ?? 0)}{" "}
                        trên{" "}
                        {formatVnd(stackRes.retained_merchandise_vnd ?? 0)} hàng
                        giữ lại ({stackRes.effective_subsidy_rate_pct}% &gt;{" "}
                        {maxSubsidyPct}%
                        {stackRes.is_negative_margin_exploit
                          ? " · rủi ro mua hàng âm tiền"
                          : ""}
                        )
                      </div>
                      <div className="flex flex-wrap gap-1.5">
                        {stackRes.per_campaign_breakdown?.map((b) => (
                          <span
                            key={b.campaign_id}
                            className="rounded-md border border-[#FECACA] bg-white px-2 py-0.5 font-mono font-semibold tabular-nums text-[#0F172A]"
                          >
                            {b.owner_team_vi}: +{formatVnd(b.final_reward_vnd)}
                          </span>
                        ))}
                      </div>
                      {stackRes.witness_transactions &&
                        stackRes.witness_transactions.length > 0 && (
                          <div className="space-y-1 rounded-lg border border-[#E6E8EC] bg-white p-2.5 text-[11px] text-[#475569]">
                            {stackRes.witness_transactions.map((tx, idx) => (
                              <div
                                key={idx}
                                className="flex flex-wrap items-center gap-x-2 gap-y-0.5 tabular-nums"
                              >
                                <span className="font-semibold text-[#0F172A]">
                                  Đơn #{idx + 1}:
                                </span>
                                <span className="font-mono font-semibold text-[#0F172A]">
                                  {formatVnd(tx.gross_amount ?? 0)}
                                </span>
                                {(tx.refund_amount ?? 0) > 0 && (
                                  <span className="text-[#B91C1C]">
                                    Hoàn trả {formatVnd(tx.refund_amount ?? 0)}
                                  </span>
                                )}
                                <span>
                                  · {STATUS_LABELS[tx.status ?? "SUCCESS"]} ·{" "}
                                  {
                                    SOURCE_LABELS[
                                      tx.payment_source ?? "MOMO_WALLET"
                                    ]
                                  }{" "}
                                  ·{" "}
                                  {CATEGORY_LABELS[tx.category ?? "ECOMMERCE"]}
                                </span>
                              </div>
                            ))}
                          </div>
                        )}
                      <p className="text-[#475569]">
                        Khuyến nghị: {stackRes.remediation_vi}
                      </p>
                    </div>
                  )}
                </div>
              )}
            </div>
          )}

          {/* TAB 3: LEGACY JSON ADAPTER */}
          {mode === "LEGACY_JSON" && (
            <div className="grid grid-cols-1 gap-4 text-xs lg:grid-cols-12">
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
                      className="rounded-lg border border-[#E6E8EC] bg-white px-2.5 py-1 font-medium text-[#0F172A] hover:bg-slate-50"
                    >
                      Mẫu: {s.title_vi}
                    </button>
                  ))}
                </div>
                <textarea
                  rows={8}
                  value={rawJsonInput}
                  onChange={(e) => setRawJsonInput(e.target.value)}
                  className="w-full rounded-lg border border-[#1E293B] bg-[#0F172A] p-3 font-mono text-[11px] text-slate-100"
                />
                <button
                  type="button"
                  onClick={() => void handleConvertLegacy()}
                  disabled={busy}
                  className="inline-flex h-9 items-center rounded-lg bg-[#111827] px-3.5 font-semibold text-white hover:bg-[#1F2937] disabled:opacity-50"
                >
                  {busy
                    ? "Đang phân tích ánh xạ…"
                    : "Chuyển đổi & kiểm tra ánh xạ"}
                </button>
              </div>

              <div className="lg:col-span-6">
                {importRes ? (
                  <div className="space-y-2.5 rounded-lg border border-[#A7F3D0] bg-[#ECFDF5]/60 p-3.5">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="font-semibold text-[#047857]">
                        Chuẩn {importRes.detected_format} (
                        {importRes.field_mappings.length} trường)
                      </span>
                      <button
                        type="button"
                        onClick={() => {
                          onImportLegacyIntoStudio(
                            pairedPromise || currentPromiseText,
                            importRes.mapped_spec,
                            `Nhập tự động từ ${importRes.detected_format}`,
                          );
                          setMode("NONE");
                        }}
                        className="inline-flex h-8 items-center rounded-lg bg-[#111827] px-3 font-semibold text-white hover:bg-[#1F2937]"
                      >
                        Đẩy vào Studio kiểm duyệt →
                      </button>
                    </div>
                    <div className="max-h-44 divide-y divide-[#E6E8EC] overflow-auto rounded-lg border border-[#E6E8EC] bg-white">
                      {importRes.field_mappings.map((m, idx) => (
                        <div
                          key={`${m.source_key}-${idx}`}
                          className="flex flex-wrap items-center justify-between gap-2 px-3 py-1.5 text-[11px]"
                        >
                          <code className="font-mono font-semibold text-[#0F172A]">
                            {m.source_key}: {m.raw_value_repr}
                          </code>
                          <span className="text-[#475569]">
                            →{" "}
                            <code className="text-[#047857]">
                              {m.target_promo_ir_path}
                            </code>
                          </span>
                        </div>
                      ))}
                    </div>
                  </div>
                ) : (
                  <div className="flex h-full min-h-[160px] items-center justify-center rounded-lg border border-dashed border-[#E6E8EC] bg-white p-6 text-center text-[#94A3B8]">
                    Bấm &ldquo;Chuyển đổi &amp; kiểm tra ánh xạ&rdquo; để xem bảng đối chiếu từng trường JSON sang cấu trúc chuẩn.
                  </div>
                )}
              </div>
            </div>
          )}

          {/* TAB 4: BLAST RADIUS SIMULATOR */}
          {mode === "BLAST_RADIUS" && (
            <div className="text-xs">
              {blastRadius ? (
                <div className="space-y-3 rounded-lg border border-[#E6E8EC] bg-white p-4">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="font-semibold text-[#0F172A]">
                      {blastRadius.executive_headline_vi}
                    </span>
                    <span
                      className={`rounded-md border px-2 py-0.5 font-mono text-[11px] font-semibold ${
                        blastRadius.release_recommendation === "ALLOW_RELEASE"
                          ? "border-[#A7F3D0] bg-[#ECFDF5] text-[#047857]"
                          : "border-[#FECACA] bg-[#FEF2F2] text-[#B91C1C]"
                      }`}
                    >
                      {blastRadius.severity}
                    </span>
                  </div>

                  <dl className="grid grid-cols-1 gap-2.5 sm:grid-cols-3">
                    <div className="rounded-lg border border-[#E6E8EC] bg-[#F8F9FB] p-3">
                      <dt className="text-[11px] text-[#94A3B8]">
                        Rò rỉ ước tính / giờ
                      </dt>
                      <dd className="mt-0.5 font-mono text-base font-bold tabular-nums text-[#B91C1C]">
                        {formatVnd(
                          blastRadius.estimated_hourly_budget_leak_vnd ?? 0,
                        )}
                      </dd>
                    </div>
                    <div className="rounded-lg border border-[#E6E8EC] bg-[#F8F9FB] p-3">
                      <dt className="text-[11px] text-[#94A3B8]">
                        Thời gian cạn quỹ giả định
                      </dt>
                      <dd className="mt-0.5 font-mono text-base font-bold tabular-nums text-[#0F172A]">
                        {blastRadius.minutes_to_drain_budget != null
                          ? `${Math.round(blastRadius.minutes_to_drain_budget)} phút`
                          : "Không cạn quỹ"}
                      </dd>
                    </div>
                    <div className="rounded-lg border border-[#E6E8EC] bg-[#F8F9FB] p-3">
                      <dt className="text-[11px] text-[#94A3B8]">
                        Ngân sách giả định
                      </dt>
                      <dd className="mt-0.5 font-mono text-base font-bold tabular-nums text-[#0F172A]">
                        {formatVnd(
                          blastRadius.assumptions.campaign_budget_vnd ??
                            200000000,
                        )}
                      </dd>
                    </div>
                  </dl>

                  <p className="text-[11px] text-[#94A3B8]">
                    Mô phỏng độ nhạy trên tham số mẫu (
                    {(
                      blastRadius.assumptions.expected_orders_per_hour ?? 3000
                    ).toLocaleString("vi-VN")}{" "}
                    đơn/giờ) — dùng tham khảo mức độ ưu tiên xử lý.
                  </p>
                </div>
              ) : (
                <div className="rounded-lg border border-dashed border-[#E6E8EC] bg-white p-5 text-center text-[#94A3B8]">
                  Hãy chạy <strong>Kiểm tra ngay</strong> ở phía trên để xem ước tính phạm vi ảnh hưởng tài chính cho chiến dịch hiện tại.
                </div>
              )}
            </div>
          )}
        </div>
      )}
    </section>
  );
}
