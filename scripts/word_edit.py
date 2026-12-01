"""Apply narrowly scoped formatting or exact text replacements."""
import io
import re
from copy import deepcopy

from docx import Document
from lxml import etree

from common import load, read, sha
from docx_tools import paragraph_nodes, serialize, text
from ooxml import archive_bytes, docx_package, package, risk_items, xml, xpath, q
from profiles import section_value, validate_profile

DOC = "word/document.xml"
STYLES = "word/styles.xml"
SPACE = "{http://www.w3.org/XML/1998/namespace}space"
SUPPORTED = {"page.paper", "page.orientation", "page.width_cm", "page.height_cm",
             "sections.columns", "sections.items", "typography.east_asia", "typography.latin",
             "typography.body_pt", "paragraphs.line_multiple", "paragraphs.alignment",
             "paragraphs.before_pt", "paragraphs.after_pt", "paragraphs.first_line_cm",
             *(f"page.margins_cm.{edge}" for edge in ("top", "right", "bottom", "left"))}
ORDER = {
    "sectPr": "headerReference footerReference footnotePr endnotePr type pgSz pgMar paperSrc pgBorders lnNumType pgNumType cols formProt vAlign noEndnote titlePg textDirection bidi rtlGutter docGrid printerSettings sectPrChange",
    "style": "name aliases basedOn next link autoRedefine hidden uiPriority semiHidden unhideWhenUsed qFormat locked personal personalCompose personalReply rsid pPr rPr tblPr trPr tcPr tblStylePr",
    "pPr": "pStyle keepNext keepLines pageBreakBefore framePr widowControl numPr suppressLineNumbers pBdr shd tabs suppressAutoHyphens kinsoku wordWrap overflowPunct topLinePunct autoSpaceDE autoSpaceDN bidi adjustRightInd snapToGrid spacing ind contextualSpacing mirrorIndents suppressOverlap jc textDirection textAlignment textboxTightWrap outlineLvl divId cnfStyle rPr sectPr pPrChange",
    "rPr": "rStyle rFonts b bCs i iCs caps smallCaps strike dstrike outline shadow emboss imprint noProof snapToGrid vanish webHidden color spacing w kern position sz szCs highlight u effect bdr shd fitText vertAlign rtl cs em lang eastAsianLayout specVanish oMath rPrChange",
}


def child(parent, tag):
    node = parent.find(q(tag))
    if node is not None:
        return node
    order = ORDER[etree.QName(parent).localname].split()
    after = set(q(name) for name in order[order.index(tag) + 1:])
    node = etree.Element(q(tag))
    for index, existing in enumerate(parent):
        if existing.tag in after:
            parent.insert(index, node)
            return node
    parent.append(node)
    return node


def assign(parent, tag, attributes):
    node = child(parent, tag)
    for key, value in attributes.items():
        if value is None:
            node.attrib.pop(q(key), None)
        else:
            node.set(q(key), str(value))
    return node


def twips(cm):
    return round(cm * 1440 / 2.54)


