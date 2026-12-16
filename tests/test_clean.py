"""Unit tests for article-to-docx modules."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent
SKILL_DIR = TESTS_DIR.parent
SCRIPTS_DIR = SKILL_DIR / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import build  # noqa: E402
import clean  # noqa: E402
import enhance_images  # noqa: E402
import extract_wechat  # noqa: E402
import extract_zhihu  # noqa: E402
import images  # noqa: E402
import polish  # noqa: E402
import report  # noqa: E402
import templates  # noqa: E402
import verify  # noqa: E402
from models import ArticleState  # noqa: E402


class TestCleanAndExtract(unittest.TestCase):
    def test_wechat_extract_and_clean(self) -> None:
        html = (TESTS_DIR / "fixtures" / "wechat_sample.html").read_text(encoding="utf-8")
        art = extract_wechat.extract(html, "https://mp.weixin.qq.com/s/abc")
        self.assertEqual(art.title, "公众号清洗测试文章")
        self.assertEqual(art.account, "测试号")
        self.assertEqual(art.author, "李四")
        self.assertTrue(art.publish_date.startswith("2023-11-1"))

        res = clean.clean_article_html(art.body_html, site="wechat", article_url=art.url)
        # Top promo + GIF removed, tail promo removed, middle "关注我们" kept
        self.assertNotIn("点击蓝字关注我们", res.clean_html)
        self.assertNotIn("top_banner.gif", res.clean_html)
        self.assertNotIn("往期推荐", res.clean_html)
        self.assertNotIn("qrcode.png", res.clean_html)
        self.assertNotIn("隐藏的文本不应保留", res.clean_html)
        self.assertIn("中段提到关注我们也不应该被删", res.clean_html)

        # Inferred h2 and h3
        self.assertIn("<h2>", res.clean_html)
        self.assertIn("<h3>", res.clean_html)
        self.assertEqual([h.level for h in res.inferred_headings], ["h2", "h3"])

        # Code block line numbers stripped and lines joined
        self.assertIn("def hello():\n    return \"world\"", res.clean_html)
        self.assertNotIn("<li>1</li>", res.clean_html)

        # Video placeholder
        self.assertIn("[视频：演示视频] 请在原文查看：https://mp.weixin.qq.com/s/abc", res.clean_html)

        # data-src preferred over data: URI
        self.assertIn("https://mmbiz.qpic.cn/diagram.png", res.clean_html)
        self.assertEqual(res.raw_img_count, 1)

    def test_all_bold_threshold_disables_heading_inference(self) -> None:
        body = "".join(
            f"<p><strong>第{i}段全句加粗测试短句</strong></p>" for i in range(1, 7)
        )
        res = clean.clean_article_html(body, site="wechat", article_url="https://mp.weixin.qq.com/s/x")
        self.assertEqual(res.inferred_headings, [])
        self.assertNotIn("<h2>", res.clean_html)
        self.assertTrue(any("40%" in w for w in res.warnings))

    def test_promo_safety_valve_15_percent(self) -> None:
        # Short article where tail marker would delete > 15% of content
        body = (
            "<p>正文只有这一小句话。</p>"
            "<p>往期推荐</p>"
            "<p>这里有很长很长的推荐列表内容用来触发百分之十五的安全阀保护机制避免误删正文。</p>"
        )
        res = clean.clean_article_html(body, site="wechat", article_url="https://mp.weixin.qq.com/s/x")
        self.assertEqual(res.removed_promos, [])
        self.assertIn("往期推荐", res.clean_html)
        self.assertTrue(any("15%" in w for w in res.warnings))

    def test_zhihu_math_links_and_images(self) -> None:
        html = (TESTS_DIR / "fixtures" / "zhihu_sample.html").read_text(encoding="utf-8")
        art = extract_zhihu.extract(html, "https://zhuanlan.zhihu.com/p/12345", "12345")
        self.assertEqual(art.title, "知乎专栏测试文章")
        self.assertEqual(art.author, "王五")
        self.assertEqual(art.publish_date, "2026-10-15")

        res = clean.clean_article_html(art.body_html, site="zhihu", article_url=art.url)
        # External link unwrapped
        self.assertIn('href="https://example.com/paper?id=1"', res.clean_html)
        self.assertNotIn("link.zhihu.com", res.clean_html)
        # Inline & display math
        self.assertIn('<script type="math/tex">E=mc^2</script>', res.clean_html)
        self.assertIn('<script type="math/tex; mode=display">L=\\sum_i x_i</script>', res.clean_html)
        self.assertEqual(res.formula_count, 2)
        # noscript duplicate image removed, data-original used
        self.assertNotIn("dup.png", res.clean_html)
        self.assertIn("https://pic1.zhimg.com/v2-real.png", res.clean_html)
        # Video placeholder
        self.assertIn("[视频：知乎视频]", res.clean_html)


class TestPolishAndTemplates(unittest.TestCase):
    def test_heading_numbering_and_records(self) -> None:
        html = (
            "<h2>一、背景介绍</h2>"
            "<h3>（一）子问题</h3>"
            "<h2>2. 已有编号</h2>"
            "<h3>1）子项</h3>"
            "<h2>（3）括号数字标题</h2>"
            "<h2>普通无序号标题</h2>"
        )
        out, applied, unapplied = polish.polish_html(html)
        self.assertEqual(unapplied, [])
        self.assertIn("<h2>1. 背景介绍</h2>", out)
        self.assertIn("<h3>1.1 子问题</h3>", out)
        self.assertIn("<h2>2. 已有编号</h2>", out)
        self.assertIn("<h3>2.1 子项</h3>", out)
        self.assertIn("<h2>3. 括号数字标题</h2>", out)
        self.assertIn("<h2>普通无序号标题</h2>", out)
        heading_recs = [e for e in applied if e.op == "heading_num"]
        self.assertEqual(len(heading_recs), 4)

    def test_empty_heading_and_trailing_br_cleanup(self) -> None:
        body = "<h2><br/></h2><h2>缘起<br/></h2><p>正文内容。</p>"
        res = clean.clean_article_html(body, site="wechat", article_url="https://mp.weixin.qq.com/s/x")
        self.assertNotIn("<h2><br/></h2>", res.clean_html)
        self.assertIn("<h2>缘起</h2>", res.clean_html)

    def test_auto_format_skips_code_and_links(self) -> None:
        html = (
            '<p>使用Python3和PyTorch训练模型,效果很好!!参考'
            '<a href="https://example.com/a,b">link(test)</a>和'
            '<code>arr[0],foo(bar)</code>。。测试(含中文)</p>'
            '<p>调用<code>go</code>工具的<code>S</code>参数查看汇编。</p>'
        )
        out, applied, _ = polish.polish_html(html)
        self.assertIn("使用 Python3 和 PyTorch 训练模型，效果很好！", out)
        self.assertIn("测试（含中文）", out)
        self.assertIn('href="https://example.com/a,b">link(test)</a>', out)
        self.assertIn("<code>arr[0],foo(bar)</code>", out)
        self.assertIn("调用 <code>go</code> 工具的 <code>S</code> 参数查看汇编。", out)
        self.assertNotIn("。。", out)
        self.assertTrue(any(e.op == "auto_format" for e in applied))

    def test_edits_merge_unbreak_replace_and_boundary_reject(self) -> None:
        raw_html = (
            "<p>第一句未结束</p>"
            "<p>接续完成。</p>"
            "<p>手动断<br/>行测试。</p>"
            "<p>这里有一个<strong>加粗词</strong>和错别字做为测试。</p>"
        )
        blocks = polish.export_blocks(raw_html)
        self.assertIn("上段未以句末标点结尾", blocks[1]["hints"])
        self.assertIn("块内有句中换行", blocks[2]["hints"])

        edits = [
            {"op": "merge", "ids": [blocks[0]["id"], blocks[1]["id"]], "reason": "合并断段"},
            {"op": "unbreak", "id": blocks[2]["id"], "reason": "移除句中换行"},
            {
                "op": "replace",
                "id": blocks[3]["id"],
                "old": "做为",
                "new": "作为",
                "type": "错别字",
                "reason": "修正错别字",
            },
            {
                "op": "replace",
                "id": blocks[3]["id"],
                "old": "一个加粗词和",
                "new": "某词",
                "type": "润色",
                "reason": "跨格式标签边界测试",
            },
        ]
        out, applied, unapplied = polish.polish_html(raw_html, edits)
        self.assertIn("<p>第一句未结束接续完成。</p>", out)
        self.assertIn("<p>手动断行测试。</p>", out)
        self.assertIn("错别字作为测试。", out)
        self.assertEqual(len(unapplied), 1)
        self.assertIn("跨越", unapplied[0].reason)
        self.assertEqual(len([e for e in applied if e.op in ("merge", "unbreak", "replace")]), 3)

    def test_templates_drop_empty_lines(self) -> None:
        meta = {
            "title": "测试标题 $100",
            "platform": "知乎专栏",
            "account": "",
            "author": "",
            "publish_date": "",
            "url": "https://zhuanlan.zhihu.com/p/1",
            "collected_date": "2026-12-16",
        }
        for tid in ("A-simple", "C-quote", "D-footnote"):
            rendered = templates.render(tid, meta, "<p>正文</p>")
            self.assertNotIn("<title>", rendered)
            self.assertIn("测试标题 $100", rendered)
            self.assertNotIn("$author", rendered)
            self.assertNotIn("作者：</strong></p>", rendered)
            self.assertNotIn("发布日期：</strong></p>", rendered)

    def test_offline_build_verify_and_report(self) -> None:
        sample_body = (SKILL_DIR / "assets" / "sample" / "sample_body.html").read_text(encoding="utf-8")
        # Convert sample_body headings back to 一、 to test end-to-end heading normalization + verify
        raw_body = sample_body.replace("<h2>1. 背景与问题概述</h2>", "<h2>一、背景与问题概述</h2>")
        res = clean.clean_article_html(raw_body, site="wechat", article_url="https://mp.weixin.qq.com/s/test")

        with tempfile.TemporaryDirectory() as tmpdir:
            art_dir = Path(tmpdir)
            # Copy sample images into tmpdir/images
            img_dir = art_dir / "images"
            img_dir.mkdir()
            for fname in ("001.png", "002.png"):
                (img_dir / fname).write_bytes(
                    (SKILL_DIR / "assets" / "sample" / "images" / fname).read_bytes()
                )

            from extract_wechat import Article

            art = Article(
                site="wechat",
                url="https://mp.weixin.qq.com/s/test",
                title="离线全流程校验测试",
                platform="微信公众号",
                account="示例号",
                author="张三",
                publish_date="2026-12-01",
                body_html=raw_body,
            )
            state = ArticleState(
                article=art,
                collected_date="2026-12-16",
                template_id="A-simple",
                raw_body_text=res.raw_body_text,
                raw_img_count=res.raw_img_count,
                formula_count=res.formula_count,
            )
            meta = {
                "title": art.title,
                "platform": art.platform,
                "account": art.account,
                "author": art.author,
                "publish_date": art.publish_date,
                "url": art.url,
                "collected_date": state.collected_date,
            }
            raw_docx = art_dir / "raw.docx"
            raw_md = art_dir / "raw.md"
            build.build_documents(res.clean_html, meta, "A-simple", art_dir, raw_docx, raw_md)

            polished_html, applied, unapplied = polish.polish_html(res.clean_html)
            state.edits = applied
            state.unapplied_edits = unapplied

            pol_docx = art_dir / "final.docx"
            pol_md = art_dir / "final.md"
            build.build_documents(polished_html, meta, "A-simple", art_dir, pol_docx, pol_md)

            vr = verify.verify_article(state, res.clean_html, raw_docx, polished_html, pol_docx)
            state.verify_result = vr
            self.assertEqual(vr.status, "ok", msg=f"verify issues: {vr.issues}")
            self.assertGreaterEqual(vr.raw_to_clean_ratio, 0.995)
            self.assertGreaterEqual(vr.raw_docx_ratio, 0.995)
            self.assertGreaterEqual(vr.polished_docx_ratio or 0.0, 0.995)
            self.assertEqual(vr.docx_img_count, 2)

            with zipfile.ZipFile(pol_docx, "r") as zf:
                media = [n for n in zf.namelist() if n.startswith("word/media/")]
                self.assertEqual(len(media), 2)

            rep = report.render_report(state)
            self.assertIn("1. 背景与问题概述", rep)
            self.assertIn("标题序号", rep)

    def test_merge_split_chapters_and_hierarchy_alignment(self) -> None:
        html = (
            "<h2>01</h2><p>通道基础</p>"
            "<h4>1.1通道概念</h4>"
            "<h3>1.1.1细分节点</h3>"
            "<h2>02</h2><h3>生命周期</h3>"
            "<h2>Part.3</h2><h2>理由说明</h2>"
        )
        out, applied, unapplied = polish.polish_html(html)
        self.assertEqual(unapplied, [])
        self.assertIn("<h2>1. 通道基础</h2>", out)
        self.assertIn("<h3>1.1 通道概念</h3>", out)
        self.assertIn("<h4>1.1.1 细分节点</h4>", out)
        self.assertIn("<h2>2. 生命周期</h2>", out)
        self.assertIn("<h2>3. 理由说明</h2>", out)
        self.assertEqual(len([e for e in applied if e.op == "merge_heading"]), 3)
        self.assertEqual(verify.verify_layout(out), [])

    def test_shift_headings_up_when_missing_h2(self) -> None:
        html = "<h3>总览说明</h3><h4>细节一</h4><p>正文内容。</p>"
        out, applied, _ = polish.polish_html(html)
        self.assertIn("<h2>总览说明</h2>", out)
        self.assertIn("<h3>细节一</h3>", out)
        self.assertTrue(any(e.op == "heading_level" for e in applied))
        self.assertEqual(verify.verify_layout(out), [])

    def test_delete_blocks_and_layout_verify_and_indent_modes(self) -> None:
        raw_html = (
            "<h2>全文共500字，建议先收藏</h2>"
            "<h2>导语介绍</h2>"
            "<p>\u3000\u3000正文第一段内容在这里。</p>"
            '<div data-custom-style="Image Paragraph"><p><img src="images/001.png"/></p></div>'
            '<div data-custom-style="Image Paragraph"><p><img src="images/002.png"/></p></div>'
            "<p>作者 | 张三 | 编辑 | 李四</p>"
        )
        # Layout verification detects issues before cleanup
        bad_issues = verify.verify_layout(raw_html)
        self.assertTrue(any("全角空格" in x for x in bad_issues))
        self.assertTrue(any("无关" in x for x in bad_issues))

        blocks = polish.export_blocks(raw_html)
        self.assertTrue(any("建议 delete" in h for h in blocks[0]["hints"]))
        self.assertTrue(any("建议 delete" in h for h in blocks[-1]["hints"]))

        edits = [
            {"op": "delete", "id": blocks[0]["id"], "type": "删除无关内容", "reason": "删除字数提示"},
            {"op": "set_heading", "id": blocks[1]["id"], "level": "p", "reason": "导语降为正文段落"},
            {"op": "delete", "id": blocks[4]["id"], "type": "删除无关内容", "reason": "删除结尾二维码图"},
            {"op": "delete", "id": blocks[5]["id"], "type": "删除无关内容", "reason": "删除作者署名"},
        ]
        polished, applied, unapplied = polish.polish_html(raw_html, edits)
        self.assertEqual(unapplied, [])
        self.assertNotIn("全文共", polished)
        self.assertNotIn("002.png", polished)
        self.assertNotIn("作者 | 张三", polished)
        self.assertIn("<p>导语介绍</p>", polished)
        self.assertIn("<p>正文第一段内容在这里。</p>", polished)
        self.assertEqual(verify.verify_layout(polished), [])

        with tempfile.TemporaryDirectory() as tmpdir:
            art_dir = Path(tmpdir)
            img_dir = art_dir / "images"
            img_dir.mkdir()
            for fname in ("001.png", "002.png"):
                (img_dir / fname).write_bytes(
                    (SKILL_DIR / "assets" / "sample" / "images" / fname).read_bytes()
                )
            from extract_wechat import Article

            art = Article(
                site="wechat",
                url="https://mp.weixin.qq.com/s/del",
                title="删除与缩进模式测试",
                platform="微信公众号",
                account="测试号",
                author="张三",
                publish_date="2026-12-16",
                body_html=raw_html,
            )
            state = ArticleState(
                article=art,
                collected_date="2026-12-16",
                template_id="A-simple",
                raw_body_text="全文共500字，建议先收藏\n导语介绍\n正文第一段内容在这里。\n作者 | 张三 | 编辑 | 李四",
                raw_img_count=2,
                indent_mode="first-line",
            )
            meta = {
                "title": art.title,
                "platform": art.platform,
                "account": art.account,
                "author": art.author,
                "publish_date": art.publish_date,
                "url": art.url,
                "collected_date": state.collected_date,
            }
            raw_docx = art_dir / "raw.docx"
            build.build_documents(raw_html, meta, "A-simple", art_dir, raw_docx, art_dir / "raw.md", indent_mode="first-line")

            state.edits = applied
            state.unapplied_edits = unapplied
            pol_docx = art_dir / "final.docx"
            build.build_documents(polished, meta, "A-simple", art_dir, pol_docx, art_dir / "final.md", indent_mode="first-line")

            vr = verify.verify_article(state, raw_html, raw_docx, polished, pol_docx)
            self.assertEqual(vr.status, "ok", msg=f"issues: {vr.issues}")
            self.assertEqual(vr.docx_img_count, 1)
            self.assertEqual(vr.layout_issues, [])

    def test_no_horizontal_dividers(self) -> None:
        import xml.etree.ElementTree as ET

        res = clean.clean_article_html(
            "<h2>一、章节</h2><hr/><p>正文内容。</p>",
            "wechat",
            "https://mp.weixin.qq.com/s/test",
        )
        self.assertNotIn("<hr", res.clean_html)

        rendered = templates.render(
            "D-footnote",
            {
                "title": "标题",
                "platform": "微信公众号",
                "account": "测试号",
                "author": "张三",
                "publish_date": "2026-12-16",
                "url": "https://mp.weixin.qq.com/s/test",
                "collected_date": "2026-12-16",
            },
            "<p>正文内容。</p>",
        )
        self.assertNotIn("<hr", rendered)

        issues = verify.verify_layout("<hr/><p>正文内容。</p>")
        self.assertTrue(any("分割线" in x for x in issues))

        ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
        for fname in ("reference.docx", "reference_indent.docx"):
            with zipfile.ZipFile(SKILL_DIR / "assets" / fname, "r") as zf:
                root = ET.fromstring(zf.read("word/styles.xml"))
            for sid in ("Heading1", "Heading2", "Heading3", "Heading4"):
                st = root.find(f".//w:style[@w:styleId='{sid}']", ns)
                self.assertIsNotNone(st)
                assert st is not None
                self.assertIsNone(st.find(".//w:pBdr", ns), msg=f"{fname} {sid} still has w:pBdr")

    def test_spacing_and_line_height_styles(self) -> None:
        import xml.etree.ElementTree as ET

        w_ns = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
        ns = {"w": w_ns}

        def w_attr(el: ET.Element, name: str) -> str | None:
            return el.attrib.get(f"{{{w_ns}}}{name}")

        for fname in ("reference.docx", "reference_indent.docx"):
            with zipfile.ZipFile(SKILL_DIR / "assets" / fname, "r") as zf:
                root = ET.fromstring(zf.read("word/styles.xml"))

            for sid in ("Normal", "BodyText", "Compact"):
                st = root.find(f".//w:style[@w:styleId='{sid}']", ns)
                self.assertIsNotNone(st, msg=f"{fname} missing {sid}")
                assert st is not None
                sp = st.find(".//w:spacing", ns)
                self.assertIsNotNone(sp, msg=f"{fname} {sid} missing w:spacing")
                assert sp is not None
                self.assertEqual(w_attr(sp, "before"), "0", msg=f"{fname} {sid}")
                self.assertEqual(w_attr(sp, "after"), "0", msg=f"{fname} {sid}")
                self.assertEqual(w_attr(sp, "line"), "300", msg=f"{fname} {sid}")
                self.assertEqual(w_attr(sp, "lineRule"), "auto", msg=f"{fname} {sid}")

            for sid in ("Heading1", "Heading2", "Heading3", "Heading4"):
                st = root.find(f".//w:style[@w:styleId='{sid}']", ns)
                self.assertIsNotNone(st, msg=f"{fname} missing {sid}")
                assert st is not None
                sp = st.find(".//w:spacing", ns)
                self.assertIsNotNone(sp, msg=f"{fname} {sid} missing w:spacing")
                assert sp is not None
                self.assertEqual(w_attr(sp, "beforeLines"), "50", msg=f"{fname} {sid}")
                self.assertEqual(w_attr(sp, "afterLines"), "50", msg=f"{fname} {sid}")
                self.assertEqual(w_attr(sp, "before"), "156", msg=f"{fname} {sid}")
                self.assertEqual(w_attr(sp, "after"), "156", msg=f"{fname} {sid}")
                self.assertEqual(w_attr(sp, "line"), "300", msg=f"{fname} {sid}")
                self.assertEqual(w_attr(sp, "lineRule"), "auto", msg=f"{fname} {sid}")

            bt = root.find(".//w:style[@w:styleId='BlockText']", ns)
            self.assertIsNotNone(bt)
            assert bt is not None
            bt_sp = bt.find(".//w:spacing", ns)
            self.assertIsNotNone(bt_sp)
            assert bt_sp is not None
            self.assertEqual(w_attr(bt_sp, "line"), "300")
            self.assertEqual(w_attr(bt_sp, "lineRule"), "auto")

    def test_upgrade_image_url(self) -> None:
        wx_url = "https://mmbiz.qpic.cn/mmbiz_png/abc123/640?wx_fmt=png&from=appmsg&tp=webp#imgIndex=0"
        upgraded_wx = images.upgrade_image_url(wx_url, "wechat")
        self.assertIn("/0?", upgraded_wx)
        self.assertNotIn("/640", upgraded_wx)
        self.assertNotIn("tp=webp", upgraded_wx)

        zh_url = "https://pic1.zhimg.com/v2-abcdef_720w.jpg?source=123"
        upgraded_zh = images.upgrade_image_url(zh_url, "zhihu")
        self.assertIn("v2-abcdef_r.jpg", upgraded_zh)

    def test_enhance_html_images_pillow_fallback_and_report(self) -> None:
        from unittest import mock
        from PIL import Image
        from extract_wechat import Article
        from models import ImageRecord

        with tempfile.TemporaryDirectory() as tmpdir:
            art_dir = Path(tmpdir)
            img_dir = art_dir / "images"
            img_dir.mkdir()

            # Create small PNG (RGBA), oversized JPEG, exact-HD PNG, unused promo PNG, and GIF
            Image.new("RGBA", (200, 100), (10, 80, 200, 180)).save(img_dir / "001.png", format="PNG")
            Image.new("RGB", (1500, 500), (20, 120, 40)).save(img_dir / "002.jpg", format="JPEG")
            Image.new("RGB", (1280, 400), (90, 90, 90)).save(img_dir / "003.png", format="PNG")
            Image.new("RGB", (100, 100), (200, 0, 0)).save(img_dir / "004.png", format="PNG")
            f1 = Image.new("RGB", (80, 80), (255, 0, 0))
            f2 = Image.new("RGB", (80, 80), (0, 255, 0))
            f1.save(img_dir / "005.gif", format="GIF", save_all=True, append_images=[f2], duration=100, loop=0)

            body_html = (
                "<h2>1. 图片高清化测试</h2>"
                '<div data-custom-style="Image Paragraph"><p><img src="images/001.png"/></p></div>'
                '<div data-custom-style="Image Paragraph"><p><img src="images/002.jpg"/></p></div>'
                '<div data-custom-style="Image Paragraph"><p><img src="images/003.png"/></p></div>'
                '<div data-custom-style="Image Paragraph"><p><img src="images/005.gif"/></p></div>'
            )

            # Simulate auto mode falling back to pillow when binary is absent, with 1280px cap
            with mock.patch.object(enhance_images, "find_realesrgan_binary", return_value=None):
                hd_html, res_map, warns = enhance_images.enhance_html_images(
                    body_html, art_dir, mode="auto", scale=2, max_width=1280
                )

            self.assertEqual(warns, [])
            self.assertIn("images_hd/001.png", hd_html)
            self.assertIn("images_hd/002.jpg", hd_html)
            self.assertIn("images_hd/005.gif", hd_html)
            self.assertNotIn("004.png", res_map)
            self.assertFalse((art_dir / "images_hd" / "004.png").exists())

            with Image.open(art_dir / "images_hd" / "001.png") as hd1:
                self.assertEqual(hd1.size, (400, 200))
                self.assertEqual(hd1.mode, "RGBA")
            with Image.open(art_dir / "images_hd" / "002.jpg") as hd2:
                self.assertEqual(hd2.size, (1280, 427))  # downscaled from 1500x500 to fit 1280px cap
            with Image.open(art_dir / "images_hd" / "003.png") as hd3:
                self.assertEqual(hd3.size, (1280, 400))  # exact target width
            self.assertEqual(res_map["images/001.png"]["engine"], "pillow (fallback)")
            self.assertEqual(res_map["images/002.jpg"]["status"], "resized_hd")
            self.assertEqual(res_map["images/002.jpg"]["engine"], "lanczos")
            self.assertEqual(res_map["images/003.png"]["status"], "already_hd")
            self.assertEqual(res_map["images/005.gif"]["status"], "skipped_gif")

            # Verify docx build + verification + report integration
            art = Article(
                site="wechat",
                url="https://mp.weixin.qq.com/s/hd",
                title="高清图片测试",
                platform="微信公众号",
                account="测试号",
                author="张三",
                publish_date="2026-12-16",
                body_html=body_html,
            )
            recs = [
                ImageRecord(src="https://a/1.png", local_path="images/001.png", orig_format="PNG", final_format="PNG", status="ok", orig_size="200x100"),
                ImageRecord(src="https://a/2.jpg", local_path="images/002.jpg", orig_format="JPEG", final_format="JPEG", status="ok", orig_size="1500x500"),
                ImageRecord(src="https://a/3.png", local_path="images/003.png", orig_format="PNG", final_format="PNG", status="ok", orig_size="1280x400"),
                ImageRecord(src="https://a/5.gif", local_path="images/005.gif", orig_format="GIF", final_format="GIF", status="ok", orig_size="80x80"),
            ]
            for r in recs:
                info = res_map[r.local_path]
                r.hd_path = info["hd_path"]
                r.hd_size = info["hd_size"]
                r.hd_engine = info["engine"]
                r.hd_status = info["status"]
            state = ArticleState(
                article=art,
                collected_date="2026-12-16",
                template_id="A-simple",
                raw_body_text="1. 图片高清化测试",
                raw_img_count=4,
                images=recs,
                hd_images_mode="auto",
                hd_max_width=1280,
            )
            meta = {
                "title": art.title,
                "platform": art.platform,
                "account": art.account,
                "author": art.author,
                "publish_date": art.publish_date,
                "url": art.url,
                "collected_date": state.collected_date,
            }
            raw_docx = art_dir / "raw.docx"
            pol_docx = art_dir / "final.docx"
            build.build_documents(body_html, meta, "A-simple", art_dir, raw_docx, art_dir / "raw.md")
            build.build_documents(hd_html, meta, "A-simple", art_dir, pol_docx, art_dir / "final.md")
            vr = verify.verify_article(state, body_html, raw_docx, hd_html, pol_docx)
            state.verify_result = vr
            self.assertEqual(vr.status, "ok", msg=f"issues: {vr.issues}")
            rep = report.render_report(state)
            self.assertIn("图片高清化", rep)
            self.assertIn("200x100 → 400x200", rep)
            self.assertIn("1500x500 → 1280x427", rep)
            self.assertIn("images_hd/001.png", rep)

    def test_uniform_body_font_size_and_black_color(self) -> None:
        import xml.etree.ElementTree as ET

        w_ns = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
        ns = {"w": w_ns}

        def w_attr(el: ET.Element, name: str) -> str | None:
            return el.attrib.get(f"{{{w_ns}}}{name}")

        body_styles = (
            "Normal",
            "BodyText",
            "FirstParagraph",
            "Compact",
            "BlockText",
            "SourceCode",
            "Meta",
            "SourceNote",
            "VerbatimChar",
            "Hyperlink",
        )
        for fname in ("reference.docx", "reference_indent.docx"):
            with zipfile.ZipFile(SKILL_DIR / "assets" / fname, "r") as zf:
                root = ET.fromstring(zf.read("word/styles.xml"))

            dd_rpr = root.find("w:docDefaults/w:rPrDefault/w:rPr", ns)
            self.assertIsNotNone(dd_rpr)
            assert dd_rpr is not None
            self.assertEqual(w_attr(dd_rpr.find("w:sz", ns), "val"), "21")  # type: ignore[arg-type]
            self.assertEqual(w_attr(dd_rpr.find("w:color", ns), "val"), "000000")  # type: ignore[arg-type]

            for sid in body_styles:
                st = root.find(f".//w:style[@w:styleId='{sid}']", ns)
                self.assertIsNotNone(st, msg=f"{fname} missing {sid}")
                assert st is not None
                sz = st.find(".//w:rPr/w:sz", ns)
                sz_cs = st.find(".//w:rPr/w:szCs", ns)
                col = st.find(".//w:rPr/w:color", ns)
                self.assertEqual(w_attr(sz, "val"), "21", msg=f"{fname} {sid} sz")  # type: ignore[arg-type]
                self.assertEqual(w_attr(sz_cs, "val"), "21", msg=f"{fname} {sid} szCs")  # type: ignore[arg-type]
                self.assertEqual(w_attr(col, "val"), "000000", msg=f"{fname} {sid} color")  # type: ignore[arg-type]

            for col_el in root.findall(".//w:color", ns):
                self.assertEqual(w_attr(col_el, "val"), "000000", msg=f"{fname} non-black color")
                self.assertIsNone(w_attr(col_el, "themeColor"), msg=f"{fname} themeColor still present")

    def test_heading_conflict_auto_demote_and_report(self) -> None:
        from extract_wechat import Article

        # 1. Nested 1. / 2. inside 1., plus 1. inside 2.1, duplicate h3 (3.2), and duplicate h4 (3.2.2)
        raw_html = (
            "<h2>1. 总览</h2>"
            "<h2>1. 子项 A</h2>"
            "<h2>2. 子项 B</h2>"
            "<h2>2. 第二章</h2>"
            "<h3>2.1 小节</h3>"
            "<h2>1. 小节内条目</h2>"
            "<h2>3. 第三章</h2>"
            "<h3>3.1 协议概览</h3>"
            "<h3>3.2 协议甲</h3>"
            "<h3>3.2 重复子协议</h3>"
            "<h4>3.2.2 细节</h4>"
            "<h4>3.2.2 重复细节</h4>"
            "<p>正文内容。</p>"
        )
        out, applied, unapplied = polish.polish_html(raw_html)
        self.assertEqual(unapplied, [])
        self.assertIn("<h2>1. 总览</h2>", out)
        self.assertIn("<h3>1.1 子项 A</h3>", out)
        self.assertIn("<h3>1.2 子项 B</h3>", out)
        self.assertIn("<h2>2. 第二章</h2>", out)
        self.assertIn("<h3>2.1 小节</h3>", out)
        self.assertIn("<h4>2.1.1 小节内条目</h4>", out)
        self.assertIn("<h2>3. 第三章</h2>", out)
        self.assertIn("<h4>3.2.1 重复子协议</h4>", out)
        self.assertIn("<h4>3.2.2 细节</h4>", out)
        self.assertIn("<p><strong>3.2.2 重复细节</strong></p>", out)
        self.assertEqual(verify.verify_layout(out), [])

        conflict_edits = [e for e in applied if e.op == "heading_conflict"]
        self.assertGreaterEqual(len(conflict_edits), 5)

        art = Article(
            site="wechat",
            url="https://mp.weixin.qq.com/s/conflict",
            title="层级冲突降级测试",
            platform="微信公众号",
            account="测试号",
            author="张三",
            publish_date="2026-12-17",
            body_html=raw_html,
        )
        state = ArticleState(
            article=art,
            collected_date="2026-12-17",
            template_id="A-simple",
            raw_body_text="",
            raw_img_count=0,
            edits=applied,
        )
        rep = report.render_report(state)
        self.assertIn("标题层级冲突降级", rep)
        self.assertIn("1.1 子项 A", rep)

    def test_verify_loop_converges_and_respects_max_rounds(self) -> None:
        # Auto-fixable issues: <hr/>, fullwidth indent, nested 1. inside 1.
        auto_html = (
            "<h2>1. 第一章</h2>"
            "<hr/>"
            "<h2>1. 内部子标题</h2>"
            "<p>\u3000\u3000正文内容。</p>"
        )
        out, applied, unapplied, rounds_used, round_logs, issues = polish.polish_with_verify_loop(
            auto_html, max_rounds=5
        )
        self.assertEqual(unapplied, [])
        self.assertEqual(issues, [])
        self.assertLessEqual(rounds_used, 5)
        self.assertGreaterEqual(len(round_logs), 1)
        self.assertIn("<h3>1.1 内部子标题</h3>", out)
        self.assertNotIn("<hr", out)
        self.assertEqual(verify.verify_layout(out), [])

        # Non-auto-fixable semantic promo text at tail: stops early and never exceeds max_rounds=5
        promo_html = "<h2>1. 正文章节</h2><p>正文内容。</p><p>作者 | 张三 | 编辑 | 李四</p>"
        _out2, _app2, _unapp2, rounds2, logs2, issues2 = polish.polish_with_verify_loop(
            promo_html, max_rounds=5
        )
        self.assertLessEqual(rounds2, 5)
        self.assertTrue(len(issues2) > 0)
        self.assertGreaterEqual(len(logs2), 1)

    def test_multi_regulation_compilation_and_whitespace_prefix(self) -> None:
        # 1) Explicit h3 '第一章..第五章' inside '01..05' stays h3 (1.1..1.5), and '02'/'03' stay h2 (2./3.)
        comp_html = (
            "<h2>01</h2><h2>公证机构反洗钱管理办法</h2>"
            "<h3>第一章  总 则</h3><p>第一条 内容。</p>"
            "<h3>第二章 监督管理</h3><p>第四条 内容。</p>"
            "<h2>02</h2><h2>律师行业反洗钱工作管理办法</h2><p>第一条 内容。</p>"
            "<h2>03</h2><h2>会计师事务所反洗钱工作管理办法</h2>"
            "<h3>第一章 总则</h3><p>第一条 内容。</p>"
        )
        out, applied, unapplied, _rounds, _logs, issues = polish.polish_with_verify_loop(
            comp_html, max_rounds=5
        )
        self.assertEqual(unapplied, [])
        self.assertEqual(issues, [])
        self.assertIn("<h2>1. 公证机构反洗钱管理办法</h2>", out)
        self.assertIn("<h3>1.1 总 则</h3>", out)
        self.assertIn("<h3>1.2 监督管理</h3>", out)
        self.assertIn("<h2>2. 律师行业反洗钱工作管理办法</h2>", out)
        self.assertIn("<h2>3. 会计师事务所反洗钱工作管理办法</h2>", out)
        self.assertIn("<h3>3.1 总则</h3>", out)

        # 2) Even if inner '第一章..第二章' were left as h2, '02' still starts a new h2 '2.' rather than '1.3'
        comp_h2_inner = (
            "<h2>1. 法规一</h2>"
            "<h2>第一章 总 则</h2><p>条文。</p>"
            "<h2>第二章 监督管理</h2><p>条文。</p>"
            "<h2>2. 法规二</h2><p>条文。</p>"
        )
        out2, _app2, _unapp2, _r2, _l2, issues2 = polish.polish_with_verify_loop(comp_h2_inner, max_rounds=5)
        self.assertEqual(issues2, [])
        self.assertIn("<h2>1. 法规一</h2>", out2)
        self.assertIn("<h3>1.1 总 则</h3>", out2)
        self.assertIn("<h3>1.2 监督管理</h3>", out2)
        self.assertIn("<h2>2. 法规二</h2>", out2)

        # 3) Leading & internal extra spaces never truncate characters like '总'
        ws_html = "<h2>  第一章   总  则</h2><p>正文。</p>"
        out3, _ = polish.polish_html(ws_html)[:2]
        self.assertIn("<h2>1. 总 则</h2>", out3)


if __name__ == "__main__":
    unittest.main()
