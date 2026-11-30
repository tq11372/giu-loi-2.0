"use client";

import React from "react";
import { CheckCircle2, ExternalLink, GitPullRequest, Shield, Terminal } from "lucide-react";

export default function ApiHubPage() {
  const curlSnippet = `curl -X POST http://localhost:8000/api/v1/campaigns/momo-tet-2027/ci-gate \\
  -H "Content-Type: application/json" \\
  -H "X-API-Key: \${GIU_LOI_API_KEY:-}" \\
  -d '{
    "reviewer_id": "ops.reviewer@momo.vn",
    "promise_spec": { "eligibility": { "order_sequence_mode": "FIRST_SUCCESSFUL_TX", "min_amount": 200000 }, "reward": { "fixed_amount": 20000 } },
    "candidate_config_spec": { "eligibility": { "order_sequence_mode": "FIRST_QUALIFYING", "min_amount": 200000 }, "reward": { "fixed_amount": 20000 } }
  }'`;

  return (
    <div className="mx-auto max-w-[1200px] space-y-6 px-4 py-8 sm:px-6">
      <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <span className="rounded-full bg-emerald-50 px-3 py-1 text-xs font-bold text-emerald-700 ring-1 ring-emerald-200">
              Enterprise B2B Integration
            </span>
            <h1 className="mt-2 text-xl font-extrabold text-slate-900">
              CỔNG TÍCH HỢP PRE-PUBLISH CI/CD GATE & OPENAPI 3.1
            </h1>
            <p className="mt-1 text-sm text-slate-600">
              Cắm thẳng Giữ Lời 2.0 vào hệ thống quản trị khuyến mãi (Campaign CMS) của Ví điện tử /
              Sàn TMĐT để tự động chặn phát hành chiến dịch sai lệch chỉ trong &lt; 100ms, không cần
              truy cập dữ liệu giao dịch cá nhân của khách hàng.
            </p>
          </div>

          <a
            href="/scalar"
            target="_blank"
            rel="noopener noreferrer"
            className="inline-flex items-center gap-2 rounded-xl bg-slate-900 px-5 py-3 text-xs font-bold text-white shadow-sm transition hover:bg-slate-800"
          >
            Mở Tài liệu Tương tác OpenAPI 3.1 (Scalar) <ExternalLink className="h-4 w-4" />
          </a>
        </div>

        <div className="mt-6 grid grid-cols-1 gap-4 md:grid-cols-3 text-xs">
          <div className="rounded-xl border border-slate-200 bg-slate-50 p-4">
            <GitPullRequest className="h-5 w-5 text-emerald-600" />
            <h3 className="mt-2 font-bold text-sm text-slate-900">
              1. Pre-Publish CMS Webhook
            </h3>
            <p className="mt-1 text-slate-600 leading-relaxed">
              Trước khi nhân viên vận hành bấm nút &ldquo;Xuất bản chiến dịch&rdquo;, CMS gọi{" "}
              <code>POST /api/v1/campaigns/&#123;id&#125;/ci-gate</code>. Nếu Z3 tìm thấy phản ví dụ
              hoặc trượt bài test hồi quy, lệnh xuất bản tự động bị khóa (<code>BLOCK_RELEASE</code>).
            </p>
          </div>
          <div className="rounded-xl border border-slate-200 bg-slate-50 p-4">
            <Shield className="h-5 w-5 text-emerald-600" />
            <h3 className="mt-2 font-bold text-sm text-slate-900">
              2. Zero-PII & Zero Latency Impact
            </h3>
            <p className="mt-1 text-slate-600 leading-relaxed">
              Chỉ kiểm tra văn bản Thể lệ và JSON Cấu hình trước giờ lên sóng — tuyệt đối không chạm
              vào dữ liệu cá nhân (PII) và không làm chậm luồng thanh toán QR thời gian thực dù chỉ
              1 mili-giây.
            </p>
          </div>
          <div className="rounded-xl border border-slate-200 bg-slate-50 p-4">
            <CheckCircle2 className="h-5 w-5 text-emerald-600" />
            <h3 className="mt-2 font-bold text-sm text-slate-900">
              3. Truy vết Kiểm toán &amp; Kiểm soát Chi phí
            </h3>
            <p className="mt-1 text-slate-600 leading-relaxed">
              Bộ đệm SHA-256 cho LLM &amp; Vision hạn chế gọi lại trùng lặp; phần giải Z3 chạy cục
              bộ (trung bình ~57 ms trên bộ 200 ca). Mỗi lượt chấm <code>/ci-gate</code> đều lưu
              nhật ký kiểm toán (<code>audit_id</code>, <code>reviewer_id</code>, mã băm phiên bản)
              và hỗ trợ xác thực <code>X-API-Key</code>.
            </p>
          </div>
        </div>

        <div className="mt-6">
          <div className="mb-2 flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-slate-700">
            <Terminal className="h-4 w-4" /> Ví dụ Gọi Cổng Chặn Phát Hành Tự Động (CI/CD Gate)
          </div>
          <pre className="overflow-x-auto rounded-xl bg-slate-950 p-4 font-mono text-xs leading-relaxed text-emerald-300">
            {curlSnippet}
          </pre>
        </div>
      </div>
    </div>
  );
}
