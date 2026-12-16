"""Block export, heading merging/normalization, deterministic auto-formatting, and edit application."""

from __future__ import annotations

import re
from typing import Any

from bs4 import BeautifulSoup, NavigableString, Tag

from models import EditRecord

_CN_DIGITS = {
    "零": 0,
    "〇": 0,
    "一": 1,
    "二": 2,
    "两": 2,
    "三": 3,
    "四": 4,
    "五": 5,
    "六": 6,
    "七": 7,
    "八": 8,
    "九": 9,
}

_SENTENCE_END_CHARS = set("。！？….”’」』.!?;:")
_CJK_RANGE = r"\u4e00-\u9fff"
_URL_OR_EMAIL_RE = re.compile(r"(?:https?://\S+|www\.\S+|[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,})")

_IRRELEVANT_META_RE = re.compile(
    r"全文共.*字|建议.*收藏|阅读需要|大家好[，,]?\s*我是|授权声明|"
    r"作者\s*[|｜]|编辑\s*[|｜]|主编\s*[|｜]|著有《|代表作《|扫码|关注公众号"
)

_PURE_CHAPTER_PATTERNS = [
    re.compile(r"^0*(\d{1,2})\s*[./、｜|]?$"),
    re.compile(r"^Part\.?\s*0*(\d{1,2})$", re.IGNORECASE),
    re.compile(r"^第\s*([一二三四五六七八九十百零〇]+|\d+)\s*[部分章节篇讲]$"),
    re.compile(r"^([一二三四五六七八九十]+)[、.]?$"),
]

_H4_DOT_RE = re.compile(r"^(\d+\.\d+\.\d+)\.?\s*(.+)$")
_H3_DOT_RE = re.compile(r"^(\d+\.\d+)\.?\s*(.+)$")

_H2_CN_PATTERNS = [
    re.compile(r"^第([一二三四五六七八九十百零〇]+)(?:部分|章|节|篇|步)\s*[：:、.．]?\s*(.+)$"),
    re.compile(r"^[（(]([一二三四五六七八九十]+|\d+)[）)]\s*[、.．]?\s*(.+)$"),
    re.compile(r"^([一二三四五六七八九十]+)[、.．]\s*(.+)$"),
    re.compile(r"^0*(\d+)[、｜|]\s*(.+)$"),
    re.compile(r"^0(\d+)\.\s*(.+)$"),
]
_H2_ARABIC_RE = re.compile(r"^(\d+)\.\s*(.+)$")

_H3_SUB_PATTERNS = [
    re.compile(r"^[（(]([一二三四五六七八九十]+|\d+)[）)]\s*[、.．]?\s*(.+)$"),
    re.compile(r"^([一二三四五六七八九十]+)[、.．]\s*(.+)$"),
    re.compile(r"^[（(](\d+)[）)]\s*[、.．]?\s*(.+)$"),
    re.compile(r"^(\d+)[、)）]\s*(.+)$"),
]


def parse_chinese_number(s: str) -> int | None:
    """Parse Chinese numerals 1..999 into int."""
    if not s:
        return None
    if s.isdigit():
        return int(s)
    if s in _CN_DIGITS:
        return _CN_DIGITS[s]
    total = 0
    if "百" in s:
        parts = s.split("百", 1)
        hundreds = _CN_DIGITS.get(parts[0], 1) if parts[0] else 1
        total += hundreds * 100
        s = parts[1]
        if s.startswith("零"):
            s = s[1:]
    if "十" in s:
        parts = s.split("十", 1)
        tens = _CN_DIGITS.get(parts[0], 1) if parts[0] else 1
        total += tens * 10
        s = parts[1]
    if s:
        if s in _CN_DIGITS:
            total += _CN_DIGITS[s]
        else:
            return None
    return total if total > 0 else None


def parse_pure_chapter_number(text: str) -> int | None:
    """Return chapter integer if text is a standalone chapter number like '01', 'Part.1', '第一章'."""
    s = re.sub(r"\s+", " ", text).strip()
    if not s or len(s) > 20:
        return None
    for pat in _PURE_CHAPTER_PATTERNS:
        m = pat.match(s)
        if m:
            num = parse_chinese_number(m.group(1))
            if num is not None and num > 0:
                return num
    return None


def _block_text_with_breaks(tag: Tag) -> str:
    """Extract block text representing <br> as ⏎."""
    parts: list[str] = []

    def walk(node: Tag | NavigableString) -> None:
        if isinstance(node, NavigableString):
            parts.append(str(node))
            return
        if not isinstance(node, Tag):
            return
        if node.name == "br":
            parts.append("⏎")
            return
        if node.name in ("script", "style"):
            return
        if tag.name == "li" and node is not tag and node.name in ("ul", "ol"):
            return
        for ch in node.children:
            walk(ch)

    walk(tag)
    raw = "".join(parts)
    raw = re.sub(r"[\r\n\t]+", " ", raw)
    raw = re.sub(r" {2,}", " ", raw)
    return raw.strip()


def enumerate_blocks(root: Tag) -> list[tuple[str, str, bool, Tag]]:
    """Deterministically enumerate content blocks in document order.

    Returns list of (block_id, kind, editable, Tag).
    """
    items: list[tuple[str, str, bool, Tag]] = []
    seq = 0

    def add(kind: str, editable: bool, tag: Tag) -> None:
        nonlocal seq
        seq += 1
        items.append((f"{kind}{seq}", kind, editable, tag))

    for child in list(root.children):
        if not isinstance(child, Tag):
            continue
        name = child.name
        if name in ("h2", "h3", "h4"):
            add(name, True, child)
        elif name == "p":
            if child.get("data-af-placeholder"):
                add("placeholder", False, child)
            elif child.find("script") and not child.get_text(strip=True):
                add("math", False, child)
            elif child.find("img") and not child.get_text(strip=True):
                add("img", False, child)
            else:
                add("p", True, child)
        elif name == "div" and child.get("data-custom-style") == "Image Paragraph":
            add("img", False, child)
        elif name == "figure":
            add("img", False, child)
        elif name in ("ul", "ol"):
            for li in child.find_all("li", recursive=False):
                add("li", True, li)
        elif name == "blockquote":
            ps = child.find_all("p", recursive=False)
            if ps:
                for p in ps:
                    add("quote", True, p)
            else:
                add("quote", True, child)
        elif name == "pre":
            add("code", False, child)
        elif name == "table":
            add("table", False, child)
        elif name == "hr":
            add("hr", False, child)
    return items


