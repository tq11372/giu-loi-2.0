"use client";

import React, { useEffect, useState } from "react";
import {
  AlertCircle,
  ChevronDown,
  ChevronUp,
  Code,
  Plus,
  RotateCcw,
  SlidersHorizontal,
  Trash2,
} from "lucide-react";
import type {
  AmountBasis,
  CampaignSpec,
  ClawbackPolicy,
  ComparisonOp,
  MonetaryCapBehavior,
  OrderSequenceMode,
  QuotaConsumptionMode,
  RewardType,
  RoundingMode,
  TierBracket,
  TimeReferenceMode,
} from "@/generated/api-types";
import {
  ALL_BANK_STATUSES_LIST,
  ALL_CATEGORIES_LIST,
  ALL_SEGMENTS_LIST,
  ALL_SOURCES_LIST,
  BANK_STATUS_LABELS,
  BASIS_LABELS,
  CATEGORY_LABELS,
  CLAWBACK_LABELS,
  formatMinuteOfDay,
  MONETARY_CAP_LABELS,
  ORDER_MODE_LABELS,
  QUOTA_MODE_LABELS,
  REWARD_TYPE_LABELS,
  ROUNDING_LABELS,
  SEGMENT_LABELS,
  SOURCE_LABELS,
  TIME_REF_LABELS,
} from "@/lib/api";

function hhmmToMinute(hhmm: string, fallback: number): number {
  const parts = hhmm.split(":");
  if (parts.length !== 2) return fallback;
  const h = Number(parts[0]);
  const m = Number(parts[1]);
  if (Number.isNaN(h) || Number.isNaN(m)) return fallback;
  return Math.max(0, Math.min(1439, h * 60 + m));
}

interface SchemaDrivenRuleBuilderProps {
  configSpec: CampaignSpec;
  onConfigSpecChange: (next: CampaignSpec) => void;
  configSummaryHint?: string;
}

const INPUT_CLS =
  "h-9 w-full rounded-lg border border-slate-200/90 bg-white px-2.5 text-xs text-[#0F172A] transition focus:border-[#0F172A] focus:outline-none focus:ring-2 focus:ring-[#A50064]/15";

