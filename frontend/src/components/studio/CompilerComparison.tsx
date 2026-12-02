import type {
  CampaignSpec,
  CompilerComparison as GrammarResult,
} from "@/generated/api-types";
import schema from "@/generated/ui-schema.json";
import {
  BANK_STATUS_LABELS,
  BASIS_LABELS,
  CATEGORY_LABELS,
  CLAWBACK_LABELS,
  formatVnd,
  MONETARY_CAP_LABELS,
  ORDER_MODE_LABELS,
  QUOTA_MODE_LABELS,
  REWARD_TYPE_LABELS,
  ROUNDING_LABELS,
  SEGMENT_LABELS,
  SOURCE_LABELS,
  TIME_REF_LABELS,
} from "@/lib/api";

export type CompileMeasurement = {
  engine: string;
  elapsedMs: number;
  providerMs?: number | null;
  grammar?: GrammarResult | null;
  spec: CampaignSpec;
};

const labels: Record<string, string> = {
  ...CATEGORY_LABELS,
  ...SOURCE_LABELS,
  ...SEGMENT_LABELS,
  ...BANK_STATUS_LABELS,
  ...ORDER_MODE_LABELS,
  ...BASIS_LABELS,
  ...REWARD_TYPE_LABELS,
  ...ROUNDING_LABELS,
  ...CLAWBACK_LABELS,
  ...QUOTA_MODE_LABELS,
  ...MONETARY_CAP_LABELS,
  ...TIME_REF_LABELS,
  GT: "Lớn hơn",
  GTE: "Từ mức này trở lên",
};

const names = Object.fromEntries(
  [
    ...Object.entries(schema.$defs.EligibilityRule.properties),
    ...Object.entries(schema.$defs.RewardFormula.properties),
    ...Object.entries(schema.$defs.CapAndLifecyclePolicy.properties),
  ].map(([key, property]) => [key, property.vi_label]),
);

function display(value: unknown, key: string): string {
  if (Array.isArray(value))
    return value.map((v) => display(v, key)).join(", ") || "Trống";
  if (value === null || value === undefined) return "Chưa quy định";
  if (typeof value === "object") return JSON.stringify(value);
  if (typeof value === "boolean") return value ? "Có" : "Không";
  if (typeof value === "number") {
    if (key === "rate_bps") return `${value / 100}%`;
    if (
      [
        "min_amount",
        "fixed_amount",
        "per_tx_cap",
        "max_total_reward_per_user",
      ].includes(key)
    )
      return formatVnd(value);
  }
  return labels[String(value)] ?? String(value);
}

function equalValues(a: unknown, b: unknown, key: string) {
  if (key.startsWith("allowed_") && Array.isArray(a) && Array.isArray(b)) {
    return (
      JSON.stringify([...a].sort()) === JSON.stringify([...b].sort())
    );
  }
  return JSON.stringify(a) === JSON.stringify(b);
}

const rewardTypesByField: Record<string, string> = {
  fixed_amount: "FIXED",
  rate_bps: "PERCENTAGE",
  tiers: "TIERED",
};