def _is_heading_name_candidate(kind: str, text: str) -> bool:
    if not text or len(text) > 40:
        return False
    if kind in ("h2", "h3", "h4"):
        return True
    if kind != "p":
        return False
    if text[-1] in "。！？；…":
        return False
    if re.match(r"^\d+\.\d+", text) or parse_pure_chapter_number(text) is not None:
        return False
    return True


def export_blocks(clean_raw_html: str) -> list[dict[str, Any]]:
    """Export numbered blocks with break/merge/delete hints for AI semantic review."""
    soup = BeautifulSoup(f"<div id='af-root'>{clean_raw_html}</div>", "lxml")
    root = soup.find(id="af-root")
    assert root is not None

    blocks = enumerate_blocks(root)
    texts = [_block_text_with_breaks(t) for _, _, _, t in blocks]
    n_blocks = len(blocks)
    result: list[dict[str, Any]] = []

    for idx, (bid, kind, editable, tag) in enumerate(blocks):
        text = texts[idx]
        hints: list[str] = []
        if editable and text:
            if idx > 0:
                _, prev_kind, prev_edit, _ = blocks[idx - 1]
                prev_text = texts[idx - 1]
                if (
                    prev_edit
                    and prev_kind in ("p", "quote")
                    and kind == prev_kind
                    and prev_text
                    and prev_text[-1] not in _SENTENCE_END_CHARS
                    and prev_text[-1] not in ("：", ":")
                ):
                    hints.append("上段未以句末标点结尾")
            if "⏎" in text:
                for seg in text.split("⏎")[:-1]:
                    if seg and seg[-1] not in _SENTENCE_END_CHARS:
                        hints.append("块内有句中换行")
                        break
            if kind == "p" and len(text) <= 15 and text[-1] not in _SENTENCE_END_CHARS:
                hints.append("极短块位于句中")

            if (
                kind in ("h2", "h3", "h4", "p")
                and parse_pure_chapter_number(text) is not None
                and idx + 1 < n_blocks
                and _is_heading_name_candidate(blocks[idx + 1][1], texts[idx + 1])
            ):
                hints.append("章节序号与名称分列两行（finalize 将自动合并）")

        # Irrelevant intro/outro detection hint in top 5 / last 12 blocks
        in_edge = idx < 5 or idx >= max(0, n_blocks - 12)
        if in_edge:
            if text and _IRRELEVANT_META_RE.search(text):
                hints.append("疑似与核心内容无关的开头/结尾介绍，建议 delete")
            elif kind == "img" and idx >= max(0, n_blocks - 12):
                for adj in range(max(0, idx - 2), min(n_blocks, idx + 3)):
                    if adj != idx and texts[adj] and _IRRELEVANT_META_RE.search(texts[adj]):
                        hints.append("疑似与核心内容无关的结尾作者/二维码图片，建议 delete")
                        break

        result.append(
            {
                "id": bid,
                "kind": kind,
                "editable": editable,
                "text": text,
                "hints": hints,
            }
        )
    return result


def _match_raw_prefix(raw_full: str, pat: re.Pattern[str]) -> str:
    """Return the exact leading prefix in raw_full up to the last capturing group of pat."""
    stripped = raw_full.lstrip()
    lead_len = len(raw_full) - len(stripped)
    m = pat.match(stripped)
    if not m or not m.lastindex:
        return ""
    return raw_full[: lead_len + m.start(m.lastindex)]


def _replace_leading_text_in_tag(tag: Tag, old_prefix: str, new_prefix: str) -> bool:
    """Replace leading prefix across leading text node(s) inside heading tag."""
    full = tag.get_text()
    if not full.startswith(old_prefix):
        return False

    remaining = len(old_prefix)
    inserted = False
    for node in list(tag.descendants):
        if isinstance(node, NavigableString):
            s = str(node)
            if not s:
                continue
            if len(s) <= remaining:
                remaining -= len(s)
                if not inserted:
                    node.replace_with(NavigableString(new_prefix))
                    inserted = True
                else:
                    node.replace_with(NavigableString(""))
                if remaining == 0:
                    return True
            else:
                tail = s[remaining:]
                if not inserted:
                    node.replace_with(NavigableString(new_prefix + tail))
                    inserted = True
                else:
                    node.replace_with(NavigableString(tail))
                return True
    return False


def merge_split_chapter_headings(
    root: Tag,
    block_map: dict[str, tuple[str, bool, Tag]],
) -> list[EditRecord]:
    """Merge standalone chapter number blocks (e.g. '01') with the immediately following title block."""
    records: list[EditRecord] = []
    tag_to_bid = {id(t): bid for bid, (_, _, t) in block_map.items() if t.parent is not None}
    children = [c for c in root.children if isinstance(c, Tag)]

    i = 0
    while i < len(children) - 1:
        curr = children[i]
        nxt = children[i + 1]
        bid1 = tag_to_bid.get(id(curr))
        bid2 = tag_to_bid.get(id(nxt))
        if not bid1 or not bid2:
            i += 1
            continue
        if curr.name not in ("h2", "h3", "h4", "p") or curr.find("img") or curr.find("script"):
            i += 1
            continue

        t1 = _block_text_with_breaks(curr).replace("⏎", "").strip()
        num = parse_pure_chapter_number(t1)
        if num is None:
            i += 1
            continue

        if nxt.name not in ("h2", "h3", "h4", "p") or nxt.find("img") or nxt.find("script") or nxt.get("data-af-placeholder"):
            i += 1
            continue

        t2 = _block_text_with_breaks(nxt).replace("⏎", "").strip()
        if not _is_heading_name_candidate(nxt.name, t2):
            i += 1
            continue

        if re.match(rf"^{num}\.\s+", t2):
            merged_text = t2
        else:
            merged_text = f"{num}. {t2}"

        curr.name = "h2"
        curr.clear()
        curr.append(NavigableString(merged_text))
        nxt.decompose()
        block_map[bid1] = ("h2", True, curr)
        block_map.pop(bid2, None)

        records.append(
            EditRecord(
                block_id=f"{bid1}+{bid2}",
                op="merge_heading",
                edit_type="章节标题合并",
                old_text=f"{t1} ‖ {t2}",
                new_text=merged_text,
                reason="合并分列两行的章节序号与章节名称",
                applied=True,
            )
        )
        i += 2
    return records


