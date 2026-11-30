import type { VerifyEquivalenceResponse } from "@/generated/api-types";
import { formatVnd } from "@/lib/api";

type Props = {
  result: VerifyEquivalenceResponse | null;
  loading: boolean;
  message: string;
  onTryText: () => void;
};

export function CampaignProof({ result, loading, message, onTryText }: Props) {
  const verification = result?.verification;
  const witness = verification?.broken_promise_witness ?? verification?.promo_exploit_witness;
  const eligibility = result?.promise_spec.eligibility;
  const count = witness?.transactions.length ?? 0;
  const heading = witness
    ? `Phát hiện lệch ${formatVnd(Math.abs(witness.delta_vnd))} trên ${count} giao dịch`
    : loading
      ? "Đang đối chiếu thể lệ với cấu hình…"
      : verification?.is_equivalent
        ? `Chưa thấy lệch tiền trong phạm vi ${verification.max_tx_horizon_checked} giao dịch`
        : result ? "Chưa đủ căn cứ kết luận" : "Kiểm tra chiến dịch trước khi phát hành";

  return (
    <section aria-labelledby="campaign-proof" className="rounded-2xl bg-slate-950 px-4 py-4 text-white sm:px-6 sm:py-5">
      <p className="text-xs font-semibold text-emerald-300">
        {result?.input_source_mode === "PRESET_CURATED_IR" ? "Kết quả từ cấu hình mẫu" : "Đối chiếu tiền hoàn"}
      </p>
      <h1 id="campaign-proof" aria-live="polite" className="mt-1 text-xl font-bold leading-tight sm:text-3xl">{heading}</h1>
      {witness ? (
        <div className="mt-2 text-sm leading-5">
          <p className="text-slate-300">{witness.transactions.map((tx, index) => {
            const gross = tx.gross_amount ?? 0;
            const net = Math.max(0, gross - (tx.other_discount ?? 0));
            let basis = net;
            if (eligibility?.threshold_basis === "GROSS") basis = gross;
            if (eligibility?.threshold_basis === "NET_INCL_SHIPPING") basis = net + (tx.shipping_fee ?? 0);
            const min = eligibility?.min_amount;
            const meets = eligibility?.threshold_op === "GT" ? basis > (min ?? 0) : basis >= (min ?? 0);
            const note = min ? (meets ? "đạt ngưỡng" : "dưới ngưỡng") : "";
            return `Đơn #${index + 1}: ${formatVnd(basis)} ${note}`.trim();
          }).join(" → ")}</p>
          <p className="mt-1">Thể lệ trả <strong>{formatVnd(witness.promise_trace.total_final_reward)}</strong> · Cấu hình trả <strong>{formatVnd(witness.config_trace.total_final_reward)}</strong>.</p>
        </div>
      ) : (
        <p className="mt-2 text-sm text-slate-300">{result ? (result.verification.soundness_notice_vi || "Xem phạm vi đã kiểm tra và quyết định của người duyệt bên dưới.") : message}</p>
      )}
      <div className="mt-3 flex flex-wrap gap-2">
        {result && <a href="#hoa-don" className="rounded-lg bg-emerald-300 px-3 py-2 text-xs font-bold text-slate-950">{witness ? `Xem ${count} hóa đơn & vá lỗi ↓` : "Xem kết quả đối chiếu ↓"}</a>}
        <button type="button" onClick={onTryText} className="rounded-lg border border-slate-500 px-3 py-2 text-xs font-bold hover:bg-slate-800">Thử câu gõ nhanh không dấu (AI Live)</button>
      </div>
    </section>
  );
}
