"""Generate styled assets/reference.docx and assets/reference_indent.docx from pandoc defaults."""

from __future__ import annotations

import subprocess
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent.parent
ASSETS_DIR = SKILL_DIR / "assets"
DEFAULT_OUTPUT = ASSETS_DIR / "reference.docx"
INDENT_OUTPUT = ASSETS_DIR / "reference_indent.docx"

W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
ET.register_namespace("w", W_NS)


def _w(tag: str) -> str:
    return f"{{{W_NS}}}{tag}"


def _set_or_replace(parent: ET.Element, child_xml: str) -> None:
    el = ET.fromstring(f'<wrap xmlns:w="{W_NS}">{child_xml}</wrap>')
    for sub in list(el):
        for old in list(parent.findall(sub.tag)):
            parent.remove(old)
        parent.append(sub)


def _find_style(root: ET.Element, style_id: str) -> ET.Element | None:
    for s in root.findall(_w("style")):
        if s.attrib.get(_w("styleId")) == style_id:
            return s
    return None


def _upsert_style(root: ET.Element, style_xml: str) -> None:
    new_el = ET.fromstring(style_xml)
    sid = new_el.attrib.get(_w("styleId"))
    if sid:
        existing = _find_style(root, sid)
        if existing is not None:
            root.remove(existing)
    root.append(new_el)


