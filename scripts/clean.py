"""HTML cleaner: denoising, media placeholders, Zhihu math, promo removal, heading inference, whitelist."""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass
from urllib.parse import parse_qs, unquote, urlparse

from bs4 import BeautifulSoup, Comment, NavigableString, Tag

from models import InferredHeading, MediaPlaceholder, RemovedItem

_DISPLAY_NONE_RE = re.compile(r"(?:^|;)\s*display\s*:\s*none\b", re.IGNORECASE)
_FONT_SIZE_PX_RE = re.compile(r"font-size\s*:\s*([0-9]+(?:\.[0-9]+)?)\s*px", re.IGNORECASE)
_FONT_WEIGHT_RE = re.compile(r"font-weight\s*:\s*(bold|bolder|[6-9]\d\d)", re.IGNORECASE)
_FONT_ITALIC_RE = re.compile(r"font-style\s*:\s*italic", re.IGNORECASE)
_TEXT_UNDERLINE_RE = re.compile(r"text-decoration[^;]*:\s*[^;]*underline", re.IGNORECASE)
_TEXT_STRIKE_RE = re.compile(r"text-decoration[^;]*:\s*[^;]*line-through", re.IGNORECASE)

_TOP_PROMO_RE = re.compile(
    r"点击.{0,4}(?:蓝字|上方|关注)|关注我们|设为星标|星标我们|点个关注"
)
_TAIL_CUT_RE = re.compile(
    r"^(?:往期推荐|往期回顾|推荐阅读|相关阅读|精彩回顾|延伸阅读|[-—–=*·\s]*END[-—–=*·\s]*)$",
    re.IGNORECASE,
)
_QR_PROMO_RE = re.compile(r"扫码|二维码|长按识别|长按关注|识别二维码|关注公众号")
_BOTTOM_PROMO_RE = re.compile(
    r"点赞|在看|转发|分享|留言|关注我们|星标|一键三连|赞同|收藏"
)
_SENTENCE_END_CHARS = set("。，；：！？…,.;:!?\"”’）》】")

_BLOCK_TAGS = {
    "p",
    "h1",
    "h2",
    "h3",
    "h4",
    "h5",
    "h6",
    "ul",
    "ol",
    "blockquote",
    "pre",
    "table",
    "hr",
    "figure",
}

_ALLOWED_TAGS = {
    "p",
    "br",
    "h2",
    "h3",
    "h4",
    "strong",
    "em",
    "u",
    "del",
    "sup",
    "sub",
    "a",
    "ul",
    "ol",
    "li",
    "blockquote",
    "pre",
    "code",
    "table",
    "thead",
    "tbody",
    "tr",
    "th",
    "td",
    "img",
    "figure",
    "figcaption",
    "script",
    "div",
}


@dataclass
class CleanResult:
    clean_html: str
    raw_body_text: str
    raw_img_count: int
    removed_svg_count: int
    formula_count: int
    removed_promos: list[RemovedItem]
    media_placeholders: list[MediaPlaceholder]
    inferred_headings: list[InferredHeading]
    warnings: list[str]


def _non_ws_len(text: str) -> int:
    return len(re.sub(r"\s+", "", text))


def _is_hidden_style(style: str | None) -> bool:
    return bool(style and _DISPLAY_NONE_RE.search(style))


def _media_title(tag: Tag) -> str:
    for attr in ("data-title", "data-name", "name", "title", "data-nickname", "data-text"):
        val = tag.get(attr)
        if isinstance(val, str) and val.strip():
            return val.strip()
    txt = tag.get_text(" ", strip=True)
    if txt and len(txt) <= 80:
        return txt
    return ""


