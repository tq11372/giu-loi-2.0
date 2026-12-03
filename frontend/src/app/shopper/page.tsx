"use client";

import React, { useEffect, useState } from "react";
import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  Plus,
  Scissors,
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
    label: "Bẫy trừ mã Shop làm hụt ngưỡng 200K",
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
    label: "Mã giảm 10K chặn mất hoàn 30K",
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
    label: "Sai nguồn tiền Ví Trả Sau & thiếu 8K",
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

const INPUT_CLS =
  "h-9 w-full rounded-lg border border-slate-200/90 bg-white px-3 text-xs text-[#0F172A] transition focus:border-[#0F172A] focus:outline-none focus:ring-2 focus:ring-[#A50064]/15";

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

  const [basketItems, setBasketItems] =
    useState<ShoppingCartItem[]>(DEFAULT_SPLIT_ITEMS);
  const [walletVouchers, setWalletVouchers] = useState<string[]>(
    DEFAULT_WALLET_VOUCHERS,
  );
  const [shipPerOrder, setShipPerOrder] = useState<number>(15000);
  const [allowedSplitSources, setAllowedSplitSources] =
    useState<PaymentSource[]>(ALL_SOURCES_LIST);
  const [splitResult, setSplitResult] =
    useState<MultiVoucherSplitResult | null>(null);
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
        err instanceof Error ? err.message : "Lỗi tối ưu tách đơn đa ưu đãi.",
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
          : "Lỗi đọc ảnh chụp ưu đãi bằng AI thị giác.",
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
  const needsReview =
    uncovered.length > 0 ||
    Boolean(
      response?.compiled_spec.clause_coverage?.some(
        (clause) =>
          clause.tier === "UNMODELED" || clause.tier === "AMBIGUOUS",
      ),
    ) ||
    /fallback|degraded/i.test(response?.compiler_engine ?? "");
  const advice = needsReview
    ? null
    : (response?.result.best_net_saving_advice ??
      response?.result.unlock_reward_advice);

  return (
    <div className="mx-auto max-w-[1380px] space-y-4 px-3 py-4 sm:px-6 sm:py-5">
      {/* Top Unified Header & Mode Switcher */}
      <div className="cmd-bar flex flex-wrap items-center justify-between gap-3 p-4 sm:px-5">
        <div>
          <h1 className="text-lg font-bold tracking-[-0.02em] text-[#0F172A]">
            Góc khách hàng & tối ưu giỏ hàng
          </h1>
          <p className="mt-0.5 text-xs text-[#475569]">
            Kiểm tra điều kiện nhận hoàn tiền thực tế, phát hiện bẫy hụt ngưỡng và tìm cách thanh toán tiết kiệm nhất.
          </p>
        </div>

        <div className="inline-flex rounded-lg border border-slate-200/90 bg-[#F3F5F8] p-0.5 text-xs">
          <button
            type="button"
            onClick={() => setActiveTab("SINGLE_CART")}
            className={`rounded-md px-3 py-1.5 font-semibold transition ${
              activeTab === "SINGLE_CART"
                ? "bg-[#0F172A] text-white shadow-sm"
                : "text-[#475569] hover:text-[#0F172A]"
            }`}
          >
            Kiểm tra 1 ưu đãi
          </button>
          <button
            type="button"
            onClick={() => {
              setActiveTab("SPLIT_MULTI");
              if (!splitResult) void runSplitOptimizer();
            }}
            className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 font-semibold transition ${
              activeTab === "SPLIT_MULTI"
                ? "bg-[#0F172A] text-white shadow-sm"
                : "text-[#475569] hover:text-[#0F172A]"
            }`}
          >
            <Scissors className="h-3.5 w-3.5 text-[#F472B6]" />
            Tách đơn & nhiều mã
          </button>
        </div>
      </div>

      {/* Quick Presets for Single Cart */}
      {activeTab === "SINGLE_CART" && (
        <div className="flex flex-wrap items-center gap-1.5">
          <span className="text-[11px] font-semibold text-[#64748B]">
            Tình huống mẫu:
          </span>
          {SHOPPER_PRESETS.map((p) => (
            <button
              key={p.id}
              type="button"
              onClick={() => {
                setPromiseText(p.tnc);
                setPlannedTx(p.tx);
                void runCheck(p.tnc, p.tx);
              }}
              className="rounded-lg border border-slate-200/90 bg-white px-3 py-1.5 text-xs font-medium text-[#334155] shadow-[0_1px_1px_rgba(15,23,42,0.03)] transition hover:border-[#A50064]/40 hover:bg-[#FDF2F8]/40 hover:text-[#A50064]"
            >
              {p.label}
            </button>
          ))}
        </div>
      )}

      {errorMsg && (
        <div
          role="alert"
          className="rounded-xl border border-[#FECACA] bg-[#FEF2F2] px-4 py-3 text-xs font-medium text-[#B91C1C]"
        >
          {errorMsg}
        </div>
      )}

      {activeTab === "SINGLE_CART" ? (
        <div className="grid grid-cols-1 items-start gap-4 lg:grid-cols-12">
          {/* Left: Checkout & Policy Input Card */}
          <div className="surface-card space-y-4 p-4 sm:p-5 lg:col-span-7">
            <div>
              <div className="mb-1.5 flex flex-wrap items-center justify-between gap-2">
                <label className="text-xs font-semibold text-[#0F172A]">
                  1. Điều khoản ưu đãi
                </label>
                <label className="inline-flex h-7 cursor-pointer items-center gap-1.5 rounded-lg border border-[#E6E8EC] bg-[#F8F9FB] px-2.5 text-[11px] font-medium text-[#0F172A] transition hover:bg-white">
                  <Upload className="h-3 w-3 text-[#D82D8B]" />
                  {ocrLoading ? "Đang đọc ảnh…" : "Đọc từ ảnh chụp ưu đãi"}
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
                className="w-full rounded-lg border border-[#E6E8EC] bg-[#F8F9FB] p-3 text-xs leading-relaxed text-[#0F172A] focus:border-[#111827] focus:bg-white focus:outline-none focus:ring-2 focus:ring-[#111827]/10"
              />
            </div>

            <div className="border-t border-[#E6E8EC] pt-4">
              <h2 className="mb-3 text-xs font-semibold text-[#0F172A]">
                2. Thông tin giỏ hàng dự kiến
              </h2>
              <div className="grid grid-cols-1 gap-3 text-xs sm:grid-cols-3">
                <div>
                  <label className="mb-1 block text-[11px] font-medium text-[#475569]">
                    Tiền hàng gốc (VNĐ)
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
                    className={`${INPUT_CLS} text-right font-mono font-semibold tabular-nums`}
                  />
                </div>
                <div>
                  <label className="mb-1 block text-[11px] font-medium text-[#475569]">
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
                    className={`${INPUT_CLS} text-right font-mono font-semibold tabular-nums`}
                  />
                </div>
                <div>
                  <label className="mb-1 block text-[11px] font-medium text-[#475569]">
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
                    className={`${INPUT_CLS} text-right font-mono font-semibold tabular-nums`}
                  />
                </div>
              </div>

              <div className="mt-3 grid grid-cols-1 gap-3 text-xs sm:grid-cols-2">
                <div>
                  <label className="mb-1 block text-[11px] font-medium text-[#475569]">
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
                    className={INPUT_CLS}
                  >
                    {ALL_CATEGORIES_LIST.map((c) => (
                      <option key={c} value={c}>
                        {CATEGORY_LABELS[c]}
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="mb-1 block text-[11px] font-medium text-[#475569]">
                    Nguồn tiền thanh toán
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
                    className={INPUT_CLS}
                  >
                    {ALL_SOURCES_LIST.map((s) => (
                      <option key={s} value={s}>
                        {SOURCE_LABELS[s]}
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              <div className="mt-3.5 flex flex-wrap items-center gap-x-5 gap-y-2 text-xs text-[#475569]">
                <label className="flex cursor-pointer items-center gap-2">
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
                  Đang dùng kèm ưu đãi khác
                </label>
                <label className="flex cursor-pointer items-center gap-2">
                  <input
                    type="checkbox"
                    checked={isNewUser}
                    onChange={(e) => {
                      setIsNewUser(e.target.checked);
                      setIsStale(true);
                    }}
                  />
                  Khách hàng mới
                </label>
                <label className="flex items-center gap-2">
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
                    className="h-8 rounded-lg border border-[#E6E8EC] bg-white px-2 font-mono text-xs tabular-nums text-[#0F172A]"
                  />
                </label>
              </div>
            </div>

            <button
              type="button"
              onClick={() => void runCheck()}
              disabled={loading}
              className="inline-flex h-10 w-full items-center justify-center rounded-lg bg-[#111827] text-xs font-semibold text-white transition hover:bg-[#1F2937] disabled:opacity-50"
            >
              {loading
                ? "Đang kiểm tra giỏ hàng…"
                : "Kiểm tra tiền hoàn & tìm phương án tối ưu"}
            </button>
          </div>

          {/* Right: Checkout Receipt Summary & Optimization Advice */}
          <div className="space-y-4 lg:col-span-5">
            {isStale && response && (
              <div className="flex items-center gap-2 rounded-xl border border-[#FDE68A] bg-[#FFFBEB] px-3.5 py-2.5 text-xs font-medium text-[#B45309]">
                <AlertTriangle className="h-4 w-4 shrink-0" />
                <span>
                  Giỏ hàng vừa thay đổi — bấm nút kiểm tra bên trái để cập nhật số tiền mới.
                </span>
              </div>
            )}

            {response && (
              <div
                className={`space-y-4 transition ${isStale ? "opacity-65" : ""}`}
              >
                {/* Current Basket Outcome Card */}
                <div
                  className={`rounded-xl border p-5 shadow-[0_1px_2px_rgba(16,24,40,0.04)] ${
                    needsReview
                      ? "border-[#FDE68A] bg-[#FFFBEB]"
                      : response.result.qualifies_currently
                        ? "border-[#A7F3D0] bg-[#ECFDF5]"
                        : "border-[#FECACA] bg-[#FEF2F2]"
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-xs font-medium text-[#475569]">
                      Giỏ hàng hiện tại
                    </span>
                    {needsReview ? (
                      <span className="rounded-md border border-[#FDE68A] bg-white px-2 py-0.5 text-[11px] font-semibold text-[#B45309]">
                        Cần duyệt thêm điều kiện
                      </span>
                    ) : response.result.qualifies_currently ? (
                      <span className="inline-flex items-center gap-1 rounded-md border border-[#A7F3D0] bg-white px-2 py-0.5 text-[11px] font-semibold text-[#047857]">
                        <CheckCircle2 className="h-3.5 w-3.5" /> Đủ điều kiện
                      </span>
                    ) : (
                      <span className="inline-flex items-center gap-1 rounded-md border border-[#FECACA] bg-white px-2 py-0.5 text-[11px] font-semibold text-[#B91C1C]">
                        <AlertTriangle className="h-3.5 w-3.5" /> Chưa đạt ưu đãi
                      </span>
                    )}
                  </div>

                  <div className="mt-4 flex items-end justify-between gap-4">
                    <div>
                      <div className="text-[11px] text-[#475569]">
                        Tiền hoàn nhận được
                      </div>
                      <div className="mt-0.5 font-mono text-3xl font-bold tracking-tight tabular-nums text-[#0F172A]">
                        {formatVnd(response.result.current_reward_vnd)}
                      </div>
                    </div>
                    <div className="text-right">
                      <div className="text-[11px] text-[#475569]">
                        Thực chi sau hoàn
                      </div>
                      <div className="mt-0.5 font-mono text-lg font-semibold tabular-nums text-[#0F172A]">
                        {formatVnd(response.result.current_out_of_pocket_vnd)}
                      </div>
                    </div>
                  </div>

                  {needsReview && (
                    <div className="mt-3 rounded-lg border border-[#FDE68A] bg-white/80 p-3 text-xs text-[#B45309]">
                      <p className="font-medium">
                        Còn điều kiện ngoài cấu hình cần xác nhận thủ công.
                      </p>
                      {uncovered.map((clause, i) => (
                        <p key={i} className="mt-1 text-[#475569]">
                          • {clause}
                        </p>
                      ))}
                    </div>
                  )}

                  {response.result.trap_warnings_vi.length > 0 && (
                    <div className="mt-3.5 space-y-1 rounded-lg border border-[#FECACA] bg-white/90 p-3 text-xs text-[#B91C1C]">
                      <div className="font-semibold">Lý do chưa nhận được ưu đãi:</div>
                      {response.result.trap_warnings_vi.map((w, i) => (
                        <div key={i} className="flex items-start gap-1.5">
                          <span>•</span>
                          <span>{w}</span>
                        </div>
                      ))}
                    </div>
                  )}
                </div>

                {/* Optimal Adjustment Card */}
                {advice && (
                  <div className="surface-card overflow-hidden">
                    <div className="border-b border-[#E6E8EC] bg-[#F8F9FB] px-5 py-3">
                      <div className="flex items-center gap-1.5 text-xs font-semibold text-[#0F172A]">
                        <Sparkles className="h-3.5 w-3.5 text-[#D82D8B]" />
                        <span>Gợi ý điều chỉnh tối ưu</span>
                      </div>
                    </div>
                    <div className="space-y-4 p-5">
                      <p className="text-sm font-medium leading-relaxed text-[#0F172A]">
                        {advice.action_summary_vi}
                      </p>

                      <dl className="grid grid-cols-2 gap-3 rounded-lg border border-[#E6E8EC] bg-[#F8F9FB] p-3 text-xs">
                        <div>
                          <dt className="text-[11px] text-[#94A3B8]">
                            Tiền hoàn mới
                          </dt>
                          <dd className="mt-0.5 font-mono text-lg font-bold tabular-nums text-[#047857]">
                            {formatVnd(advice.new_reward_vnd)}
                          </dd>
                        </div>
                        <div className="text-right">
                          <dt className="text-[11px] text-[#94A3B8]">
                            Chênh lệch thực chi
                          </dt>
                          <dd className="mt-0.5 inline-flex items-center gap-1 font-mono text-lg font-bold tabular-nums text-[#0F172A]">
                            {advice.net_out_of_pocket_change_vnd <= 0 && (
                              <TrendingDown className="h-4 w-4 text-[#047857]" />
                            )}
                            {advice.net_out_of_pocket_change_vnd <= 0
                              ? `Tiết kiệm ${formatVnd(Math.abs(advice.net_out_of_pocket_change_vnd))}`
                              : `+${formatVnd(advice.net_out_of_pocket_change_vnd)}`}
                          </dd>
                        </div>
                      </dl>

                      <button
                        type="button"
                        onClick={() => {
                          setPlannedTx(advice.recommended_tx);
                          void runCheck(promiseText, advice.recommended_tx);
                        }}
                        className="inline-flex h-9 w-full items-center justify-center gap-1.5 rounded-lg bg-[#111827] text-xs font-semibold text-white transition hover:bg-[#1F2937]"
                      >
                        Áp dụng phương án này vào giỏ hàng
                        <ArrowRight className="h-3.5 w-3.5" />
                      </button>
                    </div>
                  </div>
                )}
              </div>
            )}
          </div>
        </div>
      ) : (
        /* TAB 2: MULTI-VOUCHER ORDER SPLITTING */
        <div className="grid grid-cols-1 items-start gap-4 lg:grid-cols-12">
          <div className="surface-card space-y-4 p-4 text-xs sm:p-5 lg:col-span-7">
            <div>
              <div className="mb-2 flex items-center justify-between">
                <h2 className="font-semibold text-[#0F172A]">
                  1. Món hàng cần mua (tối đa 6 món)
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
                    className="inline-flex h-7 items-center gap-1 rounded-lg border border-[#E6E8EC] bg-white px-2.5 font-medium text-[#0F172A] hover:bg-[#F8F9FB]"
                  >
                    <Plus className="h-3.5 w-3.5" /> Thêm món
                  </button>
                )}
              </div>

              <div className="space-y-2">
                {basketItems.map((it, idx) => (
                  <div
                    key={it.item_id}
                    className="grid grid-cols-12 items-center gap-2 rounded-lg border border-[#E6E8EC] bg-[#F8F9FB] p-2"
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
                      className="col-span-12 h-8 rounded-md border border-[#E6E8EC] bg-white px-2.5 font-medium sm:col-span-4"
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
                      className="col-span-6 h-8 rounded-md border border-[#E6E8EC] bg-white px-2 text-[11px] sm:col-span-4"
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
                          price_vnd: Math.max(
                            1000,
                            Number(e.target.value) || 1000,
                          ),
                        };
                        setBasketItems(copy);
                        setIsSplitStale(true);
                      }}
                      className="col-span-5 h-8 rounded-md border border-[#E6E8EC] bg-white px-2 text-right font-mono font-semibold tabular-nums sm:col-span-3"
                    />
                    {basketItems.length > 1 && (
                      <button
                        type="button"
                        onClick={() => {
                          setBasketItems(
                            basketItems.filter((_, i) => i !== idx),
                          );
                          setIsSplitStale(true);
                        }}
                        className="col-span-1 flex justify-center text-[#94A3B8] hover:text-[#B91C1C]"
                        aria-label="Xóa món hàng"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    )}
                  </div>
                ))}
              </div>
            </div>

            <div className="border-t border-[#E6E8EC] pt-4">
              <div className="mb-2 flex items-center justify-between">
                <h2 className="font-semibold text-[#0F172A]">
                  2. Các mã ưu đãi trong ví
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
                    className="inline-flex h-7 items-center gap-1 rounded-lg border border-[#E6E8EC] bg-white px-2.5 font-medium text-[#0F172A] hover:bg-[#F8F9FB]"
                  >
                    <Plus className="h-3.5 w-3.5" /> Thêm mã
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
                      className="w-full rounded-lg border border-[#E6E8EC] bg-[#F8F9FB] p-2.5 text-xs text-[#0F172A] focus:border-[#111827] focus:bg-white focus:outline-none"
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
                        className="mt-2 text-[#94A3B8] hover:text-[#B91C1C]"
                        aria-label="Xóa mã ưu đãi"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    )}
                  </div>
                ))}
              </div>
            </div>

            <div className="space-y-3 border-t border-[#E6E8EC] pt-4">
              <div>
                <div className="mb-1.5 font-medium text-[#475569]">
                  3. Nguồn tiền bạn đang có:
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
                        className={`rounded-md border px-2.5 py-1 text-[11px] font-medium transition ${
                          active
                            ? "border-[#111827] bg-[#111827] text-white"
                            : "border-[#E6E8EC] bg-white text-[#94A3B8] hover:text-[#0F172A]"
                        }`}
                      >
                        {SOURCE_LABELS[src]}
                      </button>
                    );
                  })}
                </div>
              </div>

              <div className="flex flex-wrap items-center justify-between gap-3">
                <div className="flex items-center gap-2">
                  <span className="font-medium text-[#475569]">
                    Phí giao hàng / đơn:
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
                    className="h-8 w-28 rounded-lg border border-[#E6E8EC] bg-white px-2.5 text-right font-mono font-semibold tabular-nums"
                  />
                </div>
                <label className="flex cursor-pointer items-center gap-2 text-[#475569]">
                  <input
                    type="checkbox"
                    checked={isNewUser}
                    onChange={(e) => {
                      setIsNewUser(e.target.checked);
                      setIsSplitStale(true);
                    }}
                  />
                  Khách hàng mới
                </label>
              </div>
            </div>

            <button
              type="button"
              onClick={() => void runSplitOptimizer()}
              disabled={loading}
              className="inline-flex h-10 w-full items-center justify-center rounded-lg bg-[#111827] text-xs font-semibold text-white transition hover:bg-[#1F2937] disabled:opacity-50"
            >
              {loading
                ? "Đang tìm phương án chia đơn tối ưu…"
                : "Tìm phương án tách / gộp đơn tiết kiệm nhất"}
            </button>
          </div>

          <div className="space-y-4 text-xs lg:col-span-5">
            {isSplitStale && splitResult && (
              <div className="flex items-center gap-2 rounded-xl border border-[#FDE68A] bg-[#FFFBEB] px-3.5 py-2.5 font-medium text-[#B45309]">
                <AlertTriangle className="h-4 w-4 shrink-0" />
                <span>Giỏ hàng hoặc ưu đãi vừa thay đổi — bấm tính lại bên trái.</span>
              </div>
            )}

            {splitResult && (
              <div
                className={`surface-card overflow-hidden transition ${
                  isSplitStale ? "opacity-65" : ""
                }`}
              >
                <div className="border-b border-[#A7F3D0] bg-[#ECFDF5] px-5 py-4">
                  <div className="flex items-center justify-between gap-2">
                    <span className="rounded-md border border-[#A7F3D0] bg-white px-2 py-0.5 text-[11px] font-semibold text-[#047857]">
                      {splitResult.recommended_strategy === "SPLIT_2_ORDERS"
                        ? "Nên tách thành 2 đơn"
                        : "Nên gộp chung 1 đơn"}
                    </span>
                    <span className="text-[11px] font-medium text-[#047857]">
                      Tiết kiệm tối đa
                    </span>
                  </div>
                  <div className="mt-2 font-mono text-2xl font-bold tabular-nums text-[#0F172A]">
                    Hoàn {formatVnd(splitResult.optimal_total_cashback_vnd)}
                  </div>
                  <p className="mt-1 text-xs leading-relaxed text-[#475569]">
                    {splitResult.headline_advice_vi}
                  </p>
                </div>

                <div className="space-y-3 p-5">
                  {splitResult.sequence_sensitivity_note_vi && (
                    <div className="rounded-lg border border-[#FDE68A] bg-[#FFFBEB] p-3 font-medium text-[#B45309]">
                      {splitResult.sequence_sensitivity_note_vi}
                    </div>
                  )}

                  <div className="space-y-2">
                    {splitResult.optimal_steps.map((st) => (
                      <div
                        key={st.order_step}
                        className="rounded-lg border border-[#E6E8EC] bg-[#F8F9FB] p-3"
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-semibold text-[#0F172A]">
                            Đơn #{st.order_step} ·{" "}
                            {SOURCE_LABELS[st.recommended_payment_source]}
                          </span>
                          <span className="font-mono font-bold tabular-nums text-[#047857]">
                            +{formatVnd(st.earned_cashback_vnd)}
                          </span>
                        </div>
                        <div className="mt-1 text-[#475569]">
                          {st.items
                            .map(
                              (i) => `${i.name_vi} (${formatVnd(i.price_vnd)})`,
                            )
                            .join(" + ")}
                        </div>
                        <div className="mt-1 text-[11px] text-[#94A3B8] tabular-nums">
                          Mã áp dụng: {st.applied_campaign_name} · Ship{" "}
                          {formatVnd(st.shipping_fee_vnd)}
                        </div>
                      </div>
                    ))}
                  </div>

                  <dl className="grid grid-cols-2 gap-3 border-t border-[#E6E8EC] pt-3">
                    <div>
                      <dt className="text-[11px] text-[#94A3B8]">
                        Thực chi nếu gộp 1 đơn
                      </dt>
                      <dd className="mt-0.5 font-mono text-sm font-semibold tabular-nums text-[#475569]">
                        {formatVnd(splitResult.merged_best_out_of_pocket_vnd)}
                      </dd>
                    </div>
                    <div className="text-right">
                      <dt className="text-[11px] text-[#94A3B8]">
                        Thực chi phương án tối ưu
                      </dt>
                      <dd className="mt-0.5 font-mono text-base font-bold tabular-nums text-[#047857]">
                        {formatVnd(splitResult.optimal_net_out_of_pocket_vnd)}
                      </dd>
                    </div>
                  </dl>
                </div>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
