"""CLI entry point for article-to-docx (extract / finalize / run / list-templates)."""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from datetime import date
from pathlib import Path
from typing import Any

import build
import clean
import enhance_images
import extract_wechat
import fetch
import images
import polish
import report
import templates
import verify
from models import ArticleState

SKILL_DIR = Path(__file__).resolve().parent.parent
DEFAULT_TEMPLATE = "A-simple"


def _resolve_cache_dir() -> Path:
    env_dir = os.environ.get("ARTICLE_TO_DOCX_CACHE_DIR", "").strip()
    if env_dir:
        return Path(env_dir).expanduser()
    if len(SKILL_DIR.parents) >= 3 and SKILL_DIR.parent.name == "skills":
        ws_cache = SKILL_DIR.parents[2] / ".cache" / "article-to-docx"
        if ws_cache.exists():
            return ws_cache
    return Path.home() / ".cache" / "article-to-docx"


CACHE_DIR = _resolve_cache_dir()


def _sanitize_title(title: str) -> str:
    cleaned = re.sub(r'[\\/:*?"<>|\r\n\t]+', "_", title).strip(" .")
    cleaned = re.sub(r"_+", "_", cleaned)
    if not cleaned:
        cleaned = "未命名文章"
    return cleaned[:60].strip(" .")


def _unique_article_dir(out_root: Path, publish_date: str, title: str) -> Path:
    day = publish_date or date.today().isoformat()
    safe_title = _sanitize_title(title)
    base = f"{day}_{safe_title}"
    candidate = out_root / base
    idx = 2
    while candidate.exists():
        candidate = out_root / f"{base}-{idx}"
        idx += 1
    candidate.mkdir(parents=True, exist_ok=True)
    return candidate


def _meta_from_state(state: ArticleState) -> dict[str, Any]:
    return {
        "title": state.article.title,
        "platform": state.article.platform,
        "account": state.article.account,
        "author": state.article.author,
        "publish_date": state.article.publish_date,
        "url": state.article.url,
        "collected_date": state.collected_date,
    }


def _fetch_and_extract_article(url: str, html_file: Path | None = None):
    site, target = fetch.classify_url(url)

    if site == "wechat":
        ready_sel = "#js_content"
        if html_file is not None:
            html = html_file.read_text(encoding="utf-8")
            unavail = extract_wechat.check_unavailable(html)
            if unavail:
                raise ValueError(unavail)
            if extract_wechat.is_blocked(html):
                raise fetch.BlockedError(
                    site=site,
                    url=url,
                    ready_selector=ready_sel,
                    message="提供的 HTML 仍为微信拦截/验证页面，请通过内置浏览器代理完成验证后重新导出页面 HTML",
                )
            return extract_wechat.extract(html, url, fetch_method="browser")

        status_code, final_url, html = fetch.fetch_http(url, site)
        unavail = extract_wechat.check_unavailable(html)
        if unavail:
            raise ValueError(unavail)
        if status_code >= 400 or extract_wechat.is_blocked(html):
            raise fetch.BlockedError(
                site=site,
                url=final_url,
                ready_selector=ready_sel,
                message=f"公众号 HTTP 抓取被拦截（status={status_code}），请使用内置浏览器代理（browser / /browser）打开页面并保存完整 HTML 后通过 --html-file 重试",
            )
        return extract_wechat.extract(html, final_url, fetch_method="http")