def _replace_media_embeds(
    root: Tag,
    site: str,
    article_url: str,
    placeholders: list[MediaPlaceholder],
) -> None:
    """Replace embedded video/audio/miniprogram/card tags with placeholder paragraphs."""
    # Handle Zhihu LinkCard first -> preserve as link
    if site == "zhihu":
        for card in list(root.select(".LinkCard")):
            if card.parent is None:
                continue
            href = ""
            if card.name == "a" and card.get("href"):
                href = card["href"]
            else:
                a = card.find("a", href=True)
                if a:
                    href = a["href"]
            title_el = card.select_one(".LinkCard-title")
            title = title_el.get_text(" ", strip=True) if title_el else card.get_text(" ", strip=True)
            title = title or href
            p = BeautifulSoup("", "lxml").new_tag("p")
            if href:
                a_new = BeautifulSoup("", "lxml").new_tag("a", href=href)
                a_new.string = title
                p.append(a_new)
            else:
                p.string = title
            card.replace_with(p)

    # Media embed selectors ordered specifically
    rules: list[tuple[str, str]] = [
        ("mpvideo, iframe.video_iframe, mp-common-videosnap, a.video-box, .RichText-video", "视频"),
        ("mp-common-mpaudio, mpvoice, qqmusic, mp-common-audio", "音频"),
        ("mp-miniprogram, .weapp_display_element, mp-common-weapp", "小程序"),
        ("mp-common-profile", "公众号名片"),
        ("mp-common-product, mp-common-redpacket", "商品/活动卡片"),
        ("iframe", "嵌入内容"),
    ]
    soup_factory = BeautifulSoup("", "lxml")
    for selector, kind_label in rules:
        for el in list(root.select(selector)):
            if el.parent is None:
                continue
            title = _media_title(el)
            label = f"[{kind_label}：{title}]" if title else f"[{kind_label}]"
            placeholder_text = f"{label} 请在原文查看：{article_url}"
            p = soup_factory.new_tag("p")
            p["data-af-placeholder"] = "1"
            p.string = placeholder_text
            el.replace_with(p)
            placeholders.append(
                MediaPlaceholder(kind=kind_label, title=title, url=article_url, text=placeholder_text)
            )


def _strip_wechat_code_line_numbers(root: Tag) -> None:
    for line_idx in list(root.select(".code-snippet__line-index")):
        line_idx.decompose()


def _convert_code_blocks(root: Tag) -> None:
    """Normalize WeChat and Zhihu code containers into <pre><code>."""
    factory = BeautifulSoup("", "lxml")

    # WeChat code snippets
    for block in list(root.select("section.code-snippet__fix, pre.code-snippet__js, pre.code-snippet__css, pre[class*='code-snippet']")):
        if block.parent is None:
            continue
        for idx in block.select(".code-snippet__line-index"):
            idx.decompose()
        lang = block.get("data-lang") or ""
        code_lines = [c.get_text() for c in block.select("code")]
        if code_lines:
            code_text = "\n".join(code_lines)
        else:
            code_text = block.get_text("\n")
        pre = factory.new_tag("pre")
        code = factory.new_tag("code")
        if isinstance(lang, str) and lang.strip():
            code["class"] = [f"language-{lang.strip()}"]
        code.string = code_text
        pre.append(code)
        block.replace_with(pre)

    # Zhihu highlight blocks
    for hl in list(root.select("div.highlight")):
        if hl.parent is None:
            continue
        pre_orig = hl.find("pre")
        if pre_orig is None:
            continue
        code_orig = pre_orig.find("code")
        lang_classes = []
        if code_orig and code_orig.get("class"):
            lang_classes = [c for c in code_orig["class"] if c.startswith("language-")]
        pre = factory.new_tag("pre")
        code = factory.new_tag("code")
        if lang_classes:
            code["class"] = lang_classes
        code.string = (code_orig or pre_orig).get_text()
        pre.append(code)
        hl.replace_with(pre)


