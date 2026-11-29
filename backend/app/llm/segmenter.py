"""Deterministic Unicode-NFC & UTF-16 Safe Vietnamese Clause Segmenter (`P2.1`).

Guarantees (Radar #3):
1. Normalizes input text to canonical Unicode NFC before computing any offset.
2. Never splits inside Vietnamese formatted numbers (`20.000đ`, `1.500.000`, `5.5%`),
   dates (`01.12`), times (`12:00`), or common abbreviations (`TP.HCM`, `v.v.`, `BTC`).
3. Every `ClauseCoverageItem` satisfies:
   - `nfc_text[item.char_start : item.char_end] == item.text` (exact Python slice)
   - `utf16_start` and `utf16_end` align 1-to-1 with JavaScript `String.prototype.slice()`
     even when astral-plane emojis (`🔥`, `🎁`, `💸`) precede the clause.
"""

from __future__ import annotations

import re

from app.schema.promo_ir import (
    ClauseCoverageItem,
    CoverageTier,
    normalize_nfc,
    utf16_code_unit_offset,
)

# Keywords indicating operational/legal clauses outside mathematical checkout configuration
_UNMODELED_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (
        re.compile(
            r"(quyết định của\s+(?:btc|ban tổ chức|momo|chúng tôi|công ty).*?cuối cùng)",
            re.IGNORECASE,
        ),
        "Điều khoản pháp lý chung về thẩm quyền giải quyết tranh chấp.",
    ),
    (
        re.compile(
            r"(dấu hiệu\s+(?:gian lận|trục lợi|đầu cơ|bất thường)|hành vi\s+gian lận)",
            re.IGNORECASE,
        ),
        "Phụ thuộc hệ thống chấm điểm rủi ro / chống gian lận (Fraud Scoring) bên ngoài cấu hình ưu đãi.",
    ),
    (
        re.compile(
            r"(nhận được\s+(?:thông báo|tin nhắn|notification|lời mời)|danh sách\s+khách hàng\s+chọn lọc)",
            re.IGNORECASE,
        ),
        "Phụ thuộc danh sách phân phối thông báo (Push/CRM Target Audience) ngoài cấu hình công thức.",
    ),
    (
        re.compile(
            r"(số lượng\s+(?:ưu đãi|quà tặng|ngân sách)\s+có hạn|kết thúc sớm khi hết ngân sách"
            r"|\b\d+\s*(?:khách|người|suất|đơn)\s*(?:hàng\s+)?(?:sớm\s+nhất|đầu\s+tiên\s+trong\s+ngày)"
            r"|\btop\s*\d+\b)",
            re.IGNORECASE,
        ),
        "Phụ thuộc bộ đếm ngân sách / giới hạn số suất toàn cục thời gian thực (Global Quota Race).",
    ),
    (
        re.compile(
            r"(không có giá trị quy đổi thành tiền mặt|không được chuyển nhượng)",
            re.IGNORECASE,
        ),
        "Quy định pháp lý về tính chất ví/thẻ quà tặng, không ảnh hưởng công thức tính số tiền.",
    ),
    (
        re.compile(
            r"(\bthứ\s+(?:hai|ba|tư|năm|sáu|bảy)\b|\bchủ\s+nhật\b|\bcuối\s+tuần\b)",
            re.IGNORECASE,
        ),
        "Điều kiện lịch theo thứ trong tuần nằm ngoài khung ngày tuyến tính 0..30 của PromoIR — cần người duyệt.",
    ),
    (
        re.compile(
            r"(người\s+giới\s+thiệu|người\s+được\s+(?:mời|giới\s+thiệu)|nhập\s+mã\s+giới\s+thiệu)",
            re.IGNORECASE,
        ),
        "Chương trình giới thiệu đa tác nhân (2 tài khoản liên kết) nằm ngoài phạm vi đơn khách hàng của PromoIR.",
    ),
    (
        re.compile(
            r"(mua\s+cả\s+.+\s+lẫn\s+|kèm\s+bắp\s+nước|\bbắp\s+nước\b|\bcombo\b)",
            re.IGNORECASE,
        ),
        "Điều kiện giỏ hàng bắt buộc đồng hiện nhiều SKU cụ thể nằm ngoài mô hình tổng tiền giao dịch — cần duyệt.",
    ),
    (
        re.compile(
            r"(túi\s+thần\s+tài|sau\s+\d+\s*(?:giờ|ngày\s+làm\s+việc))",
            re.IGNORECASE,
        ),
        "Điều kiện ví nhận thưởng chuyên biệt hoặc độ trễ ghi có sau giao dịch ngoài phạm vi tính số tiền.",
    ),
    (
        re.compile(
            r"(thẻ\s+ảo|prepaid|thẻ\s+trả\s+trước|qua\s+cổng\s+\w+|riêng\s+\w+\s+(?:giảm|hoàn)\s+\d+)",
            re.IGNORECASE,
        ),
        "Điều kiện phân nhánh theo cổng trung gian / đầu BIN thẻ trả trước / dịch vụ con — cần người duyệt kiểm tra.",
    ),
)

