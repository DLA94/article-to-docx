"""Fidelity verification: text comparison and image count checks."""

from __future__ import annotations

import difflib
import json
import re
import subprocess
import tempfile
import unicodedata
import zipfile
from pathlib import Path
from typing import Any

from bs4 import BeautifulSoup, Tag

from build import strip_internal_attrs
from models import ArticleState, VerifyResult
from polish import parse_pure_chapter_number
from templates import render as render_template

_ZERO_WIDTH_RE = re.compile(r"[\u200b\u200c\u200d\ufeff\u00ad]")
_LAYOUT_IRRELEVANT_RE = re.compile(
    r"全文共\s*\d+.*字|建议.*收藏|大家好[，,]?\s*我是|作者\s*[|｜]|主编\s*[|｜]"
)


def normalize_text(text: str) -> str:
    """NFKC normalize, remove zero-width chars and all whitespace."""
    s = unicodedata.normalize("NFKC", text)
    s = _ZERO_WIDTH_RE.sub("", s)
    return re.sub(r"\s+", "", s)


def _html_body_prose_text(body_html: str) -> str:
    soup = BeautifulSoup(f"<div id='af-root'>{body_html}</div>", "lxml")
    root = soup.find(id="af-root")
    assert root is not None
    for el in list(root.select('[data-af-placeholder="1"], script, style, svg')):
        el.decompose()
    return root.get_text("\n")


def _ast_text_and_math_count(pandoc_json_str: str) -> tuple[str, int]:
    """Extract Str/Code/CodeBlock text from pandoc AST blocks and count Math nodes."""
    doc = json.loads(pandoc_json_str)
    parts: list[str] = []
    math_count = 0

    def walk(node: Any) -> None:
        nonlocal math_count
        if isinstance(node, dict):
            t = node.get("t")
            if t == "Math":
                math_count += 1
                return
            if t in ("Str", "Code", "CodeBlock"):
                c = node.get("c")
                parts.append(c[-1] if isinstance(c, list) else str(c))
                return
            if t == "Image":
                # Do not mix image alt-text changes with body prose comparison
                return
            for v in node.values():
                walk(v)
        elif isinstance(node, list):
            for x in node:
                walk(x)

    walk(doc.get("blocks", []))
    return ("".join(parts), math_count)


def _pandoc_ast_from_html(full_html: str) -> tuple[str, int]:
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", suffix=".html", delete=True) as tmp:
        tmp.write(full_html)
        tmp.flush()
        proc = subprocess.run(
            ["pandoc", tmp.name, "-f", "html", "-t", "json"],
            capture_output=True,
            text=True,
            check=True,
        )
        return _ast_text_and_math_count(proc.stdout)


def _pandoc_ast_from_docx(docx_path: Path) -> tuple[str, int]:
    proc = subprocess.run(
        ["pandoc", str(docx_path), "-f", "docx", "-t", "json"],
        capture_output=True,
        text=True,
        check=True,
    )
    return _ast_text_and_math_count(proc.stdout)


def _count_html_imgs(body_html: str) -> int:
    soup = BeautifulSoup(f"<div id='af-root'>{body_html}</div>", "lxml")
    return len(soup.find_all("img"))


def _count_docx_blips(docx_path: Path) -> int:
    with zipfile.ZipFile(docx_path, "r") as zf:
        xml = zf.read("word/document.xml").decode("utf-8", errors="replace")
    return xml.count("<a:blip")