export function SchemaDrivenRuleBuilder({
  configSpec,
  onConfigSpecChange,
  configSummaryHint,
}: SchemaDrivenRuleBuilderProps) {
  const [activeTab, setActiveTab] = useState<"VISUAL" | "JSON">("VISUAL");
  const [advancedOpen, setAdvancedOpen] = useState(false);
  const [jsonDraft, setJsonDraft] = useState<string>(() =>
    JSON.stringify(configSpec, null, 2),
  );
  const [jsonError, setJsonError] = useState<string | null>(null);

  useEffect(() => {
    if (activeTab === "VISUAL" || jsonError === null) {
      setJsonDraft(JSON.stringify(configSpec, null, 2));
      setJsonError(null);
    }
  }, [configSpec, activeTab, jsonError]);

  const el = configSpec.eligibility ?? {};
  const rw = configSpec.reward ?? {};
  const cp = configSpec.caps_and_lifecycle ?? {};

  const updateElig = (
    patch: Partial<NonNullable<CampaignSpec["eligibility"]>>,
  ) => {
    onConfigSpecChange({
      ...configSpec,
      eligibility: { ...el, ...patch },
    });
  };

  const updateReward = (
    patch: Partial<NonNullable<CampaignSpec["reward"]>>,
  ) => {
    onConfigSpecChange({
      ...configSpec,
      reward: { ...rw, ...patch },
    });
  };

  const updateCaps = (
    patch: Partial<NonNullable<CampaignSpec["caps_and_lifecycle"]>>,
  ) => {
    onConfigSpecChange({
      ...configSpec,
      caps_and_lifecycle: { ...cp, ...patch },
    });
  };

  const toggleItemInList = <T extends string>(
    current: T[] | undefined,
    fullList: T[],
    item: T,
  ): T[] => {
    const base = current && current.length > 0 ? current : fullList;
    if (base.includes(item)) {
      const next = base.filter((x) => x !== item);
      return next.length > 0 ? next : [item];
    }
    return [...base, item];
  };

  const handleJsonChange = (raw: string) => {
    setJsonDraft(raw);
    try {
      const parsed = JSON.parse(raw) as CampaignSpec;
      if (
        typeof parsed !== "object" ||
        parsed === null ||
        Array.isArray(parsed)
      ) {
        setJsonError("JSON gốc phải là một đối tượng cấu hình hợp lệ.");
        return;
      }
      if (
        parsed.eligibility?.start_day !== undefined &&
        parsed.eligibility?.end_day !== undefined &&
        parsed.eligibility.end_day < parsed.eligibility.start_day
      ) {
        setJsonError("Ngày kết thúc phải lớn hơn hoặc bằng ngày bắt đầu.");
        return;
      }
      setJsonError(null);
      onConfigSpecChange(parsed);
    } catch (err) {
      const msg =
        err instanceof Error ? err.message : "Cú pháp JSON chưa hoàn chỉnh";
      setJsonError(
        `JSON chưa hợp lệ (${msg}) — đang giữ bản cấu hình gần nhất.`,
      );
    }
  };

  const activeCatCount = (el.allowed_categories ?? ALL_CATEGORIES_LIST).length;
  const activeSrcCount = (el.allowed_payment_sources ?? ALL_SOURCES_LIST).length;
  const isCustomTimeWindow =
    (el.daily_window_start_minute ?? 0) > 0 ||
    (el.daily_window_end_minute ?? 1439) < 1439 ||
    (el.start_day ?? 0) > 0 ||
    (el.end_day ?? 30) < 30;

  return (
    <section className="surface-card flex flex-col overflow-hidden">
      {/* Header */}
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200/80 bg-[#FAFBFC] px-4 py-3 sm:px-5">
        <div className="min-w-0">
          <h2 className="text-[13px] font-semibold tracking-[-0.01em] text-[#0F172A]">
            Cấu hình khuyến mãi hiện tại
          </h2>
        </div>

        <div className="inline-flex rounded-lg border border-slate-200/90 bg-[#F3F5F8] p-0.5 text-xs">
          <button
            type="button"
            onClick={() => setActiveTab("VISUAL")}
            className={`inline-flex items-center gap-1 rounded-md px-2.5 py-1 font-medium transition ${
              activeTab === "VISUAL"
                ? "bg-white font-semibold text-[#0F172A] shadow-sm"
                : "text-[#475569] hover:text-[#0F172A]"
            }`}
          >
            <SlidersHorizontal className="h-3 w-3" /> Trực quan
          </button>
          <button
            type="button"
            onClick={() => setActiveTab("JSON")}
            className={`inline-flex items-center gap-1 rounded-md px-2.5 py-1 font-medium transition ${
              activeTab === "JSON"
                ? "bg-white text-[#0F172A] shadow-sm"
                : "text-[#475569] hover:text-[#0F172A]"
            }`}
          >
            <Code className="h-3 w-3" /> JSON
          </button>
        </div>
      </div>

      {configSummaryHint && (
        <div className="border-b border-[#E6E8EC] bg-[#F8F9FB] px-4 py-2 text-xs leading-relaxed text-[#475569] sm:px-5">
          {configSummaryHint}
        </div>
      )}

      {activeTab === "VISUAL" ? (
        <div className="space-y-4 p-4 text-xs sm:px-5">
          {/* CORE 6 PARAMETERS — Clean Spec Summary */}
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            {/* 1. Order Sequence Mode */}
            <div className="sm:col-span-2">
              <label className="mb-1 block text-[11px] font-medium text-[#475569]">
                Quy tắc xét thứ tự đơn
              </label>
              <select
                value={el.order_sequence_mode ?? "ALL_QUALIFYING"}
                onChange={(e) =>
                  updateElig({
                    order_sequence_mode: e.target.value as OrderSequenceMode,
                  })
                }
                className={INPUT_CLS}
              >
                {(Object.keys(ORDER_MODE_LABELS) as OrderSequenceMode[]).map(
                  (k) => (
                    <option key={k} value={k}>
                      {ORDER_MODE_LABELS[k]}
                    </option>
                  ),
                )}
              </select>
            </div>

            {el.order_sequence_mode === "EXACT_NTH_SUCCESSFUL_TX" && (
              <div className="sm:col-span-2">
                <label className="mb-1 block text-[11px] font-medium text-[#475569]">
                  Đơn thành công thứ N
                </label>
                <input
                  type="number"
                  min={1}
                  max={5}
                  value={el.exact_nth_order ?? 1}
                  onChange={(e) =>
                    updateElig({
                      exact_nth_order: Math.max(1, Number(e.target.value) || 1),
                    })
                  }
                  className={`${INPUT_CLS} font-mono tabular-nums`}
                />
              </div>
            )}

            {/* 2. Threshold Amount + Op */}
            <div>
              <label className="mb-1 block text-[11px] font-medium text-[#475569]">
                Ngưỡng đơn tối thiểu (VNĐ)
              </label>
              <div className="flex gap-1.5">
                <select
                  aria-label="Toán tử so sánh ngưỡng"
                  title="Từ mức ngưỡng trở lên (≥) hoặc lớn hơn hẳn (>)"
                  value={el.threshold_op ?? "GTE"}
                  onChange={(e) =>
                    updateElig({ threshold_op: e.target.value as ComparisonOp })
                  }
                  className="h-9 w-16 shrink-0 rounded-lg border border-[#E6E8EC] bg-[#F8F9FB] px-2 font-mono text-xs font-semibold text-[#0F172A] focus:border-[#111827] focus:outline-none"
                >
                  <option value="GTE">&ge;</option>
                  <option value="GT">&gt;</option>
                </select>
                <input
                  type="number"
                  step={10000}
                  min={0}
                  value={el.min_amount ?? 0}
                  onChange={(e) =>
                    updateElig({
                      min_amount: Math.max(0, Number(e.target.value) || 0),
                    })
                  }
                  className={`${INPUT_CLS} text-right font-mono font-medium tabular-nums`}
                />
              </div>
            </div>

            {/* 3. Reward Type & Value */}
            <div>
              <label className="mb-1 block text-[11px] font-medium text-[#475569]">
                Công thức thưởng
              </label>
              <select
                value={rw.reward_type ?? "FIXED"}
                onChange={(e) => {
                  const nextType = e.target.value as RewardType;
                  const patch: Partial<NonNullable<CampaignSpec["reward"]>> = {
                    reward_type: nextType,
                  };
                  if (
                    nextType === "TIERED" &&
                    (!rw.tiers || rw.tiers.length === 0)
                  ) {
                    patch.tiers = [
                      {
                        min_amount: 200000,
                        tier_reward_type: "FIXED",
                        fixed_amount: 15000,
                      },
                      {
                        min_amount: 500000,
                        tier_reward_type: "FIXED",
                        fixed_amount: 45000,
                      },
                    ];
                  }
                  updateReward(patch);
                }}
                className={INPUT_CLS}
              >
                {(Object.keys(REWARD_TYPE_LABELS) as RewardType[]).map((rt) => (
                  <option key={rt} value={rt}>
                    {REWARD_TYPE_LABELS[rt]}
                  </option>
                ))}
              </select>
            </div>

            {rw.reward_type === "FIXED" && (
              <div>
                <label className="mb-1 block text-[11px] font-medium text-[#475569]">
                  Mức hoàn cố định (VNĐ)
                </label>
                <input
                  type="number"
                  step={5000}
                  min={0}
                  value={rw.fixed_amount ?? 20000}
                  onChange={(e) =>
                    updateReward({
                      fixed_amount: Math.max(0, Number(e.target.value) || 0),
                    })
                  }
                  className={`${INPUT_CLS} text-right font-mono font-medium tabular-nums`}
                />
              </div>
            )}

            {rw.reward_type === "PERCENTAGE" && (
              <div>
                <label className="mb-1 block text-[11px] font-medium text-[#475569]">
                  Tỷ lệ hoàn (%)
                </label>
                <input
                  type="number"
                  step={0.5}
                  min={0}
                  max={100}
                  value={(rw.rate_bps ?? 500) / 100}
                  onChange={(e) => {
                    const pctVal = Math.min(
                      100,
                      Math.max(0, Number(e.target.value) || 0),
                    );
                    updateReward({ rate_bps: Math.round(pctVal * 100) });
                  }}
                  className={`${INPUT_CLS} text-right font-mono font-medium tabular-nums`}
                />
              </div>
            )}

            {/* 4. Per-Tx Cap */}
            <div>
              <label className="mb-1 block text-[11px] font-medium text-[#475569]">
                Trần mỗi đơn (VNĐ)
              </label>
              <input
                type="number"
                step={5000}
                min={0}
                placeholder="Không giới hạn"
                value={rw.per_tx_cap ?? ""}
                onChange={(e) =>
                  updateReward({
                    per_tx_cap:
                      e.target.value === ""
                        ? null
                        : Math.max(0, Number(e.target.value) || 0),
                  })
                }
                className={`${INPUT_CLS} text-right font-mono font-medium tabular-nums`}
              />
            </div>

            {/* 5. Campaign Usage Cap */}
            <div>
              <label className="mb-1 block text-[11px] font-medium text-[#475569]">
                Số lượt / chương trình
              </label>
              <input
                type="number"
                min={1}
                max={50}
                placeholder="Không giới hạn"
                value={cp.max_uses_campaign ?? ""}
                onChange={(e) =>
                  updateCaps({
                    max_uses_campaign:
                      e.target.value === ""
                        ? null
                        : Math.max(1, Number(e.target.value) || 1),
                  })
                }
                className={`${INPUT_CLS} text-right font-mono font-medium tabular-nums`}
              />
            </div>

            {/* 6. Total Reward Cap per User */}
            <div>
              <label className="mb-1 block text-[11px] font-medium text-[#475569]">
                Trần tổng / khách (VNĐ)
              </label>
              <input
                type="number"
                step={10000}
                min={0}
                placeholder="Không giới hạn"
                value={cp.max_total_reward_per_user ?? ""}
                onChange={(e) =>
                  updateCaps({
                    max_total_reward_per_user:
                      e.target.value === ""
                        ? null
                        : Math.max(0, Number(e.target.value) || 0),
                  })
                }
                className={`${INPUT_CLS} text-right font-mono font-medium tabular-nums`}
              />
            </div>
          </div>

          {/* Tiered Brackets (shown directly when TIERED is active) */}
          {rw.reward_type === "TIERED" && (
            <div className="space-y-2 rounded-lg border border-[#E6E8EC] bg-[#F8F9FB] p-3">
              <div className="flex items-center justify-between">
                <span className="text-[11px] font-semibold text-[#0F172A]">
                  Các bậc thưởng lũy tiến
                </span>
                {(rw.tiers ?? []).length < 6 && (
                  <button
                    type="button"
                    onClick={() => {
                      const cur = rw.tiers ?? [];
                      const lastMin =
                        cur.length > 0 ? cur[cur.length - 1].min_amount : 100000;
                      const nextTier: TierBracket = {
                        min_amount: lastMin + 200000,
                        tier_reward_type: "FIXED",
                        fixed_amount: 30000,
                      };
                      updateReward({ tiers: [...cur, nextTier] });
                    }}
                    className="inline-flex items-center gap-1 rounded-md border border-[#E6E8EC] bg-white px-2 py-0.5 text-[11px] font-medium text-[#0F172A] hover:bg-slate-50"
                  >
                    <Plus className="h-3 w-3" /> Thêm bậc
                  </button>
                )}
              </div>
              {(rw.tiers ?? []).map((tier, tIdx) => (
                <div
                  key={tIdx}
                  className="grid grid-cols-12 items-center gap-2"
                >
                  <div className="col-span-5">
                    <label className="mb-0.5 block text-[10px] text-[#94A3B8]">
                      Đơn từ (VNĐ)
                    </label>
                    <input
                      type="number"
                      step={50000}
                      min={0}
                      value={tier.min_amount}
                      onChange={(e) => {
                        const copy = [...(rw.tiers ?? [])];
                        copy[tIdx] = {
                          ...tier,
                          min_amount: Math.max(0, Number(e.target.value) || 0),
                        };
                        copy.sort((a, b) => a.min_amount - b.min_amount);
                        updateReward({ tiers: copy });
                      }}
                      className="h-8 w-full rounded-md border border-[#E6E8EC] bg-white px-2 text-right font-mono text-xs tabular-nums"
                    />
                  </div>
                  <div className="col-span-6">
                    <label className="mb-0.5 block text-[10px] text-[#94A3B8]">
                      {tier.tier_reward_type === "PERCENTAGE"
                        ? "Hoàn (%)"
                        : "Hoàn cố định (VNĐ)"}
                    </label>
                    {tier.tier_reward_type === "PERCENTAGE" ? (
                      <input
                        type="number"
                        step={0.5}
                        min={0}
                        max={100}
                        value={(tier.rate_bps ?? 0) / 100}
                        onChange={(e) => {
                          const copy = [...(rw.tiers ?? [])];
                          copy[tIdx] = {
                            ...tier,
                            rate_bps: Math.round(
                              Math.min(
                                100,
                                Math.max(0, Number(e.target.value) || 0),
                              ) * 100,
                            ),
                          };
                          updateReward({ tiers: copy });
                        }}
                        className="h-8 w-full rounded-md border border-[#E6E8EC] bg-white px-2 text-right font-mono text-xs tabular-nums"
                      />
                    ) : (
                      <input
                        type="number"
                        step={5000}
                        min={0}
                        value={tier.fixed_amount ?? 0}
                        onChange={(e) => {
                          const copy = [...(rw.tiers ?? [])];
                          copy[tIdx] = {
                            ...tier,
                            fixed_amount: Math.max(
                              0,
                              Number(e.target.value) || 0,
                            ),
                          };
                          updateReward({ tiers: copy });
                        }}
                        className="h-8 w-full rounded-md border border-[#E6E8EC] bg-white px-2 text-right font-mono text-xs tabular-nums"
                      />
                    )}
                  </div>
                  <div className="col-span-1 pt-4 text-center">
                    {(rw.tiers ?? []).length > 1 && (
                      <button
                        type="button"
                        onClick={() =>
                          updateReward({
                            tiers: (rw.tiers ?? []).filter(
                              (_, idx) => idx !== tIdx,
                            ),
                          })
                        }
                        className="text-[#94A3B8] hover:text-[#B91C1C]"
                        title="Xóa bậc"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    )}
                  </div>
                </div>
              ))}
            </div>
          )}

          {/* Compact Scope Summary + Progressive Disclosure Toggle */}
          <div className="border-t border-[#E6E8EC] pt-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex flex-wrap items-center gap-x-2.5 gap-y-1 text-[11px] text-[#475569]">
                <span className="tabular-nums">
                  {activeCatCount}/{ALL_CATEGORIES_LIST.length} danh mục
                </span>
                <span className="text-[#CBD5E1]">·</span>
                <span className="tabular-nums">
                  {activeSrcCount}/{ALL_SOURCES_LIST.length} nguồn tiền
                </span>
                {isCustomTimeWindow && (
                  <>
                    <span className="text-[#CBD5E1]">·</span>
                    <span className="font-mono tabular-nums">
                      {formatMinuteOfDay(el.daily_window_start_minute ?? 0)}–
                      {formatMinuteOfDay(el.daily_window_end_minute ?? 1439)}
                    </span>
                  </>
                )}
              </div>

              <button
                type="button"
                onClick={() => setAdvancedOpen((prev) => !prev)}
                aria-expanded={advancedOpen}
                className="inline-flex items-center gap-1 rounded-md px-2 py-1 text-xs font-medium text-[#475569] transition hover:bg-[#F8F9FB] hover:text-[#0F172A]"
              >
                Tùy chỉnh nâng cao (14 trường)
                {advancedOpen ? (
                  <ChevronUp className="h-3.5 w-3.5" />
                ) : (
                  <ChevronDown className="h-3.5 w-3.5" />
                )}
              </button>
            </div>

            {advancedOpen && (
              <div className="mt-3 space-y-4 rounded-lg border border-[#E6E8EC] bg-[#F8F9FB]/60 p-3.5">
                {/* Basis, Rounding, Daily Cap, Clawback */}
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                  <div className="sm:col-span-2">
                    <label className="mb-1 block text-[11px] font-medium text-[#475569]">
                      Cơ sở tiền xét ngưỡng tối thiểu
                    </label>
                    <select
                      value={el.threshold_basis ?? "NET_EXCL_SHIPPING"}
                      onChange={(e) =>
                        updateElig({
                          threshold_basis: e.target.value as AmountBasis,
                        })
                      }
                      className={INPUT_CLS}
                    >
                      {(Object.keys(BASIS_LABELS) as AmountBasis[]).map((b) => (
                        <option key={b} value={b}>
                          {BASIS_LABELS[b]}
                        </option>
                      ))}
                    </select>
                  </div>

                  {rw.reward_type === "PERCENTAGE" && (
                    <>
                      <div>
                        <label className="mb-1 block text-[11px] font-medium text-[#475569]">
                          Cơ sở tiền để nhân %
                        </label>
                        <select
                          value={rw.reward_basis ?? "NET_EXCL_SHIPPING"}
                          onChange={(e) =>
                            updateReward({
                              reward_basis: e.target.value as AmountBasis,
                            })
                          }
                          className={INPUT_CLS}
                        >
                          {(Object.keys(BASIS_LABELS) as AmountBasis[]).map(
                            (b) => (
                              <option key={b} value={b}>
                                {BASIS_LABELS[b]}
                              </option>
                            ),
                          )}
                        </select>
                      </div>
                      <div>
                        <label className="mb-1 block text-[11px] font-medium text-[#475569]">
                          Quy tắc làm tròn VNĐ
                        </label>
                        <select
                          value={rw.rounding_mode ?? "FLOOR"}
                          onChange={(e) =>
                            updateReward({
                              rounding_mode: e.target.value as RoundingMode,
                            })
                          }
                          className={INPUT_CLS}
                        >
                          {(Object.keys(ROUNDING_LABELS) as RoundingMode[]).map(
                            (rm) => (
                              <option key={rm} value={rm}>
                                {ROUNDING_LABELS[rm]}
                              </option>
                            ),
                          )}
                        </select>
                      </div>
                    </>
                  )}

                  <div>
                    <label className="mb-1 block text-[11px] font-medium text-[#475569]">
                      Giới hạn lượt / ngày
                    </label>
                    <input
                      type="number"
                      min={1}
                      max={20}
                      placeholder="Không giới hạn"
                      value={cp.max_uses_per_day ?? ""}
                      onChange={(e) =>
                        updateCaps({
                          max_uses_per_day:
                            e.target.value === ""
                              ? null
                              : Math.max(1, Number(e.target.value) || 1),
                        })
                      }
                      className={`${INPUT_CLS} text-right font-mono tabular-nums`}
                    />
                  </div>

                  <div>
                    <label className="mb-1 block text-[11px] font-medium text-[#475569]">
                      Khi chạm trần tổng tiền
                    </label>
                    <select
                      value={cp.monetary_cap_behavior ?? "CLIP"}
                      onChange={(e) =>
                        updateCaps({
                          monetary_cap_behavior: e.target
                            .value as MonetaryCapBehavior,
                        })
                      }
                      className={INPUT_CLS}
                    >
                      {(
                        Object.keys(
                          MONETARY_CAP_LABELS,
                        ) as MonetaryCapBehavior[]
                      ).map((m) => (
                        <option key={m} value={m}>
                          {MONETARY_CAP_LABELS[m]}
                        </option>
                      ))}
                    </select>
                  </div>

                  <div className="sm:col-span-2">
                    <label className="mb-1 block text-[11px] font-medium text-[#475569]">
                      Chính sách thu hồi khi hoàn / trả hàng
                    </label>
                    <select
                      value={cp.clawback_policy ?? "RECOMPUTE_ON_REMAINING"}
                      onChange={(e) =>
                        updateCaps({
                          clawback_policy: e.target.value as ClawbackPolicy,
                        })
                      }
                      className={INPUT_CLS}
                    >
                      {(Object.keys(CLAWBACK_LABELS) as ClawbackPolicy[]).map(
                        (c) => (
                          <option key={c} value={c}>
                            {CLAWBACK_LABELS[c]}
                          </option>
                        ),
                      )}
                    </select>
                  </div>

                  <div className="sm:col-span-2">
                    <label className="mb-1 block text-[11px] font-medium text-[#475569]">
                      Cơ chế hoàn lượt dùng khi thu hồi hết thưởng
                    </label>
                    <select
                      value={
                        cp.quota_consumption_mode ?? "CONSUME_ON_PAID_NO_RESTORE"
                      }
                      onChange={(e) =>
                        updateCaps({
                          quota_consumption_mode: e.target
                            .value as QuotaConsumptionMode,
                        })
                      }
                      className={INPUT_CLS}
                    >
                      {(
                        Object.keys(QUOTA_MODE_LABELS) as QuotaConsumptionMode[]
                      ).map((q) => (
                        <option key={q} value={q}>
                          {QUOTA_MODE_LABELS[q]}
                        </option>
                      ))}
                    </select>
                  </div>
                </div>

                {/* Scope Chip Toggles */}
                <div className="space-y-3 border-t border-[#E6E8EC] pt-3">
                  <div>
                    <span className="mb-1.5 block text-[11px] font-medium text-[#475569]">
                      Danh mục áp dụng
                    </span>
                    <div className="flex flex-wrap gap-1.5">
                      {ALL_CATEGORIES_LIST.map((cat) => {
                        const active = (
                          el.allowed_categories ?? ALL_CATEGORIES_LIST
                        ).includes(cat);
                        return (
                          <button
                            key={cat}
                            type="button"
                            onClick={() =>
                              updateElig({
                                allowed_categories: toggleItemInList(
                                  el.allowed_categories,
                                  ALL_CATEGORIES_LIST,
                                  cat,
                                ),
                              })
                            }
                            className={`rounded-md border px-2 py-1 text-[11px] font-medium transition ${
                              active
                                ? "border-[#111827] bg-[#111827] text-white"
                                : "border-[#E6E8EC] bg-white text-[#94A3B8] line-through hover:text-[#475569]"
                            }`}
                          >
                            {CATEGORY_LABELS[cat]}
                          </button>
                        );
                      })}
                    </div>
                  </div>

                  <div>
                    <span className="mb-1.5 block text-[11px] font-medium text-[#475569]">
                      Nguồn tiền thanh toán
                    </span>
                    <div className="flex flex-wrap gap-1.5">
                      {ALL_SOURCES_LIST.map((src) => {
                        const active = (
                          el.allowed_payment_sources ?? ALL_SOURCES_LIST
                        ).includes(src);
                        return (
                          <button
                            key={src}
                            type="button"
                            onClick={() =>
                              updateElig({
                                allowed_payment_sources: toggleItemInList(
                                  el.allowed_payment_sources,
                                  ALL_SOURCES_LIST,
                                  src,
                                ),
                              })
                            }
                            className={`rounded-md border px-2 py-1 text-[11px] font-medium transition ${
                              active
                                ? "border-[#111827] bg-[#111827] text-white"
                                : "border-[#E6E8EC] bg-white text-[#94A3B8] line-through hover:text-[#475569]"
                            }`}
                          >
                            {SOURCE_LABELS[src]}
                          </button>
                        );
                      })}
                    </div>
                  </div>

                  <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                    <div>
                      <span className="mb-1.5 block text-[11px] font-medium text-[#475569]">
                        Phân khúc khách hàng
                      </span>
                      <div className="flex flex-wrap gap-1.5">
                        {ALL_SEGMENTS_LIST.map((seg) => {
                          const active = (
                            el.allowed_segments ?? ALL_SEGMENTS_LIST
                          ).includes(seg);
                          return (
                            <button
                              key={seg}
                              type="button"
                              onClick={() =>
                                updateElig({
                                  allowed_segments: toggleItemInList(
                                    el.allowed_segments,
                                    ALL_SEGMENTS_LIST,
                                    seg,
                                  ),
                                })
                              }
                              className={`rounded-md border px-2 py-1 text-[11px] font-medium transition ${
                                active
                                  ? "border-[#111827] bg-[#111827] text-white"
                                  : "border-[#E6E8EC] bg-white text-[#94A3B8] line-through"
                              }`}
                            >
                              {SEGMENT_LABELS[seg]}
                            </button>
                          );
                        })}
                      </div>
                    </div>

                    <div>
                      <span className="mb-1.5 block text-[11px] font-medium text-[#475569]">
                        Trạng thái liên kết ngân hàng
                      </span>
                      <div className="flex flex-wrap gap-1.5">
                        {ALL_BANK_STATUSES_LIST.map((bk) => {
                          const active = (
                            el.allowed_linked_bank_statuses ??
                            ALL_BANK_STATUSES_LIST
                          ).includes(bk);
                          return (
                            <button
                              key={bk}
                              type="button"
                              onClick={() =>
                                updateElig({
                                  allowed_linked_bank_statuses:
                                    toggleItemInList(
                                      el.allowed_linked_bank_statuses,
                                      ALL_BANK_STATUSES_LIST,
                                      bk,
                                    ),
                                })
                              }
                              className={`rounded-md border px-2 py-1 text-[11px] font-medium transition ${
                                active
                                  ? "border-[#111827] bg-[#111827] text-white"
                                  : "border-[#E6E8EC] bg-white text-[#94A3B8] line-through"
                              }`}
                            >
                              {BANK_STATUS_LABELS[bk]}
                            </button>
                          );
                        })}
                      </div>
                    </div>
                  </div>
                </div>

                {/* Boolean Flags & Time Window */}
                <div className="space-y-3 border-t border-[#E6E8EC] pt-3">
                  <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                    <label className="flex items-center gap-2 text-[#0F172A]">
                      <input
                        type="checkbox"
                        checked={Boolean(el.require_new_user)}
                        onChange={(e) =>
                          updateElig({ require_new_user: e.target.checked })
                        }
                        className="rounded border-slate-300"
                      />
                      Chỉ khách hàng mới
                    </label>
                    <label className="flex items-center gap-2 text-[#0F172A]">
                      <input
                        type="checkbox"
                        checked={Boolean(el.require_kyc)}
                        onChange={(e) =>
                          updateElig({ require_kyc: e.target.checked })
                        }
                        className="rounded border-slate-300"
                      />
                      Bắt buộc đã eKYC
                    </label>
                    <label className="flex items-center gap-2 text-[#0F172A]">
                      <input
                        type="checkbox"
                        checked={Boolean(el.require_partner_whitelist)}
                        onChange={(e) =>
                          updateElig({
                            require_partner_whitelist: e.target.checked,
                          })
                        }
                        className="rounded border-slate-300"
                      />
                      Chỉ đối tác chỉ định
                    </label>
                    <label className="flex items-center gap-2 text-[#0F172A]">
                      <input
                        type="checkbox"
                        checked={el.allow_stacking_other_promos ?? true}
                        onChange={(e) =>
                          updateElig({
                            allow_stacking_other_promos: e.target.checked,
                          })
                        }
                        className="rounded border-slate-300"
                      />
                      Cho phép gộp ưu đãi khác
                    </label>
                    <label className="flex items-center gap-2 text-[#0F172A] sm:col-span-2">
                      <input
                        type="checkbox"
                        checked={el.end_day_inclusive ?? true}
                        onChange={(e) =>
                          updateElig({ end_day_inclusive: e.target.checked })
                        }
                        className="rounded border-slate-300"
                      />
                      Tính trọn ngày kết thúc (đến 23:59)
                    </label>
                  </div>

                  <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                    <div>
                      <label className="mb-1 block text-[11px] font-medium text-[#475569]">
                        Mốc thời gian ghi nhận
                      </label>
                      <select
                        value={el.time_reference_mode ?? "PAID_TIME"}
                        onChange={(e) =>
                          updateElig({
                            time_reference_mode: e.target
                              .value as TimeReferenceMode,
                          })
                        }
                        className={INPUT_CLS}
                      >
                        {(
                          Object.keys(TIME_REF_LABELS) as TimeReferenceMode[]
                        ).map((tr) => (
                          <option key={tr} value={tr}>
                            {TIME_REF_LABELS[tr]}
                          </option>
                        ))}
                      </select>
                    </div>
                    <div>
                      <label className="mb-1 block text-[11px] font-medium text-[#475569]">
                        Khung ngày hiệu lực (0–30)
                      </label>
                      <div className="flex items-center gap-1.5">
                        <input
                          type="number"
                          min={0}
                          max={30}
                          value={el.start_day ?? 0}
                          onChange={(e) => {
                            const sd = Math.min(
                              30,
                              Math.max(0, Number(e.target.value) || 0),
                            );
                            updateElig({
                              start_day: sd,
                              end_day: Math.max(sd, el.end_day ?? 30),
                            });
                          }}
                          className={`${INPUT_CLS} text-right font-mono tabular-nums`}
                          aria-label="Ngày bắt đầu"
                        />
                        <span className="text-[#94A3B8]">–</span>
                        <input
                          type="number"
                          min={el.start_day ?? 0}
                          max={30}
                          value={el.end_day ?? 30}
                          onChange={(e) =>
                            updateElig({
                              end_day: Math.max(
                                el.start_day ?? 0,
                                Math.min(30, Number(e.target.value) || 0),
                              ),
                            })
                          }
                          className={`${INPUT_CLS} text-right font-mono tabular-nums`}
                          aria-label="Ngày kết thúc"
                        />
                      </div>
                    </div>
                    <div className="sm:col-span-2">
                      <label className="mb-1 block text-[11px] font-medium text-[#475569]">
                        Khung giờ trong ngày:{" "}
                        <span className="font-mono font-semibold tabular-nums text-[#0F172A]">
                          {formatMinuteOfDay(el.daily_window_start_minute ?? 0)}{" "}
                          –{" "}
                          {formatMinuteOfDay(el.daily_window_end_minute ?? 1439)}
                        </span>
                      </label>
                      <div className="flex items-center gap-1.5">
                        <input
                          type="time"
                          value={formatMinuteOfDay(
                            el.daily_window_start_minute ?? 0,
                          )}
                          onChange={(e) => {
                            const nextStart = hhmmToMinute(
                              e.target.value,
                              el.daily_window_start_minute ?? 0,
                            );
                            updateElig({
                              daily_window_start_minute: Math.min(
                                el.daily_window_end_minute ?? 1439,
                                nextStart,
                              ),
                            });
                          }}
                          className={`${INPUT_CLS} font-mono tabular-nums`}
                          aria-label="Giờ bắt đầu"
                        />
                        <span className="text-[#94A3B8]">–</span>
                        <input
                          type="time"
                          value={formatMinuteOfDay(
                            el.daily_window_end_minute ?? 1439,
                          )}
                          onChange={(e) => {
                            const nextEnd = hhmmToMinute(
                              e.target.value,
                              el.daily_window_end_minute ?? 1439,
                            );
                            updateElig({
                              daily_window_end_minute: Math.max(
                                el.daily_window_start_minute ?? 0,
                                nextEnd,
                              ),
                            });
                          }}
                          className={`${INPUT_CLS} font-mono tabular-nums`}
                          aria-label="Giờ kết thúc"
                        />
                      </div>
                    </div>
                  </div>
                </div>
              </div>
            )}
          </div>
        </div>
      ) : (
        <div className="p-4 sm:px-5">
          {jsonError && (
            <div className="mb-3 flex items-center justify-between gap-2 rounded-lg border border-[#FECACA] bg-[#FEF2F2] px-3 py-2 text-xs text-[#B91C1C]">
              <div className="flex items-center gap-2">
                <AlertCircle className="h-4 w-4 shrink-0" />
                <span>{jsonError}</span>
              </div>
              <button
                type="button"
                onClick={() => {
                  setJsonDraft(JSON.stringify(configSpec, null, 2));
                  setJsonError(null);
                }}
                className="inline-flex shrink-0 items-center gap-1 rounded-md border border-[#FECACA] bg-white px-2 py-1 font-medium text-[#0F172A]"
              >
                <RotateCcw className="h-3 w-3" /> Khôi phục
              </button>
            </div>
          )}
          <textarea
            value={jsonDraft}
            onChange={(e) => handleJsonChange(e.target.value)}
            rows={18}
            spellCheck={false}
            aria-label="Cấu hình JSON thô"
            className="w-full rounded-lg border border-[#1E293B] bg-[#0F172A] p-3.5 font-mono text-[11.5px] leading-relaxed text-slate-100 focus:outline-none focus:ring-2 focus:ring-[#D82D8B]/40"
          />
        </div>
      )}
    </section>
  );
}