def edit_format(parts, profile, fresh=False):
    validate_profile(profile)
    chosen = {key: value["value"] for key, value in profile["provenance"].items()
              if value["status"] in ({"confirmed", "observed", "default"} if fresh else {"confirmed", "observed"})
              and key != "preservation.original" and (fresh or value["kind"] != "existing")}
    if not chosen:
        raise ValueError("沒有可直接套用的已確認格式")
    ignored = sorted(set(chosen) - SUPPORTED)
    page_layout = {key: value for key, value in chosen.items() if key.startswith(("page.", "sections."))
                   and key in SUPPORTED}
    body_format = {key: value for key, value in chosen.items() if key.startswith(("typography.", "paragraphs."))
                   and key in SUPPORTED}
    if not page_layout and not body_format:
        raise ValueError("提供的欄位須以人工或 Word 原生方式套用")
    root = xml(parts[DOC])
    before = deepcopy(root)
    if page_layout:
        sections = xpath(root, "./w:body/w:p/w:pPr/w:sectPr | ./w:body/w:sectPr")
        items = chosen.get("sections.items")
        if not sections or (items is not None and len(items) != len(sections)):
            raise ValueError("文件分節數與所選格式不相容")
        for index, section in enumerate(sections):
            descriptor = items[index] if items is not None else {}
            size = {}
            dimensions = {"width_cm": "w", "height_cm": "h"}
            # Uniform confirmed fields override an individual template section when higher priority.
            def select(key, actual=None):
                return section_value(profile, key, page_layout.get(key), actual)

            orientation = select("page.orientation", descriptor.get("orientation"))
            requested_paper = chosen.get("page.paper")
            if requested_paper not in (None, "A4", "custom") and (
                "page.width_cm" not in page_layout or "page.height_cm" not in page_layout
            ):
                raise ValueError("自訂紙張必須提供實際寬高")
            if requested_paper == "A4":
                size.update(w=twips(21), h=twips(29.7))
                direction = orientation or section_summary_orientation(section)
                if direction == "landscape":
                    size.update(w=size["h"], h=size["w"])
            for field, tag in dimensions.items():
                value = select(f"page.{field}", descriptor.get(field))
                if value is not None:
                    size[tag] = twips(value)
            if orientation is not None:
                original = section.find(q("pgSz"))
                for tag in ("w", "h"):
                    if tag not in size and original is not None and original.get(q(tag)):
                        size[tag] = int(original.get(q(tag)))
                if {"w", "h"} <= size.keys():
                    if (size["w"] > size["h"]) != (orientation == "landscape"):
                        size["w"], size["h"] = size["h"], size["w"]
                size["orient"] = orientation
            if size:
                assign(section, "pgSz", size)
            margins = {}
            for edge in ("top", "right", "bottom", "left"):
                value = select("page.margins_cm." + edge, descriptor.get("margins_cm", {}).get(edge))
                if value is not None:
                    margins[edge] = twips(value)
            if margins:
                assign(section, "pgMar", margins)
            columns = select("sections.columns", descriptor.get("columns"))
            if columns is not None:
                if not isinstance(columns, int) or isinstance(columns, bool) or not (1 <= columns <= 45):
                    raise ValueError("欄數須介於 1 和 45")
                previous = section.find(q("cols"))
                if previous is not None and len(previous) and previous.get(q("num"), "1") != str(columns):
                    raise ValueError("變更非等欄配置前須以 Word 原生方式處理")
                assign(section, "cols", {"num": columns})
                if descriptor.get("column_properties") and descriptor["column_properties"]["children"]:
                    ignored.append(f"sections.items[{index}].column_properties")
        parts[DOC] = serialize(root)
        # Full canonical comparison with only the permitted property nodes removed.
        def digest(node):
            for item in xpath(node, "./w:body/w:p/w:pPr/w:sectPr/* | ./w:body/w:sectPr/*"):
                if item.tag in (q("pgSz"), q("pgMar"), q("cols")):
                    item.getparent().remove(item)
            return etree.tostring(node, method="c14n")
        if digest(before) != digest(deepcopy(root)):
            raise ValueError("格式修改變更了允許範圍以外的內容")
    if body_format:
        styles = xml(parts[STYLES])
        normal = xpath(styles, "./w:style[@w:type='paragraph' and (@w:default='1' or @w:default='true' or @w:default='on')]")
        if len(normal) != 1:
            raise ValueError("無法識別唯一預設正文樣式")
        normal = normal[0]
        font_attrs = {}
        if "typography.east_asia" in body_format:
            font_attrs.update(eastAsia=body_format["typography.east_asia"], eastAsiaTheme=None)
        if "typography.latin" in body_format:
            font_attrs.update(ascii=body_format["typography.latin"], hAnsi=body_format["typography.latin"],
                              asciiTheme=None, hAnsiTheme=None)
        if font_attrs:
            assign(child(normal, "rPr"), "rFonts", font_attrs)
        if "typography.body_pt" in body_format:
            assign(child(normal, "rPr"), "sz", {"val": round(body_format["typography.body_pt"] * 2)})
        spacing = {}
        for field, tag in (("before_pt", "before"), ("after_pt", "after")):
            key = f"paragraphs.{field}"
            if key in body_format:
                spacing[tag] = round(body_format[key] * 20)
                spacing[tag + "Autospacing"] = None
                spacing[tag + "Lines"] = None
        if "paragraphs.line_multiple" in body_format:
            spacing.update(line=round(body_format["paragraphs.line_multiple"] * 240), lineRule="auto")
        if spacing:
            assign(child(normal, "pPr"), "spacing", spacing)
        if "paragraphs.first_line_cm" in body_format:
            assign(child(normal, "pPr"), "ind", {"firstLine": twips(body_format["paragraphs.first_line_cm"]),
                                                 "hanging": None, "firstLineChars": None, "hangingChars": None})
        if "paragraphs.alignment" in body_format:
            assign(child(normal, "pPr"), "jc", {"val": body_format["paragraphs.alignment"]})
        parts[STYLES] = serialize(styles)
    return {"applied": sorted(set(chosen) & SUPPORTED), "manual_verification": sorted(set(ignored + (
            ["sections.items 的分節方式、頁首頁尾、特殊欄寬與頁碼"] if "sections.items" in chosen else []) +
            (["正文直接格式與繼承樣式可能覆蓋預設樣式"] if body_format and not fresh else []))),
            "unresolved": profile["unresolved"]}


