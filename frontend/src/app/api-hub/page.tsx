"use client";

import React, { useState } from "react";
import {
  Check,
  CheckCircle2,
  Copy,
  ExternalLink,
  GitPullRequest,
  Shield,
  Terminal,
} from "lucide-react";

const ENDPOINTS = [
  {
    method: "POST",
    path: "/api/v1/campaigns/{id}/ci-gate",
    desc: "Cổng chặn tự động trước khi xuất bản chiến dịch (trả về PASS / REVIEW_REQUIRED / BLOCK_RELEASE kèm audit_id).",
  },
  {
    method: "POST",
    path: "/api/v1/verify-equivalence",
    desc: "Đối chiếu thể lệ và cấu hình, trả về chuỗi hóa đơn phản ví dụ ngắn nhất và bản vá 2 chiều.",
  },
  {
    method: "POST",
    path: "/api/v1/parse-and-check-ambiguity",
    desc: "Đọc thể lệ tiếng Việt, đánh dấu phủ ngữ nghĩa 3 màu và phát hiện câu mơ hồ ảnh hưởng số tiền.",
  },
  {
    method: "POST",
    path: "/api/v1/shopper/check",
    desc: "Kiểm tra giỏ hàng của khách và gợi ý điều chỉnh thanh toán tối ưu chi phí thực chi.",
  },
] as const;

const CODE_SNIPPETS: Record<
  "CI_GATE" | "VERIFY" | "PARSE",
  { label: string; code: string }
> = {
  CI_GATE: {
    label: "Cổng chặn CI/CD",
    code: `curl -X POST http://localhost:8000/api/v1/campaigns/momo-tet-2027/ci-gate \\
  -H "Content-Type: application/json" \\
  -H "X-API-Key: \${GIU_LOI_API_KEY:-}" \\
  -d '{
    "reviewer_id": "ops.reviewer@example.org",
    "promise_text_vi": "Hoàn 20.000đ nếu giao dịch thanh toán thành công đầu tiên đạt từ 200.000đ (tính trên tiền thực trả sau giảm giá).",
    "candidate_config_spec": {
      "eligibility": { "order_sequence_mode": "FIRST_QUALIFYING", "min_amount": 200000 },
      "reward": { "reward_type": "FIXED", "fixed_amount": 20000 }
    }
  }'`,
  },
  VERIFY: {
    label: "Đối chiếu tương đương",
    code: `curl -X POST http://localhost:8000/api/v1/verify-equivalence \\
  -H "Content-Type: application/json" \\
  -d '{
    "campaign_id": "momo-tet-2027",
    "max_horizon": 4,
    "promise_spec": {
      "eligibility": { "order_sequence_mode": "FIRST_SUCCESSFUL_TX", "min_amount": 200000 },
      "reward": { "reward_type": "FIXED", "fixed_amount": 20000 }
    },
    "config_spec": {
      "eligibility": { "order_sequence_mode": "FIRST_QUALIFYING", "min_amount": 200000 },
      "reward": { "reward_type": "FIXED", "fixed_amount": 20000 }
    }
  }'`,
  },
  PARSE: {
    label: "Đọc thể lệ & dò mơ hồ",
    code: `curl -X POST http://localhost:8000/api/v1/parse-and-check-ambiguity \\
  -H "Content-Type: application/json" \\
  -d '{
    "campaign_id": "draft-01",
    "promise_text_vi": "Hoàn 10% tối đa 20.000đ cho đơn đầu tiên từ 100.000đ. Tối đa 1 lượt/toàn chương trình.",
    "include_comparison": true
  }'`,
  },
};

