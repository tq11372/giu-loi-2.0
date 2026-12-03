/* AUTO-GENERATED FROM OpenAPI 3.1 (`scripts/export_openapi_and_ts.py`) */
/* DO NOT EDIT MANUALLY — SINGLE SOURCE OF TRUTH IS `backend/app/schema/promo_ir.py` */

export interface AmbiguityOption {
  option_id: string;
  label_vi: string;
  payout_in_example_vnd: number | null;
  resolved_spec: CampaignSpec;
}

export interface AmbiguityQuestion {
  ambiguity_id: string;
  pattern_code: string;
  clause_id?: string | null;
  source_excerpt: string;
  question_vi: string;
  concrete_scenario_vi: string;
  option_a: AmbiguityOption;
  option_b: AmbiguityOption;
}

export type AmountBasis = "GROSS" | "NET_EXCL_SHIPPING" | "NET_INCL_SHIPPING";

export interface BannerExtractRequest {
  image_base64: string;
  mime_type?: string;
  fallback_ocr_text_vi?: string | null;
}

export interface BannerExtractResponse {
  extraction_engine: string;
  extracted: BannerVisionExtractedPayload;
}

export interface BannerVisionExtractedPayload {
  headline_text_vi: string;
  fine_print_text_vi?: string;
  synthesized_promise_vi: string;
  visual_bait_warnings_vi?: Array<string>;
}

export interface BlastRadiusAssumptions {
  campaign_budget_vnd?: number;
  expected_orders_per_hour?: number;
  adversarial_bot_accounts?: number;
}

export interface BlastRadiusReport {
  severity: "SEV-0_VERIFIED_SAFE" | "SEV-1_CRITICAL_BLOCK" | "SEV-2_HIGH_RISK";
  release_recommendation: "ALLOW_RELEASE" | "BLOCK_IMMEDIATELY" | "HOLD_FOR_PATCH";
  assumptions: BlastRadiusAssumptions;
  per_witness_overpay_vnd: number;
  per_witness_underpay_vnd: number;
  estimated_hourly_budget_leak_vnd: number;
  minutes_to_drain_budget?: number | null;
  affected_users_per_hour: number;
  estimated_cskh_tickets_per_day: number;
  estimated_cskh_ops_cost_per_day_vnd: number;
  executive_headline_vi: string;
  breakdown_notes_vi: Array<string>;
}

export interface CampaignPayoutBreakdown {
  campaign_id: string;
  campaign_name: string;
  owner_team_vi: string;
  final_reward_vnd: number;
  trace: PayoutTrace;
}

export interface CampaignSpec {
  compilation_degraded?: boolean;
  compilation_degraded_reason?: "NO_PROVIDER" | "INVALID_JSON" | "QUOTA_EXHAUSTED" | "PROVIDER_TIMEOUT" | "PROVIDER_UNAVAILABLE" | "SCHEMA_GUARD" | null;
  campaign_id?: string;
  campaign_name?: string;
  source_text?: string | null;
  source_conflict_resolutions?: Record<string, "A" | "B">;
  eligibility?: EligibilityRule;
  reward?: RewardFormula;
  caps_and_lifecycle?: CapAndLifecyclePolicy;
  clause_coverage?: Array<ClauseCoverageItem>;
  unmodeled_clauses?: Array<string>;
  field_grounding?: Array<FieldGroundingItem>;
  promise_scope_max_amount_exclusive?: number | null;
}

export interface CapAndLifecyclePolicy {
  max_uses_per_day?: number | null;
  max_uses_campaign?: number | null;
  max_total_reward_per_user?: number | null;
  monetary_cap_behavior?: MonetaryCapBehavior;
  clawback_policy?: ClawbackPolicy;
  quota_consumption_mode?: QuotaConsumptionMode;
}