def section_summary_orientation(section):
    size = section.find(q("pgSz"))
    return size.get(q("orient"), "portrait") if size is not None else "portrait"


def revise(parts, plan):
    allowed = plan.get("allowed_paragraphs")
    operations = plan.get("operations")
    if plan.get("approved") is not True or not isinstance(allowed, list) or not isinstance(operations, list) or not operations:
        raise ValueError("修改需有已確認段落範圍及明確替換計畫")
    root = xml(parts[DOC])
    nodes = {f"p{index}": node for index, node in enumerate(paragraph_nodes(root), 1)}
    used = set()
    records = []
    for operation in operations:
        paragraph, old, new = (operation[field] for field in ("paragraph", "before", "after"))
        if paragraph not in allowed or paragraph not in nodes or paragraph in used:
            raise ValueError("段落超出授權範圍或重複指定")
        if not isinstance(old, str) or not isinstance(new, str) or not old or old == new or re.search(r"[\x00-\x1f]", new):
            raise ValueError("替換需要不同的單行、合法 XML 文字")
        node = nodes[paragraph]
        if xpath(node, ".//w:fldChar | .//w:fldSimple | .//w:ins | .//w:del | .//w:moveFrom | .//w:moveTo"):
            raise ValueError(f"含欄位或修訂的段落須以 Word 原生方式處理 {paragraph}")
        eligible = xpath(node, "./w:r[w:t and not(*[not(self::w:rPr or self::w:t)])]/w:t")
        candidates = [item for item in eligible if old in (item.text or "")]
        if len(candidates) != 1 or text(node).count(old) != 1 or candidates[0].text.count(old) != 1:
            raise ValueError(f"找不到唯一且完整位於單一純文字 run 的原文 {paragraph}")
        item = candidates[0]
        item.text = item.text.replace(old, new, 1)
        if item.text != item.text.strip():
            item.set(SPACE, "preserve")
        used.add(paragraph)
        records.append({"paragraph": paragraph, "before": old, "after": new,
                        "advisor_id": operation.get("advisor_id")})
    parts[DOC] = serialize(root)
    return records