def _convert_images_and_math(root: Tag, site: str) -> tuple[int, int]:
    """Normalize image src attributes and convert Zhihu formula images to math/tex scripts.

    Returns (normal_image_count, formula_count).
    """
    factory = BeautifulSoup("", "lxml")
    formula_count = 0
    normal_img_count = 0

    for img in list(root.find_all("img")):
        if img.parent is None:
            continue

        # Check Zhihu formula
        src_raw = (img.get("src") or "").strip()
        is_formula = site == "zhihu" and (
            img.has_attr("eeimg")
            or img.has_attr("data-formula")
            or "/equation?tex=" in src_raw
        )
        if is_formula:
            tex = (img.get("alt") or img.get("data-formula") or "").strip()
            if not tex and "/equation?tex=" in src_raw:
                qs = parse_qs(urlparse(src_raw).query)
                tex = (qs.get("tex") or [""])[0].strip()
            if tex:
                is_display = tex.endswith(r"\\") or str(img.get("eeimg") or "") == "2"
                if tex.endswith(r"\\"):
                    tex = tex[:-2].rstrip()
                script = factory.new_tag("script")
                script["type"] = "math/tex; mode=display" if is_display else "math/tex"
                script.string = tex
                img.replace_with(script)
                formula_count += 1
                continue

        # Choose best image URL
        if site == "wechat":
            candidates = [img.get("data-src"), img.get("data-original"), img.get("src")]
        else:
            candidates = [img.get("data-original"), img.get("data-actualsrc"), img.get("src")]

        chosen = ""
        for cand in candidates:
            if isinstance(cand, str) and cand.strip() and not cand.strip().startswith("data:"):
                chosen = cand.strip()
                break

        if not chosen:
            img.decompose()
            continue

        if chosen.startswith("//"):
            chosen = "https:" + chosen

        # Filter tiny 1px/2px tracking pixels
        too_small = False
        for dim_attr in ("width", "height"):
            val = img.get(dim_attr)
            if isinstance(val, str) and val.isdigit() and int(val) <= 2:
                too_small = True
        if too_small:
            img.decompose()
            continue

        img["src"] = chosen
        normal_img_count += 1

    return (normal_img_count, formula_count)


def _unwrap_zhihu_links(root: Tag) -> None:
    for a in root.find_all("a", href=True):
        href = a["href"].strip()
        parsed = urlparse(href)
        if parsed.netloc.lower() == "link.zhihu.com":
            qs = parse_qs(parsed.query)
            if "target" in qs and qs["target"]:
                a["href"] = unquote(qs["target"][0])


def _extract_raw_body_text(root: Tag) -> str:
    """Extract readable prose text excluding placeholders, SVGs, and formula scripts."""
    clone = BeautifulSoup(str(root), "lxml")
    body = clone.body or clone
    for el in list(body.select('[data-af-placeholder="1"], script, style, svg')):
        el.decompose()
    return body.get_text("\n")


def _flatten_containers(root: Tag) -> None:
    """Flatten nested <section>/<div> wrappers into top-level semantic blocks."""
    factory = BeautifulSoup("", "lxml")

    def process_container(container: Tag) -> list[Tag | NavigableString]:
        out: list[Tag | NavigableString] = []
        inline_buf: list[Tag | NavigableString] = []

        def flush_inline() -> None:
            nonlocal inline_buf
            if not inline_buf:
                return
            meaningful = any(
                (isinstance(x, NavigableString) and x.strip())
                or (isinstance(x, Tag) and (x.name in ("img", "script") or x.get_text(strip=True)))
                for x in inline_buf
            )
            if meaningful:
                p = factory.new_tag("p")
                if container.get("style"):
                    p["style"] = container["style"]
                for node in inline_buf:
                    p.append(node)
                out.append(p)
            inline_buf = []

        for child in list(container.children):
            if isinstance(child, Comment):
                continue
            if isinstance(child, NavigableString):
                inline_buf.append(NavigableString(str(child)))
                continue
            if not isinstance(child, Tag):
                continue

            if child.name in ("section", "div", "article", "main", "header", "footer"):
                flush_inline()
                out.extend(process_container(child))
            elif child.name in _BLOCK_TAGS:
                flush_inline()
                out.append(child)
            else:
                inline_buf.append(child)

        flush_inline()
        return out

    new_nodes = process_container(root)
    root.clear()
    for node in new_nodes:
        root.append(node)