export interface CartAdjustmentAdvice {
  recommended_tx: TxEvent;
  new_reward_vnd: number;
  added_merchandise_vnd: number;
  dropped_other_discount_vnd: number;
  switched_payment_source?: PaymentSource | null;
  adjusted_checkout_minute?: number | null;
  net_out_of_pocket_change_vnd: number;
  net_benefit_gain_vnd: number;
  action_summary_vi: string;
}

export interface CiGateRequest {
  promise_spec?: CampaignSpec | null;
  promise_text_vi?: string | null;
  candidate_config_spec: CampaignSpec;
  max_horizon?: number;
  allow_interleaved_refunds?: boolean;
  prefer_llm?: boolean;
  acknowledged_unmodeled_clauses?: boolean;
  reviewer_id?: string | null;
}

export interface CiGateResponse {
  audit_id?: string;
  tenant_id?: string;
  verified_reviewer?: string;
  gate_decision: "PASS" | "REVIEW_REQUIRED" | "BLOCK_RELEASE";
  gate_reason_vi?: string;
  compiler_engine_used?: string;
  compiler_degraded_reason?: "NO_PROVIDER" | "INVALID_JSON" | "QUOTA_EXHAUSTED" | "PROVIDER_TIMEOUT" | "PROVIDER_UNAVAILABLE" | "SCHEMA_GUARD" | null;
  has_grounded_payout?: boolean;
  promise_text_hash?: string;
  promise_spec_hash?: string;
  config_spec_hash?: string;
  is_formally_equivalent: boolean;
  has_unmodeled_clauses?: boolean;
  has_unresolved_ambiguity?: boolean;
  regression_passed_count: number;
  regression_failed_count: number;
  regression_outcomes: Array<RegressionCaseRunOutcome>;
  verification: EquivalenceVerificationResult;
}

export interface ClauseCoverageItem {
  clause_id: string;
  char_start: number;
  char_end: number;
  utf16_start?: number;
  utf16_end?: number;
  text: string;
  tier: CoverageTier;
  mapped_paths?: Array<string>;
  formal_summary?: string;
  warning_note?: string | null;
}

export type ClawbackPolicy = "NONE_KEEP_ALL" | "CLAWBACK_FULL_REFUND_ONLY" | "FULL_CLAWBACK_ANY_REFUND" | "RECOMPUTE_ON_REMAINING";

export type ComparisonOp = "GTE" | "GT";

export interface CompilerComparison {
  grammar_eligibility: EligibilityRule;
  grammar_reward: RewardFormula;
  grammar_caps_and_lifecycle: CapAndLifecyclePolicy;
  provider_latency_ms?: number | null;
}

export interface CounterexampleWitness {
  direction: "BROKEN_PROMISE" | "PROMO_EXPLOIT";
  customer: CustomerProfile;
  transactions: Array<TxEvent>;
  promise_trace: PayoutTrace;
  config_trace: PayoutTrace;
  delta_vnd: number;
  verified_by_python_oracle: boolean;
}

export type CoverageTier = "FORMALIZED" | "AMBIGUOUS" | "UNMODELED";

export interface CreateRegressionCaseRequest {
  title: string;
  source_direction?: string;
  customer: CustomerProfile;
  transactions: Array<TxEvent>;
  expected_final_reward_vnd: number;
}

export interface CustomerProfile {
  is_new_user?: boolean;
  kyc_verified?: boolean;
  linked_bank_status?: LinkedBankStatus;
  segment?: UserSegment;
}

export type DiscrepancyRiskType = "EQUIVALENT" | "BROKEN_PROMISE" | "PROMO_EXPLOIT" | "BIDIRECTIONAL_MISMATCH";

export interface DualPatchProposal {
  executive_summary_vi: string;
  field_diffs: Array<FieldPatchDiff>;
  patched_config_spec: CampaignSpec;
  config_patch_verified_equivalent: boolean;
  rewritten_promise_text_vi: string;
  patched_promise_spec: CampaignSpec;
  promise_patch_verified_equivalent: boolean;
}

