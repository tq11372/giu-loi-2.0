import type { CampaignSpec, CompilerComparison as GrammarResult } from "@/generated/api-types";
import schema from "@/generated/ui-schema.json";
import { BANK_STATUS_LABELS, BASIS_LABELS, CATEGORY_LABELS, CLAWBACK_LABELS, formatVnd, MONETARY_CAP_LABELS, ORDER_MODE_LABELS, QUOTA_MODE_LABELS, REWARD_TYPE_LABELS, ROUNDING_LABELS, SEGMENT_LABELS, SOURCE_LABELS, TIME_REF_LABELS } from "@/lib/api";

export type CompileMeasurement = {
  engine: string;
  elapsedMs: number;
  providerMs?: number | null;
  grammar?: GrammarResult | null;
  spec: CampaignSpec;
};

const labels: Record<string, string> = {
  ...CATEGORY_LABELS, ...SOURCE_LABELS, ...SEGMENT_LABELS, ...BANK_STATUS_LABELS,
  ...ORDER_MODE_LABELS, ...BASIS_LABELS, ...REWARD_TYPE_LABELS, ...ROUNDING_LABELS,
  ...CLAWBACK_LABELS, ...QUOTA_MODE_LABELS, ...MONETARY_CAP_LABELS, ...TIME_REF_LABELS,
  GT: "Lớn hơn", GTE: "Từ mức này trở lên",
};
const names = Object.fromEntries([
  ...Object.entries(schema.$defs.EligibilityRule.properties),
  ...Object.entries(schema.$defs.RewardFormula.properties),
  ...Object.entries(schema.$defs.CapAndLifecyclePolicy.properties),
].map(([key, property]) => [key, property.vi_label]));

function display(value: unknown, key: string): string {
  if (Array.isArray(value)) return value.map(v => display(v, key)).join(", ") || "Trống";
  if (value === null || value === undefined) return "Chưa quy định";
  if (typeof value === "object") return JSON.stringify(value);
  if (typeof value === "boolean") return value ? "Có" : "Không";
  if (typeof value === "number") {
    if (key === "rate_bps") return `${value / 100}%`;
    if (["min_amount", "fixed_amount", "per_tx_cap", "max_total_reward_per_user"].includes(key)) return formatVnd(value);
  }
  return labels[String(value)] ?? String(value);
}

function equalValues(a: unknown, b: unknown, key: string) {
  if (key.startsWith("allowed_") && Array.isArray(a) && Array.isArray(b)) {
    return JSON.stringify([...a].sort()) === JSON.stringify([...b].sort());
  }
  return JSON.stringify(a) === JSON.stringify(b);
}

export function CompilerComparison({ measurement }: { measurement: CompileMeasurement }) {
  const { engine, elapsedMs, providerMs, grammar, spec } = measurement;
  const isCache = /cache/i.test(engine);
  const isFallback = /fallback|degraded/i.test(engine);
  const isGrammar = /deterministic|grammar/i.test(engine) && !isCache;
  const isProvider = !isGrammar && !isFallback && !isCache;
  const differences: { key: string; before: string; after: string }[] = [];
  if (grammar && (isProvider || isCache)) {
    for (const group of ["eligibility", "reward", "caps_and_lifecycle"] as const) {
      const baseline = grammar[`grammar_${group}`] as Record<string, unknown>;
      const actual = (spec[group] ?? {}) as Record<string, unknown>;
      for (const key of new Set([...Object.keys(baseline), ...Object.keys(actual)])) {
        if (!equalValues(baseline[key], actual[key], key)) {
          differences.push({ key, before: display(baseline[key], key), after: display(actual[key], key) });
        }
      }
    }
  }
  const source = isCache ? `Kết quả AI đã lưu · ${engine}` : isFallback ? "Đang dùng bộ quy tắc dự phòng" : isGrammar ? "Bộ quy tắc tiếng Việt" : engine;
  return (
    <section aria-live="polite" className={`min-w-0 rounded-xl border p-4 text-sm ${isFallback || isGrammar ? "border-amber-300 bg-amber-50" : "border-slate-200 bg-white"}`}>
      <h2 className="font-bold">{source}</h2>
      <p className="mt-1 text-xs text-slate-600">
        {isProvider && providerMs != null && `Mô hình phản hồi trong ${(providerMs / 1000).toLocaleString("vi-VN", {maximumFractionDigits: 2})} giây. `}
        Toàn bộ yêu cầu mất {Math.round(elapsedMs).toLocaleString("vi-VN")} ms.
      </p>
      {(isFallback || isGrammar) && <p className="mt-2">{isFallback ? "Lượt gọi AI không hoàn tất. Cần người duyệt trước khi phát hành." : "Lần này hệ thống dùng quy tắc tiếng Việt. Chưa có phản hồi của mô hình để so sánh."}</p>}
      {isCache && <p className="mt-2">Hệ thống dùng lại kết quả đã xác thực. Lượt này không gọi mô hình.</p>}
      {(isProvider || isCache) && (
        grammar ? differences.length > 0 ? (
          <div className="mt-3 space-y-2">
            <p>So với bộ quy tắc, {differences.length} trường có giá trị khác. Người duyệt đối chiếu từng trường với câu gốc.</p>
            <dl className="divide-y divide-slate-200">{differences.map(d => <div key={d.key} className="py-2">
              <dt className="font-semibold">{names[d.key] ?? d.key}</dt>
              <dd className="break-words text-xs">Quy tắc: {d.before} · AI: {d.after}</dd>
            </div>)}</dl>
          </div>
        ) : <p className="mt-2">AI và bộ quy tắc cho cùng điều kiện, mức thưởng và giới hạn ở câu này.</p> : <p className="mt-2">Chưa có kết quả quy tắc đối chiếu cho lần chạy này.</p>
      )}
      {spec.reward && <p className="mt-2 text-xs text-slate-700">
        Mức thưởng {spec.reward.reward_type === "PERCENTAGE" ? `${(spec.reward.rate_bps ?? 0) / 100}%` : display(spec.reward.reward_type === "TIERED" ? "TIERED" : spec.reward.fixed_amount, "fixed_amount")}
        {spec.eligibility?.min_amount != null && ` · Ngưỡng đơn ${formatVnd(spec.eligibility.min_amount)}`}
        {spec.reward.per_tx_cap != null && ` · Tối đa ${formatVnd(spec.reward.per_tx_cap)}/đơn`}
        {spec.caps_and_lifecycle?.max_uses_campaign != null && ` · ${spec.caps_and_lifecycle.max_uses_campaign} lượt/khách`}.
      </p>}
    </section>
  );
}