def normalize_heading_numbers(
    root: Tag,
    block_map: dict[str, tuple[str, bool, Tag]],
) -> list[EditRecord]:
    """Normalize heading numbers to '1. ', '1.1 ', '1.1.1 ' and align heading levels starting at h2."""
    records: list[EditRecord] = []
    h2_seq = 0

    for bid, (kind, _editable, tag) in list(block_map.items()):
        if tag.parent is None or kind not in ("h2", "h3", "h4"):
            continue
        raw_full = tag.get_text()
        text = re.sub(r"\s+", " ", raw_full).strip()
        if not text:
            continue

        # 1. Explicit 3-level numbering (e.g. 1.4.1 xxx) -> h4
        m4 = _H4_DOT_RE.match(text)
        if m4:
            num_str, rest = m4.group(1), m4.group(2).strip()
            new_full = f"{num_str} {rest}"
            if tag.name != "h4":
                old_tag = tag.name
                tag.name = "h4"
                block_map[bid] = ("h4", True, tag)
                records.append(
                    EditRecord(bid, "heading_level", "标题层级", f"<{old_tag}> {text}", f"<h4> {text}", "三级编号标题对齐为四级标题（h4）", True)
                )
            if text != new_full:
                old_prefix = _match_raw_prefix(raw_full, _H4_DOT_RE)
                if old_prefix and _replace_leading_text_in_tag(tag, old_prefix, f"{num_str} "):
                    records.append(
                        EditRecord(bid, "heading_num", "标题序号", text, new_full, f"规范三级编号间距（{num_str}）", True)
                    )
            continue

        # 2. Explicit 2-level numbering (e.g. 1.1 xxx, 3.3xxx, 1.1. xxx) -> h3
        m3 = _H3_DOT_RE.match(text)
        if m3:
            num_str, rest = m3.group(1), m3.group(2).strip()
            new_full = f"{num_str} {rest}"
            if tag.name != "h3":
                old_tag = tag.name
                tag.name = "h3"
                block_map[bid] = ("h3", True, tag)
                records.append(
                    EditRecord(bid, "heading_level", "标题层级", f"<{old_tag}> {text}", f"<h3> {text}", "二级编号标题对齐为三级标题（h3）", True)
                )
            if text != new_full:
                old_prefix = _match_raw_prefix(raw_full, _H3_DOT_RE)
                if old_prefix and _replace_leading_text_in_tag(tag, old_prefix, f"{num_str} "):
                    records.append(
                        EditRecord(bid, "heading_num", "标题序号", text, new_full, f"规范二级编号间距（{num_str}）", True)
                    )
            continue

        # 3. Top-level numbered heading (1. xxx, 一、xxx, （1）xxx, 第一部分 xxx) -> h2
        m_ar = _H2_ARABIC_RE.match(text)
        if m_ar:
            num = int(m_ar.group(1))
            rest = m_ar.group(2).strip()
            new_full = f"{num}. {rest}"
            if tag.name != "h2":
                old_tag = tag.name
                tag.name = "h2"
                block_map[bid] = ("h2", True, tag)
                records.append(
                    EditRecord(bid, "heading_level", "标题层级", f"<{old_tag}> {text}", f"<h2> {text}", "一级编号标题对齐为二级标题（h2）", True)
                )
            if text != new_full:
                old_prefix = _match_raw_prefix(raw_full, _H2_ARABIC_RE)
                if old_prefix and _replace_leading_text_in_tag(tag, old_prefix, f"{num}. "):
                    records.append(
                        EditRecord(bid, "heading_num", "标题序号", text, new_full, f"规范一级编号格式（{num}.）", True)
                    )
            h2_seq = num
            continue

        matched_h2 = False
        if kind in ("h2", "h3"):
            for pat in _H2_CN_PATTERNS:
                m = pat.match(text)
                if m and (kind == "h2" or "第" in pat.pattern):
                    num = parse_chinese_number(m.group(1))
                    if num is not None:
                        rest = m.group(2).strip()
                        old_prefix = _match_raw_prefix(raw_full, pat)
                        if kind == "h3" and h2_seq > 0:
                            new_prefix = f"{h2_seq}.{num} "
                            new_full = f"{new_prefix}{rest}"
                            if old_prefix and text != new_full and _replace_leading_text_in_tag(tag, old_prefix, new_prefix):
                                records.append(
                                    EditRecord(bid, "heading_num", "标题序号", text, new_full, f"三级标题序号统一为 {h2_seq}.{num}", True)
                                )
                        else:
                            new_full = f"{num}. {rest}"
                            if tag.name != "h2":
                                old_tag = tag.name
                                tag.name = "h2"
                                block_map[bid] = ("h2", True, tag)
                                records.append(
                                    EditRecord(bid, "heading_level", "标题层级", f"<{old_tag}> {text}", f"<h2> {text}", "一级编号标题对齐为二级标题（h2）", True)
                                )
                            if old_prefix and text != new_full and _replace_leading_text_in_tag(tag, old_prefix, f"{num}. "):
                                records.append(
                                    EditRecord(bid, "heading_num", "标题序号", text, new_full, f"二级标题序号统一为阿拉伯数字（{num}.）", True)
                                )
                            h2_seq = num
                        matched_h2 = True
                    break
        if matched_h2:
            continue

        # 4. h3 sub-patterns (（一）xxx, 1）xxx)
        if tag.name == "h3":
            for pat in _H3_SUB_PATTERNS:
                m = pat.match(text)
                if m:
                    sub_n = parse_chinese_number(m.group(1))
                    if sub_n is not None:
                        rest = m.group(2).strip()
                        new_prefix = f"{h2_seq}.{sub_n} " if h2_seq > 0 else f"{sub_n}. "
                        new_full = f"{new_prefix}{rest}"
                        old_prefix = _match_raw_prefix(raw_full, pat)
                        if old_prefix and _replace_leading_text_in_tag(tag, old_prefix, new_prefix):
                            records.append(
                                EditRecord(bid, "heading_num", "标题序号", text, new_full, f"三级标题序号统一为 {new_prefix.strip()}", True)
                            )
                    break

    # 5. If document has headings but NO h2 at all, shift all remaining headings up so highest starts at h2
    active_headings = [
        (bid, kind, tag)
        for bid, (kind, _, tag) in block_map.items()
        if tag.parent is not None and kind in ("h2", "h3", "h4")
    ]
    if active_headings:
        min_lvl = min(int(k[1]) for _, k, _ in active_headings)
        if min_lvl > 2:
            delta = 2 - min_lvl
            for bid, old_kind, tag in active_headings:
                new_lvl = max(2, int(old_kind[1]) + delta)
                new_kind = f"h{new_lvl}"
                txt = re.sub(r"\s+", " ", tag.get_text()).strip()
                tag.name = new_kind
                block_map[bid] = (new_kind, True, tag)
                records.append(
                    EditRecord(
                        bid,
                        "heading_level",
                        "标题层级",
                        f"<{old_kind}> {txt}",
                        f"<{new_kind}> {txt}",
                        f"文档缺少二级标题，整体上移 {abs(delta)} 级以从二级标题开始排列",
                        True,
                    )
                )
    return records


