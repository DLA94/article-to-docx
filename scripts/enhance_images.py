"""Local image HD upscaling & sharpening (Real-ESRGAN 2x with Pillow fallback)."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

from bs4 import BeautifulSoup
from PIL import Image, ImageFilter

SKILL_DIR = Path(__file__).resolve().parent.parent


def find_realesrgan_binary() -> tuple[Path, Path] | None:
    """Locate local realesrgan-ncnn-vulkan binary and its models directory."""
    candidates: list[Path] = []
    env_bin = os.environ.get("REALESRGAN_BIN", "").strip()
    if env_bin:
        candidates.append(Path(env_bin).expanduser())
    env_cache = os.environ.get("ARTICLE_TO_DOCX_CACHE_DIR", "").strip()
    if env_cache:
        candidates.append(Path(env_cache).expanduser() / "realesrgan" / "realesrgan-ncnn-vulkan")
    if len(SKILL_DIR.parents) >= 3 and SKILL_DIR.parent.name == "skills":
        candidates.append(
            SKILL_DIR.parents[2] / ".cache" / "article-to-docx" / "realesrgan" / "realesrgan-ncnn-vulkan"
        )
    candidates.extend([
        Path.home() / ".cache" / "article-to-docx" / "realesrgan" / "realesrgan-ncnn-vulkan",
        SKILL_DIR / ".tools" / "realesrgan" / "realesrgan-ncnn-vulkan",
    ])
    which_bin = shutil.which("realesrgan-ncnn-vulkan")
    if which_bin:
        candidates.append(Path(which_bin))

    for bin_path in candidates:
        if bin_path.is_file() and os.access(bin_path, os.X_OK):
            models_dir = bin_path.parent / "models"
            if models_dir.is_dir():
                return (bin_path, models_dir)
    return None


def _pick_model_and_scale(models_dir: Path) -> tuple[str, int]:
    """Select fastest high-quality Real-ESRGAN model and native upscale factor."""
    if (
        (models_dir / "realesr-animevideov3-x2.bin").is_file()
        and (models_dir / "realesr-animevideov3-x2.param").is_file()
    ):
        return ("realesr-animevideov3", 2)
    if (
        (models_dir / "realesrgan-x4plus.bin").is_file()
        and (models_dir / "realesrgan-x4plus.param").is_file()
    ):
        return ("realesrgan-x4plus", 4)
    for bin_file in sorted(models_dir.glob("*.bin")):
        stem = bin_file.stem
        if (models_dir / f"{stem}.param").is_file():
            if stem.endswith("-x2"):
                return (stem[:-3], 2)
            if stem.endswith("-x3"):
                return (stem[:-3], 3)
            if stem.endswith("-x4"):
                return (stem[:-3], 4)
            return (stem, 4)
    return ("realesrgan-x4plus", 4)


def _compute_target_size(
    orig_w: int,
    orig_h: int,
    scale: int,
    max_width: int,
    max_pixels: int,
) -> tuple[int, int] | None:
    """Return clamped target (w, h), or None if image already meets HD thresholds."""
    if orig_w <= 0 or orig_h <= 0:
        return None
    if (max_width > 0 and orig_w >= max_width) or (max_pixels > 0 and orig_w * orig_h >= max_pixels):
        return None

    factor = float(max(1, scale))
    if max_width > 0 and orig_w * factor > max_width:
        factor = max_width / orig_w
    if max_pixels > 0 and (orig_w * factor) * (orig_h * factor) > max_pixels:
        factor = min(factor, (max_pixels / (orig_w * orig_h)) ** 0.5)

    target_w = max(orig_w, int(round(orig_w * factor)))
    target_h = max(orig_h, int(round(orig_h * factor)))
    if target_w <= orig_w and target_h <= orig_h:
        return None
    return (target_w, target_h)


def _save_image_preserve_format(im: Image.Image, dst_path: Path, orig_format: str) -> None:
    fmt = (orig_format or dst_path.suffix.lstrip(".")).upper()
    if fmt in ("JPG", "JPEG") or dst_path.suffix.lower() in (".jpg", ".jpeg"):
        im.convert("RGB").save(dst_path, format="JPEG", quality=94, subsampling=0)
    else:
        save_im = im if im.mode in ("RGB", "RGBA", "L") else im.convert("RGBA")
        save_im.save(dst_path, format="PNG", optimize=True)


def _pillow_enhance(
    im: Image.Image,
    target_w: int,
    target_h: int,
    dst_path: Path,
    orig_format: str,
) -> None:
    """Upscale with Lanczos resampling and apply mild edge-preserving sharpening."""
    has_alpha = im.mode in ("RGBA", "LA") or (im.mode == "P" and "transparency" in im.info)
    if has_alpha:
        rgba = im.convert("RGBA")
        rgb = rgba.convert("RGB").resize((target_w, target_h), Image.Resampling.LANCZOS)
        alpha = rgba.getchannel("A").resize((target_w, target_h), Image.Resampling.LANCZOS)
        sharpened = rgb.filter(ImageFilter.UnsharpMask(radius=1.2, percent=135, threshold=2))
        out = sharpened.convert("RGBA")
        out.putalpha(alpha)
    else:
        rgb = im.convert("RGB").resize((target_w, target_h), Image.Resampling.LANCZOS)
        out = rgb.filter(ImageFilter.UnsharpMask(radius=1.2, percent=135, threshold=2))
    _save_image_preserve_format(out, dst_path, orig_format)


def _realesrgan_enhance(
    im: Image.Image,
    target_w: int,
    target_h: int,
    dst_path: Path,
    orig_format: str,
    bin_info: tuple[Path, Path],
) -> None:
    """Upscale via realesrgan-ncnn-vulkan (native 2x/4x AI super-res -> target size)."""
    bin_path, models_dir = bin_info
    model_name, model_scale = _pick_model_and_scale(models_dir)
    has_alpha = im.mode in ("RGBA", "LA") or (im.mode == "P" and "transparency" in im.info)
    prep = im.convert("RGBA") if has_alpha else im.convert("RGB")

    with tempfile.TemporaryDirectory(prefix="af_hd_") as tmpdir:
        tmp_in = Path(tmpdir) / "in.png"
        tmp_out = Path(tmpdir) / "out.png"
        prep.save(tmp_in, format="PNG")

        cmd = [
            str(bin_path),
            "-i",
            str(tmp_in),
            "-o",
            str(tmp_out),
            "-m",
            str(models_dir),
            "-n",
            model_name,
            "-s",
            str(model_scale),
            "-t",
            "512",
            "-f",
            "png",
        ]
        subprocess.run(cmd, check=True, capture_output=True, text=True, timeout=90)
        if not tmp_out.is_file():
            raise RuntimeError("realesrgan-ncnn-vulkan 未生成输出文件")

        with Image.open(tmp_out) as up_im:
            if up_im.size != (target_w, target_h):
                out_im = up_im.resize((target_w, target_h), Image.Resampling.LANCZOS)
            else:
                out_im = up_im.copy()
            _save_image_preserve_format(out_im, dst_path, orig_format)


def enhance_single_image(
    src_path: Path,
    dst_path: Path,
    mode: str = "auto",
    scale: int = 2,
    max_width: int = 1280,
    max_pixels: int = 25_000_000,
) -> dict[str, str]:
    """Enhance or fit a single local image into dst_path and return metadata dict."""
    dst_path.parent.mkdir(parents=True, exist_ok=True)
    if src_path.suffix.lower() == ".gif":
        shutil.copy2(src_path, dst_path)
        with Image.open(src_path) as im:
            sz = f"{im.width}x{im.height}"
        return {"orig_size": sz, "hd_size": sz, "engine": "none", "status": "skipped_gif", "warning": ""}

    with Image.open(src_path) as im:
        orig_w, orig_h = im.size
        orig_sz = f"{orig_w}x{orig_h}"
        orig_fmt = (im.format or "PNG").upper()
        is_anim = bool(getattr(im, "is_animated", False) and getattr(im, "n_frames", 1) > 1)
        if orig_fmt == "GIF" or is_anim:
            shutil.copy2(src_path, dst_path)
            return {"orig_size": orig_sz, "hd_size": orig_sz, "engine": "none", "status": "skipped_gif", "warning": ""}

        # Downscale oversized source images cleanly to fit target resolution cap
        if (max_width > 0 and orig_w > max_width) or (max_pixels > 0 and orig_w * orig_h > max_pixels):
            factor = 1.0
            if max_width > 0 and orig_w > max_width:
                factor = min(factor, max_width / orig_w)
            if max_pixels > 0 and orig_w * orig_h > max_pixels:
                factor = min(factor, (max_pixels / (orig_w * orig_h)) ** 0.5)
            target_w = max(1, int(round(orig_w * factor)))
            target_h = max(1, int(round(orig_h * factor)))
            down_im = im.resize((target_w, target_h), Image.Resampling.LANCZOS)
            _save_image_preserve_format(down_im, dst_path, orig_fmt)
            return {
                "orig_size": orig_sz,
                "hd_size": f"{target_w}x{target_h}",
                "engine": "lanczos",
                "status": "resized_hd",
                "warning": "",
            }

        target = _compute_target_size(orig_w, orig_h, scale=scale, max_width=max_width, max_pixels=max_pixels)
        if target is None:
            shutil.copy2(src_path, dst_path)
            return {"orig_size": orig_sz, "hd_size": orig_sz, "engine": "none", "status": "already_hd", "warning": ""}

        target_w, target_h = target
        hd_sz = f"{target_w}x{target_h}"
        bin_info = find_realesrgan_binary() if mode in ("auto", "realesrgan") else None

        if bin_info is not None:
            try:
                _realesrgan_enhance(im, target_w, target_h, dst_path, orig_fmt, bin_info)
                return {
                    "orig_size": orig_sz,
                    "hd_size": hd_sz,
                    "engine": "realesrgan",
                    "status": "enhanced",
                    "warning": "",
                }
            except Exception as exc:
                _pillow_enhance(im, target_w, target_h, dst_path, orig_fmt)
                return {
                    "orig_size": orig_sz,
                    "hd_size": hd_sz,
                    "engine": "pillow (fallback)",
                    "status": "enhanced",
                    "warning": f"{src_path.name} Real-ESRGAN 执行失败，已回退算法高清化：{exc}",
                }

        _pillow_enhance(im, target_w, target_h, dst_path, orig_fmt)
        engine = "pillow (fallback)" if mode in ("auto", "realesrgan") else "pillow"
        warn = ""
        if mode == "realesrgan":
            warn = f"{src_path.name} 未检测到本地 realesrgan-ncnn-vulkan，已回退算法高清化"
        return {
            "orig_size": orig_sz,
            "hd_size": hd_sz,
            "engine": engine,
            "status": "enhanced",
            "warning": warn,
        }


def enhance_html_images(
    body_html: str,
    article_dir: Path,
    mode: str = "auto",
    scale: int = 2,
    max_width: int = 1280,
    force: bool = False,
) -> tuple[str, dict[str, dict[str, str]], list[str]]:
    """Enhance all retained local images referenced in body_html and rewrite src to images_hd/."""
    soup = BeautifulSoup(f"<div id='af-root'>{body_html}</div>", "lxml")
    root = soup.find(id="af-root")
    assert root is not None

    img_tags = list(root.find_all("img"))
    unique_rels: list[str] = []
    seen: set[str] = set()
    for img in img_tags:
        src = (img.get("src") or "").strip()
        if not src:
            continue
        norm_src = src.replace("images_hd/", "images/", 1) if src.startswith("images_hd/") else src
        if norm_src.startswith("images/") and norm_src not in seen:
            src_path = article_dir / norm_src
            if src_path.is_file():
                seen.add(norm_src)
                unique_rels.append(norm_src)

    if not unique_rels:
        return (body_html, {}, [])

    hd_dir = article_dir / "images_hd"
    hd_dir.mkdir(parents=True, exist_ok=True)
    cache_file = hd_dir / ".hd_cache.json"
    cache: dict[str, Any] = {}
    if cache_file.is_file() and not force:
        try:
            cache = json.loads(cache_file.read_text(encoding="utf-8"))
        except Exception:
            cache = {}

    results: dict[str, dict[str, str]] = {}
    to_process: list[tuple[str, Path, Path, dict[str, Any]]] = []
    warnings: list[str] = []

    for rel in unique_rels:
        src_path = article_dir / rel
        fname = src_path.name
        dst_rel = f"images_hd/{fname}"
        dst_path = article_dir / dst_rel
        st = src_path.stat()
        sig = {
            "mtime_ns": st.st_mtime_ns,
            "size": st.st_size,
            "mode": mode,
            "scale": scale,
            "max_width": max_width,
        }
        cached = cache.get(fname)
        if (
            not force
            and isinstance(cached, dict)
            and dst_path.is_file()
            and cached.get("sig") == sig
            and isinstance(cached.get("result"), dict)
        ):
            res = dict(cached["result"])
            res["hd_path"] = dst_rel
            results[rel] = res
        else:
            to_process.append((rel, src_path, dst_path, sig))

    if to_process:
        use_esrgan = mode in ("auto", "realesrgan") and find_realesrgan_binary() is not None
        workers = 2 if use_esrgan else 4
        total = len(to_process)
        done_cnt = 0
        with ThreadPoolExecutor(max_workers=workers) as pool:
            fut_map = {
                pool.submit(enhance_single_image, src_p, dst_p, mode, scale, max_width): (rel, dst_p, sig)
                for rel, src_p, dst_p, sig in to_process
            }
            for fut in as_completed(fut_map):
                rel, dst_p, sig = fut_map[fut]
                fname = dst_p.name
                res = fut.result()
                res["hd_path"] = f"images_hd/{fname}"
                if res.get("warning"):
                    warnings.append(res["warning"])
                results[rel] = res
                cache[fname] = {"sig": sig, "result": {k: v for k, v in res.items() if k != "warning"}}
                cache_file.write_text(json.dumps(cache, ensure_ascii=False, indent=2), encoding="utf-8")
                done_cnt += 1
                print(f"[hd] {done_cnt}/{total} {fname} ({res.get('engine', '')})", file=sys.stderr)

    for img in img_tags:
        src = (img.get("src") or "").strip()
        norm_src = src.replace("images_hd/", "images/", 1) if src.startswith("images_hd/") else src
        if norm_src in results:
            img["src"] = results[norm_src]["hd_path"]

    return (root.decode_contents().strip(), results, warnings)
