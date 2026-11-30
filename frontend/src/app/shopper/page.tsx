"use client";

import React, { useEffect, useState } from "react";
import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  Plus,
  Scissors,
  ShoppingBag,
  Sparkles,
  Trash2,
  TrendingDown,
  Upload,
} from "lucide-react";
import type {
  MultiVoucherSplitResult,
  PaymentSource,
  ShopperApiResponse,
  ShoppingCartItem,
  TxCategory,
  TxEvent,
} from "@/generated/api-types";
import {
  ALL_CATEGORIES_LIST,
  ALL_SOURCES_LIST,
  api,
  CATEGORY_LABELS,
  formatVnd,
  SOURCE_LABELS,
} from "@/lib/api";

const SHOPPER_PRESETS = [
  {
    id: "preset-voucher-trap",
    label: "Bẫy trừ mã giảm Shop làm hụt ngưỡng 200k",
    tnc: "Hoàn 30.000đ cho đơn mua sắm có số tiền thực trả (sau khi trừ mã giảm phụ) đạt từ 200.000đ.",
    tx: {
      gross_amount: 205000,
      other_discount: 10000,
      shipping_fee: 0,
      category: "ECOMMERCE" as TxCategory,
      payment_source: "MOMO_WALLET" as PaymentSource,
      created_minute: 750,
      has_other_promo: false,
    },
  },
  {
    id: "preset-nonstack-conflict",
    label: "Bẫy mã giảm nhỏ 10k chặn mất hoàn tiền 30k",
    tnc: "Hoàn 30.000đ cho đơn từ 200.000đ. Không áp dụng đồng thời với chương trình khuyến mãi khác.",
    tx: {
      gross_amount: 210000,
      other_discount: 10000,
      shipping_fee: 0,
      category: "SUPERMARKET" as TxCategory,
      payment_source: "MOMO_WALLET" as PaymentSource,
      created_minute: 750,
      has_other_promo: true,
    },
  },
  {
    id: "preset-postpaid-source",
    label: "Bẫy sai nguồn tiền Ví Trả Sau & thiếu 8.000đ",
    tnc: "Hoàn 15% tối đa 40.000đ cho đơn hàng từ 200.000đ thanh toán bằng Ví Trả Sau tại Siêu thị hoặc Ẩm thực.",
    tx: {
      gross_amount: 192000,
      other_discount: 0,
      shipping_fee: 15000,
      category: "FNB" as TxCategory,
      payment_source: "MOMO_WALLET" as PaymentSource,
      created_minute: 750,
      has_other_promo: false,
    },
  },
];

const DEFAULT_SPLIT_ITEMS: ShoppingCartItem[] = [
  {
    item_id: "item-1",
    name_vi: "Tai nghe Bluetooth",
    price_vnd: 160000,
    category: "ECOMMERCE",
  },
  {
    item_id: "item-2",
    name_vi: "Bàn phím cơ mini",
    price_vnd: 210000,
    category: "ECOMMERCE",
  },
];

const DEFAULT_WALLET_VOUCHERS: string[] = [
  "Khách hàng mới: Hoàn 40.000đ cho đơn đầu tiên từ 200.000đ thanh toán bằng Ví MoMo.",
  "Ví Trả Sau: Hoàn 25.000đ cho mọi đơn hàng từ 150.000đ thanh toán bằng Ví Trả Sau.",
];

function minuteToTimeStr(minOfDay: number): string {
  const clamped = Math.max(0, Math.min(1439, Math.floor(minOfDay)));
  const hh = Math.floor(clamped / 60)
    .toString()
    .padStart(2, "0");
  const mm = (clamped % 60).toString().padStart(2, "0");
  return `${hh}:${mm}`;
}

function timeStrToMinute(val: string, fallback: number): number {
  const parts = val.split(":");
  if (parts.length !== 2) return fallback;
  const h = Number(parts[0]);
  const m = Number(parts[1]);
  if (Number.isNaN(h) || Number.isNaN(m)) return fallback;
  return Math.max(0, Math.min(1439, h * 60 + m));
}

