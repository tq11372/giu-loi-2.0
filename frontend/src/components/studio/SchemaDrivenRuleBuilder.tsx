"use client";

import React, { useEffect, useState } from "react";
import { AlertCircle, Code, RotateCcw, Sliders } from "lucide-react";
import type {
  AmountBasis,
  CampaignSpec,
  ClawbackPolicy,
  ComparisonOp,
  MonetaryCapBehavior,
  OrderSequenceMode,
  PaymentSource,
  QuotaConsumptionMode,
  RewardType,
  RoundingMode,
  TimeReferenceMode,
  TxCategory,
} from "@/generated/api-types";
import {
  ALL_CATEGORIES_LIST,
  ALL_SOURCES_LIST,
  BASIS_LABELS,
  CATEGORY_LABELS,
  CLAWBACK_LABELS,
  formatMinuteOfDay,
  MONETARY_CAP_LABELS,
  ORDER_MODE_LABELS,
  QUOTA_MODE_LABELS,
  REWARD_TYPE_LABELS,
  ROUNDING_LABELS,
  SOURCE_LABELS,
  TIME_REF_LABELS,
} from "@/lib/api";

interface SchemaDrivenRuleBuilderProps {
  configSpec: CampaignSpec;
  onConfigSpecChange: (next: CampaignSpec) => void;
  configSummaryHint?: string;
}

