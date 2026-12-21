"""URL classification and HTTP fetching."""

from __future__ import annotations

import re
import time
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

    raise ValueError(f"不支持的链接域名（{host}），仅支持微信公众号文章（mp.weixin.qq.com/s/...）")


def fetch_http(url: str, site: str) -> tuple[int, str, str]:
    """Fetch URL with desktop Chrome headers, retrying up to 2 times on transient errors."""
    session = requests.Session()
    headers = {
        "User-Agent": DESKTOP_UA,
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
        "Cache-Control": "no-cache",
    }
    if site == "wechat":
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


class BlockedError(RuntimeError):
    """Raised when HTTP fetching is blocked and needs the built-in browser agent."""

    def __init__(self, site: str, url: str, ready_selector: str, message: str) -> None:
        super().__init__(message)
        self.site = site
        self.url = url
        self.ready_selector = ready_selector