export interface EligibilityRule {
  require_new_user?: boolean;
  require_kyc?: boolean;
  allowed_linked_bank_statuses?: Array<LinkedBankStatus>;
  allowed_segments?: Array<UserSegment>;
  order_sequence_mode?: OrderSequenceMode;
  exact_nth_order?: number;
  min_amount?: number;
  threshold_op?: ComparisonOp;
  threshold_basis?: AmountBasis;
  allowed_categories?: Array<TxCategory>;
  allowed_payment_sources?: Array<PaymentSource>;
  require_partner_whitelist?: boolean;
  allow_stacking_other_promos?: boolean;
  time_reference_mode?: TimeReferenceMode;
  start_day?: number;
  end_day?: number;
  end_day_inclusive?: boolean;
  daily_window_start_minute?: number;
  daily_window_end_minute?: number;
  end_minute_inclusive?: boolean;
}

export interface EquivalenceVerificationResult {
  is_equivalent: boolean;
  verdict_status?: "EQUIVALENT_WITHIN_K" | "COUNTEREXAMPLE_FOUND" | "INCONCLUSIVE_HORIZON_EXCEEDED" | "SOLVER_TIMEOUT_UNKNOWN" | "INSUFFICIENT_POLICY_COMMITMENT";
  horizon_sufficient_for_caps?: boolean;
  required_min_horizon?: number;
  soundness_notice_vi?: string;
  risk_type: DiscrepancyRiskType;
  max_tx_horizon_checked: number;
  solve_time_ms: number;
  broken_promise_witness?: CounterexampleWitness | null;
  promo_exploit_witness?: CounterexampleWitness | null;
}

export interface FieldGroundingItem {
  field_path: string;
  origin: "EXTRACTED_FROM_TEXT" | "USER_CONFIRMED" | "TECHNICAL_DEFAULT" | "UNMODELED";
  clause_id?: string | null;
  source_excerpt?: string | null;
}

export interface FieldMappingAudit {
  source_key: string;
  raw_value_repr: string;
  target_promo_ir_path: string;
  normalized_value_repr: string;
  note_vi: string;
}

export interface FieldPatchDiff {
  field_path: string;
  promise_value: unknown;
  config_value: unknown;
}

export interface GoldenSeedScenario {
  scenario_id: string;
  title_vi: string;
  category_tag: string;
  promise_text_vi: string;
  config_summary_vi: string;
  promise_spec: CampaignSpec;
  config_spec: CampaignSpec;
  expected_risk_type: DiscrepancyRiskType;
  expected_min_tx_count?: number | null;
  ambiguity_question_hint_vi?: string | null;
}

export interface HTTPValidationError {
  detail?: Array<ValidationError>;
}

export interface HealthCheckResponse {
  status: "ok" | "degraded";
  db_ok: boolean;
  z3_ok: boolean;
  z3_version: string;
  state_backend?: "redis" | "memory";
  auth_enforced?: boolean;
  configured_llm_providers: Array<string>;
}

export interface ImportLegacyConfigRequest {
  raw_json: Record<string, unknown>;
}

export interface LegacyConfigImportResult {
  detected_format: "PROMO_IR_NATIVE" | "MOMO_CMS_CAMEL" | "TALON_ONE_RULE" | "GENERIC_FINTECH_JSON";
  mapped_spec: CampaignSpec;
  field_mappings: Array<FieldMappingAudit>;
  unrecognized_keys: Array<string>;
}

export interface LegacyConfigSample {
  sample_id: string;
  title_vi: string;
  format_type: "PROMO_IR_NATIVE" | "MOMO_CMS_CAMEL" | "TALON_ONE_RULE" | "GENERIC_FINTECH_JSON";
  paired_promise_text_vi: string;
  raw_json: Record<string, unknown>;
}

export type LinkedBankStatus = "NONE" | "LINKED_EXISTING" | "LINKED_FIRST_TIME";

export type MonetaryCapBehavior = "CLIP" | "REJECT_IF_EXCEEDS";