def _format_plain_segment(seg: str, reasons: set[str]) -> str:
    """Apply deterministic CJK formatting rules to a non-URL plain text segment."""
    orig = seg

    def _paren_repl(m: re.Match[str]) -> str:
        inner = m.group(1)
        if re.search(f"[{_CJK_RANGE}]", inner):
            reasons.add("中文括号全角化")
            return f"（{inner}）"
        return m.group(0)

    seg = re.sub(r"\(([^()\n]*)\)", _paren_repl, seg)

    new_seg = re.sub(f"(?<=[{_CJK_RANGE}》」）】”]),(?=\\s*[{_CJK_RANGE}A-Za-z0-9“‘（(《])", "，", seg)
    new_seg = re.sub(f"(?<=[{_CJK_RANGE}]);(?=\\s*[{_CJK_RANGE}A-Za-z0-9])", "；", new_seg)
    new_seg = re.sub(f"(?<=[{_CJK_RANGE}]):(?=\\s*[{_CJK_RANGE}A-Za-z0-9“‘（(《\\[])", "：", new_seg)
    new_seg = re.sub(f"(?<=[{_CJK_RANGE}])\\?+", lambda m: "？" * len(m.group(0)), new_seg)
    new_seg = re.sub(f"(?<=[{_CJK_RANGE}])!+", lambda m: "！" * len(m.group(0)), new_seg)
    if new_seg != seg:
        reasons.add("中文语境标点全角化")
        seg = new_seg

    spaced = re.sub(f"([{_CJK_RANGE}])([A-Za-z0-9])", r"\1 \2", seg)
    spaced = re.sub(f"([A-Za-z0-9])([{_CJK_RANGE}])", r"\1 \2", spaced)
    if spaced != seg:
        reasons.add("中英文/数字间加空格")
        seg = spaced

    dedup = re.sub(r"。{2,}", "。", seg)
    dedup = re.sub(r"，{2,}", "，", dedup)
    if dedup != seg:
        reasons.add("合并重复标点")
        seg = dedup

    collapsed = re.sub(r" {2,}", " ", seg)
    if collapsed != seg:
        reasons.add("合并多余空格")
        seg = collapsed

    return seg if seg != orig else orig


def _format_text_preserving_urls(text: str, reasons: set[str]) -> str:
    parts: list[str] = []
    last = 0
    for m in _URL_OR_EMAIL_RE.finditer(text):
        if m.start() > last:
            parts.append(_format_plain_segment(text[last : m.start()], reasons))
        parts.append(m.group(0))
        last = m.end()
    if last < len(text):
        parts.append(_format_plain_segment(text[last:], reasons))
    return "".join(parts)


def _is_protected_node(node: NavigableString, block_tag: Tag) -> bool:
    parent = node.parent
    while isinstance(parent, Tag):
        if parent.name in ("code", "pre", "a", "script"):
            return True
        if parent is block_tag:
            break
        parent = parent.parent
    return False


def _strip_edge_spaces(tag: Tag, reasons: set[str]) -> None:
    """Strip manual leading fullwidth/ASCII indent spaces and trailing spaces on a block."""
    all_nodes = [
        n for n in list(tag.descendants)
        if isinstance(n, NavigableString) and not (tag.name == "li" and n.find_parent(["ul", "ol"]) is not tag.parent)
    ]
    if not all_nodes:
        return

    first = all_nodes[0]
    if not _is_protected_node(first, tag):
        s0 = str(first)
        stripped = s0.lstrip(" \t\u3000")
        if stripped != s0:
            first.replace_with(NavigableString(stripped))
            reasons.add("清理首行全角/多余空格")

    # Re-fetch last node cleanly
    all_nodes = [
        n for n in list(tag.descendants)
        if isinstance(n, NavigableString) and not (tag.name == "li" and n.find_parent(["ul", "ol"]) is not tag.parent)
    ]
    if all_nodes:
        last = all_nodes[-1]
        if not _is_protected_node(last, tag):
            s1 = str(last)
            stripped = s1.rstrip(" \t\u3000")
            if stripped != s1:
                last.replace_with(NavigableString(stripped))
                reasons.add("清理行尾多余空格")


