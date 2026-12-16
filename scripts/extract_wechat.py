"""WeChat Official Account (mp.weixin.qq.com) article extractor."""

from __future__ import annotations

import html as html_lib
import re
from datetime import datetime
from zoneinfo import ZoneInfo

from bs4 import BeautifulSoup

from models import Article

SHANGHAI_TZ = ZoneInfo("Asia/Shanghai")

_UNAVAILABLE_PATTERNS = [
    ("该内容已被发布者删除", "文章已被发布者删除"),
    ("此内容因违规无法查看", "文章因违规无法查看"),
    ("内容已被删除", "文章内容已被删除"),
    ("该公众号已被封禁", "该公众号已被封禁"),
    ("此内容发送失败", "文章发送失败或不可访问"),
]


def is_blocked(html_text: str) -> bool:
    """Return True if WeChat returned an anti-bot verification page."""
    if not html_text:
        return True
    if 'id="js_content"' in html_text or "id='js_content'" in html_text:
        return False
    block_markers = (
        "环境异常",
        "完成验证后即可继续访问",
        "去验证",
        "访问过于频繁",
    )
    return any(m in html_text for m in block_markers)


def check_unavailable(html_text: str) -> str | None:
    """Return reason string if the article was deleted or banned, else None."""
    for needle, reason in _UNAVAILABLE_PATTERNS:
        if needle in html_text:
            return reason
    return None


def _extract_js_var(html_text: str, var_name: str) -> str:
    patterns = [
        rf'var\s+{re.escape(var_name)}\s*=\s*htmlDecode\(\s*["\']([^"\']*)["\']\s*\)',
        rf'var\s+{re.escape(var_name)}\s*=\s*["\']([^"\']*)["\']',
        rf'{re.escape(var_name)}\s*:\s*JsDecode\(\s*["\']([^"\']*)["\']\s*\)',
    ]
    for pat in patterns:
        m = re.search(pat, html_text)
        if m:
            return html_lib.unescape(m.group(1)).strip()
    return ""


def _extract_publish_date(html_text: str, soup: BeautifulSoup) -> str:
    for pat in (
        r'var\s+ct\s*=\s*["\']?(\d{10})["\']?',
        r'create_time\s*[:=]\s*["\']?(\d{10})["\']?',
    ):
        m = re.search(pat, html_text)
        if m:
            ts = int(m.group(1))
            return datetime.fromtimestamp(ts, tz=SHANGHAI_TZ).strftime("%Y-%m-%d")

    pub_el = soup.select_one("#publish_time")
    if pub_el:
        txt = pub_el.get_text(" ", strip=True)
        m = re.search(r"(\d{4})[-/年](\d{1,2})[-/月](\d{1,2})", txt)
        if m:
            return f"{int(m.group(1)):04d}-{int(m.group(2)):02d}-{int(m.group(3)):02d}"
    return ""


def extract(html_text: str, url: str, fetch_method: str = "http") -> Article:
    """Extract metadata and #js_content body HTML from a WeChat article."""
    unavail = check_unavailable(html_text)
    if unavail:
        raise ValueError(unavail)

    soup = BeautifulSoup(html_text, "lxml")

    title = ""
    og_title = soup.select_one('meta[property="og:title"]')
    if og_title and og_title.get("content"):
        title = og_title["content"].strip()
    if not title:
        act = soup.select_one("#activity-name")
        if act:
            title = act.get_text(" ", strip=True)
    if not title:
        title = _extract_js_var(html_text, "msg_title") or "未命名公众号文章"

    account = ""
    js_name = soup.select_one("#js_name")
    if js_name:
        account = js_name.get_text(" ", strip=True)
    if not account:
        account = _extract_js_var(html_text, "nickname")

    author = ""
    meta_author = soup.select_one('meta[name="author"]')
    if meta_author and meta_author.get("content"):
        author = meta_author["content"].strip()
    if not author:
        author_el = soup.select_one("#js_author_name")
        if author_el:
            author = author_el.get_text(" ", strip=True)

    publish_date = _extract_publish_date(html_text, soup)

    content_el = soup.select_one("#js_content")
    if content_el is None:
        raise ValueError("不支持的公众号页面类型（未找到 #js_content 正文容器）")

    return Article(
        site="wechat",
        url=url,
        title=title,
        platform="微信公众号",
        account=account,
        author=author,
        publish_date=publish_date,
        body_html=content_el.decode_contents(),
        fetch_method=fetch_method,
    )