export interface MultiCampaignStackingResult {
  is_safe_within_ceiling: boolean;
  verdict_status?: "SAFE_WITHIN_K" | "BREACH_FOUND" | "SOLVER_TIMEOUT_UNKNOWN";
  is_negative_margin_exploit: boolean;
  max_subsidy_bps: number;
  solve_time_ms: number;
  triggered_campaign_ids?: Array<string>;
  witness_customer?: CustomerProfile | null;
  witness_transactions?: Array<TxEvent>;
  retained_merchandise_vnd?: number;
  combined_final_reward_vnd?: number;
  effective_subsidy_rate_pct?: number;
  per_campaign_breakdown?: Array<CampaignPayoutBreakdown>;
  verified_by_python_oracle?: boolean;
  remediation_vi: string;
}

export interface MultiVoucherSplitRequest {
  items: Array<ShoppingCartItem>;
  voucher_specs?: Array<CampaignSpec>;
  voucher_texts_vi?: Array<string>;
  customer?: CustomerProfile;
  shipping_fee_per_order_vnd?: number;
  checkout_minute?: number;
  allowed_user_sources?: Array<PaymentSource> | null;
  prefer_llm?: boolean;
}

export interface MultiVoucherSplitResult {
  recommended_strategy: "SPLIT_2_ORDERS" | "MERGE_1_ORDER";
  optimal_steps: Array<PlannedSubOrderExecution>;
  optimal_total_merchandise_vnd: number;
  optimal_total_shipping_vnd: number;
  optimal_total_cashback_vnd: number;
  optimal_net_out_of_pocket_vnd: number;
  merged_best_cashback_vnd: number;
  merged_best_out_of_pocket_vnd: number;
  extra_net_saving_vs_merge_vnd: number;
  sequence_sensitivity_note_vi?: string | null;
  headline_advice_vi: string;
}

export type OrderSequenceMode = "ALL_QUALIFYING" | "FIRST_QUALIFYING" | "FIRST_SUCCESSFUL_TX" | "FIRST_ATTEMPTED_TX" | "EXACT_NTH_SUCCESSFUL_TX";

export interface OrphanFinding {
  direction: "PROMISE_ORPHAN_IN_CONFIG" | "HIDDEN_GUARD_IN_CONFIG";
  field_path: string;
  severity: "WARNING" | "HIGH";
  message_vi: string;
  action_recommendation_vi: string;
}

export interface ParseAndAmbiguityRequest {
  promise_text_vi: string;
  config_spec?: CampaignSpec | null;
  campaign_id?: string;
  prefer_llm?: boolean;
  include_comparison?: boolean;
}

export interface ParseAndAmbiguityResponse {
  compiled_promise_spec: CampaignSpec;
  compiler_engine: string;
  compiler_degraded_reason?: "NO_PROVIDER" | "INVALID_JSON" | "QUOTA_EXHAUSTED" | "PROVIDER_TIMEOUT" | "PROVIDER_UNAVAILABLE" | "SCHEMA_GUARD" | null;
  has_grounded_payout?: boolean;
  provider_latency_ms?: number | null;
  comparison?: CompilerComparison | null;
  promise_text_hash: string;
  promise_spec_hash: string;
  clause_coverage: Array<ClauseCoverageItem>;
  ambiguity_questions: Array<AmbiguityQuestion>;
  orphan_findings: Array<OrphanFinding>;
  promise_plain_vi_bullets?: Array<PlainViBullet>;
}

export type PaymentSource = "MOMO_WALLET" | "POSTPAID_WALLET" | "LINKED_BANK" | "CREDIT_CARD";

export interface PayoutTrace {
  total_initial_granted: number;
  total_clawed_back: number;
  total_final_reward: number;
  steps: Array<TxPayoutStep>;
}

export interface PlainViBullet {
  dimension_id: string;
  dimension_title_vi: string;
  plain_vi: string;
  has_strict_trap?: boolean;
}

export interface PlainViSemanticDiffItem {
  dimension_id: string;
  dimension_title_vi: string;
  promise_plain_vi: string;
  config_plain_vi: string;
}