def auto_format_blocks(
    root: Tag,
    block_map: dict[str, tuple[str, bool, Tag]],
) -> list[EditRecord]:
    """Apply deterministic formatting fixes on editable blocks and record every changed block."""
    records: list[EditRecord] = []
    for bid, (kind, editable, tag) in list(block_map.items()):
        if not editable or tag.parent is None:
            continue
        old_full = _block_text_with_breaks(tag)
        reasons: set[str] = set()

        _strip_edge_spaces(tag, reasons)

        text_nodes = [
            n
            for n in list(tag.descendants)
            if isinstance(n, NavigableString) and not _is_protected_node(n, tag)
        ]
        for node in text_nodes:
            if tag.name == "li" and node.find_parent(["ul", "ol"]) is not tag.parent:
                continue
            orig_s = str(node)
            new_s = _format_text_preserving_urls(orig_s, reasons)
            if new_s != orig_s:
                node.replace_with(NavigableString(new_s))

        nodes_all = [n for n in list(tag.descendants) if isinstance(n, NavigableString)]
        for i in range(len(nodes_all) - 1):
            a_node, b_node = nodes_all[i], nodes_all[i + 1]
            if _is_protected_node(a_node, tag) and _is_protected_node(b_node, tag):
                continue
            sa, sb = str(a_node), str(b_node)
            if not sa or not sb:
                continue
            ca, cb = sa[-1], sb[0]
            need_space = (
                (re.match(f"[{_CJK_RANGE}]", ca) and re.match(r"[A-Za-z0-9]", cb))
                or (re.match(r"[A-Za-z0-9]", ca) and re.match(f"[{_CJK_RANGE}]", cb))
            )
            if need_space:
                if not _is_protected_node(a_node, tag):
                    new_a = NavigableString(sa + " ")
                    a_node.replace_with(new_a)
                    nodes_all[i] = new_a
                    reasons.add("中英文/数字间加空格")
                elif not _is_protected_node(b_node, tag):
                    new_b = NavigableString(" " + sb)
                    b_node.replace_with(new_b)
                    nodes_all[i + 1] = new_b
                    reasons.add("中英文/数字间加空格")

        new_full = _block_text_with_breaks(tag)
        if new_full != old_full:
            records.append(
                EditRecord(
                    block_id=bid,
                    op="auto_format",
                    edit_type="自动格式修正",
                    old_text=old_full,
                    new_text=new_full,
                    reason="、".join(sorted(reasons)) if reasons else "格式规范化",
                    applied=True,
                )
            )
    return records


def _are_adjacent_siblings(tags: list[Tag]) -> bool:
    for i in range(len(tags) - 1):
        curr = tags[i].next_sibling
        while curr is not None and isinstance(curr, NavigableString) and not str(curr).strip():
            curr = curr.next_sibling
        if curr is not tags[i + 1]:
            return False
    return True


def apply_edits(
    root: Tag,
    block_map: dict[str, tuple[str, bool, Tag]],
    edits: list[dict[str, Any]],
) -> tuple[list[EditRecord], list[EditRecord]]:
    """Apply delete / set_heading / merge / unbreak / replace edits from edits.json."""
    applied: list[EditRecord] = []
    unapplied: list[EditRecord] = []

    for item in edits:
        if not isinstance(item, dict):
            continue
        op = (item.get("op") or "").strip()
        reason = (item.get("reason") or "").strip() or "排版/语义优化"

        if op == "delete":
            bid = (item.get("id") or "").strip()
            edit_type = (item.get("type") or "删除无关内容").strip()
            entry = block_map.get(bid)
            if not entry or entry[2].parent is None:
                unapplied.append(
                    EditRecord(bid, "delete", edit_type, "", "", f"{reason}（未应用：块不存在或已被删除）", False)
                )
                continue
            kind, _editable, tag = entry
            if kind == "img":
                img = tag.find("img")
                src = img.get("src", "") if img else ""
                old_txt = f"[图片: {src}]"
            else:
                old_txt = _block_text_with_breaks(tag)
            parent = tag.parent
            tag.decompose()
            if isinstance(parent, Tag) and parent.name in ("ul", "ol", "blockquote") and not parent.find_all(True) and not parent.get_text(strip=True):
                parent.decompose()
            block_map.pop(bid, None)
            applied.append(EditRecord(bid, "delete", edit_type, old_txt, "（已删除）", reason, True))

        elif op == "set_heading":
            bid = (item.get("id") or "").strip()
            level = (item.get("level") or "").strip().lower()
            entry = block_map.get(bid)
            if level not in ("h2", "h3", "h4", "p"):
                unapplied.append(
                    EditRecord(bid, "set_heading", "标题层级", "", "", f"{reason}（未应用：不支持的层级 {level}）", False)
                )
                continue
            if not entry or not entry[1] or entry[2].parent is None or entry[2].name not in ("p", "h2", "h3", "h4"):
                unapplied.append(
                    EditRecord(bid, "set_heading", "标题层级", "", "", f"{reason}（未应用：块不存在或不支持变更标签）", False)
                )
                continue
            tag = entry[2]
            old_name = tag.name
            txt = _block_text_with_breaks(tag)
            tag.name = level
            block_map[bid] = (level, True, tag)
            applied.append(
                EditRecord(bid, "set_heading", "标题层级", f"<{old_name}> {txt}", f"<{level}> {txt}", reason, True)
            )

        elif op == "unbreak":
            bid = (item.get("id") or "").strip()
            entry = block_map.get(bid)
            if not entry or not entry[1] or entry[2].parent is None:
                unapplied.append(
                    EditRecord(bid, "unbreak", "断行", "", "", f"{reason}（未应用：块不存在或不可编辑）", False)
                )
                continue
            tag = entry[2]
            old_txt = _block_text_with_breaks(tag)
            brs = list(tag.find_all("br"))
            if not brs:
                unapplied.append(
                    EditRecord(bid, "unbreak", "断行", old_txt, old_txt, f"{reason}（未应用：块内无换行符）", False)
                )
                continue
            for br in brs:
                prev_n = br.previous_sibling
                next_n = br.next_sibling
                prev_ch = str(prev_n)[-1:] if isinstance(prev_n, NavigableString) and str(prev_n) else ""
                next_ch = str(next_n)[:1] if isinstance(next_n, NavigableString) and str(next_n) else ""
                if re.match(r"[A-Za-z0-9,.;:!?)]", prev_ch) and re.match(r"[A-Za-z0-9]", next_ch):
                    br.replace_with(NavigableString(" "))
                else:
                    br.decompose()
            new_txt = _block_text_with_breaks(tag)
            applied.append(EditRecord(bid, "unbreak", "断行", old_txt, new_txt, reason, True))

        elif op == "replace":
            bid = (item.get("id") or "").strip()
            old_s = item.get("old") or ""
            new_s = item.get("new") or ""
            edit_type = (item.get("type") or "润色").strip()
            entry = block_map.get(bid)
            if not entry or not entry[1] or entry[2].parent is None:
                unapplied.append(
                    EditRecord(bid, "replace", edit_type, old_s, new_s, f"{reason}（未应用：块不存在或不可编辑）", False)
                )
                continue
            tag = entry[2]
            full_txt = _block_text_with_breaks(tag)
            count = full_txt.count(old_s) if old_s else 0
            if count != 1:
                unapplied.append(
                    EditRecord(
                        bid,
                        "replace",
                        edit_type,
                        old_s,
                        new_s,
                        f"{reason}（未应用：原文片段在块内匹配次数为 {count}，要求恰好 1 次）",
                        False,
                    )
                )
                continue

            candidate_nodes = [
                n
                for n in list(tag.descendants)
                if isinstance(n, NavigableString)
                and not _is_protected_node(n, tag)
                and old_s in str(n)
            ]
            if len(candidate_nodes) != 1:
                unapplied.append(
                    EditRecord(
                        bid,
                        "replace",
                        edit_type,
                        old_s,
                        new_s,
                        f"{reason}（未应用：修改片段跨越了加粗/链接等格式标签边界）",
                        False,
                    )
                )
                continue

            target_node = candidate_nodes[0]
            target_node.replace_with(NavigableString(str(target_node).replace(old_s, new_s, 1)))
            applied.append(EditRecord(bid, "replace", edit_type, old_s, new_s, reason, True))

        elif op == "merge":
            ids = item.get("ids") or []
            if not isinstance(ids, list) or len(ids) < 2:
                unapplied.append(
                    EditRecord(str(ids), "merge", "段落合并", "", "", f"{reason}（未应用：ids 数量不足）", False)
                )
                continue
            entries = [block_map.get(str(i)) for i in ids]
            if any(e is None or not e[1] or e[2].parent is None for e in entries):
                unapplied.append(
                    EditRecord("+".join(map(str, ids)), "merge", "段落合并", "", "", f"{reason}（未应用：含不存在或不可编辑块）", False)
                )
                continue
            kinds = {e[0] for e in entries if e is not None}
            tags = [e[2] for e in entries if e is not None]
            if len(kinds) != 1 or not _are_adjacent_siblings(tags):
                unapplied.append(
                    EditRecord(
                        "+".join(map(str, ids)),
                        "merge",
                        "段落合并",
                        "",
                        "",
                        f"{reason}（未应用：仅支持合并相邻且同类的块）",
                        False,
                    )
                )
                continue

            old_snippets = [_block_text_with_breaks(t) for t in tags]
            target_tag = tags[0]
            for nxt in tags[1:]:
                left_txt = target_tag.get_text()
                right_txt = nxt.get_text()
                if (
                    left_txt
                    and right_txt
                    and re.match(r"[A-Za-z0-9,.;:!?)]", left_txt[-1])
                    and re.match(r"[A-Za-z0-9]", right_txt[0])
                ):
                    target_tag.append(NavigableString(" "))
                for ch in list(nxt.children):
                    target_tag.append(ch)
                nxt.decompose()
            for bid in ids[1:]:
                block_map.pop(str(bid), None)

            new_snippet = _block_text_with_breaks(target_tag)
            applied.append(
                EditRecord(
                    block_id="+".join(map(str, ids)),
                    op="merge",
                    edit_type="段落合并",
                    old_text=" ‖ ".join(old_snippets),
                    new_text=new_snippet,
                    reason=reason,
                    applied=True,
                )
            )
        else:
            unapplied.append(
                EditRecord(str(item.get("id", "")), op or "unknown", "未知操作", "", "", f"不支持的操作类型: {op}", False)
            )

    return (applied, unapplied)


