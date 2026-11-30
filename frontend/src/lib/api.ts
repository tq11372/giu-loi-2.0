import type {
  AmountBasis,
  BannerExtractRequest,
  BannerExtractResponse,
  CampaignSpec,
  CiGateRequest,
  CiGateResponse,
  ClawbackPolicy,
  CreateRegressionCaseRequest,
  GoldenSeedScenario,
  HealthCheckResponse,
  ImportLegacyConfigRequest,
  LegacyConfigImportResult,
  LegacyConfigSample,
  LinkedBankStatus,
  MonetaryCapBehavior,
  MultiCampaignStackingResult,
  MultiVoucherSplitRequest,
  MultiVoucherSplitResult,
  OrderSequenceMode,
  ParseAndAmbiguityRequest,
  ParseAndAmbiguityResponse,
  PaymentSource,
  QuotaConsumptionMode,
  RegressionCaseDTO,
  RegressionSuiteResponse,
  ResolveAmbiguityRequest,
  ResolveAmbiguityResponse,
  RewardType,
  RoundingMode,
  ShopperApiResponse,
  ShopperCheckRequest,
  StackableCampaignEntry,
  StackingVerifyRequest,
  ThreeWayBannerVerifyRequest,
  ThreeWayBannerVerifyResponse,
  TimeReferenceMode,
  TxCategory,
  TxStatus,
  UserSegment,
  VerifyEquivalenceRequest,
  VerifyEquivalenceResponse,
} from "@/generated/api-types";

const API_BASE = process.env.NEXT_PUBLIC_API_BASE_URL || "";

async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(init?.headers || {}),
    },
  });
  if (!res.ok) {
    let detail = `Lỗi HTTP ${res.status}`;
    try {
      const errBody = (await res.json()) as { detail?: unknown };
      if (typeof errBody.detail === "string") {
        detail = errBody.detail;
      } else if (errBody.detail) {
        detail = JSON.stringify(errBody.detail);
      }
    } catch {
      // keep fallback HTTP status message
    }
    throw new Error(detail);
  }
  return (await res.json()) as T;
}

