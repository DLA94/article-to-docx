"""Template discovery and HTML rendering for article-to-docx."""

from __future__ import annotations

import html
import json
import re
from datetime import date
from pathlib import Path
from string import Template
from typing import Any

SKILL_DIR = Path(__file__).resolve().parent.parent
TEMPLATES_DIR = SKILL_DIR / "assets" / "templates"

_PLACEHOLDER_RE = re.compile(r"\$(?:\{([A-Za-z_][A-Za-z0-9_]*)\}|([A-Za-z_][A-Za-z0-9_]*))")


def list_templates(templates_dir: Path = TEMPLATES_DIR) -> list[dict[str, Any]]:
    """Return metadata dicts for all available templates sorted by id."""
    items: list[dict[str, Any]] = []
    if not templates_dir.exists():
        return items
    for sub in sorted(templates_dir.iterdir()):
        meta_file = sub / "template.json"
        if sub.is_dir() and meta_file.is_file():
            data = json.loads(meta_file.read_text(encoding="utf-8"))
            data["path"] = str(sub)
            items.append(data)
    return items


def _build_vars(meta: dict[str, Any]) -> dict[str, str]:
    """Escape metadata values and compute derived template variables."""
    raw = {
        "title": (meta.get("title") or "").strip(),
        "platform": (meta.get("platform") or "").strip(),
        "account": (meta.get("account") or "").strip(),
        "author": (meta.get("author") or "").strip(),
        "publish_date": (meta.get("publish_date") or "").strip(),
        "url": (meta.get("url") or "").strip(),
        "collected_date": (meta.get("collected_date") or date.today().isoformat()).strip(),
    }
    esc = {k: html.escape(v, quote=True) for k, v in raw.items()}

    account = esc["account"]
    author = esc["author"]
    platform = esc["platform"]
    publish_date = esc["publish_date"]
    url = esc["url"]

    if account and author:
        byline = account if account == author else f"{account}（作者：{author}）"
    else:
        byline = account or author

    if platform and account:
        platform_source = f"{platform}「{account}」"
    else:
        platform_source = platform or account

    meta_parts: list[str] = []
    if byline or platform:
        meta_parts.append(byline or platform)
    if publish_date:
        meta_parts.append(publish_date)
    if url:
        meta_parts.append(f'<a href="{url}">原文链接</a>')
    meta_line = " · ".join(meta_parts)

    source_parts: list[str] = [
        f"本文转载自{platform_source}" if platform_source else "本文整理自网络"
    ]
    if author:
        source_parts.append(f"作者：{author}")
    if publish_date:
        source_parts.append(f"发布于 {publish_date}")
    source_sentence = "，".join(source_parts) + "。"

    esc["byline"] = byline
    esc["platform_source"] = platform_source
    esc["meta_line"] = meta_line
    esc["source_sentence"] = source_sentence
    return esc


def _render_fragment(template_text: str, vars_map: dict[str, str]) -> str:
    """Render a template fragment, dropping lines that reference empty variables."""
    rendered_lines: list[str] = []
    for line in template_text.splitlines():
        names = [m.group(1) or m.group(2) for m in _PLACEHOLDER_RE.finditer(line)]
        if any(name in vars_map and vars_map[name] == "" for name in names):
            continue
        rendered_lines.append(Template(line).substitute(vars_map))
    return "\n".join(rendered_lines)


def render(
    template_id: str,
    meta: dict[str, Any],
    body_html: str,
    templates_dir: Path = TEMPLATES_DIR,
) -> str:
    """Render a complete HTML document (without <title>) for pandoc conversion."""
    tpl_dir = templates_dir / template_id
    header_path = tpl_dir / "header.html"
    if not header_path.is_file():
        available = [t["id"] for t in list_templates(templates_dir)]
        raise ValueError(f"Unknown template '{template_id}'. Available: {available}")

    vars_map = _build_vars(meta)
    header_html = _render_fragment(header_path.read_text(encoding="utf-8"), vars_map)

    footer_path = tpl_dir / "footer.html"
    footer_html = ""
    if footer_path.is_file():
        footer_html = _render_fragment(footer_path.read_text(encoding="utf-8"), vars_map)

    parts = [header_html.strip(), body_html.strip()]
    if footer_html.strip():
        parts.append(footer_html.strip())

    content = "\n\n".join(p for p in parts if p)
    return (
        "<!DOCTYPE html>\n"
        '<html lang="zh-CN">\n'
        "<head>\n"
        '<meta charset="utf-8">\n'
        "</head>\n"
        "<body>\n"
        f"{content}\n"
        "</body>\n"
        "</html>\n"
    )