def _is_gif_block(tag: Tag) -> bool:
    imgs = tag.find_all("img")
    if not imgs or tag.get_text(strip=True):
        return False
    for img in imgs:
        src = (img.get("src") or "").lower()
        if ".gif" in src or "wx_fmt=gif" in src:
            return True
    return False


def _is_image_only_block(tag: Tag) -> bool:
    return bool(tag.find_all("img")) and not tag.get_text(strip=True)


def _remove_promos(
    root: Tag,
    removed_promos: list[RemovedItem],
    warnings: list[str],
) -> None:
    """Remove top/bottom promotional blocks with a 15% character safety valve."""
    blocks = [c for c in root.children if isinstance(c, Tag)]
    n = len(blocks)
    if n == 0:
        return

    total_chars = sum(_non_ws_len(b.get_text()) for b in blocks)
    marks: dict[int, tuple[str, str]] = {}

    # 1. Top 3 blocks
    for i in range(min(3, n)):
        txt = blocks[i].get_text(" ", strip=True)
        if txt and len(txt) < 50 and _TOP_PROMO_RE.search(txt):
            marks[i] = ("开头引流", "匹配开头关注/星标引流文案")
            for adj in (i - 1, i + 1):
                if 0 <= adj < min(4, n) and _is_gif_block(blocks[adj]):
                    marks.setdefault(adj, ("开头引流", "紧邻开头引流文案的 GIF 图"))

    # 2. Tail truncation in last 40%
    tail_start_min = int(n * 0.6)
    cut_idx: int | None = None
    for i in range(tail_start_min, n):
        if blocks[i].find("img"):
            continue
        txt = blocks[i].get_text(" ", strip=True)
        if txt and len(txt) < 40 and _TAIL_CUT_RE.match(txt):
            cut_idx = i
            break
    if cut_idx is not None:
        for i in range(cut_idx, n):
            marks.setdefault(i, ("文末推荐/END截断", f"命中文末截断标记（自第 {cut_idx + 1} 块起）"))

    # 3. Last 8 blocks
    bottom_start = max(0, n - 8)
    for i in range(bottom_start, n):
        txt = blocks[i].get_text(" ", strip=True)
        if txt and _QR_PROMO_RE.search(txt):
            marks.setdefault(i, ("文末二维码引流", "匹配扫码/关注二维码文案"))
            for adj in range(max(bottom_start, i - 2), min(n, i + 3)):
                if _is_image_only_block(blocks[adj]):
                    marks.setdefault(adj, ("文末二维码图片", "紧邻二维码引导文案的图片"))
        elif txt and len(txt) < 50 and _BOTTOM_PROMO_RE.search(txt):
            marks.setdefault(i, ("文末互动引导", "匹配点赞/在看/分享等文末引导文案"))

    if not marks:
        return

    removed_chars = sum(_non_ws_len(blocks[i].get_text()) for i in marks)
    if total_chars > 0 and (removed_chars / total_chars) > 0.15:
        warnings.append(
            f"去引流安全阀触发：拟删除内容占正文 {removed_chars / total_chars:.1%}（超过 15%），已撤销全部引流删除，请人工核对。"
        )
        return

    for idx in sorted(marks):
        kind, reason = marks[idx]
        b = blocks[idx]
        txt = b.get_text(" ", strip=True)
        if txt:
            snippet = txt
        else:
            imgs = b.find_all("img")
            snippet = imgs[0].get("src", "[图片]") if imgs else "[空块]"
        pos = "开头" if idx < 3 else "文末"
        removed_promos.append(RemovedItem(position=pos, kind=kind, snippet=snippet, reason=reason))
        b.decompose()