_CONFLICT_H2_RE = re.compile(r"^(\d+)\.\s+(.+)$")
_CONFLICT_H3_RE = re.compile(r"^(\d+)\.(\d+)\s+(.+)$")
_CONFLICT_H4_RE = re.compile(r"^(\d+)\.(\d+)\.(\d+)\s+(.+)$")


def resolve_heading_conflicts(
    root: Tag,
    block_map: dict[str, tuple[str, bool, Tag]],
) -> list[EditRecord]:
    """Detect heading hierarchy/numbering conflicts (e.g. '1.' inside '1.') and demote conflicting headings."""
    records: list[EditRecord] = []
    active = [
        (bid, kind, tag)
        for bid, (kind, _, tag) in block_map.items()
        if tag.parent is not None and kind in ("h2", "h3", "h4")
    ]
    if not active:
        return records

    h2_nums_by_idx: dict[int, int] = {}
    for idx, (_bid, kind, tag) in enumerate(active):
        if kind == "h2":
            t = re.sub(r"\s+", " ", tag.get_text()).strip()
            m2 = _CONFLICT_H2_RE.match(t)
            if m2:
                h2_nums_by_idx[idx] = int(m2.group(1))

    cur_h2_num = 0
    cur_h3_pair: tuple[int, int] | None = None
    used_h3: set[tuple[int, int]] = set()
    used_h4: set[tuple[int, int, int]] = set()
    sub_h3_counter = 0
    sub_h4_counter = 0
    in_demoted_h2_seq = False
    last_inner_n2 = 0

    def _next_unused_h3_b(a: int) -> int:
        b = max(1, sub_h3_counter + 1)
        while (a, b) in used_h3:
            b += 1
        return b

    def _next_unused_h4_c(a: int, b: int) -> int:
        c = max(1, sub_h4_counter + 1)
        while (a, b, c) in used_h4:
            c += 1
        return c

    for idx, (bid, kind, tag) in enumerate(active):
        if tag.parent is None:
            continue
        raw_full = tag.get_text()
        text = re.sub(r"\s+", " ", raw_full).strip()
        if not text:
            continue

        if kind == "h2":
            m2 = _CONFLICT_H2_RE.match(text)
            if not m2:
                in_demoted_h2_seq = False
                last_inner_n2 = 0
                continue
            n2 = int(m2.group(1))
            rest = m2.group(2).strip()
            later_h2_nums = {v for j, v in h2_nums_by_idx.items() if j > idx}
            is_inner_seq = (
                cur_h2_num > 0
                and (
                    n2 <= cur_h2_num
                    or (
                        in_demoted_h2_seq
                        and n2 == last_inner_n2 + 1
                        and (n2 in later_h2_nums or (cur_h2_num + 1) in later_h2_nums)
                    )
                )
            )
            if is_inner_seq:
                in_demoted_h2_seq = True
                last_inner_n2 = n2
                old_prefix = _match_raw_prefix(raw_full, _CONFLICT_H2_RE)
                if cur_h3_pair is not None:
                    a, b = cur_h3_pair
                    sub_c = _next_unused_h4_c(a, b)
                    sub_h4_counter = sub_c
                    new_prefix = f"{a}.{b}.{sub_c} "
                    new_tag = "h4"
                    used_h4.add((a, b, sub_c))
                else:
                    sub_b = _next_unused_h3_b(cur_h2_num)
                    sub_h3_counter = sub_b
                    new_prefix = f"{cur_h2_num}.{sub_b} "
                    new_tag = "h3"
                    used_h3.add((cur_h2_num, sub_b))
                    cur_h3_pair = None
                _replace_leading_text_in_tag(tag, old_prefix, new_prefix)
                tag.name = new_tag
                block_map[bid] = (new_tag, True, tag)
                new_text = re.sub(r"\s+", " ", tag.get_text()).strip()
                records.append(
                    EditRecord(
                        bid,
                        "heading_conflict",
                        "标题层级冲突降级",
                        f"<h2> {text}",
                        f"<{new_tag}> {new_text}",
                        f"二级标题序号 {n2}. 与当前章节 {cur_h2_num}. 层级冲突，自动降级为 <{new_tag}>",
                        True,
                    )
                )
            else:
                cur_h2_num = n2
                cur_h3_pair = None
                used_h3.clear()
                used_h4.clear()
                sub_h3_counter = 0
                sub_h4_counter = 0
                in_demoted_h2_seq = False
                last_inner_n2 = 0

        elif kind == "h3":
            m3 = _CONFLICT_H3_RE.match(text)
            if not m3:
                continue
            a, b = int(m3.group(1)), int(m3.group(2))
            rest = m3.group(3).strip()
            old_prefix = _match_raw_prefix(raw_full, _CONFLICT_H3_RE)
            if (a, b) in used_h3:
                pa, pb = cur_h3_pair if cur_h3_pair is not None else (a, b)
                sub_c = _next_unused_h4_c(pa, pb)
                sub_h4_counter = sub_c
                new_prefix = f"{pa}.{pb}.{sub_c} "
                _replace_leading_text_in_tag(tag, old_prefix, new_prefix)
                tag.name = "h4"
                block_map[bid] = ("h4", True, tag)
                used_h4.add((pa, pb, sub_c))
                new_text = re.sub(r"\s+", " ", tag.get_text()).strip()
                records.append(
                    EditRecord(
                        bid,
                        "heading_conflict",
                        "标题层级冲突降级",
                        f"<h3> {text}",
                        f"<h4> {new_text}",
                        f"三级标题编号 {a}.{b} 与同级已有编号冲突，自动降级为 <h4>",
                        True,
                    )
                )
            elif cur_h2_num > 0 and a != cur_h2_num:
                if cur_h3_pair is not None:
                    pa, pb = cur_h3_pair
                    sub_c = _next_unused_h4_c(pa, pb)
                    sub_h4_counter = sub_c
                    new_prefix = f"{pa}.{pb}.{sub_c} "
                    _replace_leading_text_in_tag(tag, old_prefix, new_prefix)
                    tag.name = "h4"
                    block_map[bid] = ("h4", True, tag)
                    used_h4.add((pa, pb, sub_c))
                    new_text = re.sub(r"\s+", " ", tag.get_text()).strip()
                    records.append(
                        EditRecord(
                            bid,
                            "heading_conflict",
                            "标题层级冲突降级",
                            f"<h3> {text}",
                            f"<h4> {new_text}",
                            f"三级标题 {a}.{b} 与所属章节 {cur_h2_num}. 归属冲突，自动降级为 <h4>",
                            True,
                        )
                    )
                else:
                    new_b = b if (cur_h2_num, b) not in used_h3 else _next_unused_h3_b(cur_h2_num)
                    new_prefix = f"{cur_h2_num}.{new_b} "
                    _replace_leading_text_in_tag(tag, old_prefix, new_prefix)
                    used_h3.add((cur_h2_num, new_b))
                    cur_h3_pair = (cur_h2_num, new_b)
                    sub_h3_counter = max(sub_h3_counter, new_b)
                    used_h4.clear()
                    sub_h4_counter = 0
                    new_text = re.sub(r"\s+", " ", tag.get_text()).strip()
                    records.append(
                        EditRecord(
                            bid,
                            "heading_conflict",
                            "标题层级冲突降级",
                            f"<h3> {text}",
                            f"<h3> {new_text}",
                            f"三级标题章号 {a}.{b} 与当前章节 {cur_h2_num}. 不一致，对齐为 {cur_h2_num}.{new_b}",
                            True,
                        )
                    )
            else:
                used_h3.add((a, b))
                cur_h3_pair = (a, b)
                sub_h3_counter = max(sub_h3_counter, b)
                used_h4.clear()
                sub_h4_counter = 0

        elif kind == "h4":
            m4 = _CONFLICT_H4_RE.match(text)
            if not m4:
                continue
            a, b, c = int(m4.group(1)), int(m4.group(2)), int(m4.group(3))
            rest = m4.group(4).strip()
            old_prefix = _match_raw_prefix(raw_full, _CONFLICT_H4_RE)
            if (a, b, c) in used_h4:
                # Already at lowest heading level (h4): demote to bold paragraph
                factory = BeautifulSoup("", "lxml")
                strong = factory.new_tag("strong")
                for ch in list(tag.contents):
                    strong.append(ch)
                tag.clear()
                tag.append(strong)
                tag.name = "p"
                block_map[bid] = ("p", True, tag)
                records.append(
                    EditRecord(
                        bid,
                        "heading_conflict",
                        "标题层级冲突降级",
                        f"<h4> {text}",
                        f"<p> {text}",
                        f"四级标题编号 {a}.{b}.{c} 与同级已有编号冲突，自动降级为加粗正文段落",
                        True,
                    )
                )
            elif cur_h3_pair is not None and (a, b) != cur_h3_pair:
                pa, pb = cur_h3_pair
                new_c = c if (pa, pb, c) not in used_h4 else _next_unused_h4_c(pa, pb)
                new_prefix = f"{pa}.{pb}.{new_c} "
                _replace_leading_text_in_tag(tag, old_prefix, new_prefix)
                used_h4.add((pa, pb, new_c))
                sub_h4_counter = max(sub_h4_counter, new_c)
                new_text = re.sub(r"\s+", " ", tag.get_text()).strip()
                records.append(
                    EditRecord(
                        bid,
                        "heading_conflict",
                        "标题层级冲突降级",
                        f"<h4> {text}",
                        f"<h4> {new_text}",
                        f"四级标题 {a}.{b}.{c} 与所属小节 {pa}.{pb} 归属冲突，对齐为 {pa}.{pb}.{new_c}",
                        True,
                    )
                )
            else:
                used_h4.add((a, b, c))
                sub_h4_counter = max(sub_h4_counter, c)

    return records


