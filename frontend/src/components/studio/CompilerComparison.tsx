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

const rewardTypesByField: Record<string, string> = {
  fixed_amount: "FIXED",
  rate_bps: "PERCENTAGE",
  tiers: "TIERED",
};

export function CompilerComparison({ measurement }: { measurement: CompileMeasurement }) {
  const { engine, elapsedMs, providerMs, grammar, spec } = measurement;
  const isCache = /^(?:db-cache|cache):/i.test(engine);
  const isFallback = Boolean(spec.compilation_degraded) || /fallback|degraded/i.test(engine);
  const isGrammar = /deterministic|grammar/i.test(engine) && !isCache && !isFallback;
  const isProvider = !isGrammar && !isFallback && !isCache;
  const differences: { key: string; before: string; after: string }[] = [];
  if (grammar && (isProvider || isCache)) {
    for (const group of ["eligibility", "reward", "caps_and_lifecycle"] as const) {
      const baseline = grammar[`grammar_${group}`] as Record<string, unknown>;
      const actual = (spec[group] ?? {}) as Record<string, unknown>;
      for (const key of new Set([...Object.keys(baseline), ...Object.keys(actual)])) {
        const type = group === "reward" ? rewardTypesByField[key] : undefined;
        const before = type && baseline.reward_type !== type ? undefined : baseline[key];
        const after = type && actual.reward_type !== type ? undefined : actual[key];
        if (!equalValues(before, after, key)) {
          differences.push({ key, before: display(before, key), after: display(after, key) });
        }
      }
    }
  }
  const source = isFallback ? "Cần người duyệt · Đang dùng chế độ dự phòng"
    : isCache ? `Kết quả AI đã lưu · ${engine.replace(/^(?:db-cache|cache):/i, "")}`
    : isGrammar ? "Bộ quy tắc tiếng Việt" : engine;
  const providerTime = isProvider && providerMs != null
    ? ` · ${(providerMs / 1000).toLocaleString("vi-VN", { maximumFractionDigits: 2 })} giây` : "";
  return (
    <section aria-live="polite" className={`min-w-0 rounded-xl border p-4 text-sm ${isFallback || isGrammar ? "border-amber-300 bg-amber-50" : "border-slate-200 bg-white"}`}>
      <h2 className="break-words font-bold">{source}{providerTime}</h2>
      <p className="mt-1 text-xs text-slate-600">
        Toàn bộ yêu cầu mất {Math.round(elapsedMs).toLocaleString("vi-VN")} ms.
      </p>
      {isFallback && <p className="mt-2 font-medium text-amber-950">AI chưa đọc được thể lệ. Các điều kiện bên dưới do bộ quy tắc dự phòng trích xuất và cần được duyệt trước khi phát hành.</p>}
      {isGrammar && <p className="mt-2">Lượt này hệ thống dùng quy tắc tiếng Việt.</p>}
      {isCache && <p className="mt-2">Lượt này dùng kết quả của lần gọi AI trước.</p>}
      {spec.reward && (
        <dl aria-label="Điều kiện đọc được từ thể lệ" className="mt-3 grid grid-cols-2 gap-2 sm:grid-cols-4">
          <div className="rounded-lg border border-slate-200 bg-white/80 p-2.5">
            <dt className="text-xs text-slate-600">Ngưỡng đơn</dt>
            <dd className="font-semibold">{display(spec.eligibility?.min_amount, "min_amount")}</dd>
          </div>
          <div className="rounded-lg border border-slate-200 bg-white/80 p-2.5">
            <dt className="text-xs text-slate-600">Mức ưu đãi</dt>
            <dd className="font-semibold">{spec.reward.reward_type === "PERCENTAGE"
              ? display(spec.reward.rate_bps, "rate_bps")
              : display(spec.reward.reward_type === "TIERED" ? "TIERED" : spec.reward.fixed_amount, "fixed_amount")}</dd>
          </div>
          <div className="rounded-lg border border-slate-200 bg-white/80 p-2.5">
            <dt className="text-xs text-slate-600">Tối đa mỗi đơn</dt>
            <dd className="font-semibold">{display(spec.reward.per_tx_cap, "per_tx_cap")}</dd>
          </div>
          <div className="rounded-lg border border-slate-200 bg-white/80 p-2.5">
            <dt className="text-xs text-slate-600">Số lượt mỗi khách</dt>
            <dd className="font-semibold">{display(spec.caps_and_lifecycle?.max_uses_campaign, "max_uses_campaign")}</dd>
          </div>
        </dl>
      )}
      {(isProvider || isCache) && (
        grammar ? differences.length > 0 ? (
          <div className="mt-3 space-y-2">
            <p>So với bộ quy tắc, {differences.length} trường có giá trị khác. Người duyệt đối chiếu từng trường với câu gốc.</p>
            <dl className="divide-y divide-slate-200">{differences.map(d => <div key={d.key} className="py-2">
              <dt className="font-semibold">{names[d.key] ?? "Điều kiện bổ sung"}</dt>
              <dd className="break-words text-xs">Bộ quy tắc đọc {d.before} · AI đọc {d.after}</dd>
            </div>)}</dl>
          </div>
        ) : <p className="mt-2">AI và bộ quy tắc cho cùng điều kiện, mức thưởng và giới hạn ở câu này.</p> : <p className="mt-2">Chưa có kết quả quy tắc đối chiếu cho lần chạy này.</p>
      )}
    </section>
  );
}