def _block_font_size(tag: Tag) -> float | None:
    sizes: list[tuple[float, int]] = []
    for el in [tag, *tag.find_all(True)]:
        style = el.get("style") or ""
        m = _FONT_SIZE_PX_RE.search(style)
        if m:
            txt_len = _non_ws_len(el.get_text())
            if txt_len > 0:
                sizes.append((float(m.group(1)), txt_len))
    if not sizes:
        return None
    # Weighted dominant font-size inside this block
    counter: Counter[float] = Counter()
    for sz, weight in sizes:
        counter[sz] += weight
    return counter.most_common(1)[0][0]


def _is_fully_bold(tag: Tag) -> bool:
    style = tag.get("style") or ""
    if _FONT_WEIGHT_RE.search(style):
        return True
    total_chars = _non_ws_len(tag.get_text())
    if total_chars == 0:
        return False
    bold_chars = 0
    for node in tag.descendants:
        if isinstance(node, NavigableString):
            c_len = _non_ws_len(str(node))
            if c_len == 0:
                continue
            parent = node.parent
            is_bold = False
            while isinstance(parent, Tag) and parent is not tag.parent:
                if parent.name in ("strong", "b") or _FONT_WEIGHT_RE.search(parent.get("style") or ""):
                    is_bold = True
                    break
                if parent is tag:
                    break
                parent = parent.parent
            if is_bold:
                bold_chars += c_len
    return bold_chars == total_chars


def _normalize_and_infer_headings(
    root: Tag,
    site: str,
    inferred_headings: list[InferredHeading],
    warnings: list[str],
) -> None:
    """Shift existing h1-h6 so highest becomes h2, and infer WeChat subheadings."""
    existing_hs = root.find_all(["h1", "h2", "h3", "h4", "h5", "h6"])
    if existing_hs:
        min_lvl = min(int(h.name[1]) for h in existing_hs)
        delta = 2 - min_lvl
        for h in existing_hs:
            new_lvl = max(2, min(4, int(h.name[1]) + delta))
            h.name = f"h{new_lvl}"

    if site != "wechat":
        return

    # Top-level paragraphs not inside list/blockquote/table
    p_blocks = [
        c
        for c in root.children
        if isinstance(c, Tag)
        and c.name == "p"
        and not c.get("data-af-placeholder")
        and not c.find("img")
        and not c.find("script")
    ]
    if not p_blocks:
        return

    # Estimate body modal font size
    size_counter: Counter[float] = Counter()
    for p in p_blocks:
        sz = _block_font_size(p)
        if sz is not None:
            size_counter[round(sz, 1)] += _non_ws_len(p.get_text())
    modal_size = size_counter.most_common(1)[0][0] if size_counter else 15.0

    candidates: list[tuple[Tag, float, str]] = []
    for p in p_blocks:
        txt = re.sub(r"\s+", " ", p.get_text(" ", strip=True)).strip()
        if not (2 <= len(txt) <= 40):
            continue
        if txt[-1] in _SENTENCE_END_CHARS:
            continue
        sz = _block_font_size(p)
        is_large = sz is not None and sz >= modal_size + 2.0
        is_bold = _is_fully_bold(p)
        if is_large or is_bold:
            eff_size = round(sz if sz is not None else modal_size, 1)
            reason = []
            if is_bold:
                reason.append("全句加粗")
            if is_large:
                reason.append(f"字号 {eff_size:g}px ≥ 正文 {modal_size:g}px + 2px")
            candidates.append((p, eff_size, "、".join(reason)))

    if not candidates:
        return

    if len(p_blocks) >= 3 and len(candidates) > 0.4 * len(p_blocks):
        warnings.append(
            f"公众号段落中 {len(candidates)}/{len(p_blocks)}（超过 40%）符合加粗/大字号特征，疑似全文加粗风格，已关闭小标题自动推断。"
        )
        return

    distinct_sizes = sorted({c[1] for c in candidates}, reverse=True)
    top_size = distinct_sizes[0]
    for p, eff_size, reason in candidates:
        level = "h2" if (len(distinct_sizes) == 1 or eff_size == top_size) else "h3"
        txt = re.sub(r"\s+", " ", p.get_text(" ", strip=True)).strip()
        p.name = level
        inferred_headings.append(InferredHeading(level=level, text=txt, reason=reason))