export function CompilerComparison({
  measurement,
  compact = false,
}: {
  measurement: CompileMeasurement;
  compact?: boolean;
}) {
  const { engine, elapsedMs, providerMs, grammar, spec } = measurement;
  const isCache = /^(?:db-cache|cache):/i.test(engine);
  const isFallback =
    Boolean(spec.compilation_degraded) || /fallback|degraded/i.test(engine);
  const isGrammar =
    /deterministic|grammar/i.test(engine) && !isCache && !isFallback;
  const isProvider = !isGrammar && !isFallback && !isCache;

  const differences: { key: string; before: string; after: string }[] = [];
  if (grammar && (isProvider || isCache)) {
    for (const group of [
      "eligibility",
      "reward",
      "caps_and_lifecycle",
    ] as const) {
      const baseline = grammar[`grammar_${group}`] as Record<string, unknown>;
      const actual = (spec[group] ?? {}) as Record<string, unknown>;
      for (const key of new Set([
        ...Object.keys(baseline),
        ...Object.keys(actual),
      ])) {
        const type = group === "reward" ? rewardTypesByField[key] : undefined;
        const before =
          type && baseline.reward_type !== type ? undefined : baseline[key];
        const after =
          type && actual.reward_type !== type ? undefined : actual[key];
        if (!equalValues(before, after, key)) {
          differences.push({
            key,
            before: display(before, key),
            after: display(after, key),
          });
        }
      }
    }
  }

  const source = isFallback
    ? "Chế độ dự phòng (Quy tắc)"
    : isCache
      ? `AI đã lưu · ${engine.replace(/^(?:db-cache|cache):/i, "")}`
      : isGrammar
        ? "Bộ quy tắc tiếng Việt"
        : `AI trực tiếp · ${engine}`;
  const providerTime =
    isProvider && providerMs != null
      ? ` · ${(providerMs / 1000).toLocaleString("vi-VN", { maximumFractionDigits: 2 })} giây`
      : "";

  return (
    <section
      aria-live="polite"
      className={`min-w-0 rounded-xl border p-4 text-xs ${
        isFallback
          ? "border-[#FDE68A] bg-[#FFFBEB]"
          : "border-[#E6E8EC] bg-white"
      }`}
    >
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h3 className="break-words text-[13px] font-semibold text-[#0F172A]">
          {source}
          <span className="font-normal tabular-nums text-[#475569]">
            {providerTime}
          </span>
        </h3>
        <span className="font-mono text-[11px] tabular-nums text-[#94A3B8]">
          {Math.round(elapsedMs).toLocaleString("vi-VN")} ms
        </span>
      </div>

      {isFallback && (
        <p className="mt-1.5 leading-relaxed text-[#B45309]">
          AI chưa phản hồi. Điều kiện dưới đây được trích xuất bằng quy tắc dự phòng và bắt buộc rà soát trước khi phát hành.
        </p>
      )}
      {isCache && (
        <p className="mt-1 text-[#475569]">
          Sử dụng kết quả đã xác thực từ bộ đệm cùng văn bản thể lệ.
        </p>
      )}

      {spec.reward && !compact && (
        <dl
          aria-label="Điều kiện đọc được từ thể lệ"
          className="mt-3 grid grid-cols-2 gap-2 sm:grid-cols-4"
        >
          <div className="rounded-lg border border-[#E6E8EC] bg-[#F8F9FB] px-3 py-2">
            <dt className="text-[11px] text-[#94A3B8]">Ngưỡng đơn</dt>
            <dd className="mt-0.5 font-mono text-xs font-semibold tabular-nums text-[#0F172A]">
              {display(spec.eligibility?.min_amount, "min_amount")}
            </dd>
          </div>
          <div className="rounded-lg border border-[#E6E8EC] bg-[#F8F9FB] px-3 py-2">
            <dt className="text-[11px] text-[#94A3B8]">Mức ưu đãi</dt>
            <dd className="mt-0.5 font-mono text-xs font-semibold tabular-nums text-[#0F172A]">
              {spec.reward.reward_type === "PERCENTAGE"
                ? display(spec.reward.rate_bps, "rate_bps")
                : display(
                    spec.reward.reward_type === "TIERED"
                      ? "TIERED"
                      : spec.reward.fixed_amount,
                    "fixed_amount",
                  )}
            </dd>
          </div>
          <div className="rounded-lg border border-[#E6E8EC] bg-[#F8F9FB] px-3 py-2">
            <dt className="text-[11px] text-[#94A3B8]">Trần mỗi đơn</dt>
            <dd className="mt-0.5 font-mono text-xs font-semibold tabular-nums text-[#0F172A]">
              {display(spec.reward.per_tx_cap, "per_tx_cap")}
            </dd>
          </div>
          <div className="rounded-lg border border-[#E6E8EC] bg-[#F8F9FB] px-3 py-2">
            <dt className="text-[11px] text-[#94A3B8]">Số lượt / khách</dt>
            <dd className="mt-0.5 font-mono text-xs font-semibold tabular-nums text-[#0F172A]">
              {display(
                spec.caps_and_lifecycle?.max_uses_campaign,
                "max_uses_campaign",
              )}
            </dd>
          </div>
        </dl>
      )}

      {(isProvider || isCache) && (
        <div className="mt-3 border-t border-[#E6E8EC] pt-2.5">
          {grammar ? (
            differences.length > 0 ? (
              <div className="space-y-1.5">
                <p className="font-medium text-[#475569]">
                  Phát hiện {differences.length} điểm AI hiểu khác bộ quy tắc:
                </p>
                <div className="divide-y divide-[#E6E8EC] rounded-lg border border-[#E6E8EC] bg-[#F8F9FB]">
                  {differences.map((d) => (
                    <div
                      key={d.key}
                      className="flex flex-wrap items-baseline justify-between gap-2 px-3 py-2"
                    >
                      <span className="font-medium text-[#0F172A]">
                        {names[d.key] ?? d.key}
                      </span>
                      <span className="text-[11px] tabular-nums text-[#475569]">
                        Quy tắc: <strong className="text-[#0F172A]">{d.before}</strong> · AI:{" "}
                        <strong className="text-[#BE185D]">{d.after}</strong>
                      </span>
                    </div>
                  ))}
                </div>
              </div>
            ) : (
              <p className="text-[#047857]">
                AI và bộ quy tắc thống nhất hoàn toàn các điều kiện cốt lõi.
              </p>
            )
          ) : (
            <p className="text-[#94A3B8]">
              Chưa có bảng đối chiếu quy tắc cho lần đọc này.
            </p>
          )}
        </div>
      )}
    </section>
  );
}