def repair_layout_once(
    root: Tag,
    block_map: dict[str, tuple[str, bool, Tag]],
) -> list[EditRecord]:
    """Run deterministic layout repairs (<hr>, empty blocks, heading conflicts, formatting)."""
    repairs: list[EditRecord] = []

    for hr in list(root.find_all("hr")):
        hr.decompose()
        repairs.append(EditRecord("layout", "layout_fix", "自动版式修复", "<hr/>", "（已删除）", "移除禁止使用的水平分割线", True))

    for bid, (kind, _editable, tag) in list(block_map.items()):
        if tag.parent is None:
            continue
        if kind in ("h2", "h3", "h4"):
            while tag.contents and isinstance(tag.contents[0], Tag) and tag.contents[0].name == "br":
                tag.contents[0].decompose()
                repairs.append(EditRecord(bid, "layout_fix", "自动版式修复", "<br/>", "", "移除标题首部多余换行", True))
            while tag.contents and isinstance(tag.contents[-1], Tag) and tag.contents[-1].name == "br":
                tag.contents[-1].decompose()
                repairs.append(EditRecord(bid, "layout_fix", "自动版式修复", "<br/>", "", "移除标题尾部多余换行", True))
            if not tag.get_text(strip=True):
                tag.decompose()
                block_map.pop(bid, None)
                repairs.append(EditRecord(bid, "layout_fix", "自动版式修复", f"<{kind}></{kind}>", "（已删除）", "删除空标题标签", True))
        elif kind == "p" and not tag.find("img") and not tag.find("script") and not tag.get_text(strip=True):
            tag.decompose()
            block_map.pop(bid, None)
            repairs.append(EditRecord(bid, "layout_fix", "自动版式修复", "<p></p>", "（已删除）", "删除空段落", True))

    repairs.extend(merge_split_chapter_headings(root, block_map))
    repairs.extend(normalize_heading_numbers(root, block_map))
    repairs.extend(resolve_heading_conflicts(root, block_map))
    repairs.extend(auto_format_blocks(root, block_map))
    return repairs


