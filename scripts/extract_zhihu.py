"""Zhihu Column (zhuanlan.zhihu.com/p/<id>) article extractor."""

from __future__ import annotations

import json
import re
from datetime import datetime
from zoneinfo import ZoneInfo

from bs4 import BeautifulSoup

from models import Article

SHANGHAI_TZ = ZoneInfo("Asia/Shanghai")


def _parse_initial_data(soup: BeautifulSoup, article_id: str) -> dict | None:
    script = soup.select_one("script#js-initialData")
    if not script or not script.string:
        return None
    try:
        data = json.loads(script.string)
    except json.JSONDecodeError:
        return None
    articles = data.get("initialState", {}).get("entities", {}).get("articles", {})
    if article_id in articles:
        return articles[article_id]
    if len(articles) == 1:
        return next(iter(articles.values()))
    return None


def is_blocked(status_code: int, final_url: str, html_text: str) -> bool:
    """Return True if Zhihu blocked the request or requires login/verification."""
    if status_code in (401, 403, 429):
        return True
    if "zhihu.com/signin" in (final_url or ""):
        return True
    if not html_text:
        return True

    block_markers = ("zse-ck", "安全验证", "开始验证", "unhuman")
    if any(m in html_text for m in block_markers) and "Post-RichText" not in html_text:
        return True

    soup = BeautifulSoup(html_text, "lxml")
    if soup.select_one(".Post-RichText") is not None:
        return False
    script = soup.select_one("script#js-initialData")
    if script and script.string and '"content":' in script.string:
        return False
    return True


def extract(
    html_text: str,
    url: str,
    article_id: str,
    fetch_method: str = "http",
) -> Article:
    """Extract metadata and body HTML from a Zhihu Column article."""
    soup = BeautifulSoup(html_text, "lxml")
    article_json = _parse_initial_data(soup, article_id)

    title = ""
    account = ""
    author = ""
    publish_date = ""
    body_html = ""

    if article_json:
        title = (article_json.get("title") or "").strip()
        body_html = article_json.get("content") or ""
        author_obj = article_json.get("author") or {}
        if isinstance(author_obj, dict):
            author = (author_obj.get("name") or "").strip()
        col_obj = article_json.get("column") or {}
        if isinstance(col_obj, dict):
            account = (col_obj.get("title") or "").strip()
        created = article_json.get("created") or article_json.get("updated")
        if isinstance(created, (int, float)) and created > 0:
            publish_date = datetime.fromtimestamp(int(created), tz=SHANGHAI_TZ).strftime("%Y-%m-%d")

    # DOM fallback for any missing field
    if not title:
        t_el = soup.select_one("h1.Post-Title") or soup.select_one("title")
        if t_el:
            title = t_el.get_text(" ", strip=True)
    if not author:
        a_el = soup.select_one(".AuthorInfo-name")
        if a_el:
            author = a_el.get_text(" ", strip=True)
    if not account:
        c_el = soup.select_one(".ColumnLink")
        if c_el:
            account = c_el.get_text(" ", strip=True)
    if not publish_date:
        time_el = soup.select_one(".ContentItem-time")
        if time_el:
            m = re.search(r"(\d{4}-\d{2}-\d{2})", time_el.get_text(" ", strip=True))
            if m:
                publish_date = m.group(1)
    if not body_html:
        rich = soup.select_one(".Post-RichText")
        if rich:
            body_html = rich.decode_contents()

    if not body_html.strip():
        raise ValueError("未能从知乎专栏页面提取到正文内容")

    return Article(
        site="zhihu",
        url=url,
        title=title or f"知乎专栏_{article_id}",
        platform="知乎专栏",
        account=account,
        author=author,
        publish_date=publish_date,
        body_html=body_html,
        fetch_method=fetch_method,
    )