def verify_layout(clean_polished_html: str, indent_mode: str = "none") -> list[str]:
    """Check polished HTML for structural/aesthetic layout issues."""
    _ = indent_mode
    soup = BeautifulSoup(f"<div id='af-root'>{clean_polished_html}</div>", "lxml")
    root = soup.find(id="af-root")
    assert root is not None

    layout_issues: list[str] = []
    if root.find("hr"):
        layout_issues.append("文档中包含禁止使用的水平分割线 <hr>")

    headings = root.find_all(["h2", "h3", "h4"])
    if headings and not any(h.name == "h2" for h in headings):
        layout_issues.append("文档存在小标题但缺少二级标题（h2），标题层级未从二级标题开始")

    cur_h2_num = 0
    cur_h3_pair: tuple[int, int] | None = None
    used_h3: set[tuple[int, int]] = set()
    used_h4: set[tuple[int, int, int]] = set()

    for h in headings:
        txt = " ".join(h.get_text(" ", strip=True).split())
        if not txt:
            layout_issues.append(f"存在空标题标签 <{h.name}>")
            continue
        if h.contents and (
            (isinstance(h.contents[0], Tag) and h.contents[0].name == "br")
            or (isinstance(h.contents[-1], Tag) and h.contents[-1].name == "br")
        ):
            layout_issues.append(f"标题 <{h.name}> {txt} 首尾残留多余换行 <br>")
        if parse_pure_chapter_number(txt) is not None:
            layout_issues.append(f"存在孤立的纯章节序号标题 <{h.name}> {txt}（未与章节名合并）")
        m4 = re.match(r"^(\d+)\.(\d+)\.(\d+)\s+(.+)$", txt)
        m3 = re.match(r"^(\d+)\.(\d+)\s+(.+)$", txt)
        m2 = re.match(r"^(\d+)\.\s+(.+)$", txt)
        if m4:
            if h.name != "h4":
                layout_issues.append(f"三级编号标题 `{txt}` 当前标签为 <{h.name}>，应为 <h4>")
            key4 = (int(m4.group(1)), int(m4.group(2)), int(m4.group(3)))
            if key4 in used_h4:
                layout_issues.append(f"四级标题编号冲突：{txt}（与同级已有编号重复）")
            elif cur_h3_pair is not None and (key4[0], key4[1]) != cur_h3_pair:
                layout_issues.append(
                    f"四级标题层级归属冲突：{txt}（当前所属二级标题为 {cur_h3_pair[0]}.{cur_h3_pair[1]}）"
                )
            used_h4.add(key4)
        elif m3:
            if h.name != "h3":
                layout_issues.append(f"二级编号标题 `{txt}` 当前标签为 <{h.name}>，应为 <h3>")
            key3 = (int(m3.group(1)), int(m3.group(2)))
            if key3 in used_h3 or (cur_h2_num > 0 and key3[0] != cur_h2_num):
                layout_issues.append(
                    f"三级标题层级冲突：{txt}（与已有同级编号重复或归属章节 {cur_h2_num}. 不一致）"
                )
            used_h3.add(key3)
            cur_h3_pair = key3
            used_h4.clear()
        elif m2:
            if h.name != "h2":
                layout_issues.append(f"一级编号标题 `{txt}` 当前标签为 <{h.name}>，应为 <h2>")
            n2 = int(m2.group(1))
            if n2 <= cur_h2_num:
                layout_issues.append(
                    f"一级编号标题层级冲突：{txt}（位于章节 {cur_h2_num}. 内部或序号未递增）"
                )
            cur_h2_num = n2
            cur_h3_pair = None
            used_h3.clear()
            used_h4.clear()

    for p in root.find_all(["p", "blockquote"]):
        if p.name == "p" and not p.find("img") and not p.find("script") and not p.get_text(strip=True):
            layout_issues.append("存在空段落 <p>")
            continue
        raw_txt = p.get_text()
        if raw_txt.startswith("\u3000"):
            layout_issues.append(f"段落开头残留全角空格缩进：{raw_txt[:20]}…")

    top_blocks = [c for c in root.children if isinstance(c, Tag)]
    for idx, blk in enumerate(top_blocks):
        if idx < 3 or idx >= max(0, len(top_blocks) - 5):
            txt = " ".join(blk.get_text(" ", strip=True).split())
            if txt and _LAYOUT_IRRELEVANT_RE.search(txt):
                pos = "开头" if idx < 3 else "结尾"
                layout_issues.append(f"{pos}疑似残留与正文无关的元信息/引导：{txt[:40]}")

    return layout_issues


