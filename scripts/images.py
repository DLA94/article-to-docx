"""Concurrent image downloading, format normalization, and resizing."""

from __future__ import annotations

import io
import re
import shutil
import subprocess
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

import requests
from bs4 import BeautifulSoup, Tag
from PIL import Image, ImageSequence

from models import ImageRecord

DESKTOP_UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/131.0.0.0 Safari/537.36"
)


def _download_bytes(url: str, referer: str) -> bytes:
    headers = {
        "User-Agent": DESKTOP_UA,
        "Referer": referer,
        "Accept": "image/avif,image/webp,image/apng,image/svg+xml,image/*,*/*;q=0.8",
    }
    last_exc: Exception | None = None
    for attempt in range(3):
        try:
            resp = requests.get(url, headers=headers, timeout=25)
            resp.raise_for_status()
            return resp.content
        except Exception as exc:
            last_exc = exc
    raise RuntimeError(f"下载失败: {last_exc}")


def _is_svg(data: bytes) -> bool:
    head = data[:512].lstrip().lower()
    return head.startswith(b"<svg") or (head.startswith(b"<?xml") and b"<svg" in data[:2048].lower())


def upgrade_image_url(url: str, site: str) -> str:
    """Attempt to rewrite WeChat/Zhihu thumbnail image URLs to full-resolution originals."""
    parsed = urlparse(url)
    host = parsed.netloc.lower()
    if site == "wechat" or "mmbiz.qpic.cn" in host or "mmbiz.qlogo.cn" in host:
        new_path = re.sub(r"/(?:640|300)(?=/|$)", "/0", parsed.path)
        query_items = [
            (k, v)
            for k, v in parse_qsl(parsed.query, keep_blank_values=True)
            if not (k.lower() == "tp" and v.lower() == "webp")
        ]
        new_query = urlencode(query_items)
        return urlunparse(parsed._replace(path=new_path, query=new_query))
    if site == "zhihu" or "zhimg.com" in host:
        new_path = re.sub(r"_(?:720w|b)(?=\.(?:jpg|jpeg|png|webp|gif)$)", "_r", parsed.path, flags=re.I)
        return urlunparse(parsed._replace(path=new_path))
    return url


def _is_valid_image_bytes(data: bytes) -> bool:
    if _is_svg(data):
        return True
    try:
        with Image.open(io.BytesIO(data)) as test_im:
            _ = test_im.size
            _ = test_im.format
        return True
    except Exception:
        return False


def _download_best_bytes(url: str, referer: str, site: str) -> bytes:
    upgraded = upgrade_image_url(url, site)
    if upgraded != url:
        try:
            cand = _download_bytes(upgraded, referer)
            if _is_valid_image_bytes(cand):
                return cand
        except Exception:
            pass
    return _download_bytes(url, referer)


def _resize_if_needed(img: Image.Image, max_width: int | None) -> Image.Image:
    if max_width and max_width > 0 and img.width > max_width:
        new_h = max(1, int(round(img.height * (max_width / img.width))))
        return img.resize((max_width, new_h), Image.Resampling.LANCZOS)
    return img