def create_draft(draft):
    document = Document()
    if not isinstance(draft["blocks"], list) or not draft["blocks"]:
        raise ValueError("草稿需包含章節或內容")
    if not isinstance(draft["title"], str) or not draft["title"].strip():
        raise ValueError("草稿需有標題")
    document.add_paragraph(draft["title"], style="Title")
    for block in draft["blocks"]:
        kind = block["type"]
        if kind == "heading":
            level = block.get("level", 1)
            if type(level) is not int or not 1 <= level <= 9:
                raise ValueError("標題層級為 1–9")
            document.add_heading(block["text"], level)
        elif kind in ("paragraph", "caption"):
            document.add_paragraph(block["text"], style="Caption" if kind == "caption" else None)
        elif kind == "table":
            rows = block["rows"]
            if not rows or not rows[0] or any(len(row) != len(rows[0]) for row in rows):
                raise ValueError("表格需為矩形且包含資料")
            table = document.add_table(rows=len(rows), cols=len(rows[0]), style="Table Grid")
            for index, row in enumerate(rows):
                for column, value in enumerate(row):
                    table.cell(index, column).text = str(value)
        elif kind == "image":
            image = read(block["path"])
            if not image.startswith((b"\x89PNG\r\n\x1a\n", b"\xff\xd8\xff")):
                raise ValueError("草稿圖片只接受 PNG 或 JPEG")
            from docx.shared import Cm
            width = float(block["width_cm"])
            if not 0 < width <= 50:
                raise ValueError("圖片寬度超出支援範圍")
            document.add_picture(io.BytesIO(image), width=Cm(width))
        else:
            raise ValueError(f"草稿含不支援的內容物件 {kind}")
    buffer = io.BytesIO()
    document.save(buffer)
    return package(buffer.getvalue())


def edit(original, mode, profile=None, plan=None, draft=None):
    if draft is not None:
        if original or mode not in ("write", "full") or profile is None:
            raise ValueError("新稿需要 Write/Full 模式、草稿及 Profile")
        parts = create_draft(draft)
        original_sha = None
    else:
        payload, parts = docx_package(original)
        original_sha = sha(payload)
        if any(name.startswith("_xmlsignatures/") for name in parts):
            raise ValueError("已簽署文件須使用原生簽章處理流程")
    prior = parts.copy()
    changes = revise(parts, plan) if mode in ("revise", "full") and plan else []
    profile = validate_profile(profile) if profile else None
    if mode == "full" and draft is None and profile is not None and not any(
        origin["kind"] not in ("existing", "default") and origin["status"] in ("confirmed", "observed")
        for field, origin in profile["provenance"].items() if field != "preservation.original"
    ):
        formatting = {"applied": [], "manual_verification": [], "unresolved": profile["unresolved"]}
    else:
        formatting = edit_format(parts, profile, fresh=draft is not None) if profile else None
    if mode == "format" and (not profile or plan or draft):
        raise ValueError("Format 只接受來源 DOCX 與 Profile")
    if mode == "revise" and (profile or draft or not changes):
        raise ValueError("Revise 只接受已確認的文字修改計畫")
    if mode == "write" and draft is None:
        raise ValueError("Write 需由草稿建立新文件")
    if not changes and not formatting:
        raise ValueError("沒有授權的修改項目")
    payload = archive_bytes(parts) if original is None or parts != prior else payload
    reparsed = package(payload, (DOC,))
    if reparsed != parts or prior.keys() != parts.keys():
        raise ValueError("輸出套件部件完整性驗證失敗")
    allowed = {DOC, STYLES} if formatting else {DOC}
    changed = [name for name in parts if parts[name] != prior[name]]
    if set(changed) - allowed:
        raise ValueError("非授權的套件部件變動")
    if original and sha(read(original)) != original_sha:
        raise ValueError("原始檔在處理期間變更")
    return payload, {"status": "PASS", "original_sha256": original_sha, "sha256": sha(payload),
                     "changed_parts": changed, "text_changes": changes, "formatting": formatting,
                     "render_safety_items": risk_items(parts)}