export const api = {
  health: () => requestJson<HealthCheckResponse>("/api/v1/health"),
  listScenarios: () => requestJson<GoldenSeedScenario[]>("/api/v1/scenarios"),
  parseAndCheckAmbiguity: (body: ParseAndAmbiguityRequest) =>
    requestJson<ParseAndAmbiguityResponse>("/api/v1/parse-and-check-ambiguity", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  resolveAmbiguity: (body: ResolveAmbiguityRequest) =>
    requestJson<ResolveAmbiguityResponse>("/api/v1/resolve-ambiguity", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  verifyEquivalence: (body: VerifyEquivalenceRequest) =>
    requestJson<VerifyEquivalenceResponse>("/api/v1/verify-equivalence", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  getRunById: (runId: string) =>
    requestJson<VerifyEquivalenceResponse>(`/api/v1/runs/${encodeURIComponent(runId)}`),
  getRegressionSuite: (campaignId: string) =>
    requestJson<RegressionSuiteResponse>(
      `/api/v1/campaigns/${encodeURIComponent(campaignId)}/regression-tests`,
    ),
  addRegressionCase: (campaignId: string, body: CreateRegressionCaseRequest) =>
    requestJson<RegressionCaseDTO>(
      `/api/v1/campaigns/${encodeURIComponent(campaignId)}/regression-tests`,
      {
        method: "POST",
        body: JSON.stringify(body),
      },
    ),
  deleteRegressionCase: (campaignId: string, testId: string) =>
    requestJson<{ deleted: string }>(
      `/api/v1/campaigns/${encodeURIComponent(campaignId)}/regression-tests/${encodeURIComponent(testId)}`,
      { method: "DELETE" },
    ),
  runCiGate: (campaignId: string, body: CiGateRequest) =>
    requestJson<CiGateResponse>(
      `/api/v1/campaigns/${encodeURIComponent(campaignId)}/ci-gate`,
      {
        method: "POST",
        body: JSON.stringify(body),
      },
    ),
  shopperCheck: (body: ShopperCheckRequest) =>
    requestJson<ShopperApiResponse>("/api/v1/shopper/check", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  shopperSplitOptimize: (body: MultiVoucherSplitRequest) =>
    requestJson<MultiVoucherSplitResult>("/api/v1/shopper/split-optimize", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  listLegacySamples: () =>
    requestJson<LegacyConfigSample[]>("/api/v1/adapters/legacy-samples"),
  importLegacyConfig: (body: ImportLegacyConfigRequest) =>
    requestJson<LegacyConfigImportResult>("/api/v1/adapters/import-config", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  getStackingPreset: () =>
    requestJson<StackableCampaignEntry[]>("/api/v1/stacking/preset"),
  verifyStacking: (body: StackingVerifyRequest) =>
    requestJson<MultiCampaignStackingResult>("/api/v1/stacking/verify", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  extractBanner: (body: BannerExtractRequest) =>
    requestJson<BannerExtractResponse>("/api/v1/vision/extract-banner", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  verifyBanner3Way: (body: ThreeWayBannerVerifyRequest) =>
    requestJson<ThreeWayBannerVerifyResponse>("/api/v1/verify-banner-3way", {
      method: "POST",
      body: JSON.stringify(body),
    }),
};

export function formatVnd(amount: number): string {
  const sign = amount < 0 ? "-" : "";
  const abs = Math.abs(Math.round(amount));
  return `${sign}${abs.toLocaleString("vi-VN")}đ`;
}

export function formatMinuteOfDay(minute: number): string {
  const safe = Math.max(0, Math.min(1439, minute));
  const h = Math.floor(safe / 60);
  const m = safe % 60;
  return `${String(h).padStart(2, "0")}:${String(m).padStart(2, "0")}`;
}

export const ALL_CATEGORIES_LIST: TxCategory[] = [
  "ECOMMERCE",
  "FNB",
  "SUPERMARKET",
  "MOVIE",
  "BILL_ELECTRIC",
  "BILL_WATER",
  "TELECOM_TOPUP",
  "P2P_TRANSFER",
];

export const ALL_SOURCES_LIST: PaymentSource[] = [
  "MOMO_WALLET",
  "POSTPAID_WALLET",
  "LINKED_BANK",
  "CREDIT_CARD",
];

export const ALL_SEGMENTS_LIST: UserSegment[] = [
  "STANDARD",
  "VIP",
  "STUDENT",
  "MERCHANT_PARTNER",
];

export const ALL_BANK_STATUSES_LIST: LinkedBankStatus[] = [
  "NONE",
  "LINKED_EXISTING",
  "LINKED_FIRST_TIME",
];

export const CATEGORY_LABELS: Record<TxCategory, string> = {
  ECOMMERCE: "Mua sắm TMĐT",
  FNB: "Ẩm thực & Cà phê",
  SUPERMARKET: "Siêu thị & Cửa hàng",
  MOVIE: "Vé xem phim",
  BILL_ELECTRIC: "Hóa đơn Điện",
  BILL_WATER: "Hóa đơn Nước",
  TELECOM_TOPUP: "Viễn thông / Thẻ cào",
  P2P_TRANSFER: "Chuyển tiền P2P",
};

export const SOURCE_LABELS: Record<PaymentSource, string> = {
  MOMO_WALLET: "Số dư Ví điện tử",
  POSTPAID_WALLET: "Ví Trả Sau",
  LINKED_BANK: "Ngân hàng liên kết",
  CREDIT_CARD: "Thẻ tín dụng Quốc tế",
};

export const SEGMENT_LABELS: Record<UserSegment, string> = {
  STANDARD: "Khách tiêu chuẩn",
  VIP: "Khách VIP",
  STUDENT: "Sinh viên",
  MERCHANT_PARTNER: "Đối tác bán hàng",
};

export const BANK_STATUS_LABELS: Record<LinkedBankStatus, string> = {
  NONE: "Chưa liên kết NH",
  LINKED_EXISTING: "Đã liên kết NH sẵn",
  LINKED_FIRST_TIME: "Lần đầu liên kết NH",
};

export const ORDER_MODE_LABELS: Record<OrderSequenceMode, string> = {
  ALL_QUALIFYING: "Mọi đơn đủ điều kiện (theo giới hạn lượt)",
  FIRST_QUALIFYING: "Đơn đầu tiên đạt đủ điều kiện",
  FIRST_SUCCESSFUL_TX: "Chỉ xét đơn thanh toán thành công đầu tiên (dưới ngưỡng mất quyền)",
  FIRST_ATTEMPTED_TX: "Chỉ xét đơn tạo đầu tiên (kể cả đơn bị hủy)",
  EXACT_NTH_SUCCESSFUL_TX: "Đúng đơn thanh toán thành công thứ N",
};

export const BASIS_LABELS: Record<AmountBasis, string> = {
  GROSS: "Tổng tiền hàng gốc (trước giảm giá phụ)",
  NET_EXCL_SHIPPING: "Tiền hàng thực trả sau giảm giá (chưa gồm phí giao hàng)",
  NET_INCL_SHIPPING: "Tổng thanh toán sau giảm giá (gồm cả phí giao hàng)",
};

export const REWARD_TYPE_LABELS: Record<RewardType, string> = {
  FIXED: "Số tiền cố định (VNĐ)",
  PERCENTAGE: "Theo phần trăm (%)",
  TIERED: "Bậc thang lũy tiến",
};

export const ROUNDING_LABELS: Record<RoundingMode, string> = {
  FLOOR: "Làm tròn xuống đồng chẵn",
  ROUND_HALF_UP: "Làm tròn chuẩn (từ 0,5 lên 1đ)",
  FLOOR_THOUSAND: "Làm tròn xuống chẵn hàng nghìn",
};

export const CLAWBACK_LABELS: Record<ClawbackPolicy, string> = {
  RECOMPUTE_ON_REMAINING: "Tính lại ngưỡng & thưởng trên phần đơn còn lại (Chuẩn an toàn)",
  FULL_CLAWBACK_ANY_REFUND: "Thu hồi 100% thưởng nếu phát sinh bất kỳ hoàn trả nào",
  CLAWBACK_FULL_REFUND_ONLY: "Chỉ thu hồi khi hoàn toàn bộ (bỏ sót hoàn 1 phần)",
  NONE_KEEP_ALL: "Không thu hồi thưởng kể cả hoàn đơn (Rủi ro cao)",
};

export const QUOTA_MODE_LABELS: Record<QuotaConsumptionMode, string> = {
  CONSUME_ON_PAID_NO_RESTORE: "Mất lượt ngay khi thanh toán (không hoàn lượt khi thu hồi)",
  RESTORE_ON_FULL_CLAWBACK: "Khôi phục lượt dùng nếu tiền thưởng bị thu hồi hết",
};

export const MONETARY_CAP_LABELS: Record<MonetaryCapBehavior, string> = {
  CLIP: "Chi đúng phần hạn mức còn dư",
  REJECT_IF_EXCEEDS: "Từ chối thưởng (0đ) nếu vượt hạn mức còn dư",
};

export const TIME_REF_LABELS: Record<TimeReferenceMode, string> = {
  PAID_TIME: "Thời điểm hoàn tất thanh toán",
  CREATED_TIME: "Thời điểm khởi tạo đơn hàng",
};

export const STATUS_LABELS: Record<TxStatus, string> = {
  SUCCESS: "Thành công",
  CANCELLED: "Đã hủy trước thanh toán",
  REFUNDED_PARTIAL: "Hoàn tiền một phần",
  REFUNDED_FULL: "Hoàn tiền toàn bộ",
};

export function createBlankCampaignSpec(id = "camp-custom"): CampaignSpec {
  return {
    campaign_id: id,
    campaign_name: "Chiến dịch tự thiết kế",
    eligibility: {
      require_new_user: false,
      require_kyc: false,
      allowed_linked_bank_statuses: [...ALL_BANK_STATUSES_LIST],
      allowed_segments: [...ALL_SEGMENTS_LIST],
      order_sequence_mode: "FIRST_QUALIFYING",
      exact_nth_order: 1,
      min_amount: 200000,
      threshold_op: "GTE",
      threshold_basis: "NET_EXCL_SHIPPING",
      allowed_categories: [...ALL_CATEGORIES_LIST],
      allowed_payment_sources: [...ALL_SOURCES_LIST],
      require_partner_whitelist: false,
      allow_stacking_other_promos: true,
      time_reference_mode: "PAID_TIME",
      start_day: 0,
      end_day: 30,
      end_day_inclusive: true,
      daily_window_start_minute: 0,
      daily_window_end_minute: 1439,
      end_minute_inclusive: true,
    },
    reward: {
      reward_type: "FIXED",
      fixed_amount: 20000,
      rate_bps: 0,
      reward_basis: "NET_EXCL_SHIPPING",
      rounding_mode: "FLOOR",
      per_tx_cap: null,
      cap_at_net_paid: false,
      tiers: [],
    },
    caps_and_lifecycle: {
      max_uses_per_day: null,
      max_uses_campaign: 1,
      max_total_reward_per_user: null,
      monetary_cap_behavior: "CLIP",
      clawback_policy: "RECOMPUTE_ON_REMAINING",
      quota_consumption_mode: "CONSUME_ON_PAID_NO_RESTORE",
    },
    clause_coverage: [],
    unmodeled_clauses: [],
  };
}
