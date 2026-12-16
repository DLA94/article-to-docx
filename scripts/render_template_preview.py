"""Render template previews (docx + qlmanage thumbnails) using sample article."""

from __future__ import annotations

import shutil
import struct
import subprocess
import zlib
from datetime import date
from pathlib import Path

from templates import list_templates, render

SKILL_DIR = Path(__file__).resolve().parent.parent
WORKSPACE_DIR = SKILL_DIR.parents[2]
SAMPLE_DIR = SKILL_DIR / "assets" / "sample"
REFERENCE_DOCX = SKILL_DIR / "assets" / "reference.docx"
PREVIEW_DIR = WORKSPACE_DIR / "output" / "_template_preview"


def _make_png(path: Path, width: int, height: int, bg_rgb: tuple[int, int, int], band_rgb: tuple[int, int, int]) -> None:
    """Create a valid 8-bit RGB PNG with a horizontal accent band using stdlib only."""
    path.parent.mkdir(parents=True, exist_ok=True)
    raw_rows: list[bytes] = []
    band_top = height // 3
    band_bottom = band_top + height // 6
    for y in range(height):
        rgb = band_rgb if band_top <= y < band_bottom else bg_rgb
        row = bytes([0]) + bytes(rgb) * width
        raw_rows.append(row)
    compressed = zlib.compress(b"".join(raw_rows), level=6)

    def chunk(tag: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(tag + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", crc)

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    png_bytes = (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", ihdr)
        + chunk(b"IDAT", compressed)
        + chunk(b"IEND", b"")
    )
    path.write_bytes(png_bytes)


def ensure_sample_images() -> None:
    """Ensure sample PNG assets exist."""
    _make_png(SAMPLE_DIR / "images" / "001.png", 800, 450, (232, 240, 254), (66, 133, 244))
    _make_png(SAMPLE_DIR / "images" / "002.png", 800, 450, (230, 244, 234), (52, 168, 83))


def generate_previews() -> list[dict[str, str]]:
    """Generate .docx files and PNG thumbnails for all templates."""
    ensure_sample_images()
    PREVIEW_DIR.mkdir(parents=True, exist_ok=True)

    body_html = (SAMPLE_DIR / "sample_body.html").read_text(encoding="utf-8")
    meta = {
        "title": "从网页文章到 Word 文档：高保真排版与公式迁移实践",
        "platform": "微信公众号",
        "account": "示例科技",
        "author": "张三",
        "publish_date": "2026-12-01",
        "url": "https://mp.weixin.qq.com/s/example",
        "collected_date": date.today().isoformat(),
    }

    outputs: list[dict[str, str]] = []
    for tpl in list_templates():
        tid = tpl["id"]
        tname = tpl["name"]
        html_str = render(tid, meta, body_html)
        html_path = PREVIEW_DIR / f"{tid}-{tname}.html"
        docx_path = PREVIEW_DIR / f"{tid}-{tname}.docx"
        html_path.write_text(html_str, encoding="utf-8")

        subprocess.run(
            [
                "pandoc",
                str(html_path),
                "-f",
                "html",
                "-t",
                "docx",
                "--reference-doc",
                str(REFERENCE_DOCX),
                "--resource-path",
                str(SAMPLE_DIR),
                "-o",
                str(docx_path),
            ],
            check=True,
        )
        html_path.unlink(missing_ok=True)

        thumb_path = PREVIEW_DIR / f"{docx_path.name}.png"
        thumb_path.unlink(missing_ok=True)
        ql_ok = False
        if shutil.which("qlmanage"):
            res = subprocess.run(
                ["qlmanage", "-t", "-s", "1400", "-o", str(PREVIEW_DIR), str(docx_path)],
                capture_output=True,
                text=True,
            )
            ql_ok = res.returncode == 0 and thumb_path.is_file()

        outputs.append(
            {
                "id": tid,
                "name": tname,
                "description": tpl["description"],
                "docx": str(docx_path),
                "thumb": str(thumb_path) if ql_ok else "",
            }
        )
    return outputs


if __name__ == "__main__":
    results = generate_previews()
    for r in results:
        print(f"{r['id']} ({r['name']}): docx={r['docx']} thumb={r['thumb'] or 'FAILED'}")