export default function ShopperAssistantPage() {
  const [activeTab, setActiveTab] = useState<"SINGLE_CART" | "SPLIT_MULTI">(
    "SINGLE_CART",
  );
  const [promiseText, setPromiseText] = useState(SHOPPER_PRESETS[0].tnc);
  const [plannedTx, setPlannedTx] = useState<TxEvent>(SHOPPER_PRESETS[0].tx);
  const [isNewUser, setIsNewUser] = useState(true);
  const [response, setResponse] = useState<ShopperApiResponse | null>(null);
  const [isStale, setIsStale] = useState(false);
  const [loading, setLoading] = useState(false);
  const [ocrLoading, setOcrLoading] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  // Multi-Voucher & Order-Splitting State (`P7.5`)
  const [basketItems, setBasketItems] =
    useState<ShoppingCartItem[]>(DEFAULT_SPLIT_ITEMS);
  const [walletVouchers, setWalletVouchers] = useState<string[]>(
    DEFAULT_WALLET_VOUCHERS,
  );
  const [shipPerOrder, setShipPerOrder] = useState<number>(15000);
  const [allowedSplitSources, setAllowedSplitSources] =
    useState<PaymentSource[]>(ALL_SOURCES_LIST);
  const [splitResult, setSplitResult] = useState<MultiVoucherSplitResult | null>(
    null,
  );
  const [isSplitStale, setIsSplitStale] = useState(false);

  const runCheck = async (tncOverride?: string, txOverride?: TxEvent) => {
    setLoading(true);
    setErrorMsg(null);
    try {
      const res = await api.shopperCheck({
        promise_text_vi: tncOverride ?? promiseText,
        customer: {
          is_new_user: isNewUser,
          kyc_verified: true,
          linked_bank_status: "LINKED_EXISTING",
          segment: "STANDARD",
        },
        planned_tx: txOverride ?? plannedTx,
        max_topup_vnd: 200000,
      });
      setResponse(res);
      setIsStale(false);
    } catch (err) {
      setErrorMsg(
        err instanceof Error ? err.message : "Lỗi kiểm tra giỏ hàng.",
      );
    } finally {
      setLoading(false);
    }
  };

  const runSplitOptimizer = async () => {
    setLoading(true);
    setErrorMsg(null);
    try {
      const res = await api.shopperSplitOptimize({
        items: basketItems,
        voucher_texts_vi: walletVouchers.filter((v) => v.trim().length > 0),
        customer: {
          is_new_user: isNewUser,
          kyc_verified: true,
          linked_bank_status: "LINKED_EXISTING",
          segment: "STANDARD",
        },
        shipping_fee_per_order_vnd: shipPerOrder,
        checkout_minute: plannedTx.created_minute ?? 750,
        allowed_user_sources: allowedSplitSources,
      });
      setSplitResult(res);
      setIsSplitStale(false);
    } catch (err) {
      setErrorMsg(
        err instanceof Error ? err.message : "Lỗi tối ưu tách đơn đa voucher.",
      );
    } finally {
      setLoading(false);
    }
  };

  const handleScreenshotUpload = async (file: File) => {
    setOcrLoading(true);
    setErrorMsg(null);
    try {
      const dataUrl = await new Promise<string>((resolve, reject) => {
        const reader = new FileReader();
        reader.onload = () => resolve(String(reader.result || ""));
        reader.onerror = () => reject(new Error("Không đọc được file ảnh."));
        reader.readAsDataURL(file);
      });
      const out = await api.extractBanner({
        image_base64: dataUrl,
        mime_type: file.type || "image/png",
      });
      setPromiseText(out.extracted.synthesized_promise_vi);
      await runCheck(out.extracted.synthesized_promise_vi, plannedTx);
    } catch (err) {
      setErrorMsg(
        err instanceof Error
          ? err.message
          : "Lỗi đọc ảnh chụp voucher bằng Gemini Vision.",
      );
    } finally {
      setOcrLoading(false);
    }
  };

  useEffect(() => {
    void runCheck(SHOPPER_PRESETS[0].tnc, SHOPPER_PRESETS[0].tx);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const uncovered = response?.compiled_spec.unmodeled_clauses ?? [];
  const needsReview = uncovered.length > 0 || Boolean(
    response?.compiled_spec.clause_coverage?.some(clause => clause.tier === "UNMODELED" || clause.tier === "AMBIGUOUS"),
  ) || /fallback|degraded/i.test(response?.compiler_engine ?? "");
  const advice = needsReview ? null :
    response?.result.best_net_saving_advice ?? response?.result.unlock_reward_advice;

  return (
    <div className="mx-auto max-w-[1280px] space-y-6 px-4 py-6 sm:px-6">
      {/* Header & Consumer Mode Switcher */}
      <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-emerald-600 text-white">
              <ShoppingBag className="h-5 w-5" />
            </div>
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <h1 className="text-base font-extrabold text-slate-900">
                  Giả lập giỏ hàng cho QA và chăm sóc khách hàng
                </h1>
                <span className="rounded-full bg-amber-100 px-2.5 py-0.5 text-[11px] font-bold text-amber-900 ring-1 ring-amber-300">
                  Labs
                </span>
              </div>
              <p className="text-xs text-slate-500">
                Dùng đơn hàng giả lập để kiểm tra điều kiện nhận thưởng và giải thích kết quả cho khách.
              </p>
            </div>
          </div>

          <div className="flex rounded-xl bg-slate-100 p-1 text-xs font-bold">
            <button
              type="button"
              onClick={() => setActiveTab("SINGLE_CART")}
              className={`rounded-lg px-3.5 py-2 transition ${
                activeTab === "SINGLE_CART"
                  ? "bg-slate-900 text-white shadow-sm"
                  : "text-slate-600 hover:text-slate-900"
              }`}
            >
              Soi 1 Mã & Tải Ảnh Voucher
            </button>
            <button
              type="button"
              onClick={() => {
                setActiveTab("SPLIT_MULTI");
                if (!splitResult) void runSplitOptimizer();
              }}
              className={`inline-flex items-center gap-1.5 rounded-lg px-3.5 py-2 transition ${
                activeTab === "SPLIT_MULTI"
                  ? "bg-slate-900 text-white shadow-sm"
                  : "text-slate-600 hover:text-slate-900"
              }`}
            >
              <Scissors className="h-3.5 w-3.5 text-emerald-400" /> Tách Đơn vs Gộp
              Đơn (Ví Nhiều Mã)
            </button>
          </div>
        </div>

        {activeTab === "SINGLE_CART" && (
          <div className="mt-4 flex flex-wrap gap-2">
            {SHOPPER_PRESETS.map((p) => (
              <button
                key={p.id}
                type="button"
                onClick={() => {
                  setPromiseText(p.tnc);
                  setPlannedTx(p.tx);
                  void runCheck(p.tnc, p.tx);
                }}
                className="rounded-xl border border-slate-200 bg-slate-50 px-3.5 py-2 text-xs font-semibold text-slate-800 transition hover:border-slate-900 hover:bg-white"
              >
                {p.label}
              </button>
            ))}
          </div>
        )}
      </div>

      {errorMsg && (
        <div className="rounded-xl border border-rose-300 bg-rose-50 p-3 text-xs font-semibold text-rose-900">
          {errorMsg}
        </div>
      )}

      {activeTab === "SINGLE_CART" ? (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
          {/* Left Input Form */}
          <div className="space-y-4 rounded-2xl border border-slate-200 bg-white p-5 shadow-sm lg:col-span-7">
            <div>
              <div className="mb-1.5 flex flex-wrap items-center justify-between gap-2">
                <label className="text-xs font-bold uppercase tracking-wider text-slate-700">
                  1. Dán Điều khoản Ưu đãi hoặc Tải Ảnh Chụp Màn Hình Voucher
                </label>
                <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-emerald-300 bg-emerald-50 px-2.5 py-1 text-xs font-bold text-emerald-900 hover:bg-emerald-100">
                  <Upload className="h-3.5 w-3.5" />
                  {ocrLoading
                    ? "Gemini đang đọc ảnh..."
                    : "Đọc từ Ảnh Chụp Voucher"}
                  <input
                    type="file"
                    accept="image/png,image/jpeg,image/webp"
                    className="hidden"
                    onChange={(e) => {
                      const f = e.target.files?.[0];
                      if (f) void handleScreenshotUpload(f);
                    }}
                  />
                </label>
              </div>
              <textarea
                rows={3}
                value={promiseText}
                onChange={(e) => {
                  setPromiseText(e.target.value);
                  setIsStale(true);
                }}
                className="w-full rounded-xl border border-slate-200 bg-slate-50 p-3 text-sm text-slate-900 focus:border-slate-900 focus:bg-white focus:outline-none"
              />
            </div>

            <div className="border-t border-slate-100 pt-3">
              <h2 className="mb-3 text-xs font-bold uppercase tracking-wider text-slate-700">
                2. Thông tin Giỏ hàng dự kiến của bạn
              </h2>
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-3 text-xs">
                <div>
                  <label className="mb-1 block font-semibold text-slate-700">
                    Tổng tiền hàng gốc (VNĐ)
                  </label>
                  <input
                    type="number"
                    step={5000}
                    min={1000}
                    value={plannedTx.gross_amount ?? 200000}
                    onChange={(e) => {
                      setPlannedTx({
                        ...plannedTx,
                        gross_amount: Math.max(
                          1000,
                          Number(e.target.value) || 1000,
                        ),
                      });
                      setIsStale(true);
                    }}
                    className="w-full rounded-lg border border-slate-300 px-3 py-2 font-mono text-sm font-semibold"
                  />
                </div>
                <div>
                  <label className="mb-1 block font-semibold text-slate-700">
                    Mã giảm phụ / Shop (VNĐ)
                  </label>
                  <input
                    type="number"
                    step={5000}
                    min={0}
                    value={plannedTx.other_discount ?? 0}
                    onChange={(e) => {
                      setPlannedTx({
                        ...plannedTx,
                        other_discount: Math.max(
                          0,
                          Number(e.target.value) || 0,
                        ),
                      });
                      setIsStale(true);
                    }}
                    className="w-full rounded-lg border border-slate-300 px-3 py-2 font-mono text-sm font-semibold"
                  />
                </div>
                <div>
                  <label className="mb-1 block font-semibold text-slate-700">
                    Phí giao hàng (VNĐ)
                  </label>
                  <input
                    type="number"
                    step={5000}
                    min={0}
                    value={plannedTx.shipping_fee ?? 0}
                    onChange={(e) => {
                      setPlannedTx({
                        ...plannedTx,
                        shipping_fee: Math.max(0, Number(e.target.value) || 0),
                      });
                      setIsStale(true);
                    }}
                    className="w-full rounded-lg border border-slate-300 px-3 py-2 font-mono text-sm font-semibold"
                  />
                </div>
              </div>

              <div className="mt-3 grid grid-cols-1 gap-3 sm:grid-cols-2 text-xs">
                <div>
                  <label className="mb-1 block font-semibold text-slate-700">
                    Danh mục mua sắm
                  </label>
                  <select
                    value={plannedTx.category ?? "ECOMMERCE"}
                    onChange={(e) => {
                      setPlannedTx({
                        ...plannedTx,
                        category: e.target.value as TxCategory,
                      });
                      setIsStale(true);
                    }}
                    className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2"
                  >
                    {ALL_CATEGORIES_LIST.map((c) => (
                      <option key={c} value={c}>
                        {CATEGORY_LABELS[c]}
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="mb-1 block font-semibold text-slate-700">
                    Nguồn tiền đang chọn
                  </label>
                  <select
                    value={plannedTx.payment_source ?? "MOMO_WALLET"}
                    onChange={(e) => {
                      setPlannedTx({
                        ...plannedTx,
                        payment_source: e.target.value as PaymentSource,
                      });
                      setIsStale(true);
                    }}
                    className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2"
                  >
                    {ALL_SOURCES_LIST.map((s) => (
                      <option key={s} value={s}>
                        {SOURCE_LABELS[s]}
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              <div className="mt-3 flex flex-wrap items-center gap-5 text-xs">
                <label className="flex items-center gap-2 font-medium text-slate-700">
                  <input
                    type="checkbox"
                    checked={Boolean(plannedTx.has_other_promo)}
                    onChange={(e) => {
                      setPlannedTx({
                        ...plannedTx,
                        has_other_promo: e.target.checked,
                      });
                      setIsStale(true);
                    }}
                  />
                  Đang bật kèm ưu đãi khác trên ví
                </label>
                <label className="flex items-center gap-2 font-medium text-slate-700">
                  <input
                    type="checkbox"
                    checked={isNewUser}
                    onChange={(e) => {
                      setIsNewUser(e.target.checked);
                      setIsStale(true);
                    }}
                  />
                  Tôi là khách hàng mới lần đầu
                </label>
                <label className="flex items-center gap-2 font-medium text-slate-700">
                  <span>Giờ thanh toán:</span>
                  <input
                    type="time"
                    value={minuteToTimeStr(plannedTx.created_minute ?? 750)}
                    onChange={(e) => {
                      setPlannedTx({
                        ...plannedTx,
                        created_minute: timeStrToMinute(
                          e.target.value,
                          plannedTx.created_minute ?? 750,
                        ),
                      });
                      setIsStale(true);
                    }}
                    className="rounded-lg border border-slate-300 bg-white px-2 py-1 font-mono text-xs font-semibold text-slate-800"
                  />
                </label>
              </div>
            </div>

            <button
              type="button"
              onClick={() => void runCheck()}
              disabled={loading}
              className="w-full rounded-xl bg-slate-900 py-3 text-sm font-bold text-white shadow-sm transition hover:bg-slate-800 disabled:opacity-50"
            >
              {loading
                ? "Đang kiểm tra giỏ hàng…"
                : "Kiểm tra Tiền Hoàn Thực Nhận & Tối Ưu Giỏ Hàng"}
            </button>
          </div>

          {/* Right Outcome & Counterfactual Z3 Optimizer */}
          <div className="space-y-4 lg:col-span-5">
            {isStale && response && (
              <div className="flex items-center gap-2 rounded-xl border border-amber-300 bg-amber-50 p-3 text-xs font-semibold text-amber-950">
                <AlertTriangle className="h-4 w-4 shrink-0 text-amber-600" />
                <span>
                  Giỏ hàng hoặc thể lệ vừa thay đổi. Bấm{" "}
                  <strong>&ldquo;Kiểm tra Tiền Hoàn Thực Nhận&rdquo;</strong> để tính lại kết quả mới.
                </span>
              </div>
            )}
            {response && (
              <div className={isStale ? "space-y-4 opacity-70 transition" : "space-y-4 transition"}>
                <div
                  className={`rounded-2xl border-2 p-5 shadow-sm ${
                    needsReview ? "border-amber-400 bg-amber-50" : response.result.qualifies_currently
                      ? "border-emerald-400 bg-emerald-50/70"
                      : "border-rose-400 bg-rose-50/70"
                  }`}
                >
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-bold uppercase tracking-wider text-slate-600">
                      Kết quả với giỏ hàng hiện tại
                    </span>
                    {needsReview ? <strong className="text-amber-900">Cần người duyệt điều kiện</strong> : response.result.qualifies_currently ? (
                      <span className="inline-flex items-center gap-1 rounded-full bg-emerald-600 px-2.5 py-0.5 text-xs font-bold text-white">
                        <CheckCircle2 className="h-3.5 w-3.5" /> Đạt ưu đãi
                      </span>
                    ) : (
                      <span className="inline-flex items-center gap-1 rounded-full bg-rose-600 px-2.5 py-0.5 text-xs font-bold text-white">
                        <AlertTriangle className="h-3.5 w-3.5" /> Hụt ưu đãi (0đ)
                      </span>
                    )}
                  </div>

                  <div className="mt-3 flex items-baseline justify-between">
                    <div>
                      <div className="text-xs text-slate-600">
                        Tiền hoàn theo phần đã mô hình hóa
                      </div>
                      <div className="font-mono text-3xl font-extrabold text-slate-900">
                        {formatVnd(response.result.current_reward_vnd)}
                      </div>
                    </div>
                    <div className="text-right">
                      <div className="text-xs text-slate-600">
                        Thực chi dự kiến sau hoàn
                      </div>
                      <div className="font-mono text-xl font-bold text-slate-800">
                        {formatVnd(response.result.current_out_of_pocket_vnd)}
                      </div>
                    </div>
                  </div>

                  {needsReview && <div className="mt-3 text-sm text-amber-950">
                    <p>Chưa thể xác nhận quyền hưởng ưu đãi vì còn điều kiện phải kiểm tra. Chỉ dùng số tiền trên để tham khảo.</p>
                    {uncovered.map((clause, i) => <p key={i} className="mt-1">{clause}</p>)}
                  </div>}
                  {response.result.trap_warnings_vi.length > 0 && (
                    <div className="mt-4 space-y-1.5 rounded-xl bg-white/90 p-3 text-xs text-rose-900 ring-1 ring-rose-200">
                      <div className="font-bold">
                        Lý do bị chặn / Bẫy điều kiện phát hiện:
                      </div>
                      {response.result.trap_warnings_vi.map((w, i) => (
                        <div key={i} className="flex items-start gap-1.5">
                          <span>•</span>
                          <span>{w}</span>
                        </div>
                      ))}
                    </div>
                  )}
                </div>

                {advice && (
                  <div className="rounded-2xl border-2 border-slate-900 bg-slate-900 p-5 text-white shadow-md">
                    <div className="flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-emerald-400">
                      <Sparkles className="h-4 w-4" />
                      <span>Phương án cho giỏ hàng giả lập</span>
                    </div>
                    <p className="mt-2 text-sm font-semibold leading-relaxed">
                      {advice.action_summary_vi}
                    </p>

                    <div className="mt-3.5 grid grid-cols-2 gap-2.5 rounded-xl bg-slate-800 p-3 text-xs">
                      <div>
                        <span className="text-slate-400">Tiền hoàn mới:</span>
                        <div className="font-mono text-base font-bold text-emerald-400">
                          {formatVnd(advice.new_reward_vnd)}
                        </div>
                      </div>
                      <div>
                        <span className="text-slate-400">
                          Thay đổi tiền thực chi:
                        </span>
                        <div className="flex items-center gap-1 font-mono text-base font-bold text-white">
                          <TrendingDown className="h-4 w-4 text-emerald-400" />
                          {advice.net_out_of_pocket_change_vnd <= 0
                            ? `Giảm ${formatVnd(Math.abs(advice.net_out_of_pocket_change_vnd))}`
                            : `+${formatVnd(advice.net_out_of_pocket_change_vnd)}`}
                        </div>
                      </div>
                    </div>

                    <button
                      type="button"
                      onClick={() => {
                        setPlannedTx(advice.recommended_tx);
                        void runCheck(promiseText, advice.recommended_tx);
                      }}
                      className="mt-4 inline-flex w-full items-center justify-center gap-2 rounded-xl bg-emerald-500 py-2.5 text-xs font-extrabold text-slate-950 transition hover:bg-emerald-400"
                    >
                      Áp dụng phương án tối ưu này vào giỏ hàng{" "}
                      <ArrowRight className="h-4 w-4" />
                    </button>
                  </div>
                )}
              </div>
            )}
          </div>
        </div>
      ) : (
        /* TAB 2: MULTI-VOUCHER & ORDER-SPLITTING OPTIMIZER (`P7.5`) */
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
          <div className="space-y-4 rounded-2xl border border-slate-200 bg-white p-5 shadow-sm lg:col-span-7 text-xs">
            <div>
              <div className="mb-2 flex items-center justify-between">
                <h2 className="font-bold uppercase tracking-wider text-slate-700">
                  1. Danh sách món hàng cần mua (Tối đa 6 món)
                </h2>
                {basketItems.length < 6 && (
                  <button
                    type="button"
                    onClick={() => {
                      setBasketItems([
                        ...basketItems,
                        {
                          item_id: `item-${Date.now()}`,
                          name_vi: `Món hàng #${basketItems.length + 1}`,
                          price_vnd: 100000,
                          category: "ECOMMERCE",
                        },
                      ]);
                      setIsSplitStale(true);
                    }}
                    className="inline-flex items-center gap-1 rounded-lg bg-slate-100 px-2.5 py-1 font-bold text-slate-800 hover:bg-slate-200"
                  >
                    <Plus className="h-3.5 w-3.5" /> Thêm món
                  </button>
                )}
              </div>

              <div className="space-y-2">
                {basketItems.map((it, idx) => (
                  <div
                    key={it.item_id}
                    className="grid grid-cols-12 items-center gap-2 rounded-xl border border-slate-200 bg-slate-50 p-2.5"
                  >
                    <input
                      type="text"
                      value={it.name_vi}
                      onChange={(e) => {
                        const copy = [...basketItems];
                        copy[idx] = { ...it, name_vi: e.target.value };
                        setBasketItems(copy);
                        setIsSplitStale(true);
                      }}
                      className="col-span-4 rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 font-semibold"
                    />
                    <select
                      value={it.category ?? "ECOMMERCE"}
                      onChange={(e) => {
                        const copy = [...basketItems];
                        copy[idx] = {
                          ...it,
                          category: e.target.value as TxCategory,
                        };
                        setBasketItems(copy);
                        setIsSplitStale(true);
                      }}
                      className="col-span-4 rounded-lg border border-slate-300 bg-white px-2 py-1.5 text-[11px] font-medium text-slate-700"
                    >
                      {ALL_CATEGORIES_LIST.map((c) => (
                        <option key={c} value={c}>
                          {CATEGORY_LABELS[c]}
                        </option>
                      ))}
                    </select>
                    <input
                      type="number"
                      step={10000}
                      min={1000}
                      value={it.price_vnd}
                      onChange={(e) => {
                        const copy = [...basketItems];
                        copy[idx] = {
                          ...it,
                          price_vnd: Math.max(1000, Number(e.target.value) || 1000),
                        };
                        setBasketItems(copy);
                        setIsSplitStale(true);
                      }}
                      className="col-span-3 rounded-lg border border-slate-300 bg-white px-2 py-1.5 font-mono font-bold"
                    />
                    {basketItems.length > 1 && (
                      <button
                        type="button"
                        onClick={() => {
                          setBasketItems(basketItems.filter((_, i) => i !== idx));
                          setIsSplitStale(true);
                        }}
                        className="col-span-1 flex justify-center text-slate-400 hover:text-rose-600"
                      >
                        <Trash2 className="h-4 w-4" />
                      </button>
                    )}
                  </div>
                ))}
              </div>
            </div>

            <div className="border-t border-slate-100 pt-3">
              <div className="mb-2 flex items-center justify-between">
                <h2 className="font-bold uppercase tracking-wider text-slate-700">
                  2. Các Voucher đang có trong Ví Ưu Đãi của bạn
                </h2>
                {walletVouchers.length < 5 && (
                  <button
                    type="button"
                    onClick={() => {
                      setWalletVouchers([
                        ...walletVouchers,
                        "Hoàn 20.000đ cho đơn từ 150.000đ thanh toán bằng Ví MoMo.",
                      ]);
                      setIsSplitStale(true);
                    }}
                    className="inline-flex items-center gap-1 rounded-lg bg-slate-100 px-2.5 py-1 font-bold text-slate-800 hover:bg-slate-200"
                  >
                    <Plus className="h-3.5 w-3.5" /> Thêm Voucher
                  </button>
                )}
              </div>
              <div className="space-y-2">
                {walletVouchers.map((vTxt, idx) => (
                  <div key={idx} className="flex items-start gap-2">
                    <textarea
                      rows={2}
                      value={vTxt}
                      onChange={(e) => {
                        const copy = [...walletVouchers];
                        copy[idx] = e.target.value;
                        setWalletVouchers(copy);
                        setIsSplitStale(true);
                      }}
                      className="w-full rounded-xl border border-slate-200 bg-slate-50 p-2.5 text-xs text-slate-900"
                    />
                    {walletVouchers.length > 1 && (
                      <button
                        type="button"
                        onClick={() => {
                          setWalletVouchers(
                            walletVouchers.filter((_, i) => i !== idx),
                          );
                          setIsSplitStale(true);
                        }}
                        className="mt-2 text-slate-400 hover:text-rose-600"
                      >
                        <Trash2 className="h-4 w-4" />
                      </button>
                    )}
                  </div>
                ))}
              </div>
            </div>

            <div className="space-y-3 border-t border-slate-100 pt-3">
              <div>
                <div className="mb-1.5 font-bold text-slate-700">
                  3. Nguồn tiền bạn đang sở hữu (không gợi ý nguồn chưa mở):
                </div>
                <div className="flex flex-wrap gap-1.5">
                  {ALL_SOURCES_LIST.map((src) => {
                    const active = allowedSplitSources.includes(src);
                    return (
                      <button
                        key={src}
                        type="button"
                        onClick={() => {
                          const next = active
                            ? allowedSplitSources.filter((s) => s !== src)
                            : [...allowedSplitSources, src];
                          if (next.length > 0) {
                            setAllowedSplitSources(next);
                            setIsSplitStale(true);
                          }
                        }}
                        className={`rounded-lg px-2.5 py-1 text-[11px] font-bold transition ${
                          active
                            ? "bg-emerald-600 text-white"
                            : "border border-slate-300 bg-white text-slate-600 hover:bg-slate-50"
                        }`}
                      >
                        {SOURCE_LABELS[src]}
                      </button>
                    );
                  })}
                </div>
              </div>

              <div className="flex flex-wrap items-center justify-between gap-4">
                <div className="flex items-center gap-2">
                  <span className="font-bold text-slate-700">
                    Phí giao hàng mỗi đơn (VNĐ):
                  </span>
                  <input
                    type="number"
                    step={5000}
                    min={0}
                    value={shipPerOrder}
                    onChange={(e) => {
                      setShipPerOrder(Math.max(0, Number(e.target.value) || 0));
                      setIsSplitStale(true);
                    }}
                    className="w-28 rounded-lg border border-slate-300 px-2.5 py-1.5 font-mono font-bold"
                  />
                </div>

                <label className="flex items-center gap-2 font-semibold text-slate-700">
                  <input
                    type="checkbox"
                    checked={isNewUser}
                    onChange={(e) => {
                      setIsNewUser(e.target.checked);
                      setIsSplitStale(true);
                    }}
                  />
                  Khách hàng mới chưa từng đặt đơn
                </label>
              </div>
            </div>

            <button
              type="button"
              onClick={() => void runSplitOptimizer()}
              disabled={loading}
              className="w-full rounded-xl bg-slate-900 py-3 text-sm font-bold text-white shadow-sm hover:bg-slate-800"
            >
              {loading
                ? "Đang giải bài toán phân hoạch giỏ hàng & thứ tự đơn..."
                : "Tìm Phương Án Tách Đơn / Gộp Đơn Lời Nhất"}
            </button>
          </div>

          <div className="space-y-4 lg:col-span-5 text-xs">
            {isSplitStale && splitResult && (
              <div className="flex items-center gap-2 rounded-xl border border-amber-300 bg-amber-50 p-3 text-xs font-semibold text-amber-950">
                <AlertTriangle className="h-4 w-4 shrink-0 text-amber-600" />
                <span>
                  Giỏ hàng, voucher hoặc nguồn tiền vừa thay đổi. Bấm nút tối ưu bên trái để tính lại.
                </span>
              </div>
            )}
            {splitResult && (
              <div
                className={`rounded-2xl border-2 border-slate-900 bg-slate-900 p-5 text-white shadow-md space-y-4 transition ${
                  isSplitStale ? "opacity-70" : ""
                }`}
              >
                <div className="flex items-center justify-between">
                  <span className="rounded-full bg-emerald-500 px-3 py-1 font-extrabold text-slate-950">
                    {splitResult.recommended_strategy === "SPLIT_2_ORDERS"
                      ? "✂️ KHUYÊN TÁCH THÀNH 2 ĐƠN"
                      : "📦 KHUYÊN GỘP CHUNG 1 ĐƠN"}
                  </span>
                  <span className="font-mono text-emerald-300 font-bold">
                    Tổng hoàn: {formatVnd(splitResult.optimal_total_cashback_vnd)}
                  </span>
                </div>

                <p className="text-sm font-bold leading-relaxed text-white">
                  {splitResult.headline_advice_vi}
                </p>

                {splitResult.sequence_sensitivity_note_vi && (
                  <div className="rounded-xl border border-amber-400 bg-amber-950/70 p-3 font-semibold text-amber-200">
                    ⚠️ {splitResult.sequence_sensitivity_note_vi}
                  </div>
                )}

                <div className="space-y-2.5">
                  {splitResult.optimal_steps.map((st) => (
                    <div
                      key={st.order_step}
                      className="rounded-xl bg-slate-800 p-3.5 space-y-1.5"
                    >
                      <div className="flex items-center justify-between font-bold text-emerald-400">
                        <span>
                          Bước #{st.order_step}: Thanh toán bằng{" "}
                          {SOURCE_LABELS[st.recommended_payment_source]}
                        </span>
                        <span className="font-mono">
                          Hoàn +{formatVnd(st.earned_cashback_vnd)}
                        </span>
                      </div>
                      <div className="text-slate-200 font-semibold">
                        Món mua:{" "}
                        {st.items
                          .map((i) => `${i.name_vi} (${formatVnd(i.price_vnd)})`)
                          .join(" + ")}
                      </div>
                      <div className="text-slate-400">
                        Áp voucher: &ldquo;{st.applied_campaign_name}&rdquo; · Phí
                        ship: {formatVnd(st.shipping_fee_vnd)}
                      </div>
                    </div>
                  ))}
                </div>

                <div className="grid grid-cols-2 gap-2 border-t border-slate-700 pt-3">
                  <div>
                    <div className="text-slate-400">Nếu gộp 1 đơn thực chi:</div>
                    <div className="font-mono text-sm font-bold text-slate-300">
                      {formatVnd(splitResult.merged_best_out_of_pocket_vnd)}
                    </div>
                  </div>
                  <div className="text-right">
                    <div className="text-slate-400">Phương án tối ưu thực chi:</div>
                    <div className="font-mono text-base font-extrabold text-emerald-400">
                      {formatVnd(splitResult.optimal_net_out_of_pocket_vnd)}
                    </div>
                  </div>
                </div>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
