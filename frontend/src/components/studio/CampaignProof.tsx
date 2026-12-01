import { ArrowDown, Sparkles } from "lucide-react";
import type { TxEvent, VerifyEquivalenceResponse } from "@/generated/api-types";
import { formatVnd } from "@/lib/api";

type Props = {
  result: VerifyEquivalenceResponse | null;
  preview: boolean;
  loading: boolean;
  message: string;
  productPromise: string;
  onTryText: () => void;
};

function paidMinute(transaction: TxEvent) {
  return (transaction.created_day ?? 0) * 1440 +
    (transaction.created_minute ?? 720) + (transaction.payment_lag_minutes ?? 0);
}

export function CampaignProof({ result, preview, loading, message, productPromise, onTryText }: Props) {
  const verification = result?.verification;
  const witness = verification?.broken_promise_witness ?? verification?.promo_exploit_witness;
  const eligibility = result?.promise_spec.eligibility;
  const needsReview = result?.promise_spec.compilation_degraded ||
    result?.config_spec.compilation_degraded ||
    Boolean(result?.promise_spec.unmodeled_clauses?.length) ||
    result?.promise_spec.clause_coverage?.some(clause => clause.tier !== "FORMALIZED");
  const showExample = Boolean(witness || preview);
  const count = witness?.transactions.length ?? 2;
  const promised = witness?.promise_trace.total_final_reward ?? 0;
  const configured = witness?.config_trace.total_final_reward ?? 20_000;
  const transactions = witness?.transactions;
  const usePaymentOrder = transactions?.every(tx => tx.status !== "CANCELLED");
  const orderedTransactions = transactions && usePaymentOrder
    ? [...transactions].sort((a, b) => paidMinute(a) - paidMinute(b))
    : transactions;
  const orders = orderedTransactions?.map((tx, index) => {
    const gross = tx.gross_amount ?? 0;
    const net = Math.max(0, gross - (tx.other_discount ?? 0));
    const basis = eligibility?.threshold_basis === "GROSS"
      ? gross
      : net + (eligibility?.threshold_basis === "NET_INCL_SHIPPING" ? tx.shipping_fee ?? 0 : 0);
    const min = eligibility?.min_amount ?? 0;
    const meets = eligibility?.threshold_op === "GT" ? basis > min : basis >= min;
    const label = usePaymentOrder ? `Thanh toán #${index + 1}` : `Đơn #${tx.tx_index ?? index + 1}`;
    return `${label} ${formatVnd(basis)}${min ? (meets ? " đạt ngưỡng" : " dưới ngưỡng") : ""}`;
  }) ?? ["Thanh toán #1 150.000đ dưới ngưỡng", "Thanh toán #2 200.000đ đạt ngưỡng"];
  const heading = showExample
    ? `${preview ? "Ví dụ lệch" : "Phát hiện lệch"} ${formatVnd(Math.abs(witness?.delta_vnd ?? 20_000))} trên ${count} giao dịch`
    : loading
      ? "Đang đối chiếu thể lệ với cấu hình…"
      : needsReview
        ? "Còn điều kiện cần người duyệt"
        : verification?.is_equivalent
          ? `Chưa thấy lệch tiền trong phạm vi ${verification.max_tx_horizon_checked} giao dịch`
          : result ? "Chưa đủ căn cứ kết luận" : "Kiểm tra chiến dịch trước khi phát hành";

  return (
    <section aria-labelledby="campaign-proof" className="rounded-2xl bg-slate-950 px-4 py-4 text-white sm:px-6 sm:py-5">
      <div className="lg:grid lg:grid-cols-[1fr_auto] lg:gap-x-8">
        <div className="min-w-0">
          <p className="text-xs font-semibold text-emerald-300">
            {preview ? "Ví dụ S09 · Đang lấy kết quả trực tiếp" : result?.input_source_mode === "PRESET_CURATED_IR" ? "Kết quả từ cấu hình mẫu" : "Duyệt chiến dịch khuyến mãi"}
          </p>
          <h1 id="campaign-proof" aria-live="polite" className="mt-1 text-xl font-bold leading-tight sm:text-3xl">{heading}</h1>
          {showExample ? (
            <p className="mt-2 text-sm leading-5 text-slate-300">{orders.join(" → ")}</p>
          ) : (
            <p className="mt-2 text-sm text-slate-300">{needsReview
              ? "Xem các điều kiện cần xác nhận trước khi phát hành."
              : result && !verification?.is_equivalent
                ? "Hãy mở kết quả để xem phạm vi cần kiểm tra thêm."
                : message}</p>
          )}
        </div>
        {showExample && (
          <dl aria-label="Số tiền hoàn trên hai cấu hình" className="mt-3 grid grid-cols-2 divide-x divide-slate-700 rounded-xl bg-slate-900 lg:mt-0 lg:min-w-64 lg:self-center">
            <div className="px-3 py-2">
              <dt className="text-xs text-slate-300">Thể lệ trả</dt>
              <dd className="text-lg font-bold tabular-nums">{formatVnd(promised)}</dd>
            </div>
            <div className="px-3 py-2">
              <dt className="text-xs text-slate-300">Cấu hình trả</dt>
              <dd className="text-lg font-bold tabular-nums text-amber-300">{formatVnd(configured)}</dd>
            </div>
          </dl>
        )}
      </div>
      <div className="mt-3 flex flex-wrap gap-2">
        {(result || preview) && (
          <a href="#hoa-don" className="inline-flex min-h-10 items-center gap-1 rounded-lg bg-emerald-300 px-3 py-2 text-xs font-bold text-slate-950 hover:bg-emerald-200">
            {showExample ? `Xem ${count} hóa đơn & vá lỗi` : "Xem kết quả đối chiếu"}
            <ArrowDown aria-hidden="true" className="h-3.5 w-3.5" />
          </a>
        )}
        <button type="button" onClick={onTryText} className="inline-flex min-h-10 items-center gap-1 rounded-lg border border-slate-500 px-3 py-2 text-xs font-bold hover:bg-slate-800">
          Thử câu gõ nhanh không dấu (AI Live)
          <Sparkles aria-hidden="true" className="h-3.5 w-3.5 text-emerald-300" />
        </button>
      </div>
      {showExample && <p className="mt-3 text-xs leading-5 text-slate-300">{productPromise}</p>}
    </section>
  );
}