def _whitelist_and_wrap(root: Tag) -> None:
    """Convert inline formatting spans, strip disallowed tags/attrs, wrap images."""
    factory = BeautifulSoup("", "lxml")

    # Convert inline bold/italic/underline/strike spans before unwrapping
    for tag in list(root.find_all(["span", "font", "b", "i", "s", "strike"])):
        if tag.parent is None:
            continue
        if tag.find_parent("pre") is not None:
            tag.unwrap()
            continue
        if tag.name == "b":
            tag.name = "strong"
            continue
        if tag.name == "i":
            tag.name = "em"
            continue
        if tag.name in ("s", "strike"):
            tag.name = "del"
            continue

        style = tag.get("style") or ""
        wraps: list[str] = []
        if _FONT_WEIGHT_RE.search(style):
            wraps.append("strong")
        if _FONT_ITALIC_RE.search(style):
            wraps.append("em")
        if _TEXT_UNDERLINE_RE.search(style):
            wraps.append("u")
        if _TEXT_STRIKE_RE.search(style):
            wraps.append("del")

        if wraps:
            current = tag
            tag.name = wraps[0]
            for extra in wraps[1:]:
                inner = factory.new_tag(extra)
                for ch in list(current.children):
                    inner.append(ch)
                current.append(inner)
                current = inner
        else:
            tag.unwrap()

    # Unwrap any remaining unknown tags
    for tag in list(root.find_all(True)):
        if tag.parent is None:
            continue
        if tag.name not in _ALLOWED_TAGS:
            tag.unwrap()

    # Normalize &nbsp; -> normal space in all text nodes
    for node in list(root.descendants):
        if isinstance(node, NavigableString) and not isinstance(node, Comment):
            s = str(node)
            if "\xa0" in s:
                node.replace_with(NavigableString(s.replace("\xa0", " ")))

    # Strip attributes to whitelist
    for tag in root.find_all(True):
        if tag.name == "a":
            href = tag.get("href")
            tag.attrs = {"href": href} if href else {}
        elif tag.name in ("td", "th"):
            kept = {}
            for k in ("colspan", "rowspan"):
                if tag.get(k):
                    kept[k] = tag[k]
            tag.attrs = kept
        elif tag.name == "img":
            kept = {"src": tag.get("src", "")}
            if tag.get("alt"):
                kept["alt"] = tag["alt"]
            tag.attrs = kept
        elif tag.name == "code":
            classes = [c for c in (tag.get("class") or []) if isinstance(c, str) and c.startswith("language-")]
            tag.attrs = {"class": classes} if classes else {}
        elif tag.name == "script":
            t = tag.get("type", "")
            tag.attrs = {"type": t} if t.startswith("math/tex") else {}
        elif tag.name == "p" and tag.get("data-af-placeholder"):
            tag.attrs = {"data-af-placeholder": "1"}
        elif tag.name == "div" and tag.get("data-custom-style"):
            tag.attrs = {"data-custom-style": tag["data-custom-style"]}
        else:
            tag.attrs = {}

    # Remove empty paragraphs and headings (no text, no img, no math script)
    for tag in list(root.find_all(["p", "h2", "h3", "h4"])):
        if tag.parent is None:
            continue
        if tag.find("img") or tag.find("script"):
            continue
        if not tag.get_text(strip=True):
            tag.decompose()

    # Strip leading/trailing <br> inside headings
    for h in list(root.find_all(["h2", "h3", "h4"])):
        for side in (0, -1):
            while h.contents:
                edge = h.contents[side]
                if isinstance(edge, NavigableString) and not str(edge).strip():
                    edge.extract()
                elif isinstance(edge, Tag) and edge.name == "br":
                    edge.decompose()
                elif isinstance(edge, Tag) and edge.contents:
                    inner = edge.contents[side]
                    if isinstance(inner, NavigableString) and not str(inner).strip():
                        inner.extract()
                    elif isinstance(inner, Tag) and inner.name == "br":
                        inner.decompose()
                    else:
                        break
                else:
                    break

    # Wrap standalone image paragraphs for centered Image Paragraph custom style
    for p in list(root.children):
        if not isinstance(p, Tag) or p.name != "p":
            continue
        if p.parent and p.parent.name == "figure":
            continue
        imgs = p.find_all("img")
        if len(imgs) == 1 and not p.get_text(strip=True):
            div = factory.new_tag("div")
            div["data-custom-style"] = "Image Paragraph"
            p.replace_with(div)
            div.append(p)


