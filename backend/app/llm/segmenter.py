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

_COUNT = r"(?:\d+|một|hai|ba|bốn|tư|năm|sáu|bảy|tám|chín|mười)"
_CLOCK_RANGE = re.compile(
    r"(?<!\d)([01]?\d|2[0-3])(?:[:h]([0-5]\d)|h)\s*(?:đến|tới|[-–—])\s*"
    r"([01]?\d|2[0-3])(?:[:h]([0-5]\d)|h)(?!\d)", re.IGNORECASE,
)
_NEW_ONLY = re.compile(
    r"\bchỉ\s+(?:(?:áp dụng|dành)\s+cho\s+)?khách(?:\s+hàng)?\s+mới\b", re.I
)
_RETURNING_ALLOWED = re.compile(
    r"\bkhách(?:\s+hàng)?\s+(?:cũ|hiện hữu|đã mua(?: hàng)?(?: rồi)?)\s+"
    r"(?:vẫn\s+|cũng\s+)?(?:dùng được|được (?:dùng|sử dụng|áp dụng|hưởng))\b", re.I
)


def conflicting_customer_clause(text: str) -> re.Match[str] | None:
    """Return the affirmative returning-customer rule if both assertions are present."""
    return _RETURNING_ALLOWED.search(text) if _NEW_ONLY.search(text) else None


def _overnight(text: str) -> bool:
    for match in _CLOCK_RANGE.finditer(text):
        h1, m1, h2, m2 = (int(group or 0) for group in match.groups())
        if (h1, m1) > (h2, m2):
            return True
    return False


_UNMODELED_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"qua nửa đêm|(?:đến|tới).{0,24}(?:hôm|ngày) sau", re.I),
     "Khung giờ kéo dài sang ngày kế tiếp cần người duyệt."),
    (re.compile(rf"\b{_COUNT}\s+(?:hóa đơn|đơn hàng|khách(?: hàng)?|người|suất)"
                r"\s+(?:thanh toán\s+)?(?:sớm nhất|đầu tiên mỗi ngày)", re.I),
     "Ưu đãi phụ thuộc thứ tự thanh toán của nhiều khách."),
    (re.compile(rf"(?:{_COUNT}\s+(?:ngày|tuần)\s+(?:liên tiếp|trượt)|cửa sổ trượt)", re.I),
     "Giới hạn lượt trong cửa sổ trượt cần đối chiếu lịch sử."),
    (re.compile(r"\b(?:có|mua)\s+cả\s+.+?\s+(?:lẫn|và)\s+\S", re.I),
     "Cần biết từng mặt hàng trong cùng giỏ."),
    (re.compile(r"(?:sáu|6)\s+(?:chữ\s+)?số\s+đầu(?:\s+tiên)?\s+(?:của\s+)?thẻ"
                r"|\bđầu\s+số\s+thẻ\s+(?:là\s+)?\d{6}\b", re.I),
     "Cần kiểm tra đầu số thẻ của giao dịch."),
    (re.compile(r"(?:trả hàng|hoàn trả|hoàn đơn).{0,70}(?:"
                rf"{_COUNT}\s+(?:giờ|ngày)\b|sau (?:khi hết hạn|hạn|thời hạn))", re.I),
     "Quyết định thu hồi phụ thuộc thời hạn trả hàng sau thanh toán."),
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
            r"(mua\s+cả\s+.+\s+lẫn\s+|kèm\s+bắp\s+nước|\bbắp\s+nước\b|\bcombo\b"
            r"|(?:tối\s+thiểu|ít\s+nhất|mua\s+từ)\s+\d+\s*(?:sản\s+phẩm|món|vé|ly|cốc|mặt\s+hàng))",
            re.IGNORECASE,
        ),
        "Điều kiện số lượng SKU tối thiểu hoặc giỏ hàng đồng hiện nhiều món nằm ngoài mô hình tổng tiền PromoIR — cần duyệt.",
    ),
    (
        re.compile(
            r"(túi\s+thần\s+tài|sau\s+\d+\s*(?:giờ|ngày\s+làm\s+việc)"
            r"|(?:cho|ở)\s+đơn\s+(?:hàng\s+)?(?:tiếp\s+theo|sau)\b"
            r"|hạn\s+(?:dùng|sử\s+dụng)\s+\d+\s*(?:ngày|giờ|tuần))",
            re.IGNORECASE,
        ),
        "Điều kiện phần thưởng trả chậm / thẻ quà tặng cho đơn tiếp theo / ví chuyên biệt nằm ngoài công thức hoàn tiền tức thì.",
    ),
    (
        re.compile(
            r"(thẻ\s+ảo|prepaid|thẻ\s+trả\s+trước|qua\s+cổng\s+\w+|riêng\s+\w+\s+(?:giảm|hoàn)\s+\d+"
            r"|đầu\s+bin|\bbin\s+\d{4,}"
            r"|thẻ\s+(?:tín\s+dụng|ghi\s+nợ)\s+(?!quốc\s+tế\b|nội\s+địa\b|trong\s+nước\b|hoặc\b|và\b|từ\b|cho\b|đạt\b|khi\b)[A-Za-zÀ-ỹ]{2,})",
            re.IGNORECASE,
        ),
        "Điều kiện phân nhánh theo cổng trung gian / ngân hàng phát hành cụ thể / đầu BIN thẻ / dịch vụ con — cần người duyệt.",
    ),
    (
        re.compile(
            r"(chỉ\s+áp\s+dụng\s+tại\s+(?:các\s+)?(?:cửa\s+hàng\s+ở|khu\s+vực|tỉnh|thành\s+phố|chi\s+nhánh)"
            r"|khu\s+vực\s+(?:tp\.?hcm|hà\s+nội|đà\s+nẵng|miền\s+\w+)"
            r"|tại\s+các\s+cửa\s+hàng\s+ở)",
            re.IGNORECASE,
        ),
        "Điều kiện giới hạn địa lý / khu vực cửa hàng nằm ngoài 12 chiều PromoIR — cần kiểm tra tích hợp bản đồ/merchant.",
    ),
    (
        re.compile(
            r"(sinh\s+nhật|(?:từ|đủ|dưới)\s+\d{1,2}\s*tuổi|độ\s+tuổi|giao\s+hỏa\s+tốc|mini\s+app|phiên\s+bản\s+mới\s+nhất)",
            re.IGNORECASE,
        ),
        "Điều kiện nhân khẩu học (sinh nhật/độ tuổi) hoặc kênh/hình thức giao vận nằm ngoài 12 chiều PromoIR — cần duyệt.",
    ),
    (
        re.compile(
            r"((?:không\s+áp\s+dụng|loại\s+trừ).+?(?:ngoại\s+trừ|trừ\s+trường\s+hợp)"
            r"|(?:không\s+áp\s+dụng|loại\s+trừ)\s+(?:cho\s+)?(?:khách\s+hàng\s+mới|bạn\s+mới)"
            r"|chỉ\s+(?:áp\s+dụng|dành)\s+(?:cho\s+)?khách\s+(?:hàng\s+)?(?:cũ|hiện\s+hữu))",
            re.IGNORECASE,
        ),
        "Điều khoản ngoại lệ chồng chéo hoặc loại trừ riêng khách hàng mới vượt quá mô hình tuyến tính 12 chiều PromoIR — cần duyệt.",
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
        if tier == CoverageTier.FORMALIZED and _overnight(clause_text):
            tier = CoverageTier.UNMODELED
            warning_note = "Khung giờ kéo dài sang ngày kế tiếp cần người duyệt."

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