export interface PlannedSubOrderExecution {
  order_step: number;
  items: Array<ShoppingCartItem>;
  merchandise_subtotal_vnd: number;
  shipping_fee_vnd: number;
  applied_campaign_id: string;
  applied_campaign_name: string;
  recommended_payment_source: PaymentSource;
  earned_cashback_vnd: number;
  net_out_of_pocket_vnd: number;
}

export type QuotaConsumptionMode = "CONSUME_ON_PAID_NO_RESTORE" | "RESTORE_ON_FULL_CLAWBACK";

export interface RegressionCaseDTO {
  test_id: string;
  campaign_id: string;
  title: string;
  source_direction: string;
  created_at_iso: string;
  customer: CustomerProfile;
  transactions: Array<TxEvent>;
  expected_final_reward_vnd: number;
}

export interface RegressionCaseRunOutcome {
  test_id: string;
  title: string;
  passed: boolean;
  expected_final_reward_vnd: number;
  actual_final_reward_vnd: number;
}

export interface RegressionSuiteResponse {
  campaign_id: string;
  cases: Array<RegressionCaseDTO>;
  pytest_code: string;
  junit5_java_code?: string;
  go_test_code?: string;
  postman_collection_json?: string;
}

export interface ResolveAmbiguityRequest {
  base_promise_spec: CampaignSpec;
  ambiguity_questions: Array<AmbiguityQuestion>;
  resolutions: Record<string, "A" | "B">;
}

export interface ResolveAmbiguityResponse {
  resolved_promise_spec: CampaignSpec;
  promise_spec_hash: string;
}

export interface RewardFormula {
  reward_type?: RewardType;
  fixed_amount?: number;
  rate_bps?: number;
  reward_basis?: AmountBasis;
  rounding_mode?: RoundingMode;
  per_tx_cap?: number | null;
  cap_at_net_paid?: boolean;
  tiers?: Array<TierBracket>;
}

export type RewardType = "FIXED" | "PERCENTAGE" | "TIERED";

export interface RoundTripBackTranslation {
  promise_bullets: Array<PlainViBullet>;
  config_bullets: Array<PlainViBullet>;
  semantic_diffs: Array<PlainViSemanticDiffItem>;
}

export type RoundingMode = "FLOOR" | "ROUND_HALF_UP" | "FLOOR_THOUSAND";

export interface ShopperApiResponse {
  compiled_spec: CampaignSpec;
  compiler_engine: string;
  result: ShopperCheckResult;
}

export interface ShopperCheckRequest {
  promise_text_vi?: string | null;
  campaign_spec?: CampaignSpec | null;
  customer?: CustomerProfile;
  planned_tx: TxEvent;
  prior_transactions?: Array<TxEvent>;
  max_topup_vnd?: number;
  allowed_user_sources?: Array<PaymentSource> | null;
  prefer_llm?: boolean;
}

export interface ShopperCheckResult {
  qualifies_currently: boolean;
  current_reward_vnd: number;
  current_out_of_pocket_vnd: number;
  trap_warnings_vi: Array<string>;
  best_net_saving_advice?: CartAdjustmentAdvice | null;
  unlock_reward_advice?: CartAdjustmentAdvice | null;
  baseline_trace: PayoutTrace;
}

export interface ShoppingCartItem {
  item_id: string;
  name_vi: string;
  price_vnd: number;
  category?: TxCategory;
}

export interface StackableCampaignEntry {
  spec: CampaignSpec;
  owner_team_vi?: string;
  mutex_group?: string | null;
}

export interface StackingVerifyRequest {
  campaigns: Array<StackableCampaignEntry>;
  max_subsidy_bps?: number;
  max_horizon?: number;
  max_external_discount_bps?: number;
}

export interface ThreeWayBannerVerifyRequest {
  image_base64: string;
  mime_type?: string;
  config_spec: CampaignSpec;
  detailed_terms_text_vi?: string | null;
  fallback_ocr_text_vi?: string | null;
  max_horizon?: number;
}