def clean_article_html(
    body_html: str,
    site: str,
    article_url: str,
    keep_promo: bool = False,
) -> CleanResult:
    """Clean raw WeChat/Zhihu body HTML into semantic HTML without altering prose wording."""
    soup = BeautifulSoup(f"<div id='af-root'>{body_html}</div>", "lxml")
    root = soup.find(id="af-root")
    assert root is not None

    removed_promos: list[RemovedItem] = []
    media_placeholders: list[MediaPlaceholder] = []
    inferred_headings: list[InferredHeading] = []
    warnings: list[str] = []

    # 1. Denoise: comments, script, style, noscript, display:none children
    for c in list(root.find_all(string=lambda t: isinstance(t, Comment))):
        c.extract()
    for tag in list(root.find_all(["script", "style", "noscript", "hr"])):
        tag.decompose()
    for tag in list(root.find_all(True)):
        if tag.parent is not None and _is_hidden_style(tag.get("style")):
            tag.decompose()

    # Remove decorative inline SVGs
    removed_svg_count = 0
    for svg in list(root.find_all("svg")):
        if svg.parent is not None:
            svg.decompose()
            removed_svg_count += 1

    # Strip WeChat line numbers early so raw text snapshot matches prose
    _strip_wechat_code_line_numbers(root)

    # 2. Media placeholders & Zhihu LinkCard
    _replace_media_embeds(root, site, article_url, media_placeholders)

    # 3. Images and Zhihu math formulas
    raw_img_count, formula_count = _convert_images_and_math(root, site)

    # Snapshot prose text right after denoising, media placeholders, and math extraction
    raw_body_text = _extract_raw_body_text(root)

    # 4. Zhihu external link unwrapping
    if site == "zhihu":
        _unwrap_zhihu_links(root)

    # Code blocks normalization before container flattening
    _convert_code_blocks(root)

    # Flatten wrappers into top-level blocks
    _flatten_containers(root)

    # 5. Remove promos (unless disabled)
    if not keep_promo:
        _remove_promos(root, removed_promos, warnings)

    kept_img_count = len(root.find_all("img"))

    # 6. Heading level shift & WeChat subheading inference
    _normalize_and_infer_headings(root, site, inferred_headings, warnings)

    # 7. Whitelist tags/attrs & wrap standalone images
    _whitelist_and_wrap(root)

    return CleanResult(
        clean_html=root.decode_contents().strip(),
        raw_body_text=raw_body_text,
        raw_img_count=kept_img_count,
        removed_svg_count=removed_svg_count,
        formula_count=formula_count,
        removed_promos=removed_promos,
        media_placeholders=media_placeholders,
        inferred_headings=inferred_headings,
        warnings=warnings,
    )
