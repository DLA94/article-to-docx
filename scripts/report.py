"""Generate report.md with verification metrics and full edit audit trail."""

from __future__ import annotations

from collections import Counter

from models import ArticleState, EditRecord


def _esc_md_cell(text: str) -> str:
    return (
        text.replace("|", "\\|")
        .replace("\r", "")
        .replace("\n", "<br>")
    )


def _snippet(text: str, max_len: int = 80) -> str:
    s = " ".join(text.split())
    return s if len(s) <= max_len else s[:max_len] + "…"


def render_report(
    state: ArticleState,
    block_previews: dict[str, str] | None = None,
) -> str:
    """Render detailed markdown audit report for a processed article."""
    art = state.article
    vr = state.verify_result
    block_previews = block_previews or {}

    lines: list[str] = [f"# 转换与排版核验报告：{art.title}", ""]

    # 1. Basic info
    lines.extend([
        "## 1. 基本信息",
        "",
        f"- **来源平台**：{art.platform}",
        f"- **账号 / 专栏**：{art.account or '（无）'}",
        f"- **作者**：{art.author or '（无）'}",
        f"- **发布日期**：{art.publish_date or '（未提取到）'}",
        f"- **整理日期**：{state.collected_date}",
        f"- **原文链接**：{art.url}",
        f"- **抓取方式**：{art.fetch_method}",
        f"- **输出模板**：{state.template_id}",
        f"- **段落缩进**：{'首行缩进 2 字符' if state.indent_mode == 'first-line' else '取消首行缩进'}",
        f"- **图片高清化**：{state.hd_images_mode}（最大宽 {state.hd_max_width}px）" if state.hd_images_mode != "off" else "- **图片高清化**：关闭（保留原图）",
        f"- **最终状态**：`{vr.status if vr else 'extracted'}`",
        "",
    ])

    # 2. Verification results
    lines.extend(["## 2. 保真与排版校验结果", ""])
    if vr:
        lines.append(f"- **原文 → clean.raw.html 一致率**：`{vr.raw_to_clean_ratio:.4%}`（阈值 ≥ 99.50%）")
        lines.append(f"- **clean.raw.html → 原文版 .docx 一致率**：`{vr.raw_docx_ratio:.4%}`（阈值 ≥ 99.50%）")
        if vr.polished_docx_ratio is not None:
            lines.append(f"- **clean.html → 优化版 .docx 一致率**：`{vr.polished_docx_ratio:.4%}`（阈值 ≥ 99.50%）")
        if vr.polish_drift_ratio is not None:
            lines.append(f"- **原文版 vs 优化版文本留存率**：`{vr.polish_drift_ratio:.2%}`（低于 90% 将触发提醒）")
        lines.append(f"- **图片数量核对**：原文有效图片 `{vr.raw_img_count}` 张 / .docx 内嵌 `{vr.docx_img_count}` 张")
        lines.append(f"- **知乎公式转换**：`{state.formula_count}` 处 | **清理装饰 SVG**：`{state.removed_svg_count}` 个")
        if not vr.layout_issues:
            lines.append(
                f"- **排版美观度与循环校验**：✅ 通过（共校验 `{vr.verify_rounds}/{vr.max_verify_rounds}` 轮，无孤立序号、层级冲突、空标题、水平分割线、全角缩进或残留无关介绍）"
            )
        else:
            lines.append(
                f"- **排版美观度与循环校验**：⚠️ 经 `{vr.verify_rounds}/{vr.max_verify_rounds}` 轮校验仍存在 {len(vr.layout_issues)} 项待处理问题"
            )
            for li in vr.layout_issues:
                lines.append(f"  - ⚠️ {li}")
        if vr.verify_round_logs and (len(vr.verify_round_logs) > 1 or vr.layout_issues):
            for rlog in vr.verify_round_logs:
                lines.append(f"  - 🔁 {rlog}")
        if vr.issues:
            lines.append("")
            lines.append("**校验异常项**：")
            for issue in vr.issues:
                lines.append(f"- ⚠️ {issue}")
    else:
        lines.append("- 尚未执行校验。")
    lines.append("")

    # 3. Polish edits audit trail
    lines.extend(["## 3. 排版优化修改记录", ""])
    auto_edits = [e for e in state.edits if e.op == "auto_format"]
    semantic_edits = [e for e in state.edits if e.op != "auto_format"]

    if not state.edits and not state.unapplied_edits:
        lines.append("本次未执行或未产生排版修改（保留原文样式）。")
    else:
        type_counts = Counter(e.edit_type for e in state.edits)
        lines.append("**修改类型统计**：")
        for etype, cnt in type_counts.items():
            lines.append(f"- {etype}：{cnt} 处")
        if state.unapplied_edits:
            lines.append(f"- 未应用的修改：{len(state.unapplied_edits)} 处")
        lines.append("")

        if semantic_edits:
            lines.append("### 3.1 标题序号、合并与语义优化明细")
            lines.append("")
            lines.append("| 序号 | 位置 | 类型 | 原文 | 修改后 | 理由 |")
            lines.append("|---|---|---|---|---|---|")
            for idx, ed in enumerate(semantic_edits, start=1):
                head_hint = block_previews.get(ed.block_id, "")
                if not head_hint and "+" in ed.block_id:
                    first_id = ed.block_id.split("+", 1)[0]
                    head_hint = block_previews.get(first_id, "")
                pos = f"`{ed.block_id}`" + (f"（{_esc_md_cell(head_hint)}）" if head_hint else "")
                lines.append(
                    f"| {idx} | {pos} | {_esc_md_cell(ed.edit_type)} | "
                    f"{_esc_md_cell(ed.old_text)} | {_esc_md_cell(ed.new_text)} | {_esc_md_cell(ed.reason)} |"
                )
            lines.append("")

        if auto_edits:
            lines.append(f"### 3.2 自动格式修正（共 {len(auto_edits)} 个段落）")
            lines.append("")
            lines.append("<details>")
            lines.append("<summary>点击展开每段自动格式修正前后对照</summary>")
            lines.append("")
            lines.append("| 块 ID | 原文 | 修改后 | 触发规则 |")
            lines.append("|---|---|---|---|")
            for ed in auto_edits:
                lines.append(
                    f"| `{ed.block_id}` | {_esc_md_cell(ed.old_text)} | "
                    f"{_esc_md_cell(ed.new_text)} | {_esc_md_cell(ed.reason)} |"
                )
            lines.append("")
            lines.append("</details>")
            lines.append("")

        if state.unapplied_edits:
            lines.append("### 3.3 未应用的修改")
            lines.append("")
            for ed in state.unapplied_edits:
                lines.append(
                    f"- `{ed.block_id}`（{ed.edit_type}）：`{ed.old_text}` → `{ed.new_text}` — {ed.reason}"
                )
            lines.append("")

    # 4. Removed promos
    lines.extend(["## 4. 已删除的引流内容", ""])
    if not state.removed_promos:
        lines.append("未删除任何引流内容。")
    else:
        for item in state.removed_promos:
            lines.append(f"- **[{item.position} / {item.kind}]** {_snippet(item.snippet)}（原因：{item.reason}）")
    lines.append("")

    # 5. Media placeholders
    lines.extend(["## 5. 多媒体占位替换", ""])
    if not state.media_placeholders:
        lines.append("无音视频/小程序等外部媒体组件。")
    else:
        for mp in state.media_placeholders:
            lines.append(f"- **[{mp.kind}]** {mp.text}")
    lines.append("")

    # 6. Inferred headings
    lines.extend(["## 6. 自动识别的小标题", ""])
    if not state.inferred_headings:
        lines.append("无自动推断的小标题（原文已自带标题标签或未触发推断条件）。")
    else:
        for ih in state.inferred_headings:
            lines.append(f"- `{ih.level}` **{ih.text}**（依据：{ih.reason}）")
    lines.append("")

    # 7. Image processing
    lines.extend(["## 7. 图片处理汇总", ""])
    if not state.images:
        lines.append("正文无图片。")
    else:
        ok_cnt = sum(1 for im in state.images if im.status != "failed")
        fail_cnt = len(state.images) - ok_cnt
        hd_cnt = sum(1 for im in state.images if im.hd_status == "enhanced")
        hd_resized = sum(1 for im in state.images if im.hd_status == "resized_hd")
        hd_skip_gif = sum(1 for im in state.images if im.hd_status == "skipped_gif")
        hd_already = sum(1 for im in state.images if im.hd_status == "already_hd")
        hd_summary = ""
        if state.hd_images_mode != "off" and (hd_cnt or hd_resized or hd_skip_gif or hd_already):
            hd_summary = f"；其中超分增强 {hd_cnt} 张、缩放适配 {hd_resized} 张、已达标 {hd_already} 张、保留 GIF 动画 {hd_skip_gif} 张"
        lines.append(f"共 {len(state.images)} 张图片：成功 {ok_cnt} 张，失败 {fail_cnt} 张{hd_summary}。")
        lines.append("")
        for im in state.images:
            hd_note = ""
            if im.hd_status == "enhanced":
                hd_note = f" → HD `{im.hd_path}`（{im.orig_size} → {im.hd_size}，引擎：{im.hd_engine}）"
            elif im.hd_status == "resized_hd":
                hd_note = f" → HD `{im.hd_path}`（适配目标分辨率：{im.orig_size} → {im.hd_size}，引擎：{im.hd_engine}）"
            elif im.hd_status == "skipped_gif":
                hd_note = " → 保留 GIF 动画原样插入"
            elif im.hd_status == "already_hd":
                hd_note = f" → 原图已达目标分辨率（{im.orig_size}），原样保留"
            if im.status == "failed":
                lines.append(f"- ❌ `{im.src}` — 失败：{im.error}")
            elif im.status == "converted":
                lines.append(f"- 🔄 `{im.local_path}`（{im.orig_format} → {im.final_format}）{hd_note}")
            elif im.status == "resized":
                lines.append(f"- 📐 `{im.local_path}`（{im.orig_format} 已按最大宽度等比缩放）{hd_note}")
            else:
                lines.append(f"- ✅ `{im.local_path}`（{im.orig_format}）{hd_note}")
    lines.append("")

    # 8. Warnings
    all_warnings = vr.warnings if vr else state.warnings
    lines.extend(["## 8. 警告与提示", ""])
    if not all_warnings:
        lines.append("无额外警告。")
    else:
        for w in all_warnings:
            lines.append(f"- ⚠️ {w}")
    lines.append("")

    return "\n".join(lines)
