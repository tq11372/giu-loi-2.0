import type {
  CampaignSpec,
  CompilerComparison as GrammarResult,
  FieldGroundingItem,
} from "@/generated/api-types";
import schema from "@/generated/ui-schema.json";
import {
  ALL_CATEGORIES_LIST,
  BANK_STATUS_LABELS,
  BASIS_LABELS,
  CATEGORY_LABELS,
  CLAWBACK_LABELS,
  DEGRADED_REASON_LABELS,
  FIELD_ORIGIN_LABELS,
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
  degradedReason?: string | null;
  hasGroundedPayout?: boolean;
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
  const {
    engine,
    elapsedMs,
    providerMs,
    grammar,
    spec,
    degradedReason,
    hasGroundedPayout = true,
  } = measurement;
  const effectiveDegradedReason =
    degradedReason ?? spec.compilation_degraded_reason ?? null;
  const isCache = /^(?:db-cache|cache):/i.test(engine);
  const isFallback =
    Boolean(spec.compilation_degraded) || /fallback|degraded/i.test(engine);
  const isGrammar =
    /deterministic|grammar/i.test(engine) && !isCache && !isFallback;
  const isProvider = !isGrammar && !isFallback && !isCache;

  const groundingList: FieldGroundingItem[] = spec.field_grounding ?? [];
  const findGrounding = (...prefixes: string[]): FieldGroundingItem | null => {
    for (const prefix of prefixes) {
      const hit = groundingList.find(
        (g) => g.field_path === prefix || g.field_path.startsWith(`${prefix}.`),
      );
      if (hit) return hit;
    }
    return null;
  };
  const rewardGrounding = findGrounding(
    "reward.fixed_amount",
    "reward.rate_bps",
    "reward.tiers",
    "reward",
  );
  const minGrounding = findGrounding(
    "eligibility.min_amount",
    "promise_scope.max_amount_exclusive",
  );
  const capGrounding = findGrounding("reward.per_tx_cap");
  const usesGrounding = findGrounding("caps_and_lifecycle.max_uses_campaign");
  const catGrounding = findGrounding("eligibility.allowed_categories");
  const narrowedCategories =
    spec.eligibility?.allowed_categories &&
    spec.eligibility.allowed_categories.length < ALL_CATEGORIES_LIST.length
      ? spec.eligibility.allowed_categories
      : null;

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

  const originTag = (g: FieldGroundingItem | null) => {
    if (!g) return null;
    const isDefault = g.origin === "TECHNICAL_DEFAULT";
    return (
      <span
        className={`mt-1 inline-block rounded px-1.5 py-0.5 text-[10px] font-medium ${
          isDefault
            ? "bg-slate-100 text-[#64748B]"
            : g.origin === "USER_CONFIRMED"
              ? "bg-[#EEF2FF] text-[#3730A3]"
              : "bg-[#ECFDF5] text-[#047857]"
        }`}
        title={g.source_excerpt || undefined}
      >
        {FIELD_ORIGIN_LABELS[g.origin] ?? g.origin}
      </span>
    );
  };

  return (
    <section
      aria-live="polite"
      className={`animate-reveal min-w-0 rounded-xl border p-4 text-xs shadow-card sm:p-5 ${
        isFallback || !hasGroundedPayout
          ? "border-[#FDE68A] border-l-4 border-l-[#D97706] bg-gradient-to-r from-[#FFFBEB]/75 via-white to-white"
          : isProvider || isCache
            ? "border-slate-200/90 border-l-4 border-l-[#A50064] bg-white"
            : "border-slate-200/90 bg-white"
      }`}
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex min-w-0 items-center gap-2">
          <span
            className={`h-2 w-2 shrink-0 rounded-full ${
              isFallback || !hasGroundedPayout
                ? "bg-[#D97706]"
                : isProvider || isCache
                  ? "bg-[#A50064]"
                  : "bg-[#64748B]"
            }`}
          />
          <h3 className="break-words text-[13px] font-semibold tracking-[-0.01em] text-[#0F172A]">
            {source}
            <span className="font-normal tabular-nums text-[#475569]">
              {providerTime}
            </span>
          </h3>
        </div>
        <span className="rounded-md border border-slate-200/80 bg-[#F8FAFC] px-2 py-0.5 font-mono text-[11px] font-medium tabular-nums text-[#475569]">
          {Math.round(elapsedMs).toLocaleString("vi-VN")} ms
        </span>
      </div>

      {isFallback && (
        <p className="mt-2 leading-relaxed text-[#92400E]">
          {effectiveDegradedReason
            ? (DEGRADED_REASON_LABELS[effectiveDegradedReason] ??
              "AI chưa phản hồi — đang dùng bộ quy tắc dự phòng.")
            : "AI chưa phản hồi. Điều kiện dưới đây được trích xuất bằng quy tắc dự phòng và bắt buộc rà soát trước khi phát hành."}
        </p>
      )}
      {isCache && (
        <p className="mt-1.5 text-[#475569]">
          Sử dụng kết quả đã xác thực từ bộ đệm cùng văn bản thể lệ.
        </p>
      )}
      {!hasGroundedPayout && (
        <p className="mt-2.5 rounded-lg border border-[#FDE68A] bg-[#FFFBEB]/80 px-3 py-2 font-medium leading-relaxed text-[#92400E]">
          Văn bản hiện chưa chứa cam kết chi trả (mức hoàn, tỷ lệ giảm hoặc bậc ưu đãi cụ thể). Hệ thống không coi giá trị mặc định kỹ thuật là cam kết và sẽ không tự chặn phát hành. Vui lòng bổ sung thể lệ trước khi đối chiếu.
        </p>
      )}

      {spec.reward && !compact && hasGroundedPayout && (
        <dl
          aria-label="Điều kiện đọc được từ thể lệ"
          className="mt-3.5 grid grid-cols-2 gap-2 sm:grid-cols-4"
        >
          <div className="surface-inset px-3 py-2.5">
            <dt className="text-[11px] font-medium text-[#64748B]">Ngưỡng đơn</dt>
            <dd className="mt-1 font-mono text-[13px] font-semibold tabular-nums text-[#0F172A]">
              {spec.promise_scope_max_amount_exclusive != null
                ? `< ${formatVnd(spec.promise_scope_max_amount_exclusive)}`
                : display(spec.eligibility?.min_amount, "min_amount")}
            </dd>
            {originTag(minGrounding)}
          </div>
          <div className="surface-inset px-3 py-2.5">
            <dt className="text-[11px] font-medium text-[#64748B]">Mức ưu đãi</dt>
            <dd className="mt-1 font-mono text-[13px] font-semibold tabular-nums text-[#0F172A]">
              {spec.reward.reward_type === "PERCENTAGE"
                ? display(spec.reward.rate_bps, "rate_bps")
                : display(
                    spec.reward.reward_type === "TIERED"
                      ? "TIERED"
                      : spec.reward.fixed_amount,
                    "fixed_amount",
                  )}
            </dd>
            {originTag(rewardGrounding)}
          </div>
          <div className="surface-inset px-3 py-2.5">
            <dt className="text-[11px] font-medium text-[#64748B]">Trần mỗi đơn</dt>
            <dd className="mt-1 font-mono text-[13px] font-semibold tabular-nums text-[#0F172A]">
              {display(spec.reward.per_tx_cap, "per_tx_cap")}
            </dd>
            {originTag(capGrounding)}
          </div>
          <div className="surface-inset px-3 py-2.5">
            <dt className="text-[11px] font-medium text-[#64748B]">Số lượt / khách</dt>
            <dd className="mt-1 font-mono text-[13px] font-semibold tabular-nums text-[#0F172A]">
              {display(
                spec.caps_and_lifecycle?.max_uses_campaign,
                "max_uses_campaign",
              )}
            </dd>
            {originTag(usesGrounding)}
          </div>
        </dl>
      )}

      {!compact && hasGroundedPayout && (
        <div className="mt-2.5 space-y-1.5 text-[11.5px] text-[#475569]">
          {narrowedCategories && (
            <div className="surface-inset flex flex-wrap items-center gap-1.5 px-3 py-2">
              <span className="font-semibold text-[#0F172A]">Danh mục áp dụng:</span>
              <span className="rounded-md border border-[#F5CFE4] bg-[#FDF2F8] px-2 py-0.5 font-semibold text-[#A50064]">
                {narrowedCategories.map((c) => CATEGORY_LABELS[c] ?? c).join(", ")}
              </span>
              {catGrounding?.source_excerpt && (
                <span className="text-[#475569]">
                  · trích từ &ldquo;{catGrounding.source_excerpt.slice(0, 72)}
                  {catGrounding.source_excerpt.length > 72 ? "…" : ""}&rdquo;
                </span>
              )}
            </div>
          )}
          {rewardGrounding?.source_excerpt && (
            <div className="surface-inset px-3 py-2">
              <span className="font-semibold text-[#0F172A]">Đoạn nguồn cam kết: </span>
              <span className="italic text-[#334155]">
                &ldquo;{rewardGrounding.source_excerpt}&rdquo;
              </span>
            </div>
          )}
        </div>
      )}

      {(isProvider || isCache) && (
        <div className="mt-3.5 border-t border-slate-200/80 pt-3">
          {grammar ? (
            differences.length > 0 ? (
              <div className="space-y-2">
                <p className="font-semibold text-[#334155]">
                  Phát hiện {differences.length} điểm AI hiểu khác bộ quy tắc:
                </p>
                <div className="divide-y divide-slate-200/80 overflow-hidden rounded-lg border border-slate-200/90 bg-[#F8FAFC]">
                  {differences.map((d) => (
                    <div
                      key={d.key}
                      className="flex flex-wrap items-baseline justify-between gap-2 px-3 py-2"
                    >
                      <span className="font-semibold text-[#0F172A]">
                        {names[d.key] ?? d.key}
                      </span>
                      <span className="text-[11.5px] tabular-nums text-[#475569]">
                        Quy tắc: <strong className="text-[#334155]">{d.before}</strong> · AI:{" "}
                        <strong className="text-[#A50064]">{d.after}</strong>
                      </span>
                    </div>
                  ))}
                </div>
              </div>
            ) : (
              <p className="font-medium text-[#065F46]">
                AI và bộ quy tắc thống nhất hoàn toàn các điều kiện cốt lõi.
              </p>
            )
          ) : (
            <p className="text-[#64748B]">
              Chưa có bảng đối chiếu quy tắc cho lần đọc này.
            </p>
          )}
        </div>
      )}
    </section>
  );
}