export function SchemaDrivenRuleBuilder({
  configSpec,
  onConfigSpecChange,
  configSummaryHint,
}: SchemaDrivenRuleBuilderProps) {
  const [activeTab, setActiveTab] = useState<"VISUAL" | "JSON">("VISUAL");
  const [jsonDraft, setJsonDraft] = useState<string>(() =>
    JSON.stringify(configSpec, null, 2),
  );
  const [jsonError, setJsonError] = useState<string | null>(null);

  // Sync canonical `configSpec` -> `jsonDraft` ONLY when not actively editing invalid JSON
  useEffect(() => {
    if (activeTab === "VISUAL" || jsonError === null) {
      setJsonDraft(JSON.stringify(configSpec, null, 2));
      setJsonError(null);
    }
  }, [configSpec, activeTab, jsonError]);

  const el = configSpec.eligibility ?? {};
  const rw = configSpec.reward ?? {};
  const cp = configSpec.caps_and_lifecycle ?? {};

  const updateElig = (patch: Partial<NonNullable<CampaignSpec["eligibility"]>>) => {
    onConfigSpecChange({
      ...configSpec,
      eligibility: { ...el, ...patch },
    });
  };

  const updateReward = (patch: Partial<NonNullable<CampaignSpec["reward"]>>) => {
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
      return next.length > 0 ? next : [item]; // Require >= 1 item per PromoIR invariant
    }
    return [...base, item];
  };

  const handleJsonChange = (raw: string) => {
    setJsonDraft(raw);
    try {
      const parsed = JSON.parse(raw) as CampaignSpec;
      if (typeof parsed !== "object" || parsed === null || Array.isArray(parsed)) {
        setJsonError("JSON gốc phải là một đối tượng CampaignSpec hợp lệ.");
        return;
      }
      if (
        parsed.eligibility?.start_day !== undefined &&
        parsed.eligibility?.end_day !== undefined &&
        parsed.eligibility.end_day < parsed.eligibility.start_day
      ) {
        setJsonError("Lỗi bất biến: end_day phải lớn hơn hoặc bằng start_day.");
        return;
      }
      setJsonError(null);
      onConfigSpecChange(parsed);
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Cú pháp JSON chưa hoàn chỉnh";
      setJsonError(`Cú pháp JSON chưa hợp lệ (${msg}) — đang giữ cấu hình an toàn gần nhất.`);
    }
  };

  return (
    <div className="flex flex-col rounded-2xl border border-slate-200 bg-white shadow-sm">
      {/* Header & Bidirectional View Switcher */}
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 px-5 py-3.5">
        <div>
          <div className="flex items-center gap-2">
            <span className="inline-flex h-6 w-6 items-center justify-center rounded-md bg-emerald-600 text-xs font-bold text-white">
              2
            </span>
            <h2 className="text-sm font-bold text-slate-900">
              CẤU HÌNH HỆ THỐNG ĐANG KIỂM TRA (Rule Engine / PromoIR)
            </h2>
          </div>
          <p className="mt-0.5 text-xs text-slate-500">
            Đồng bộ 2 chiều tức thời giữa Form trực quan và mã cấu hình JSON
          </p>
        </div>

        <div className="flex items-center gap-1 rounded-lg bg-slate-100 p-1">
          <button
            type="button"
            onClick={() => setActiveTab("VISUAL")}
            className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1 text-xs font-semibold transition ${
              activeTab === "VISUAL"
                ? "bg-white text-slate-900 shadow-sm"
                : "text-slate-600 hover:text-slate-900"
            }`}
          >
            <Sliders className="h-3.5 w-3.5" /> Form Trực Quan
          </button>
          <button
            type="button"
            onClick={() => setActiveTab("JSON")}
            className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1 text-xs font-semibold transition ${
              activeTab === "JSON"
                ? "bg-white text-slate-900 shadow-sm"
                : "text-slate-600 hover:text-slate-900"
            }`}
          >
            <Code className="h-3.5 w-3.5" /> Mã JSON / PromoIR
          </button>
        </div>
      </div>

      {configSummaryHint && (
        <div className="border-b border-slate-100 bg-slate-50/80 px-5 py-2 text-xs text-slate-600">
          <strong className="text-slate-800">Ghi chú cấu hình hiện tại:</strong>{" "}
          {configSummaryHint}
        </div>
      )}

      {activeTab === "VISUAL" ? (
        <div className="max-h-[600px] space-y-4 overflow-y-auto p-4 text-xs">
          {/* Section 1: Order Sequence & Threshold */}
          <section className="rounded-xl border border-slate-200 bg-slate-50/60 p-3.5 space-y-3">
            <h3 className="font-bold uppercase tracking-wider text-slate-700">
              A. Thứ tự Đơn hàng & Ngưỡng Tối thiểu
            </h3>
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <div className="sm:col-span-2">
                <label className="mb-1 block font-semibold text-slate-700">
                  Quy tắc xét thứ tự đơn hàng
                </label>
                <select
                  value={el.order_sequence_mode ?? "ALL_QUALIFYING"}
                  onChange={(e) =>
                    updateElig({ order_sequence_mode: e.target.value as OrderSequenceMode })
                  }
                  className="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-2 text-xs font-medium text-slate-900"
                >
                  {(Object.keys(ORDER_MODE_LABELS) as OrderSequenceMode[]).map((k) => (
                    <option key={k} value={k}>
                      {ORDER_MODE_LABELS[k]}
                    </option>
                  ))}
                </select>
              </div>

              {el.order_sequence_mode === "EXACT_NTH_SUCCESSFUL_TX" && (
                <div>
                  <label className="mb-1 block font-semibold text-slate-700">
                    Đơn thành công thứ N
                  </label>
                  <input
                    type="number"
                    min={1}
                    max={5}
                    value={el.exact_nth_order ?? 1}
                    onChange={(e) =>
                      updateElig({ exact_nth_order: Math.max(1, Number(e.target.value) || 1) })
                    }
                    className="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 font-mono"
                  />
                </div>
              )}

              <div>
                <label className="mb-1 block font-semibold text-slate-700">
                  Ngưỡng tối thiểu (VNĐ)
                </label>
                <input
                  type="number"
                  step={10000}
                  min={0}
                  value={el.min_amount ?? 0}
                  onChange={(e) =>
                    updateElig({ min_amount: Math.max(0, Number(e.target.value) || 0) })
                  }
                  className="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 font-mono text-slate-900"
                />
              </div>

              <div>
                <label className="mb-1 block font-semibold text-slate-700">
                  Toán tử so sánh ngưỡng
                </label>
                <select
                  value={el.threshold_op ?? "GTE"}
                  onChange={(e) => updateElig({ threshold_op: e.target.value as ComparisonOp })}
                  className="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 font-mono text-slate-900"
                >
                  <option value="GTE">&gt;= (Từ mức ngưỡng trở lên - GTE)</option>
                  <option value="GT">&gt; (Lớn hơn hẳn ngưỡng - GT)</option>
                </select>
              </div>

              <div className="sm:col-span-2">
                <label className="mb-1 block font-semibold text-slate-700">
                  Cơ sở tiền xét ngưỡng tối thiểu
                </label>
                <select
                  value={el.threshold_basis ?? "NET_EXCL_SHIPPING"}
                  onChange={(e) =>
                    updateElig({ threshold_basis: e.target.value as AmountBasis })
                  }
                  className="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-slate-900"
                >
                  {(Object.keys(BASIS_LABELS) as AmountBasis[]).map((b) => (
                    <option key={b} value={b}>
                      {BASIS_LABELS[b]}
                    </option>
                  ))}
                </select>
              </div>
            </div>
          </section>

          {/* Section 2: Reward Formula */}
          <section className="rounded-xl border border-slate-200 bg-slate-50/60 p-3.5 space-y-3">
            <h3 className="font-bold uppercase tracking-wider text-slate-700">
              B. Công thức Tính Tiền thưởng & Làm tròn
            </h3>
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <div>
                <label className="mb-1 block font-semibold text-slate-700">
                  Loại công thức thưởng
                </label>
                <select
                  value={rw.reward_type ?? "FIXED"}
                  onChange={(e) => {
                    const nextType = e.target.value as RewardType;
                    const patch: Partial<NonNullable<CampaignSpec["reward"]>> = {
                      reward_type: nextType,
                    };
                    if (nextType === "TIERED" && (!rw.tiers || rw.tiers.length === 0)) {
                      patch.tiers = [
                        { min_amount: 200000, tier_reward_type: "FIXED", fixed_amount: 15000 },
                        { min_amount: 500000, tier_reward_type: "FIXED", fixed_amount: 45000 },
                      ];
                    }
                    updateReward(patch);
                  }}
                  className="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5"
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
                  <label className="mb-1 block font-semibold text-slate-700">
                    Số tiền hoàn cố định (VNĐ)
                  </label>
                  <input
                    type="number"
                    step={5000}
                    min={0}
                    value={rw.fixed_amount ?? 20000}
                    onChange={(e) =>
                      updateReward({ fixed_amount: Math.max(0, Number(e.target.value) || 0) })
                    }
                    className="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 font-mono"
                  />
                </div>
              )}

              {rw.reward_type === "PERCENTAGE" && (
                <>
                  <div>
                    <label className="mb-1 block font-semibold text-slate-700">
                      Tỷ lệ hoàn (% — ví dụ 10% = 1000 bps)
                    </label>
                    <input
                      type="number"
                      step={100}
                      min={0}
                      max={10000}
                      value={rw.rate_bps ?? 500}
                      onChange={(e) =>
                        updateReward({
                          rate_bps: Math.min(10000, Math.max(0, Number(e.target.value) || 0)),
                        })
                      }
                      className="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 font-mono"
                    />
                  </div>
                  <div>
                    <label className="mb-1 block font-semibold text-slate-700">
                      Trần thưởng mỗi đơn (VNĐ, trống = không trần)
                    </label>
                    <input
                      type="number"
                      step={5000}
                      min={0}
                      placeholder="Không giới hạn trần"
                      value={rw.per_tx_cap ?? ""}
                      onChange={(e) =>
                        updateReward({
                          per_tx_cap:
                            e.target.value === ""
                              ? null
                              : Math.max(0, Number(e.target.value) || 0),
                        })
                      }
                      className="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 font-mono"
                    />
                  </div>
                  <div className="sm:col-span-2">
                    <label className="mb-1 block font-semibold text-slate-700">
                      Quy tắc làm tròn VNĐ
                    </label>
                    <select
                      value={rw.rounding_mode ?? "FLOOR"}
                      onChange={(e) =>
                        updateReward({ rounding_mode: e.target.value as RoundingMode })
                      }
                      className="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5"
                    >
                      {(Object.keys(ROUNDING_LABELS) as RoundingMode[]).map((rm) => (
                        <option key={rm} value={rm}>
                          {ROUNDING_LABELS[rm]}
                        </option>
                      ))}
                    </select>
                  </div>
                </>
              )}
            </div>
          </section>

          {/* Section 3: Caps & Refund Clawback Lifecycle */}
          <section className="rounded-xl border border-slate-200 bg-slate-50/60 p-3.5 space-y-3">
            <h3 className="font-bold uppercase tracking-wider text-slate-700">
              C. Giới hạn Tích lũy & Xử lý Hoàn / Hủy Đơn
            </h3>
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <div>
                <label className="mb-1 block font-semibold text-slate-700">
                  Giới hạn lượt / ngày (trống = KGH)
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
                        e.target.value === "" ? null : Math.max(1, Number(e.target.value) || 1),
                    })
                  }
                  className="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 font-mono"
                />
              </div>

              <div>
                <label className="mb-1 block font-semibold text-slate-700">
                  Giới hạn lượt / toàn chiến dịch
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
                        e.target.value === "" ? null : Math.max(1, Number(e.target.value) || 1),
                    })
                  }
                  className="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 font-mono"
                />
              </div>

              <div>
                <label className="mb-1 block font-semibold text-slate-700">
                  Trần tổng tiền / khách (VNĐ)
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
                        e.target.value === "" ? null : Math.max(0, Number(e.target.value) || 0),
                    })
                  }
                  className="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 font-mono"
                />
              </div>

              <div>
                <label className="mb-1 block font-semibold text-slate-700">
                  Khi chạm trần tổng tiền
                </label>
                <select
                  value={cp.monetary_cap_behavior ?? "CLIP"}
                  onChange={(e) =>
                    updateCaps({ monetary_cap_behavior: e.target.value as MonetaryCapBehavior })
                  }
                  className="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5"
                >
                  {(Object.keys(MONETARY_CAP_LABELS) as MonetaryCapBehavior[]).map((m) => (
                    <option key={m} value={m}>
                      {MONETARY_CAP_LABELS[m]}
                    </option>
                  ))}
                </select>
              </div>

              <div className="sm:col-span-2">
                <label className="mb-1 block font-semibold text-slate-700">
                  Chính sách thu hồi khi khách hoàn / trả hàng
                </label>
                <select
                  value={cp.clawback_policy ?? "RECOMPUTE_ON_REMAINING"}
                  onChange={(e) =>
                    updateCaps({ clawback_policy: e.target.value as ClawbackPolicy })
                  }
                  className="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5"
                >
                  {(Object.keys(CLAWBACK_LABELS) as ClawbackPolicy[]).map((c) => (
                    <option key={c} value={c}>
                      {CLAWBACK_LABELS[c]}
                    </option>
                  ))}
                </select>
              </div>

              <div className="sm:col-span-2">
                <label className="mb-1 block font-semibold text-slate-700">
                  Cơ chế hoàn lượt dùng khi thu hồi hết thưởng
                </label>
                <select
                  value={cp.quota_consumption_mode ?? "CONSUME_ON_PAID_NO_RESTORE"}
                  onChange={(e) =>
                    updateCaps({
                      quota_consumption_mode: e.target.value as QuotaConsumptionMode,
                    })
                  }
                  className="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5"
                >
                  {(Object.keys(QUOTA_MODE_LABELS) as QuotaConsumptionMode[]).map((q) => (
                    <option key={q} value={q}>
                      {QUOTA_MODE_LABELS[q]}
                    </option>
                  ))}
                </select>
              </div>
            </div>
          </section>

          {/* Section 4: Categories, Payment Sources & Customer Flags */}
          <section className="rounded-xl border border-slate-200 bg-slate-50/60 p-3.5 space-y-3">
            <h3 className="font-bold uppercase tracking-wider text-slate-700">
              D. Phạm vi Danh mục, Nguồn tiền & Thời gian
            </h3>

            <div>
              <span className="mb-1.5 block font-semibold text-slate-700">
                Danh mục dịch vụ được phép áp dụng:
              </span>
              <div className="flex flex-wrap gap-1.5">
                {ALL_CATEGORIES_LIST.map((cat) => {
                  const active = (el.allowed_categories ?? ALL_CATEGORIES_LIST).includes(cat);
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
                      className={`rounded-md px-2.5 py-1 text-[11px] font-semibold transition ${
                        active
                          ? "bg-slate-900 text-white"
                          : "bg-white text-slate-400 line-through ring-1 ring-slate-200"
                      }`}
                    >
                      {CATEGORY_LABELS[cat]}
                    </button>
                  );
                })}
              </div>
            </div>

            <div>
              <span className="mb-1.5 block font-semibold text-slate-700">
                Nguồn tiền thanh toán hợp lệ:
              </span>
              <div className="flex flex-wrap gap-1.5">
                {ALL_SOURCES_LIST.map((src) => {
                  const active = (el.allowed_payment_sources ?? ALL_SOURCES_LIST).includes(src);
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
                      className={`rounded-md px-2.5 py-1 text-[11px] font-semibold transition ${
                        active
                          ? "bg-emerald-700 text-white"
                          : "bg-white text-slate-400 line-through ring-1 ring-slate-200"
                      }`}
                    >
                      {SOURCE_LABELS[src]}
                    </button>
                  );
                })}
              </div>
            </div>

            <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 pt-1">
              <label className="flex items-center gap-2 font-medium text-slate-700">
                <input
                  type="checkbox"
                  checked={Boolean(el.require_new_user)}
                  onChange={(e) => updateElig({ require_new_user: e.target.checked })}
                  className="rounded border-slate-300"
                />
                Chỉ áp dụng Khách hàng mới
              </label>
              <label className="flex items-center gap-2 font-medium text-slate-700">
                <input
                  type="checkbox"
                  checked={Boolean(el.require_kyc)}
                  onChange={(e) => updateElig({ require_kyc: e.target.checked })}
                  className="rounded border-slate-300"
                />
                Bắt buộc đã định danh eKYC
              </label>
              <label className="flex items-center gap-2 font-medium text-slate-700">
                <input
                  type="checkbox"
                  checked={el.allow_stacking_other_promos ?? true}
                  onChange={(e) =>
                    updateElig({ allow_stacking_other_promos: e.target.checked })
                  }
                  className="rounded border-slate-300"
                />
                Cho phép gộp cùng ưu đãi khác
              </label>
              <label className="flex items-center gap-2 font-medium text-slate-700">
                <input
                  type="checkbox"
                  checked={el.end_day_inclusive ?? true}
                  onChange={(e) => updateElig({ end_day_inclusive: e.target.checked })}
                  className="rounded border-slate-300"
                />
                Tính trọn ngày kết thúc (đến 23:59)
              </label>
            </div>

            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 pt-1">
              <div>
                <label className="mb-1 block font-semibold text-slate-700">
                  Mốc thời gian ghi nhận
                </label>
                <select
                  value={el.time_reference_mode ?? "PAID_TIME"}
                  onChange={(e) =>
                    updateElig({ time_reference_mode: e.target.value as TimeReferenceMode })
                  }
                  className="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5"
                >
                  {(Object.keys(TIME_REF_LABELS) as TimeReferenceMode[]).map((tr) => (
                    <option key={tr} value={tr}>
                      {TIME_REF_LABELS[tr]}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="mb-1 block font-semibold text-slate-700">
                  Khung giờ trong ngày:{" "}
                  <span className="font-mono text-emerald-700">
                    {formatMinuteOfDay(el.daily_window_start_minute ?? 0)} –{" "}
                    {formatMinuteOfDay(el.daily_window_end_minute ?? 1439)}
                  </span>
                </label>
                <div className="flex items-center gap-2">
                  <input
                    type="number"
                    min={0}
                    max={1439}
                    value={el.daily_window_start_minute ?? 0}
                    onChange={(e) =>
                      updateElig({
                        daily_window_start_minute: Math.min(
                          el.daily_window_end_minute ?? 1439,
                          Math.max(0, Number(e.target.value) || 0),
                        ),
                      })
                    }
                    className="w-full rounded-lg border border-slate-300 bg-white px-2 py-1.5 font-mono"
                  />
                  <span>→</span>
                  <input
                    type="number"
                    min={0}
                    max={1439}
                    value={el.daily_window_end_minute ?? 1439}
                    onChange={(e) =>
                      updateElig({
                        daily_window_end_minute: Math.max(
                          el.daily_window_start_minute ?? 0,
                          Math.min(1439, Number(e.target.value) || 0),
                        ),
                      })
                    }
                    className="w-full rounded-lg border border-slate-300 bg-white px-2 py-1.5 font-mono"
                  />
                </div>
              </div>
            </div>
          </section>
        </div>
      ) : (
        <div className="p-4">
          {jsonError && (
            <div className="mb-3 flex items-center justify-between gap-2 rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-800">
              <div className="flex items-center gap-2">
                <AlertCircle className="h-4 w-4 shrink-0 text-rose-600" />
                <span>{jsonError}</span>
              </div>
              <button
                type="button"
                onClick={() => {
                  setJsonDraft(JSON.stringify(configSpec, null, 2));
                  setJsonError(null);
                }}
                className="inline-flex shrink-0 items-center gap-1 rounded bg-white px-2 py-1 font-semibold text-slate-800 ring-1 ring-rose-300"
              >
                <RotateCcw className="h-3 w-3" /> Khôi phục
              </button>
            </div>
          )}
          <textarea
            value={jsonDraft}
            onChange={(e) => handleJsonChange(e.target.value)}
            rows={22}
            spellCheck={false}
            className="w-full rounded-xl border border-slate-800 bg-slate-950 p-4 font-mono text-xs leading-relaxed text-emerald-300 focus:outline-none focus:ring-2 focus:ring-emerald-500"
          />
        </div>
      )}
    </div>
  );
}