def run_extract_one(
    url: str,
    out_root: Path,
    template_id: str,
    keep_promo: bool,
    html_file: Path | None,
    max_image_width: int | None,
    indent_mode: str = "none",
    hd_images_mode: str = "auto",
    hd_max_width: int = 1280,
) -> dict[str, Any]:
    print(f"[extract] 处理: {url}", file=sys.stderr)
    article = _fetch_and_extract_article(url, html_file=html_file)
    clean_res = clean.clean_article_html(
        article.body_html,
        site=article.site,
        article_url=article.url,
        keep_promo=keep_promo,
    )

    article_dir = _unique_article_dir(out_root, article.publish_date, article.title)
    html_with_imgs, img_records = images.download_and_rewrite_images(
        clean_res.clean_html,
        site=article.site,
        article_dir=article_dir,
        max_width=max_image_width,
    )

    (article_dir / "clean.raw.html").write_text(html_with_imgs, encoding="utf-8")
    blocks = polish.export_blocks(html_with_imgs)
    (article_dir / "blocks.json").write_text(
        json.dumps(blocks, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    safe_name = _sanitize_title(article.title)
    raw_docx = article_dir / f"{safe_name}（原文版）.docx"
    raw_md = article_dir / "article.raw.md"

    state = ArticleState(
        article=article,
        collected_date=date.today().isoformat(),
        template_id=template_id,
        raw_body_text=clean_res.raw_body_text,
        raw_img_count=clean_res.raw_img_count,
        removed_svg_count=clean_res.removed_svg_count,
        formula_count=clean_res.formula_count,
        removed_promos=clean_res.removed_promos,
        media_placeholders=clean_res.media_placeholders,
        inferred_headings=clean_res.inferred_headings,
        images=img_records,
        warnings=list(clean_res.warnings),
        raw_docx_path=str(raw_docx),
        raw_md_path=str(raw_md),
        indent_mode=indent_mode,
        hd_images_mode=hd_images_mode,
        hd_max_width=hd_max_width,
    )

    build_warns = build.build_documents(
        html_with_imgs,
        _meta_from_state(state),
        template_id,
        article_dir,
        raw_docx,
        raw_md,
        indent_mode=indent_mode,
    )
    state.warnings.extend(build_warns)

    vr = verify.verify_article(state, html_with_imgs, raw_docx)
    state.verify_result = vr

    (article_dir / "state.json").write_text(
        json.dumps(state.to_dict(), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    return {
        "url": url,
        "status": vr.status,
        "article_dir": str(article_dir),
        "blocks": str(article_dir / "blocks.json"),
        "raw_docx": str(raw_docx),
        "docx": "",
        "report": "",
        "error": "",
    }


def _apply_hd_enhancement(
    state: ArticleState,
    article_dir: Path,
    html_text: str,
    hd_mode: str,
    hd_max_width: int,
    force: bool = False,
) -> str:
    """Enhance images referenced in html_text when enabled and record metadata on state.images."""
    state.warnings = [w for w in state.warnings if "Real-ESRGAN" not in w]
    if hd_mode == "off":
        for rec in state.images:
            rec.hd_path = ""
            rec.hd_size = ""
            rec.hd_engine = ""
            rec.hd_status = ""
        return html_text

    updated_html, hd_results, hd_warns = enhance_images.enhance_html_images(
        html_text,
        article_dir=article_dir,
        mode=hd_mode,
        scale=2,
        max_width=hd_max_width,
        force=force,
    )
    for w in hd_warns:
        if w not in state.warnings:
            state.warnings.append(w)
    for rec in state.images:
        info = hd_results.get(rec.local_path)
        if info:
            rec.orig_size = info.get("orig_size", rec.orig_size)
            rec.hd_path = info.get("hd_path", "")
            rec.hd_size = info.get("hd_size", "")
            rec.hd_engine = info.get("engine", "")
            rec.hd_status = info.get("status", "")
        else:
            rec.hd_path = ""
            rec.hd_size = ""
            rec.hd_engine = ""
            rec.hd_status = ""
    return updated_html


def run_finalize_one(
    article_dir: Path,
    template_override: str | None = None,
    edits_filename: str = "edits.json",
    no_polish: bool = False,
    indent_override: str | None = None,
    hd_images_override: str | None = None,
    hd_max_width_override: int | None = None,
    force_hd: bool = False,
    max_verify_rounds: int = 5,
) -> dict[str, Any]:
    state_path = article_dir / "state.json"
    raw_html_path = article_dir / "clean.raw.html"
    if not state_path.is_file() or not raw_html_path.is_file():
        raise FileNotFoundError(f"目录缺少 state.json 或 clean.raw.html: {article_dir}")

    state = ArticleState.from_dict(json.loads(state_path.read_text(encoding="utf-8")))
    if template_override:
        state.template_id = template_override
    if indent_override:
        state.indent_mode = indent_override
    if hd_images_override is not None:
        state.hd_images_mode = hd_images_override
    if hd_max_width_override is not None:
        state.hd_max_width = hd_max_width_override

    clean_raw_html = raw_html_path.read_text(encoding="utf-8")
    raw_docx = Path(state.raw_docx_path)

    # Map block_id -> first 10 chars preview from blocks.json if present
    block_previews: dict[str, str] = {}
    blocks_path = article_dir / "blocks.json"
    if blocks_path.is_file():
        for blk in json.loads(blocks_path.read_text(encoding="utf-8")):
            txt = " ".join((blk.get("text") or "").split())
            block_previews[blk["id"]] = txt[:10] + ("…" if len(txt) > 10 else "")

    edits_list: list[dict[str, Any]] | None = None
    edits_path = article_dir / edits_filename
    if not no_polish and edits_path.is_file():
        loaded = json.loads(edits_path.read_text(encoding="utf-8"))
        edits_list = loaded["edits"] if isinstance(loaded, dict) and "edits" in loaded else loaded

    verify_rounds = 1
    verify_round_logs: list[str] = []
    if no_polish:
        clean_final_html = clean_raw_html
        state.edits = []
        state.unapplied_edits = []
    else:
        (
            clean_final_html,
            applied,
            unapplied,
            verify_rounds,
            verify_round_logs,
            _loop_issues,
        ) = polish.polish_with_verify_loop(
            clean_raw_html,
            edits_list,
            indent_mode=state.indent_mode,
            max_rounds=max_verify_rounds,
        )
        state.edits = applied
        state.unapplied_edits = unapplied

    clean_final_html = _apply_hd_enhancement(
        state,
        article_dir=article_dir,
        html_text=clean_final_html,
        hd_mode=state.hd_images_mode,
        hd_max_width=state.hd_max_width,
        force=force_hd,
    )

    (article_dir / "clean.html").write_text(clean_final_html, encoding="utf-8")

    safe_name = _sanitize_title(state.article.title)
    final_docx = article_dir / f"{safe_name}.docx"
    final_md = article_dir / "article.md"

    state.warnings = [w for w in state.warnings if "生成的文档体积较大" not in w]
    build_warns = build.build_documents(
        clean_final_html,
        _meta_from_state(state),
        state.template_id,
        article_dir,
        final_docx,
        final_md,
        indent_mode=state.indent_mode,
    )
    for w in build_warns:
        if w not in state.warnings:
            state.warnings.append(w)

    state.polished_docx_path = str(final_docx)
    state.polished_md_path = str(final_md)

    vr = verify.verify_article(
        state,
        clean_raw_html,
        raw_docx,
        clean_polished_html=clean_final_html,
        polished_docx_path=final_docx,
    )
    vr.verify_rounds = verify_rounds
    vr.max_verify_rounds = max(1, int(max_verify_rounds))
    vr.verify_round_logs = verify_round_logs
    state.verify_result = vr

    report_path = article_dir / "report.md"
    report_path.write_text(report.render_report(state, block_previews), encoding="utf-8")

    state_path.write_text(
        json.dumps(state.to_dict(), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    return {
        "url": state.article.url,
        "status": vr.status,
        "article_dir": str(article_dir),
        "raw_docx": str(raw_docx),
        "docx": str(final_docx),
        "report": str(report_path),
        "error": "",
    }


def run_enhance_one(
    article_dir: Path,
    hd_mode: str = "auto",
    hd_max_width: int = 1280,
    force_hd: bool = False,
) -> dict[str, Any]:
    """Run HD image enhancement on an existing article directory and rebuild final outputs if present."""
    state_path = article_dir / "state.json"
    raw_html_path = article_dir / "clean.raw.html"
    if not state_path.is_file() or not raw_html_path.is_file():
        raise FileNotFoundError(f"目录缺少 state.json 或 clean.raw.html: {article_dir}")

    state = ArticleState.from_dict(json.loads(state_path.read_text(encoding="utf-8")))
    state.hd_images_mode = hd_mode
    state.hd_max_width = hd_max_width

    clean_html_path = article_dir / "clean.html"
    source_html_path = clean_html_path if clean_html_path.is_file() else raw_html_path
    src_html = source_html_path.read_text(encoding="utf-8")

    updated_html = _apply_hd_enhancement(
        state,
        article_dir=article_dir,
        html_text=src_html,
        hd_mode=hd_mode,
        hd_max_width=hd_max_width,
        force=force_hd,
    )
    clean_html_path.write_text(updated_html, encoding="utf-8")

    safe_name = _sanitize_title(state.article.title)
    final_docx = Path(state.polished_docx_path) if state.polished_docx_path else (article_dir / f"{safe_name}.docx")
    final_md = Path(state.polished_md_path) if state.polished_md_path else (article_dir / "article.md")

    state.warnings = [w for w in state.warnings if "生成的文档体积较大" not in w]
    build_warns = build.build_documents(
        updated_html,
        _meta_from_state(state),
        state.template_id,
        article_dir,
        final_docx,
        final_md,
        indent_mode=state.indent_mode,
    )
    for w in build_warns:
        if w not in state.warnings:
            state.warnings.append(w)

    state.polished_docx_path = str(final_docx)
    state.polished_md_path = str(final_md)

    clean_raw_html = raw_html_path.read_text(encoding="utf-8")
    raw_docx = Path(state.raw_docx_path)
    vr = verify.verify_article(
        state,
        clean_raw_html,
        raw_docx,
        clean_polished_html=updated_html,
        polished_docx_path=final_docx,
    )
    state.verify_result = vr

    block_previews: dict[str, str] = {}
    blocks_path = article_dir / "blocks.json"
    if blocks_path.is_file():
        for blk in json.loads(blocks_path.read_text(encoding="utf-8")):
            txt = " ".join((blk.get("text") or "").split())
            block_previews[blk["id"]] = txt[:10] + ("…" if len(txt) > 10 else "")

    report_path = article_dir / "report.md"
    report_path.write_text(report.render_report(state, block_previews), encoding="utf-8")
    state_path.write_text(json.dumps(state.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")

    return {
        "url": state.article.url,
        "status": vr.status,
        "article_dir": str(article_dir),
        "raw_docx": str(raw_docx),
        "docx": str(final_docx),
        "report": str(report_path),
        "error": "",
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Convert WeChat Official Account articles to .docx")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_list = sub.add_parser("list-templates", help="List available output templates")
    p_list.set_defaults(cmd="list-templates")

    def add_extract_args(p: argparse.ArgumentParser) -> None:
        p.add_argument("urls", nargs="+", help="One or more article URLs")
        p.add_argument("--out", default=str(Path.cwd() / "output"), help="Output root directory")
        p.add_argument("--template", default=DEFAULT_TEMPLATE, help="Template ID (default: A-simple)")
        p.add_argument(
            "--indent",
            choices=["none", "first-line"],
            default="none",
            help="Paragraph indentation mode (default: none)",
        )
        p.add_argument("--keep-promo", action="store_true", help="Do not remove top/bottom promotional blocks")
        p.add_argument(
            "--html-file",
            default=None,
            help="Pre-fetched HTML file path (e.g. exported via built-in browser agent) to bypass blocked HTTP fetch",
        )
        p.add_argument("--max-image-width", type=int, default=None, help="Downscale images wider than N px")
        p.add_argument(
            "--hd-images",
            choices=["off", "auto", "realesrgan", "pillow"],
            default="auto",
            help="HD image enhancement mode before final docx build (default: auto)",
        )
        p.add_argument(
            "--hd-max-width",
            type=int,
            default=1280,
            help="Target max pixel width for HD images (default: 1280)",
        )

    p_ext = sub.add_parser("extract", help="Fetch, clean, download images, and export blocks.json")
    add_extract_args(p_ext)

    p_fin = sub.add_parser("finalize", help="Apply formatting & edits.json, build final docx, verify, and report")
    p_fin.add_argument("dirs", nargs="+", help="One or more extracted article directories")
    p_fin.add_argument("--template", default=None, help="Override template ID")
    p_fin.add_argument(
        "--indent",
        choices=["none", "first-line"],
        default=None,
        help="Override paragraph indentation mode",
    )
    p_fin.add_argument("--edits", default="edits.json", help="Edits JSON filename inside article_dir")
    p_fin.add_argument("--no-polish", action="store_true", help="Skip formatting & edits")
    p_fin.add_argument(
        "--hd-images",
        choices=["off", "auto", "realesrgan", "pillow"],
        default=None,
        help="Override HD image enhancement mode",
    )
    p_fin.add_argument("--hd-max-width", type=int, default=None, help="Override HD max pixel width")
    p_fin.add_argument("--force-hd", action="store_true", help="Re-run HD enhancement ignoring cache")
    p_fin.add_argument(
        "--max-verify-rounds",
        type=int,
        default=5,
        help="Max layout verification/repair loop rounds (default: 5)",
    )

    p_enh = sub.add_parser("enhance", help="Enhance retained images in extracted article dirs and rebuild docx")
    p_enh.add_argument("dirs", nargs="+", help="One or more extracted article directories")
    p_enh.add_argument(
        "--hd-images",
        choices=["auto", "realesrgan", "pillow"],
        default="auto",
        help="HD image enhancement mode (default: auto)",
    )
    p_enh.add_argument("--hd-max-width", type=int, default=1280, help="Target max pixel width for HD images (default: 1280)")
    p_enh.add_argument("--force-hd", action="store_true", help="Re-run HD enhancement ignoring cache")

    p_run = sub.add_parser("run", help="One-step extract + finalize")
    add_extract_args(p_run)
    p_run.add_argument("--no-polish", action="store_true", help="Skip formatting & edits")
    p_run.add_argument(
        "--max-verify-rounds",
        type=int,
        default=5,
        help="Max layout verification/repair loop rounds (default: 5)",
    )

    args = parser.parse_args(argv)

    if args.cmd == "list-templates":
        print(json.dumps({"templates": templates.list_templates()}, ensure_ascii=False, indent=2))
        return 0

    results: list[dict[str, Any]] = []
    if args.cmd in ("extract", "run"):
        # Validate template upfront
        templates.render(args.template, {"title": "test"}, "<p>test</p>")
        out_root = Path(args.out).resolve()
        out_root.mkdir(parents=True, exist_ok=True)
        if args.html_file and len(args.urls) != 1:
            print("[error] 使用 --html-file 时仅支持传入单个 URL", file=sys.stderr)
            return 1
        html_file_path = Path(args.html_file).resolve() if args.html_file else None
        for url in args.urls:
            try:
                res = run_extract_one(
                    url=url,
                    out_root=out_root,
                    template_id=args.template,
                    keep_promo=args.keep_promo,
                    html_file=html_file_path,
                    max_image_width=args.max_image_width,
                    indent_mode=args.indent,
                    hd_images_mode=args.hd_images,
                    hd_max_width=args.hd_max_width,
                )
                if args.cmd == "run":
                    res = run_finalize_one(
                        Path(res["article_dir"]),
                        template_override=args.template,
                        no_polish=args.no_polish,
                        indent_override=args.indent,
                        hd_images_override=args.hd_images,
                        hd_max_width_override=args.hd_max_width,
                        max_verify_rounds=args.max_verify_rounds,
                    )
                results.append(res)
            except fetch.BlockedError as exc:
                print(f"[blocked] {url}: {exc}", file=sys.stderr)
                results.append(
                    {
                        "url": url,
                        "status": "blocked",
                        "site": exc.site,
                        "ready_selector": exc.ready_selector,
                        "article_dir": "",
                        "raw_docx": "",
                        "docx": "",
                        "report": "",
                        "error": str(exc),
                    }
                )
            except Exception as exc:
                print(f"[error] {url}: {exc}", file=sys.stderr)
                results.append(
                    {
                        "url": url,
                        "status": "failed",
                        "article_dir": "",
                        "raw_docx": "",
                        "docx": "",
                        "report": "",
                        "error": str(exc),
                    }
                )
    elif args.cmd == "finalize":
        if args.template:
            templates.render(args.template, {"title": "test"}, "<p>test</p>")
        for d in args.dirs:
            d_path = Path(d).resolve()
            try:
                res = run_finalize_one(
                    d_path,
                    template_override=args.template,
                    edits_filename=args.edits,
                    no_polish=args.no_polish,
                    indent_override=args.indent,
                    hd_images_override=args.hd_images,
                    hd_max_width_override=args.hd_max_width,
                    force_hd=args.force_hd,
                    max_verify_rounds=args.max_verify_rounds,
                )
                results.append(res)
            except Exception as exc:
                print(f"[error] {d}: {exc}", file=sys.stderr)
                results.append(
                    {
                        "url": "",
                        "status": "failed",
                        "article_dir": str(d_path),
                        "raw_docx": "",
                        "docx": "",
                        "report": "",
                        "error": str(exc),
                    }
                )
    elif args.cmd == "enhance":
        for d in args.dirs:
            d_path = Path(d).resolve()
            try:
                res = run_enhance_one(
                    d_path,
                    hd_mode=args.hd_images,
                    hd_max_width=args.hd_max_width,
                    force_hd=args.force_hd,
                )
                results.append(res)
            except Exception as exc:
                print(f"[error] {d}: {exc}", file=sys.stderr)
                results.append(
                    {
                        "url": "",
                        "status": "failed",
                        "article_dir": str(d_path),
                        "raw_docx": "",
                        "docx": "",
                        "report": "",
                        "error": str(exc),
                    }
                )

    print(json.dumps({"results": results}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