export default function ApiHubPage() {
  const [activeSnippet, setActiveSnippet] = useState<
    "CI_GATE" | "VERIFY" | "PARSE"
  >("CI_GATE");
  const [copied, setCopied] = useState(false);

  const currentCode = CODE_SNIPPETS[activeSnippet].code;

  const handleCopy = () => {
    if (typeof navigator !== "undefined") {
      navigator.clipboard.writeText(currentCode);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    }
  };

  return (
    <div className="mx-auto max-w-[1160px] space-y-5 px-3 py-5 sm:px-6 sm:py-6">
      {/* Header Card */}
      <section className="surface-card animate-reveal border-l-4 border-l-[#A50064] p-5 sm:p-6">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="max-w-2xl">
            <span className="inline-flex items-center gap-1.5 rounded-md border border-[#F5CFE4] bg-[#FDF2F8] px-2.5 py-0.5 font-mono text-[11px] font-semibold text-[#A50064]">
              OpenAPI 3.1 · Webhook CI/CD
            </span>
            <h1 className="mt-2.5 text-xl font-bold tracking-[-0.02em] text-[#0F172A] sm:text-2xl">
              Tích hợp cổng kiểm duyệt vào hệ thống khuyến mãi
            </h1>
            <p className="mt-1.5 text-xs leading-relaxed text-[#475569] sm:text-[13px]">
              Gắn trực tiếp Giữ Lời vào quy trình xuất bản chiến dịch (CMS / CI/CD) để tự động chặn sai lệch tiền trong dưới 100 ms mà không cần truy cập dữ liệu giao dịch người dùng thật.
            </p>
          </div>

          <a
            href="/scalar"
            target="_blank"
            rel="noopener noreferrer"
            className="btn-primary h-9 shrink-0 px-4"
          >
            Mở tài liệu tương tác (Scalar)
            <ExternalLink className="h-3.5 w-3.5 text-[#F472B6]" />
          </a>
        </div>

        {/* 3 Clean Value Pillars */}
        <div className="mt-5 grid grid-cols-1 gap-3 text-xs md:grid-cols-3">
          <div className="surface-inset p-4">
            <GitPullRequest className="h-4 w-4 text-[#A50064]" />
            <h2 className="mt-2 font-semibold text-[#0F172A]">
              1. Khóa xuất bản tự động
            </h2>
            <p className="mt-1 leading-relaxed text-[#475569]">
              CMS gọi cổng CI trước khi bấm xuất bản. Khi có phản ví dụ lệch tiền hoặc trượt test hồi quy, hệ thống trả về{" "}
              <code className="rounded bg-[#FEF2F2] px-1 py-0.5 font-mono text-[#B91C1C]">BLOCK_RELEASE</code>.
            </p>
          </div>
          <div className="surface-inset p-4">
            <Shield className="h-4 w-4 text-[#059669]" />
            <h2 className="mt-2 font-semibold text-[#0F172A]">
              2. Không chạm dữ liệu cá nhân
            </h2>
            <p className="mt-1 leading-relaxed text-[#475569]">
              Chỉ phân tích văn bản thể lệ và cấu hình quy tắc trước giờ lên sóng — không đọc PII và không ảnh hưởng độ trễ thanh toán thời gian thực.
            </p>
          </div>
          <div className="surface-inset p-4">
            <CheckCircle2 className="h-4 w-4 text-[#0F172A]" />
            <h2 className="mt-2 font-semibold text-[#0F172A]">
              3. Dấu vết kiểm toán đầy đủ
            </h2>
            <p className="mt-1 leading-relaxed text-[#475569]">
              Mỗi lần chấm cổng đều lưu <code className="font-mono text-[#0F172A]">audit_id</code>,{" "}
              <code className="font-mono text-[#0F172A]">reviewer_id</code>, mã băm phiên bản SHA-256 và hỗ trợ phân quyền RBAC /{" "}
              <code className="font-mono text-[#0F172A]">X-API-Key</code>.
            </p>
          </div>
        </div>
      </section>

      {/* Endpoint Table */}
      <section className="surface-card overflow-hidden">
        <div className="border-b border-slate-200/80 bg-[#FAFBFC] px-5 py-3.5">
          <h2 className="text-[13px] font-semibold tracking-[-0.01em] text-[#0F172A]">
            Các điểm cuối API chính
          </h2>
        </div>
        <div className="divide-y divide-slate-200/70">
          {ENDPOINTS.map((ep) => (
            <div
              key={ep.path}
              className="flex flex-col gap-1.5 px-5 py-3.5 text-xs transition hover:bg-[#F8FAFC]/80 sm:flex-row sm:items-center sm:justify-between sm:gap-4"
            >
              <div className="flex items-center gap-2.5">
                <span className="rounded-md border border-[#A7F3D0] bg-[#ECFDF5] px-2 py-0.5 font-mono text-[10.5px] font-bold text-[#065F46]">
                  {ep.method}
                </span>
                <code className="font-mono text-xs font-semibold text-[#0F172A]">
                  {ep.path}
                </code>
              </div>
              <p className="text-[#475569] sm:text-right">{ep.desc}</p>
            </div>
          ))}
        </div>
      </section>

      {/* Interactive Code Sample Card */}
      <section className="surface-card overflow-hidden">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200/80 bg-[#FAFBFC] px-5 py-3">
          <div className="flex flex-wrap items-center gap-2.5">
            <Terminal className="h-4 w-4 text-[#475569]" />
            <div className="inline-flex rounded-lg border border-slate-200/90 bg-[#F3F5F8] p-0.5 text-xs">
              {(Object.keys(CODE_SNIPPETS) as Array<keyof typeof CODE_SNIPPETS>).map(
                (key) => (
                  <button
                    key={key}
                    type="button"
                    onClick={() => setActiveSnippet(key)}
                    className={`rounded-md px-2.5 py-1 font-medium transition ${
                      activeSnippet === key
                        ? "bg-white font-semibold text-[#0F172A] shadow-sm"
                        : "text-[#475569] hover:text-[#0F172A]"
                    }`}
                  >
                    {CODE_SNIPPETS[key].label}
                  </button>
                ),
              )}
            </div>
          </div>

          <button
            type="button"
            onClick={handleCopy}
            className="btn-secondary h-8"
          >
            {copied ? (
              <>
                <Check className="h-3.5 w-3.5 text-[#059669]" /> Đã chép lệnh
              </>
            ) : (
              <>
                <Copy className="h-3.5 w-3.5 text-[#64748B]" /> Sao chép cURL
              </>
            )}
          </button>
        </div>

        <pre className="overflow-x-auto bg-[#0F172A] p-5 font-mono text-xs leading-relaxed text-slate-100">
          {currentCode}
        </pre>
      </section>
    </div>
  );
}
