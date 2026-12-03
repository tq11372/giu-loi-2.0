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
import unicodedata

from app.schema.promo_ir import (
    CampaignSpec,
    ClauseCoverageItem,
    CoverageTier,
    normalize_nfc,
    utf16_code_unit_offset,
)

_FOLDED_COUNT = r"(?:\d+(?:[.,]\d{3})*|mot|hai|ba|bon|tu|nam|sau|bay|tam|chin|muoi)"
_QUOTA_UNIT = r"(?:luot(?:\s+dung)?|lan(?:\s+su\s+dung)?|ma|suat|phieu|voucher)"
_QUOTA_SCOPE = (
    r"(?:cua\s+hang|chi\s+nhanh|diem\s+ban|nha\s+ban|thuong\s+hieu|dich\s+vu|"
    r"thiet\s+bi|ho\s+gia\s+dinh|ma)"
)
_QUOTA_PERIOD = r"(?:tuan|thang|quy|nam)"

# These conditions require facts beyond PromoIR. Match on folded Vietnamese so
# spelling, accents and spacing do not affect review; keep the original clause for UI.
_EXTERNAL_QUOTA = re.compile(
    rf"\b{_FOLDED_COUNT}\s+{_QUOTA_UNIT}\s*"
    rf"(?:/|(?:(?:moi|trong|ca|mot|hang)\s+)+)\s*{_QUOTA_PERIOD}\b"
    rf"|\b(?:moi|trong|ca|hang)\s+{_QUOTA_PERIOD}\b.{{0,75}}\b{_FOLDED_COUNT}\s+{_QUOTA_UNIT}\b"
    rf"|\b{_FOLDED_COUNT}\s+{_QUOTA_UNIT}\s*(?:/|(?:cho\s+)?(?:moi|tung|theo)\s+)\s*"
    rf"(?:moi\s+)?{_QUOTA_SCOPE}\b"
    rf"|\b(?:moi|tung|theo|mot)\s+{_QUOTA_SCOPE}\b.{{0,55}}\b{_FOLDED_COUNT}\s+{_QUOTA_UNIT}\b"
    rf"|\b(?:so\s+(?:luong\s+)?{_QUOTA_UNIT}|(?:het|du)\s+{_QUOTA_UNIT})\b"
    r".{0,45}\b(?:co\s+han|gioi\s+han|moi\s+ngay|trong\s+ngay|da\s+cap)\b"
    rf"|\b(?:co|chi\s+co|phat\s+hanh|gioi\s+han)\s+{_FOLDED_COUNT}\s+(?:suat|ma|phieu|voucher)\b"
    rf"|\b{_FOLDED_COUNT}\s+{_QUOTA_UNIT}\b.{{0,30}}\b"
    rf"(?:bat\s+ky\s+)?{_FOLDED_COUNT}\s+(?:ngay|tuan|thang)\s+"
    r"(?:gan\s+nhat|lien\s+tiep|truot|tinh\s+lui|nao)\b"
    rf"|\b(?:trong\s+vong|bat\s+ky)\s+{_FOLDED_COUNT}\s+(?:ngay|tuan|thang)\b"
    rf".{{0,65}}\b(?:khong\s+qua|toi\s+da|gioi\s+han)\s+{_FOLDED_COUNT}\s+{_QUOTA_UNIT}\b"
)
_EXTERNAL_SCOPE_RULES: tuple[tuple[re.Pattern[str], str], ...] = (
    (_EXTERNAL_QUOTA, "Cần kiểm tra hạn mức theo kỳ, theo nhóm hoặc tổng số suất của chương trình."),
    (
        re.compile(r"qua nua dem|(?:den|toi).{0,24}(?:hom|ngay) sau"),
        "Khung giờ kéo dài sang ngày kế tiếp cần người duyệt.",
    ),
    (
        re.compile(
            rf"\b{_FOLDED_COUNT}\s+(?:hoa don|don hang|khach(?: hang)?|nguoi|suat)"
            r"\s+(?:thanh toan\s+)?(?:som nhat|dau tien\s+(?:moi|trong)\s+(?:ngay|toi|sang|trua|chieu|dem|tuan|thang|dot))"
            rf"|\b{_FOLDED_COUNT}\s+(?:khach(?: hang)?|nguoi|suat)\s+(?:thanh toan\s+)?dau tien\b"
        ),
        "Ưu đãi phụ thuộc thứ tự thanh toán của nhiều khách.",
    ),
    (
        re.compile(rf"\b(?:{_FOLDED_COUNT}\s+(?:ngay|tuan)\s+(?:lien tiep|truot)|cua so truot)\b"),
        "Giới hạn lượt trong cửa sổ trượt cần đối chiếu lịch sử.",
    ),
    (
        re.compile(r"\b(?:co|mua)\s+ca\s+.+?\s+(?:lan|va)\s+\S"),
        "Cần biết từng mặt hàng trong cùng giỏ.",
    ),
    (
        re.compile(
            r"(?:sau|6)\s+(?:chu\s+)?so\s+dau(?:\s+tien)?\s+(?:cua\s+)?the"
            r"|\bdau\s+so\s+the\s+(?:la\s+)?\d{6}\b"
        ),
        "Cần kiểm tra đầu số thẻ của giao dịch.",
    ),
    (
        re.compile(
            rf"(?:tra hang|hoan tra|hoan don).{{0,70}}(?:"
            rf"{_FOLDED_COUNT}\s+(?:gio|ngay)\b|sau (?:khi het han|han|thoi han))"
        ),
        "Quyết định thu hồi phụ thuộc thời hạn trả hàng sau thanh toán.",
    ),
    (
        re.compile(
            rf"\b(?:cham\s+nhat|trong\s+vong)\s+{_FOLDED_COUNT}\s+(?:ngay|gio)"
            r"\s+(?:ke\s+tu|tinh\s+tu)\s+(?:(?:luc|khi)\s+)?"
            r"(?:giao(?:\s+hang)?\s+thanh\s+cong|thanh\s+toan)\b"
        ),
        "Cần đối chiếu thời hạn trả thưởng theo thời điểm giao hàng hoặc thanh toán.",
    ),
    (
        re.compile(
            r"\b(?:hang|phan\s+hang)\s+(?:bac|vang|kim\s+cuong|bach\s+kim)\b"
            r"|\b(?:da\s+gan|vua\s+mo)\s+vi\b"
            r"|\bchua\s+tung\s+nhan\s+(?:voucher|phieu|ma)\b"
        ),
        "Cần dữ liệu về phân hạng, thời điểm mở ví hoặc lịch sử nhận ưu đãi.",
    ),
    (
        re.compile(
            r"\b(?:lan\s+dau\s+(?:tien\s+)?(?:tra\s+gop|dung\s+tra\s+gop|su\s+dung\s+tra\s+gop)"
            r"|(?:da\s+tung|truoc\s+day\s+chua|chua\s+tung)\s+"
            r"(?:mua|thanh\s+toan|dat|giao\s+dich|su\s+dung)"
            r"|(?:da\s+)?(?:hon\s+|tu\s+)?(?:\d+|[a-z]+)\s+(?:ngay|tuan|thang)\s+"
            r"(?:khong\s+co|khong)\s+(?:giao\s+dich|thanh\s+toan|su\s+dung)"
            r"|(?:vua|lan\s+dau(?:\s+tien)?)\s+(?:them|gan)\s+the)\b"
        ),
        "Cần đối chiếu lịch sử sử dụng sản phẩm, dịch vụ hoặc thẻ của từng khách.",
    ),
    (
        re.compile(
            r"\b(?:duoc(?:\s+[a-z0-9]+){0,3}\s+nhan\s+tin|duoc\s+(?:chon|moi)\s+(?:tham\s+gia|nhan\s+uu\s+dai)"
            r"|trung\s+(?:thuong|quay\s+so)|quay\s+so\s+(?:nhan|trung)"
            r"|(?:dien\s+thoai|so\s+(?:dien\s+thoai|dang\s+ky)).{0,35}"
            r"(?:phai\s+trung|trung\s+khoi|khop\s+voi)"
            r"|(?:vao|truy\s+cap)\s+trang\s+chuong\s+trinh\s+de\s+nhan)\b"
        ),
        "Cần xác minh danh sách nhận ưu đãi, kết quả rút thưởng hoặc thông tin định danh.",
    ),
    (
        re.compile(
            rf"\b(?:tich\s+(?:(?:{_FOLDED_COUNT})\s+)?(?:tem|diem)"
            r"|(?:phieu|voucher|ma)\s+co\s+hieu\s+luc\s+"
            rf"(?:trong\s+)?{_FOLDED_COUNT}\s+(?:ngay|tuan|thang|gio)"
            r"|(?:mua\s+xong|sau\s+khi\s+(?:mua|thanh\s+toan)).{0,30}"
            r"(?:con\s+duoc|nhan\s+them|duoc\s+tang)\s+(?:phieu|voucher|ma))\b"
        ),
        "Cần kiểm tra tích điểm, phát phiếu cho lần mua sau hoặc thời hạn của phiếu.",
    ),
    (
        re.compile(
            r"\b(?:dang\s+ky\s+tai\s+khoan\s+chung\s+khoan"
            r"|mo\s+(?:moi\s+)?tai\s+khoan(?:\s+[a-z0-9]+){0,3}\s+tai\b"
            r"|(?:quet|dung|thanh\s+toan\s+(?:bang|qua))\s+(?:ma\s+)?"
            r"(?:vnpay[- ]?qr|qr(?:[- ]?pay)?)\s+(?:tren|trong|tu)\s+(?:app|ung\s+dung)"
            r"|(?:phu\s+phi|cuoc\s+phi)\s+(?:nam\s+ngoai|khong\s+tinh\s+vao)\s+(?:phan\s+)?cuoc)\b"
        ),
        "Cần kiểm tra bước đăng ký, kênh thanh toán hoặc cấu phần cước thực tế.",
    ),
    (
        re.compile(
            # Uppercase or punctuated brand names survive folding; exclude generic card names.
            r"\bthe\s+(?:visa|mastercard|jcb|amex|napas)\b"
            r"|\bthe\s+(?:[a-z0-9-]*bank|mb|bidv|hsbc|ocb|msb|tpb|vcb|vib|acb)\b"
        ),
        "Cần đối chiếu tổ chức phát hành, mạng lưới hoặc dòng thẻ cụ thể.",
    ),
)
_CLOCK_TIME = r"([01]?\d|2[0-3])(?:[:h]([0-5]\d)|h|\s+gio(?:\s+([0-5]\d)\s*phut)?)"
_CLOCK_RANGE = re.compile(
    rf"(?<!\d){_CLOCK_TIME}(?:\s+hom\s+nay)?\s*(?:den|toi|[-–—])\s*{_CLOCK_TIME}(?!\d)"
)
_NEW_ONLY = re.compile(
    r"(?<!không )\bchỉ\s+(?:(?:áp dụng|dành)\s+cho\s+)?khách(?:\s+hàng)?\s+mới\b", re.I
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
        h1, m1_compact, m1_written, h2, m2_compact, m2_written = match.groups()
        start = (int(h1), int(m1_compact or m1_written or 0))
        end = (int(h2), int(m2_compact or m2_written or 0))
        if start > end:
            return True
    return False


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
_BULLET_PREFIX_RE = re.compile(r"^\s*(?:[-•*▪◦]\s*|\d+[.)]\s+)")


def _fold_vietnamese(text: str) -> str:
    folded = unicodedata.normalize("NFD", text.casefold().replace("đ", "d"))
    return " ".join(
        "".join(ch for ch in folded if not unicodedata.combining(ch)).split()
    )


def has_external_quota(text: str) -> bool:
    return bool(_EXTERNAL_QUOTA.search(_fold_vietnamese(text)))


def _out_of_scope_warning(text: str) -> str | None:
    folded = _fold_vietnamese(text)
    warnings = [reason for pattern, reason in _EXTERNAL_SCOPE_RULES if pattern.search(folded)]
    legacy_warning = next((reason for pattern, reason in _UNMODELED_PATTERNS if pattern.search(text)), None)
    if legacy_warning:
        warnings.append(legacy_warning)
    elif _overnight(folded):
        warnings.append("Khung giờ kéo dài sang ngày kế tiếp cần người duyệt.")
    return " ".join(warnings) or None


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
            if nfc[i] == "." and i + 1 < n and nfc[i + 1] in " \t" and nfc[seg_start:i].strip().isdecimal():
                continue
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

        warning_note = _out_of_scope_warning(clause_text)
        tier = CoverageTier.UNMODELED if warning_note else CoverageTier.FORMALIZED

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


def recheck_source_scope(spec: CampaignSpec) -> CampaignSpec:
    """Apply current scope checks to source carried by previously compiled specs."""
    if not spec.source_text:
        return spec
    _, source_clauses = segment_vietnamese_clauses(spec.source_text)
    warnings = {
        (clause.char_start, clause.char_end): clause
        for clause in source_clauses
        if clause.tier == CoverageTier.UNMODELED
    }
    if not warnings:
        return spec

    coverage = []
    unmodeled = list(spec.unmodeled_clauses)
    for clause in spec.clause_coverage:
        source_warning = warnings.pop((clause.char_start, clause.char_end), None)
        if source_warning is not None:
            if source_warning.text not in unmodeled:
                unmodeled.append(source_warning.text)
            clause = source_warning.model_copy(update={"clause_id": clause.clause_id})
        coverage.append(clause)
    for warning in warnings.values():
        if warning.text not in unmodeled:
            unmodeled.append(warning.text)
        # Some older clients split clauses differently. Highlight their existing spans
        # when they cover the warning, and keep offsets disjoint.
        overlaps = [
            i for i, clause in enumerate(coverage)
            if clause.char_start < warning.char_end and warning.char_start < clause.char_end
        ]
        if not overlaps:
            coverage.append(warning.model_copy(update={"clause_id": f"review-{warning.clause_id}"}))
        for i in overlaps:
            clause = coverage[i]
            coverage[i] = clause.model_copy(update={
                "tier": CoverageTier.UNMODELED,
                "mapped_paths": [],
                "formal_summary": "",
                "warning_note": warning.warning_note,
            })
    return spec.model_copy(update={
        "clause_coverage": sorted(coverage, key=lambda clause: clause.char_start),
        "unmodeled_clauses": unmodeled,
    })
