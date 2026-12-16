"""URL classification and HTTP / Playwright Chrome fetching."""

from __future__ import annotations

import re
import sys
import time
from pathlib import Path
from typing import Callable
from urllib.parse import urlparse

import requests

DESKTOP_UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/131.0.0.0 Safari/537.36"
)


def classify_url(url: str) -> tuple[str, str]:
    """Return (site, target_id_or_url) or raise ValueError for unsupported URLs."""
    parsed = urlparse(url.strip())
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ValueError(f"无效的链接格式：{url}")

    host = parsed.netloc.lower()
    if host == "mp.weixin.qq.com" and parsed.path.startswith("/s"):
        return ("wechat", url.strip())

    if host == "zhuanlan.zhihu.com":
        m = re.match(r"^/p/(\d+)", parsed.path)
        if m:
            return ("zhihu", m.group(1))
        raise ValueError("仅支持知乎专栏文章（zhuanlan.zhihu.com/p/...），暂不支持其他知乎链接")

    if host.endswith("zhihu.com"):
        raise ValueError("仅支持知乎专栏文章（zhuanlan.zhihu.com/p/...），暂不支持问答、想法等其他知乎链接")

    raise ValueError(f"不支持的链接域名（{host}），仅支持微信公众号文章或知乎专栏文章")


def fetch_http(url: str, site: str) -> tuple[int, str, str]:
    """Fetch URL with desktop Chrome headers, retrying up to 2 times on transient errors."""
    session = requests.Session()
    headers = {
        "User-Agent": DESKTOP_UA,
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
        "Cache-Control": "no-cache",
    }
    if site == "zhihu":
        headers["Referer"] = "https://zhuanlan.zhihu.com/"
    elif site == "wechat":
        headers["Referer"] = "https://mp.weixin.qq.com/"

    last_exc: Exception | None = None
    for attempt in range(3):
        try:
            resp = session.get(url, headers=headers, timeout=20, allow_redirects=True)
            if resp.status_code >= 500 and attempt < 2:
                time.sleep(1.0 * (attempt + 1))
                continue
            if not resp.encoding or resp.encoding.lower() == "iso-8859-1":
                resp.encoding = resp.apparent_encoding or "utf-8"
            return (resp.status_code, resp.url, resp.text)
        except requests.RequestException as exc:
            last_exc = exc
            if attempt < 2:
                time.sleep(1.0 * (attempt + 1))
    raise RuntimeError(f"HTTP 请求失败：{last_exc}")


def _wait_ready_in_context(
    context,
    url: str,
    ready_selector: str,
    timeout_s: int,
    check_blocked_fn: Callable[[str, str], bool] | None = None,
) -> tuple[bool, str, str]:
    """Navigate and poll until ready_selector exists and page is not blocked."""
    page = context.pages[0] if context.pages else context.new_page()
    page.goto(url, wait_until="domcontentloaded", timeout=30000)

    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        try:
            loc = page.locator(ready_selector)
            if loc.count() > 0:
                html = page.content()
                current_url = page.url
                if check_blocked_fn is None or not check_blocked_fn(current_url, html):
                    return (True, current_url, html)
        except Exception:
            pass
        time.sleep(2.0)

    try:
        return (False, page.url, page.content())
    except Exception:
        return (False, url, "")


def fetch_browser(
    url: str,
    ready_selector: str,
    cache_dir: Path,
    headless_timeout: int = 20,
    manual_timeout: int = 300,
    check_blocked_fn: Callable[[str, str], bool] | None = None,
) -> tuple[str, str]:
    """Fetch page using local Google Chrome via Playwright persistent profile.

    Tries headless first; if blocked or timed out, opens a visible Chrome window
    so the user can complete login/verification manually. Never bypasses CAPTCHAs.
    """
    from playwright.sync_api import sync_playwright

    profile_dir = cache_dir / "chrome-profile"
    profile_dir.mkdir(parents=True, exist_ok=True)

    with sync_playwright() as p:
        # 1. Headless attempt
        context = p.chromium.launch_persistent_context(
            user_data_dir=str(profile_dir),
            channel="chrome",
            headless=True,
            locale="zh-CN",
            viewport={"width": 1280, "height": 900},
        )
        try:
            ok, final_url, html = _wait_ready_in_context(
                context, url, ready_selector, headless_timeout, check_blocked_fn
            )
            if ok:
                return (final_url, html)
        finally:
            context.close()

        # 2. Visible window fallback for manual login/verification
        print(
            "[fetch] 检测到登录或安全验证，已打开可见 Chrome 窗口，请手动完成登录/验证，完成后自动继续（最多等待 5 分钟）...",
            file=sys.stderr,
        )
        context = p.chromium.launch_persistent_context(
            user_data_dir=str(profile_dir),
            channel="chrome",
            headless=False,
            locale="zh-CN",
            viewport={"width": 1280, "height": 900},
        )
        try:
            ok, final_url, html = _wait_ready_in_context(
                context, url, ready_selector, manual_timeout, check_blocked_fn
            )
            if ok:
                return (final_url, html)
            raise RuntimeError(f"浏览器等待超时（{manual_timeout}s），仍未检测到正文元素 {ready_selector}")
        finally:
            context.close()