# Bullet prefix stripper at start of lines (`- `, `• `, `* `, `1. `, `1) `)
_BULLET_PREFIX_RE = re.compile(r"^\s*(?:[-•*▪◦]|\d+[.)])\s*")


def _is_sentence_boundary(text: str, dot_pos: int) -> bool:
    """Return True iff `text[dot_pos]` is a true clause-ending punctuation mark."""
    ch = text[dot_pos]
    if ch in (";", "\n"):
        return True
    if ch not in (".", "!", "?"):
        return False

    if ch == ".":
        # Do NOT split inside numbers like `20.000`, `1.500.000`, `01.12`
        prev_is_digit = dot_pos > 0 and text[dot_pos - 1].isdigit()
        next_is_digit = dot_pos + 1 < len(text) and text[dot_pos + 1].isdigit()
        if prev_is_digit and next_is_digit:
            return False

        # Do NOT split common Vietnamese abbreviations (`TP.HCM`, `v.v.`, `Tp.`)
        prefix_window = text[max(0, dot_pos - 4) : dot_pos].lower()
        if prefix_window.endswith(("tp", "v.v", "mr", "ms", "dr", "st", "q", "p")):
            return False

    # Require whitespace or end-of-string after `.` / `!` / `?`
    return dot_pos + 1 >= len(text) or text[dot_pos + 1].isspace()


def segment_vietnamese_clauses(raw_text: str) -> tuple[str, list[ClauseCoverageItem]]:
    """Normalize `raw_text` to NFC and split into exact non-overlapping `ClauseCoverageItem`s."""
    nfc = normalize_nfc(raw_text)
    if not nfc.strip():
        return nfc, []

    raw_spans: list[tuple[int, int]] = []
    seg_start = 0
    n = len(nfc)

    for i in range(n):
        if _is_sentence_boundary(nfc, i):
            end_idx = i if nfc[i] == "\n" else i + 1
            raw_spans.append((seg_start, end_idx))
            seg_start = i + 1

    if seg_start < n:
        raw_spans.append((seg_start, n))

    items: list[ClauseCoverageItem] = []
    clause_num = 0

    for span_start, span_end in raw_spans:
        # Trim leading/trailing whitespace & bullet markers while tracking exact offsets!
        s = span_start
        e = span_end
        while s < e and nfc[s].isspace():
            s += 1
        while e > s and nfc[e - 1].isspace():
            e -= 1
        if s >= e:
            continue

        bullet_match = _BULLET_PREFIX_RE.match(nfc[s:e])
        if bullet_match:
            s += bullet_match.end()
        while e > s and nfc[e - 1].isspace():
            e -= 1
        if s >= e:
            continue

        clause_text = nfc[s:e]
        clause_num += 1

        # Preliminary check for unmodeled external/legal clauses
        tier = CoverageTier.FORMALIZED
        warning_note: str | None = None
        for pat, reason in _UNMODELED_PATTERNS:
            if pat.search(clause_text):
                tier = CoverageTier.UNMODELED
                warning_note = reason
                break

        items.append(
            ClauseCoverageItem(
                clause_id=f"c{clause_num}",
                char_start=s,
                char_end=e,
                utf16_start=utf16_code_unit_offset(nfc, s),
                utf16_end=utf16_code_unit_offset(nfc, e),
                text=clause_text,
                tier=tier,
                mapped_paths=[],
                formal_summary="",
                warning_note=warning_note,
            )
        )

    return nfc, items