def _patch_styles_xml(xml_text: str, indent_mode: str) -> str:
    root = ET.fromstring(xml_text)

    # Reset pandoc default paragraph spacing to 0 before/after, 1.25x line height, 五号字 (10.5pt = sz 21), black
    doc_defaults = root.find(_w("docDefaults"))
    if doc_defaults is not None:
        r_default = doc_defaults.find(_w("rPrDefault"))
        if r_default is not None:
            _set_or_replace(
                r_default,
                '<w:rPr><w:rFonts w:ascii="Calibri" w:eastAsia="微软雅黑" w:hAnsi="Calibri" w:cs="Calibri" />'
                '<w:color w:val="000000" /><w:sz w:val="21" /><w:szCs w:val="21" />'
                '<w:lang w:val="en-US" w:eastAsia="zh-CN" w:bidi="ar-SA" /></w:rPr>',
            )
        p_default = doc_defaults.find(_w("pPrDefault"))
        if p_default is not None:
            _set_or_replace(
                p_default,
                '<w:pPr><w:spacing w:before="0" w:after="0" w:line="300" w:lineRule="auto" /></w:pPr>',
            )

    body_spacing = '<w:spacing w:before="0" w:after="0" w:line="300" w:lineRule="auto" />'
    body_rpr = (
        '<w:rPr><w:rFonts w:ascii="Calibri" w:eastAsia="微软雅黑" w:hAnsi="Calibri" w:cs="Calibri" />'
        '<w:color w:val="000000" /><w:sz w:val="21" /><w:szCs w:val="21" /></w:rPr>'
    )
    if indent_mode == "first-line":
        body_ind = '<w:ind w:firstLineChars="200" w:firstLine="420" />'
    else:
        body_ind = '<w:ind w:firstLine="0" w:firstLineChars="0" />'

    # Normal: base clean typography, no indent, 0 before/after, 1.25x line spacing, 五号字 black
    normal = _find_style(root, "Normal")
    if normal is not None:
        _set_or_replace(
            normal,
            '<w:pPr><w:spacing w:before="0" w:after="0" w:line="300" w:lineRule="auto" /><w:ind w:firstLine="0" w:firstLineChars="0" /></w:pPr>'
            + body_rpr,
        )

    # BodyText (and FirstParagraph which is basedOn BodyText)
    body = _find_style(root, "BodyText")
    if body is not None:
        _set_or_replace(body, f"<w:pPr>{body_spacing}{body_ind}</w:pPr>" + body_rpr)

    first_p = _find_style(root, "FirstParagraph")
    if first_p is not None:
        _set_or_replace(first_p, body_rpr)

    # Compact (lists): no first-line indent, 0 before/after, 1.25x line spacing, 五号字 black
    compact = _find_style(root, "Compact")
    if compact is not None:
        _set_or_replace(
            compact,
            '<w:pPr><w:spacing w:before="0" w:after="0" w:line="300" w:lineRule="auto" />'
            '<w:ind w:firstLine="0" w:firstLineChars="0" /></w:pPr>'
            + body_rpr,
        )

    # Headings 1-4: 0.5-line before/after, 1.25x line spacing, crisp hierarchy, pure black, keepNext + keepLines
    heading_spacing = '<w:spacing w:before="156" w:beforeLines="50" w:after="156" w:afterLines="50" w:line="300" w:lineRule="auto" />'
    heading_specs = [
        (
            "Heading1",
            f'<w:pPr><w:keepNext /><w:keepLines />{heading_spacing}'
            '<w:ind w:firstLine="0" w:firstLineChars="0" /><w:outlineLvl w:val="0" /></w:pPr>',
            '<w:rPr><w:rFonts w:ascii="Calibri" w:eastAsia="微软雅黑" w:hAnsi="Calibri" w:cs="Calibri" />'
            '<w:b /><w:bCs /><w:color w:val="000000" /><w:sz w:val="36" /><w:szCs w:val="36" /></w:rPr>',
        ),
        (
            "Heading2",
            f'<w:pPr><w:keepNext /><w:keepLines />{heading_spacing}'
            '<w:ind w:firstLine="0" w:firstLineChars="0" /><w:outlineLvl w:val="1" /></w:pPr>',
            '<w:rPr><w:rFonts w:ascii="Calibri" w:eastAsia="微软雅黑" w:hAnsi="Calibri" w:cs="Calibri" />'
            '<w:b /><w:bCs /><w:color w:val="000000" /><w:sz w:val="28" /><w:szCs w:val="28" /></w:rPr>',
        ),
        (
            "Heading3",
            f'<w:pPr><w:keepNext /><w:keepLines />{heading_spacing}'
            '<w:ind w:firstLine="0" w:firstLineChars="0" /><w:outlineLvl w:val="2" /></w:pPr>',
            '<w:rPr><w:rFonts w:ascii="Calibri" w:eastAsia="微软雅黑" w:hAnsi="Calibri" w:cs="Calibri" />'
            '<w:b /><w:bCs /><w:color w:val="000000" /><w:sz w:val="24" /><w:szCs w:val="24" /></w:rPr>',
        ),
        (
            "Heading4",
            f'<w:pPr><w:keepNext /><w:keepLines />{heading_spacing}'
            '<w:ind w:firstLine="0" w:firstLineChars="0" /><w:outlineLvl w:val="3" /></w:pPr>',
            '<w:rPr><w:rFonts w:ascii="Calibri" w:eastAsia="微软雅黑" w:hAnsi="Calibri" w:cs="Calibri" />'
            '<w:b /><w:bCs /><w:color w:val="000000" /><w:sz w:val="22" /><w:szCs w:val="22" /></w:rPr>',
        ),
    ]
    heading_char_sizes = {"Heading1Char": "36", "Heading2Char": "28", "Heading3Char": "24", "Heading4Char": "22"}
    for sid, ppr, rpr in heading_specs:
        st = _find_style(root, sid)
        if st is not None:
            _set_or_replace(st, ppr + rpr)
    for csid, csz in heading_char_sizes.items():
        cst = _find_style(root, csid)
        if cst is not None:
            _set_or_replace(
                cst,
                f'<w:rPr><w:rFonts w:ascii="Calibri" w:eastAsia="微软雅黑" w:hAnsi="Calibri" w:cs="Calibri" />'
                f'<w:b /><w:bCs /><w:color w:val="000000" /><w:sz w:val="{csz}" /><w:szCs w:val="{csz}" /></w:rPr>',
            )

    # BlockText (blockquote): left border + soft background, never indented first line, 1.25x line spacing, 五号字 black
    block_text = _find_style(root, "BlockText")
    if block_text is not None:
        _set_or_replace(
            block_text,
            '<w:pPr><w:spacing w:before="80" w:after="80" w:line="300" w:lineRule="auto" />'
            '<w:pBdr><w:left w:val="single" w:sz="18" w:space="8" w:color="94A3B8" /></w:pBdr>'
            '<w:shd w:val="clear" w:color="auto" w:fill="F8FAFC" />'
            '<w:ind w:firstLine="0" w:firstLineChars="0" w:left="360" w:right="240" /></w:pPr>'
            + body_rpr,
        )

    # Character styles used in body: BodyTextChar, VerbatimChar, Hyperlink -> uniform 五号字 (sz 21) & pure black
    body_char = _find_style(root, "BodyTextChar")
    if body_char is not None:
        _set_or_replace(body_char, body_rpr)

    verbatim_char = _find_style(root, "VerbatimChar")
    if verbatim_char is not None:
        _set_or_replace(
            verbatim_char,
            '<w:rPr><w:rFonts w:ascii="Menlo" w:eastAsia="微软雅黑" w:hAnsi="Menlo" w:cs="Consolas" />'
            '<w:color w:val="000000" /><w:sz w:val="21" /><w:szCs w:val="21" /></w:rPr>',
        )

    hyperlink = _find_style(root, "Hyperlink")
    if hyperlink is not None:
        _set_or_replace(
            hyperlink,
            '<w:rPr><w:color w:val="000000" /><w:u w:val="single" />'
            '<w:sz w:val="21" /><w:szCs w:val="21" /></w:rPr>',
        )

    # Custom / added styles
    custom_styles = [
        f"""<w:style xmlns:w="{W_NS}" w:type="paragraph" w:customStyle="1" w:styleId="SourceCode">
  <w:name w:val="Source Code" />
  <w:basedOn w:val="Normal" />
  <w:pPr>
    <w:spacing w:before="100" w:after="140" w:line="300" w:lineRule="auto" />
    <w:shd w:val="clear" w:color="auto" w:fill="F3F4F6" />
    <w:ind w:firstLine="0" w:firstLineChars="0" w:left="180" w:right="180" />
  </w:pPr>
  <w:rPr>
    <w:rFonts w:ascii="Menlo" w:eastAsia="微软雅黑" w:hAnsi="Menlo" w:cs="Consolas" />
    <w:color w:val="000000" />
    <w:sz w:val="21" />
    <w:szCs w:val="21" />
  </w:rPr>
</w:style>""",
        f"""<w:style xmlns:w="{W_NS}" w:type="paragraph" w:customStyle="1" w:styleId="Meta">
  <w:name w:val="Meta" />
  <w:basedOn w:val="Normal" />
  <w:pPr>
    <w:spacing w:before="40" w:after="180" w:line="300" w:lineRule="auto" />
    <w:ind w:firstLine="0" w:firstLineChars="0" />
  </w:pPr>
  <w:rPr>
    <w:color w:val="000000" />
    <w:sz w:val="21" />
    <w:szCs w:val="21" />
  </w:rPr>
</w:style>""",
        f"""<w:style xmlns:w="{W_NS}" w:type="paragraph" w:customStyle="1" w:styleId="ImageParagraph">
  <w:name w:val="Image Paragraph" />
  <w:basedOn w:val="Normal" />
  <w:pPr>
    <w:spacing w:before="120" w:after="120" />
    <w:ind w:firstLine="0" w:firstLineChars="0" />
    <w:jc w:val="center" />
  </w:pPr>
</w:style>""",
        f"""<w:style xmlns:w="{W_NS}" w:type="paragraph" w:customStyle="1" w:styleId="SourceNote">
  <w:name w:val="Source Note" />
  <w:basedOn w:val="Normal" />
  <w:pPr>
    <w:spacing w:before="240" w:after="80" w:line="300" w:lineRule="auto" />
    <w:ind w:firstLine="0" w:firstLineChars="0" />
  </w:pPr>
  <w:rPr>
    <w:color w:val="000000" />
    <w:sz w:val="21" />
    <w:szCs w:val="21" />
  </w:rPr>
</w:style>""",
    ]
    for s_xml in custom_styles:
        _upsert_style(root, s_xml)

    # Sweep ALL <w:rPr>/<w:color> across styles.xml to guarantee every text color is pure black (#000000)
    for rpr_el in root.iter(_w("rPr")):
        for col_el in list(rpr_el.findall(_w("color"))):
            for attr_name in (_w("themeColor"), _w("themeTint"), _w("themeShade")):
                col_el.attrib.pop(attr_name, None)
            col_el.set(_w("val"), "000000")

    out_bytes = ET.tostring(root, encoding="utf-8", xml_declaration=True)
    ET.fromstring(out_bytes)
    return out_bytes.decode("utf-8")


