"""Build .docx and .md outputs from body HTML using templates and pandoc."""

from __future__ import annotations

import subprocess
import tempfile
from pathlib import Path
from typing import Any

from bs4 import BeautifulSoup

from templates import render as render_template

SKILL_DIR = Path(__file__).resolve().parent.parent
REFERENCE_DOCX = SKILL_DIR / "assets" / "reference.docx"
REFERENCE_INDENT_DOCX = SKILL_DIR / "assets" / "reference_indent.docx"
DOCX_SIZE_WARN_BYTES = 20 * 1024 * 1024


def strip_internal_attrs(body_html: str) -> str:
    """Remove internal data-af-* marker attributes before final HTML rendering."""
    soup = BeautifulSoup(f"<div id='af-root'>{body_html}</div>", "lxml")
    root = soup.find(id="af-root")
    assert root is not None
    for tag in root.find_all(True):
        for attr in list(tag.attrs):
            if attr.startswith("data-af-"):
                del tag.attrs[attr]
    return root.decode_contents().strip()


def build_documents(
    body_html: str,
    meta: dict[str, Any],
    template_id: str,
    article_dir: Path,
    docx_path: Path,
    md_path: Path,
    indent_mode: str = "none",
) -> list[str]:
    """Render template + body HTML and invoke pandoc to create .docx and .md.

    Returns a list of non-fatal warnings (e.g. large docx size).
    """
    warnings: list[str] = []
    ref_docx = REFERENCE_INDENT_DOCX if indent_mode == "first-line" else REFERENCE_DOCX
    clean_body = strip_internal_attrs(body_html)
    full_html = render_template(template_id, meta, clean_body)

    docx_path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        mode="w",
        encoding="utf-8",
        suffix=".html",
        dir=str(article_dir),
        delete=True,
    ) as tmp:
        tmp.write(full_html)
        tmp.flush()

        subprocess.run(
            [
                "pandoc",
                tmp.name,
                "-f",
                "html",
                "-t",
                "docx",
                "--reference-doc",
                str(ref_docx),
                "--resource-path",
                str(article_dir),
                "-o",
                str(docx_path),
            ],
            check=True,
            capture_output=True,
            text=True,
        )

        subprocess.run(
            [
                "pandoc",
                tmp.name,
                "-f",
                "html",
                "-t",
                "gfm",
                "--wrap=none",
                "-o",
                str(md_path),
            ],
            check=True,
            capture_output=True,
            text=True,
        )

    if docx_path.is_file() and docx_path.stat().st_size > DOCX_SIZE_WARN_BYTES:
        mb = docx_path.stat().st_size / (1024 * 1024)
        warnings.append(
            f"生成的文档体积较大（{mb:.1f} MB > 20 MB），如需减小体积可使用 --max-image-width 1200 重新生成。"
        )
    return warnings