def _process_single_image(
    idx: int,
    url: str,
    referer: str,
    images_dir: Path,
    max_width: int | None,
    site: str = "",
) -> ImageRecord:
    try:
        raw = _download_best_bytes(url, referer, site)
    except Exception as exc:
        return ImageRecord(
            src=url,
            local_path="",
            orig_format="unknown",
            final_format="",
            status="failed",
            error=str(exc),
        )

    # SVG -> PNG via rsvg-convert
    if _is_svg(raw):
        rsvg = shutil.which("rsvg-convert")
        if not rsvg:
            return ImageRecord(
                src=url,
                local_path="",
                orig_format="SVG",
                final_format="",
                status="failed",
                error="未安装 rsvg-convert，无法转换 SVG 图片",
            )
        out_name = f"{idx:03d}.png"
        out_path = images_dir / out_name
        try:
            proc = subprocess.run(
                [rsvg, "-f", "png", "-o", str(out_path)],
                input=raw,
                capture_output=True,
                check=True,
            )
            _ = proc
            orig_size = ""
            with Image.open(out_path) as im:
                if max_width and max_width > 0 and im.width > max_width:
                    resized = _resize_if_needed(im, max_width)
                    resized.save(out_path, format="PNG")
                    orig_size = f"{resized.width}x{resized.height}"
                else:
                    orig_size = f"{im.width}x{im.height}"
            return ImageRecord(
                src=url,
                local_path=f"images/{out_name}",
                orig_format="SVG",
                final_format="PNG",
                status="converted",
                orig_size=orig_size,
            )
        except Exception as exc:
            return ImageRecord(
                src=url,
                local_path="",
                orig_format="SVG",
                final_format="",
                status="failed",
                error=f"SVG 转换失败: {exc}",
            )

    try:
        im = Image.open(io.BytesIO(raw))
        orig_fmt = (im.format or "UNKNOWN").upper()
    except Exception as exc:
        return ImageRecord(
            src=url,
            local_path="",
            orig_format="unknown",
            final_format="",
            status="failed",
            error=f"无法识别图片格式: {exc}",
        )

    with im:
        orig_dims = f"{im.width}x{im.height}"
        # GIF preserved directly
        if orig_fmt == "GIF":
            out_name = f"{idx:03d}.gif"
            (images_dir / out_name).write_bytes(raw)
            return ImageRecord(
                src=url,
                local_path=f"images/{out_name}",
                orig_format="GIF",
                final_format="GIF",
                status="ok",
                orig_size=orig_dims,
            )

        # Animated WEBP -> GIF
        is_animated = bool(getattr(im, "is_animated", False) and getattr(im, "n_frames", 1) > 1)
        if orig_fmt == "WEBP" and is_animated:
            out_name = f"{idx:03d}.gif"
            frames = [frame.copy().convert("RGBA") for frame in ImageSequence.Iterator(im)]
            duration = im.info.get("duration", 100)
            frames[0].save(
                images_dir / out_name,
                format="GIF",
                save_all=True,
                append_images=frames[1:],
                duration=duration,
                loop=im.info.get("loop", 0),
                disposal=2,
            )
            return ImageRecord(
                src=url,
                local_path=f"images/{out_name}",
                orig_format="WEBP(animated)",
                final_format="GIF",
                status="converted",
                orig_size=orig_dims,
            )

        # Static WEBP -> PNG (alpha) or JPEG (opaque)
        if orig_fmt == "WEBP":
            has_alpha = im.mode in ("RGBA", "LA") or (im.mode == "P" and "transparency" in im.info)
            resized = _resize_if_needed(im, max_width)
            final_dims = f"{resized.width}x{resized.height}"
            if has_alpha:
                out_name = f"{idx:03d}.png"
                resized.convert("RGBA").save(images_dir / out_name, format="PNG")
                final_fmt = "PNG"
            else:
                out_name = f"{idx:03d}.jpg"
                resized.convert("RGB").save(images_dir / out_name, format="JPEG", quality=92)
                final_fmt = "JPEG"
            return ImageRecord(
                src=url,
                local_path=f"images/{out_name}",
                orig_format="WEBP",
                final_format=final_fmt,
                status="converted",
                orig_size=final_dims,
            )

        # PNG / JPEG preserved (resized only if max_width exceeded)
        if orig_fmt in ("PNG", "JPEG"):
            ext = "png" if orig_fmt == "PNG" else "jpg"
            out_name = f"{idx:03d}.{ext}"
            if max_width and max_width > 0 and im.width > max_width:
                resized = _resize_if_needed(im, max_width)
                final_dims = f"{resized.width}x{resized.height}"
                if orig_fmt == "JPEG":
                    resized.convert("RGB").save(images_dir / out_name, format="JPEG", quality=92)
                else:
                    resized.save(images_dir / out_name, format="PNG")
                status = "resized"
            else:
                (images_dir / out_name).write_bytes(raw)
                final_dims = orig_dims
                status = "ok"
            return ImageRecord(
                src=url,
                local_path=f"images/{out_name}",
                orig_format=orig_fmt,
                final_format=orig_fmt,
                status=status,
                orig_size=final_dims,
            )

        # Other formats (BMP, TIFF, etc.) -> PNG
        out_name = f"{idx:03d}.png"
        resized = _resize_if_needed(im, max_width)
        resized.convert("RGBA").save(images_dir / out_name, format="PNG")
        return ImageRecord(
            src=url,
            local_path=f"images/{out_name}",
            orig_format=orig_fmt,
            final_format="PNG",
            status="converted",
            orig_size=f"{resized.width}x{resized.height}",
        )


def download_and_rewrite_images(
    clean_html: str,
    site: str,
    article_dir: Path,
    max_width: int | None = None,
) -> tuple[str, list[ImageRecord]]:
    """Download all <img> in clean_html concurrently, save to images/, and rewrite src."""
    soup = BeautifulSoup(f"<div id='af-root'>{clean_html}</div>", "lxml")
    root = soup.find(id="af-root")
    assert root is not None

    img_tags = list(root.find_all("img"))
    if not img_tags:
        return (root.decode_contents().strip(), [])

    images_dir = article_dir / "images"
    images_dir.mkdir(parents=True, exist_ok=True)
    referer = "https://mp.weixin.qq.com/" if site == "wechat" else "https://zhuanlan.zhihu.com/"

    # Deduplicate same URL downloads while keeping sequential numbering
    unique_urls: list[str] = []
    url_to_idx: dict[str, int] = {}
    for img in img_tags:
        src = (img.get("src") or "").strip()
        parsed = urlparse(src)
        if not src or parsed.scheme not in ("http", "https"):
            continue
        if src not in url_to_idx:
            url_to_idx[src] = len(unique_urls) + 1
            unique_urls.append(src)

    records_by_url: dict[str, ImageRecord] = {}
    with ThreadPoolExecutor(max_workers=8) as pool:
        futures = {
            pool.submit(_process_single_image, url_to_idx[u], u, referer, images_dir, max_width, site): u
            for u in unique_urls
        }
        for fut in as_completed(futures):
            u = futures[fut]
            records_by_url[u] = fut.result()

    factory = BeautifulSoup("", "lxml")
    ordered_records: list[ImageRecord] = [records_by_url[u] for u in unique_urls]

    for img in img_tags:
        src = (img.get("src") or "").strip()
        rec = records_by_url.get(src)
        if rec and rec.local_path:
            img["src"] = rec.local_path
        elif rec:
            # Replace failed image (and its Image Paragraph wrapper if sole child) with placeholder
            placeholder = factory.new_tag("p")
            placeholder["data-af-placeholder"] = "1"
            placeholder.string = f"[图片加载失败] {src}"
            parent_p = img.parent
            if (
                isinstance(parent_p, Tag)
                and parent_p.name == "p"
                and parent_p.parent
                and parent_p.parent.get("data-custom-style") == "Image Paragraph"
                and len(parent_p.find_all("img")) == 1
                and not parent_p.get_text(strip=True)
            ):
                parent_p.parent.replace_with(placeholder)
            elif (
                isinstance(parent_p, Tag)
                and parent_p.name == "p"
                and len(parent_p.find_all("img")) == 1
                and not parent_p.get_text(strip=True)
            ):
                parent_p.replace_with(placeholder)
            else:
                img.replace_with(placeholder)

    return (root.decode_contents().strip(), ordered_records)