def build_reference_docx(output_path: Path = DEFAULT_OUTPUT, indent_mode: str = "none") -> Path:
    """Create reference.docx (indent_mode='none' or 'first-line') with polished styles."""
    proc = subprocess.run(
        ["pandoc", "--print-default-data-file", "reference.docx"],
        capture_output=True,
        check=True,
    )
    default_bytes = proc.stdout

    output_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_in = output_path.with_suffix(".default.tmp.docx")
    tmp_in.write_bytes(default_bytes)
    try:
        with zipfile.ZipFile(tmp_in, "r") as zin, zipfile.ZipFile(
            output_path, "w", compression=zipfile.ZIP_DEFLATED
        ) as zout:
            for item in zin.infolist():
                data = zin.read(item.filename)
                if item.filename == "word/styles.xml":
                    xml_text = _patch_styles_xml(data.decode("utf-8"), indent_mode)
                    data = xml_text.encode("utf-8")
                zout.writestr(item, data)
    finally:
        tmp_in.unlink(missing_ok=True)
    return output_path


def build_all() -> tuple[Path, Path]:
    p_none = build_reference_docx(DEFAULT_OUTPUT, indent_mode="none")
    p_indent = build_reference_docx(INDENT_OUTPUT, indent_mode="first-line")
    return (p_none, p_indent)


if __name__ == "__main__":
    p1, p2 = build_all()
    print(f"Generated: {p1}")
    print(f"Generated: {p2}")