def polish_html(
    clean_raw_html: str,
    edits: list[dict[str, Any]] | None = None,
) -> tuple[str, list[EditRecord], list[EditRecord]]:
    """Run AI edits, split-chapter heading merge, heading normalization, conflict demotion, and auto-formatting."""
    soup = BeautifulSoup(f"<div id='af-root'>{clean_raw_html}</div>", "lxml")
    root = soup.find(id="af-root")
    assert root is not None

    all_applied: list[EditRecord] = []
    all_unapplied: list[EditRecord] = []

    blocks = enumerate_blocks(root)
    block_map = {bid: (kind, editable, tag) for bid, kind, editable, tag in blocks}

    # 1. AI edits first so `old` strings & block IDs match blocks.json verbatim
    if edits:
        app, unapp = apply_edits(root, block_map, edits)
        all_applied.extend(app)
        all_unapplied.extend(unapp)

    # 2. Merge standalone chapter numbers ('01') with the following title line
    all_applied.extend(merge_split_chapter_headings(root, block_map))

    # 3. Heading numbers & hierarchy alignment starting from h2
    all_applied.extend(normalize_heading_numbers(root, block_map))

    # 4. Detect & demote conflicting heading levels/numbers (e.g. '1.' inside '1.')
    all_applied.extend(resolve_heading_conflicts(root, block_map))

    # 5. Deterministic auto-formatting & edge whitespace cleanup
    all_applied.extend(auto_format_blocks(root, block_map))

    return (root.decode_contents().strip(), all_applied, all_unapplied)


def polish_with_verify_loop(
    clean_raw_html: str,
    edits: list[dict[str, Any]] | None = None,
    indent_mode: str = "none",
    max_rounds: int = 5,
) -> tuple[str, list[EditRecord], list[EditRecord], int, list[str], list[str]]:
    """Apply edits and run multi-round layout verification & repair loop (up to max_rounds)."""
    import verify as _verify

    max_rounds = max(1, int(max_rounds))
    soup = BeautifulSoup(f"<div id='af-root'>{clean_raw_html}</div>", "lxml")
    root = soup.find(id="af-root")
    assert root is not None

    all_applied: list[EditRecord] = []
    all_unapplied: list[EditRecord] = []
    round_logs: list[str] = []

    blocks = enumerate_blocks(root)
    block_map = {bid: (kind, editable, tag) for bid, kind, editable, tag in blocks}

    if edits:
        app, unapp = apply_edits(root, block_map, edits)
        all_applied.extend(app)
        all_unapplied.extend(unapp)

    rounds_used = 0
    layout_issues: list[str] = []
    for round_idx in range(1, max_rounds + 1):
        rounds_used = round_idx
        repairs = repair_layout_once(root, block_map)
        all_applied.extend(repairs)
        cur_html = root.decode_contents().strip()
        layout_issues = _verify.verify_layout(cur_html, indent_mode)
        if not layout_issues:
            round_logs.append(f"第 {round_idx} 轮校验：通过（本轮自动修正 {len(repairs)} 处）")
            break
        round_logs.append(
            f"第 {round_idx} 轮校验：发现 {len(layout_issues)} 项待处理问题（本轮自动修正 {len(repairs)} 处）"
        )
        if round_idx > 1 and not repairs:
            break

    return (root.decode_contents().strip(), all_applied, all_unapplied, rounds_used, round_logs, layout_issues)