export interface ThreeWayBannerVerifyResponse {
  extraction_engine: string;
  banner_extraction: BannerVisionExtractedPayload;
  compiled_banner_spec: CampaignSpec;
  compiled_terms_spec?: CampaignSpec | null;
  banner_vs_config: EquivalenceVerificationResult;
  banner_vs_terms?: EquivalenceVerificationResult | null;
}

export interface TierBracket {
  min_amount: number;
  threshold_op?: ComparisonOp;
  tier_reward_type?: "FIXED" | "PERCENTAGE";
  fixed_amount?: number;
  rate_bps?: number;
  tier_cap?: number | null;
}

export type TimeReferenceMode = "CREATED_TIME" | "PAID_TIME";

export type TxCategory = "ECOMMERCE" | "FNB" | "SUPERMARKET" | "MOVIE" | "BILL_ELECTRIC" | "BILL_WATER" | "TELECOM_TOPUP" | "P2P_TRANSFER";

export interface TxEvent {
  tx_index?: number;
  created_day?: number;
  created_minute?: number;
  payment_lag_minutes?: number;
  gross_amount?: number;
  other_discount?: number;
  shipping_fee?: number;
  category?: TxCategory;
  payment_source?: PaymentSource;
  merchant_whitelisted?: boolean;
  has_other_promo?: boolean;
  status?: TxStatus;
  refund_amount?: number;
  refund_lag_minutes?: number;
}

export interface TxPayoutStep {
  tx_index: number;
  status: TxStatus;
  eligible_at_checkout: boolean;
  initial_granted_reward: number;
  clawed_back_amount: number;
  final_net_reward: number;
  rejection_or_adjustment_reasons?: Array<string>;
}

export type TxStatus = "SUCCESS" | "CANCELLED" | "REFUNDED_FULL" | "REFUNDED_PARTIAL";

export type UserSegment = "STANDARD" | "VIP" | "STUDENT" | "MERCHANT_PARTNER";

export interface ValidationError {
  loc: Array<string | number>;
  msg: string;
  type: string;
  input?: unknown;
  ctx?: Record<string, unknown>;
}

export interface VerifyEquivalenceRequest {
  promise_spec?: CampaignSpec | null;
  promise_text_vi?: string | null;
  config_spec: CampaignSpec;
  campaign_id?: string;
  max_horizon?: number;
  allow_interleaved_refunds?: boolean;
  prefer_llm?: boolean;
  persist_run?: boolean;
  input_source_mode?: "PRESET_CURATED_IR" | "LIVE_TEXT_COMPILER";
  blast_assumptions?: BlastRadiusAssumptions | null;
}

export interface VerifyEquivalenceResponse {
  run_id: string;
  tenant_id?: string;
  permalink_path: string;
  created_at_iso: string;
  campaign_id: string;
  compiler_engine_used?: string;
  compiler_degraded_reason?: "NO_PROVIDER" | "INVALID_JSON" | "QUOTA_EXHAUSTED" | "PROVIDER_TIMEOUT" | "PROVIDER_UNAVAILABLE" | "SCHEMA_GUARD" | null;
  input_source_mode?: "PRESET_CURATED_IR" | "LIVE_TEXT_COMPILER";
  promise_text_hash?: string;
  promise_spec_hash?: string;
  config_spec_hash?: string;
  has_grounded_payout?: boolean;
  is_legacy_ungrounded_record?: boolean;
  recommended_gate_decision?: "PASS" | "REVIEW_REQUIRED" | "BLOCK_RELEASE" | null;
  recommended_gate_reason_vi?: string;
  promise_spec: CampaignSpec;
  config_spec: CampaignSpec;
  verification: EquivalenceVerificationResult;
  orphan_findings: Array<OrphanFinding>;
  dual_patch: DualPatchProposal;
  regression_outcomes: Array<RegressionCaseRunOutcome>;
  roundtrip_translation?: RoundTripBackTranslation | null;
  blast_radius?: BlastRadiusReport | null;
}