def _collect_diff_snippets(a: str, b: str, limit: int = 5) -> list[str]:
    sm = difflib.SequenceMatcher(None, a, b)
    diffs: list[str] = []
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            continue
        left = a[max(0, i1 - 6) : min(len(a), i2 + 6)]
        right = b[max(0, j1 - 6) : min(len(b), j2 + 6)]
        diffs.append(f"[{tag}] 原: `{left}` vs 新: `{right}`")
        if len(diffs) >= limit:
            break
    return diffs


def verify_article(
    state: ArticleState,
    clean_raw_html: str,
    raw_docx_path: Path,
    clean_polished_html: str | None = None,
    polished_docx_path: Path | None = None,
) -> VerifyResult:
    """Run text fidelity and image count verification checks."""
    issues: list[str] = []
    warnings: list[str] = list(state.warnings)

    # 1. Raw body text (minus removed promos) vs clean.raw.html prose text
    raw_text = state.raw_body_text
    for item in state.removed_promos:
        if item.snippet and item.snippet in raw_text:
            raw_text = raw_text.replace(item.snippet, "", 1)

    clean_raw_prose = _html_body_prose_text(clean_raw_html)
    norm_raw = normalize_text(raw_text)
    norm_clean_raw = normalize_text(clean_raw_prose)
    raw_to_clean_ratio = (
        difflib.SequenceMatcher(None, norm_raw, norm_clean_raw).ratio()
        if (norm_raw or norm_clean_raw)
        else 1.0
    )
    if raw_to_clean_ratio < 0.995:
        issues.append(
            f"原文到 clean.raw.html 文字一致率过低（{raw_to_clean_ratio:.4f} < 0.995）："
            + "；".join(_collect_diff_snippets(norm_raw, norm_clean_raw))
        )

    meta: dict[str, Any] = {
        "title": state.article.title,
        "platform": state.article.platform,
        "account": state.article.account,
        "author": state.article.author,
        "publish_date": state.article.publish_date,
        "url": state.article.url,
        "collected_date": state.collected_date,
    }

    # 2. clean.raw.html (rendered) vs raw_docx
    raw_rendered = render_template(state.template_id, meta, strip_internal_attrs(clean_raw_html))
    raw_html_str, raw_html_math = _pandoc_ast_from_html(raw_rendered)
    raw_docx_str, raw_docx_math = _pandoc_ast_from_docx(raw_docx_path)
    raw_html_plain = normalize_text(raw_html_str)
    raw_docx_plain = normalize_text(raw_docx_str)
    raw_docx_ratio = (
        difflib.SequenceMatcher(None, raw_html_plain, raw_docx_plain).ratio()
        if (raw_html_plain or raw_docx_plain)
        else 1.0
    )
    if raw_docx_ratio < 0.995:
        issues.append(
            f"clean.raw.html 到原文版 .docx 文字一致率过低（{raw_docx_ratio:.4f} < 0.995）："
            + "；".join(_collect_diff_snippets(raw_html_plain, raw_docx_plain))
        )
    if raw_html_math != raw_docx_math:
        issues.append(f"原文版公式数量不一致：HTML {raw_html_math} 处 vs .docx {raw_docx_math} 处")

    raw_html_imgs = _count_html_imgs(clean_raw_html)
    raw_docx_imgs = _count_docx_blips(raw_docx_path)
    if raw_html_imgs != raw_docx_imgs:
        issues.append(f"原文版图片数不一致：HTML {raw_html_imgs} 张 vs .docx {raw_docx_imgs} 张")

    # 3. Finalize checks (polished html vs polished docx + polish drift)
    polished_docx_ratio: float | None = None
    polish_drift_ratio: float | None = None
    final_docx_imgs = raw_docx_imgs

    if clean_polished_html is not None and polished_docx_path is not None:
        pol_rendered = render_template(
            state.template_id, meta, strip_internal_attrs(clean_polished_html)
        )
        pol_html_str, pol_html_math = _pandoc_ast_from_html(pol_rendered)
        pol_docx_str, pol_docx_math = _pandoc_ast_from_docx(polished_docx_path)
        pol_html_plain = normalize_text(pol_html_str)
        pol_docx_plain = normalize_text(pol_docx_str)
        polished_docx_ratio = (
            difflib.SequenceMatcher(None, pol_html_plain, pol_docx_plain).ratio()
            if (pol_html_plain or pol_docx_plain)
            else 1.0
        )
        if polished_docx_ratio < 0.995:
            issues.append(
                f"clean.html 到优化版 .docx 文字一致率过低（{polished_docx_ratio:.4f} < 0.995）："
                + "；".join(_collect_diff_snippets(pol_html_plain, pol_docx_plain))
            )
        if pol_html_math != pol_docx_math:
            issues.append(f"优化版公式数量不一致：HTML {pol_html_math} 处 vs .docx {pol_docx_math} 处")

        deleted_imgs = sum(
            1
            for ed in state.edits
            if ed.op == "delete" and ed.applied and ed.old_text.startswith("[图片:")
        )
        pol_html_imgs = _count_html_imgs(clean_polished_html)
        final_docx_imgs = _count_docx_blips(polished_docx_path)
        expected_imgs = max(0, raw_docx_imgs - deleted_imgs)
        if pol_html_imgs != final_docx_imgs or final_docx_imgs != expected_imgs:
            issues.append(
                f"优化版图片数不一致：原文版 {raw_docx_imgs} 张（删除 {deleted_imgs} 张）/ HTML {pol_html_imgs} 张 / 优化版 .docx {final_docx_imgs} 张"
            )

        # Drift check (ignore recorded heading_num prefix differences and intentional deletions)
        raw_prose_for_drift = _html_body_prose_text(clean_raw_html)
        pol_prose_for_drift = _html_body_prose_text(clean_polished_html)
        for ed in state.edits:
            if not ed.applied:
                continue
            if ed.op == "delete" and ed.old_text and not ed.old_text.startswith("[图片:"):
                if ed.old_text in raw_prose_for_drift:
                    raw_prose_for_drift = raw_prose_for_drift.replace(ed.old_text, "", 1)
            elif ed.op in ("heading_num", "heading_conflict"):
                if ed.old_text in raw_prose_for_drift:
                    raw_prose_for_drift = raw_prose_for_drift.replace(ed.old_text, ed.new_text, 1)
        norm_before = normalize_text(raw_prose_for_drift)
        norm_after = normalize_text(pol_prose_for_drift)
        polish_drift_ratio = (
            difflib.SequenceMatcher(None, norm_before, norm_after).ratio()
            if (norm_before or norm_after)
            else 1.0
        )
        if polish_drift_ratio < 0.90:
            warnings.append(
                f"排版优化改动比例较大（扣除已删除无关内容后留存率 {polish_drift_ratio:.1%} < 90%），请重点核对 report.md 中的修改记录。"
            )

    layout_issues: list[str] = []
    if clean_polished_html is not None:
        layout_issues = verify_layout(clean_polished_html, state.indent_mode)
        issues.extend(layout_issues)

    failed_imgs = [im for im in state.images if im.status == "failed"]
    if failed_imgs:
        issues.append(f"有 {len(failed_imgs)} 张图片下载或转换失败，已替换为占位文本。")

    status = "ok" if not issues else "needs_review"
    return VerifyResult(
        status=status,
        raw_to_clean_ratio=round(raw_to_clean_ratio, 6),
        raw_docx_ratio=round(raw_docx_ratio, 6),
        polished_docx_ratio=round(polished_docx_ratio, 6) if polished_docx_ratio is not None else None,
        polish_drift_ratio=round(polish_drift_ratio, 6) if polish_drift_ratio is not None else None,
        raw_img_count=state.raw_img_count,
        docx_img_count=final_docx_imgs,
        issues=issues,
        warnings=warnings,
        layout_issues=layout_issues,
    )
