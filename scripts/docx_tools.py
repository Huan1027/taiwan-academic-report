"""Inspect Word formatting and edit selected OOXML nodes."""
import io
import re

from docx import Document
from lxml import etree

from common import sha
from ooxml import W, all_relationships, attributes, describe, docx_package, field_codes, q, val, xml, xpath


def props(node, name):
    section = node.find(q(name)) if node is not None else None
    return {info["name"]: info for item in section if isinstance(item.tag, str)
            for info in [describe(item)]} if section is not None else {}


def merge_props(*sources):
    result = {}
    for source in sources:
        for name, item in source.items():
            previous = result.get(name, {"attributes": {}, "children": []})
            attrs = {**previous["attributes"], **item["attributes"]}
            if name == "rFonts":
                for explicit, theme in (("ascii", "asciiTheme"), ("hAnsi", "hAnsiTheme"),
                                        ("eastAsia", "eastAsiaTheme"), ("cs", "cstheme")):
                    if explicit in item["attributes"] and theme not in item["attributes"]:
                        attrs.pop(theme, None)
                    if theme in item["attributes"]:
                        attrs.pop(explicit, None)
            elif name == "spacing":
                for concrete, automatic in (("before", "beforeAutospacing"), ("after", "afterAutospacing")):
                    if concrete in item["attributes"] and automatic not in item["attributes"]:
                        attrs.pop(automatic, None)
            result[name] = {"name": name, "attributes": attrs,
                            "children": item["children"] or previous["children"]}
    return result


def style_state(parts):
    styles = xml(parts["word/styles.xml"]) if "word/styles.xml" in parts else etree.Element(q("styles"))
    defaults = {}
    default_ids = {}
    definitions = {}
    for field in ("pPr", "rPr"):
        found = xpath(styles, f"./w:docDefaults/w:{field}Default")
        defaults[field] = props(found[0], field) if found else {}
    for style in styles.findall(q("style")):
        key = style.get(q("styleId"))
        definitions[key] = {"name": val(style, "name"), "type": style.get(q("type")),
                            "based_on": val(style, "basedOn"), "link": val(style, "link"),
                            **{tag: props(style, tag) for tag in ("pPr", "rPr", "tblPr", "trPr", "tcPr")},
                            "conditional": [describe(item) for item in style.findall(q("tblStylePr"))]}
        if style.get(q("default")) in ("1", "on", "true"):
            default_ids[style.get(q("type"))] = key

    def chain(key):
        found = []
        while key in definitions:
            if key in found:
                raise ValueError(f"Word 樣式繼承循環 {key}")
            found.append(key)
            key = definitions[key]["based_on"]
        return found[::-1]

    def effective(field, *keys, include_defaults=True):
        layers = [defaults.get(field, {})] if include_defaults else []
        seen = set()
        for key in keys:
            for style in chain(key):
                if style in seen:
                    continue
                seen.add(style)
                updates = definitions[style][field].copy()
                if field == "rPr":
                    # ISO style-level toggle semantics differ from direct run overrides.
                    for name in ("b", "bCs", "i", "iCs", "caps", "smallCaps", "strike", "outline",
                                 "shadow", "emboss", "imprint", "vanish"):
                        if name not in updates:
                            continue
                        enabled = updates[name]["attributes"].get("val", "1") not in ("0", "false", "off")
                        previous = merge_props(*layers).get(name, {}).get("attributes", {}).get("val", "0")
                        if enabled:
                            updates[name] = {**updates[name], "attributes":
                                             {"val": "1" if previous in ("0", "false", "off") else "0"}}
                        else:
                            updates.pop(name)
                layers.append(updates)
        return merge_props(*layers)

    for key, data in definitions.items():
        data["chain"] = chain(key)
        data["effective"] = {field: effective(field, key) for field in ("pPr", "rPr", "tblPr", "trPr", "tcPr")}
    return defaults, default_ids, definitions, effective


def section_summary(node):
    size = attributes(node.find(q("pgSz")))
    margins = attributes(node.find(q("pgMar")))
    columns = node.find(q("cols"))
    def cm(value):
        return round(int(value) * 2.54 / 1440, 5) if value is not None else None
    return {"width_cm": cm(size.get("w")), "height_cm": cm(size.get("h")),
            "orientation": size.get("orient", "portrait") if size else None,
            "margins_cm": {name: cm(margins.get(name)) for name in ("top", "right", "bottom", "left",
                                                                     "gutter", "header", "footer")},
            "columns": int(columns.get(q("num"), "1")) if columns is not None else 1,
            "column_properties": describe(columns) if columns is not None else None,
            "page_number": attributes(node.find(q("pgNumType"))),
            "headers_footers": [describe(child) for child in xpath(node, "./w:headerReference | ./w:footerReference")],
            "break_type": val(node, "type", "nextPage"), "properties": describe(node)}


def paragraph_nodes(root):
    return xpath(root, "./w:body//w:p[not(ancestor::w:p)]")


def text(node):
    return "".join(item.text or "" for item in xpath(node, ".//w:t | .//m:t"))


def inspect(path):
    payload, parts = docx_package(path)
    return inspect_parts(payload, parts)


def inspect_parts(payload, parts):
    root = xml(parts["word/document.xml"])
    if root.tag != q("document"):
        raise ValueError("目前支援 Transitional WordprocessingML")
    defaults, default_ids, defs, effective = style_state(parts)
    paras = []
    for index, node in enumerate(paragraph_nodes(root), 1):
        pp = node.find(q("pPr"))
        style = val(pp, "pStyle", default_ids.get("paragraph"))
        table = next(node.iterancestors(q("tbl")), None)
        table_style = val(table.find(q("tblPr")), "tblStyle", default_ids.get("table")) if table is not None else None
        direct = props(node, "pPr")
        runs = []
        for run in xpath(node, ".//w:r[not(ancestor::w:p[2])]"):
            cs = val(run.find(q("rPr")), "rStyle", default_ids.get("character"))
            rd = props(run, "rPr")
            runs.append({"text": text(run), "character_style": cs, "direct": rd,
                         "effective": merge_props(effective("rPr", table_style, style, cs), rd)})
        paras.append({"id": f"p{index}", "path": root.getroottree().getpath(node), "text": text(node),
                      "style": style, "direct": direct,
                      "effective": merge_props(effective("pPr", table_style, style), direct),
                      "in_table": table is not None, "runs": runs})
    objects = {}
    for name, payload_part in parts.items():
        if not name.startswith("word/") or not name.endswith((".xml", ".vml")):
            continue
        part = xml(payload_part)
        fields = field_codes(part)
        collected = {}
        for key, expr in {
            "tables": ".//w:tbl", "inline": ".//wp:inline", "floating": ".//wp:anchor",
            "legacy_images": ".//w:pict", "equations": ".//m:oMath[not(ancestor::m:oMath)]",
            "footnotes": ".//w:footnote | .//w:footnoteReference",
            "endnotes": ".//w:endnote | .//w:endnoteReference",
            "bookmarks": ".//w:bookmarkStart | .//w:bookmarkEnd", "hyperlinks": ".//w:hyperlink",
            "comments": ".//w:comment | .//w:commentRangeStart | .//w:commentRangeEnd | .//w:commentReference",
            "revisions": ".//w:ins | .//w:del | .//w:moveFrom | .//w:moveTo | .//w:pPrChange | .//w:rPrChange",
        }.items():
            matches = xpath(part, expr)
            if matches:
                collected[key] = [{"path": part.getroottree().getpath(item), "attrs": attributes(item),
                                   **({"text": text(item)} if key not in ("tables", "inline", "floating") else {}),
                                   **({"structure": describe(item)} if key in ("inline", "floating") else {})}
                                  for item in matches]
        if fields or collected or re.match(r"word/(header|footer|footnotes|endnotes)", name):
            objects[name] = {"fields": fields, **collected,
                             **({"text": text(part)} if re.match(r"word/(header|footer)", name) else {})}
    tables = []
    for table in xpath(root, ".//w:tbl"):
        tables.append({"properties": props(table, "tblPr"),
                       "grid": [attributes(child) for child in xpath(table, "./w:tblGrid/w:gridCol")],
                       "rows": [{"properties": props(row, "trPr"), "cells": [props(cell, "tcPr")
                                 for cell in row.findall(q("tc"))]} for row in table.findall(q("tr"))]})
    counts = {}
    for part in objects.values():
        for key, values in part.items():
            if isinstance(values, list):
                counts[key] = counts.get(key, 0) + len(values)
    api = {}
    try:
        document = Document(io.BytesIO(payload))
        api = {"section_count": len(document.sections), "top_level_paragraph_count": len(document.paragraphs),
               "top_level_table_count": len(document.tables)}
    except (ValueError, KeyError) as error:
        api = {"status": "UNVERIFIED", "reason": str(error)}
    theme = {}
    if "word/theme/theme1.xml" in parts:
        theme_root = xml(parts["word/theme/theme1.xml"])
        theme = {local_name: [describe(node) for node in xpath(theme_root, f".//a:{local_name}")]
                 for local_name in ("majorFont", "minorFont")}
    return {"status": "PASS", "sha256": sha(payload), "python_docx": api,
            "sections": [section_summary(node) for node in xpath(root, "./w:body/w:p/w:pPr/w:sectPr | ./w:body/w:sectPr")],
            "defaults": defaults, "default_styles": default_ids, "styles": defs, "theme": theme,
            "paragraphs": paras, "tables": tables, "objects": objects, "object_counts": counts,
            "captions": [p["id"] for p in paras if (defs.get(p["style"], {}).get("name") or "").casefold()
                         in ("caption", "圖說", "表說") or re.match(r"^\s*[圖表]\s*[\d一二三四五六七八九十]", p["text"])],
            "numbering": [describe(node) for node in xml(parts["word/numbering.xml"]) if isinstance(node.tag, str)]
            if "word/numbering.xml" in parts else [],
            "relationships": all_relationships(parts),
            "unresolved": ["字型替代與物理頁碼", "表格條件式樣式與編號覆蓋的最終樣貌",
                           "主題/語系字型的最終渲染", "修訂顯示狀態與欄位重新計算"]}


def uniform(section_values):
    return section_values[0] if section_values and all(value == section_values[0] for value in section_values) else None


def format_source(path, kind):
    report = inspect(path)
    sections = report["sections"]
    fields = {}
    provenance = {}

    def add(group, name, value, location):
        if value is not None:
            fields.setdefault(group, {})[name] = value
            provenance[f"{group}.{name}"] = {"location": location, "method": "OOXML 擷取", "status": "observed"}

    simple = ("width_cm", "height_cm", "orientation")
    for key in simple:
        add("page", key, uniform([section[key] for section in sections]), "word/document.xml w:sectPr/w:pgSz")
    dims = (fields.get("page", {}).get("width_cm"), fields.get("page", {}).get("height_cm"))
    if None not in dims and all(abs(a - b) < .03 for a, b in zip(sorted(dims), (21, 29.7))):
        add("page", "paper", "A4", "word/document.xml w:sectPr/w:pgSz")
    elif all(dims):
        add("page", "paper", "custom", "word/document.xml w:sectPr/w:pgSz")
    margins = {}
    for edge in ("top", "bottom", "left", "right"):
        value = uniform([section["margins_cm"][edge] for section in sections])
        if value is not None:
            margins[edge] = value
            provenance[f"page.margins_cm.{edge}"] = {
                "location": f"word/document.xml w:sectPr/w:pgMar/@w:{edge}", "method": "OOXML 擷取", "status": "observed"}
    if margins:
        fields.setdefault("page", {})["margins_cm"] = margins
    shared_columns = uniform([section["columns"] for section in sections])
    add("sections", "columns", shared_columns, "word/document.xml w:sectPr/w:cols")
    if len(sections) > 1:
        add("sections", "items", sections, "word/document.xml w:sectPr 依文件順序")
        if shared_columns is None:
            fields["sections"]["columns"] = None
            provenance["sections.columns"] = {"location": "word/document.xml w:sectPr/w:cols",
                                               "method": "分節欄數不同，見 sections.items",
                                               "status": "unresolved"}
    style_id = report["default_styles"].get("paragraph")
    style = report["styles"].get(style_id, {}).get("effective", report["defaults"])
    run = style["rPr"]
    paragraph = style["pPr"]
    fonts = run.get("rFonts", {}).get("attributes", {})
    for name, attr in (("east_asia", "eastAsia"), ("latin", "ascii")):
        key = f"typography.{name}"
        if fonts.get(attr):
            add("typography", name, fonts[attr], f"word/styles.xml {style_id}/w:rPr/w:rFonts/@w:{attr}")
        else:
            fields.setdefault("typography", {})[name] = None
            provenance[key] = {"location": f"word/styles.xml {style_id}/w:rPr/w:rFonts",
                               "method": "使用主題字型或未指定", "status": "unresolved"}
    size = run.get("sz", {}).get("attributes", {}).get("val")
    if size:
        add("typography", "body_pt", int(size) / 2, f"word/styles.xml {style_id}/w:rPr/w:sz")
    spacing = paragraph.get("spacing", {}).get("attributes", {})
    if "line" in spacing and spacing.get("lineRule", "auto") == "auto":
        add("paragraphs", "line_multiple", int(spacing["line"]) / 240, f"word/styles.xml {style_id}/w:pPr/w:spacing")
    elif "line" in spacing:
        fields.setdefault("paragraphs", {})["line_multiple"] = None
        provenance["paragraphs.line_multiple"] = {"location": f"word/styles.xml {style_id}/w:pPr/w:spacing",
                                                   "method": "使用固定或最小行高", "status": "unresolved"}
    for name, attr in (("before_pt", "before"), ("after_pt", "after")):
        if attr in spacing and spacing.get(attr + "Autospacing") not in ("1", "true", "on"):
            add("paragraphs", name, int(spacing[attr]) / 20, f"word/styles.xml {style_id}/w:pPr/w:spacing")
    align = paragraph.get("jc", {}).get("attributes", {}).get("val")
    if align in ("left", "center", "right", "both", "distribute"):
        add("paragraphs", "alignment", align, f"word/styles.xml {style_id}/w:pPr/w:jc")
    indent = paragraph.get("ind", {}).get("attributes", {})
    value = indent.get("firstLine")
    if value is not None and not {"firstLineChars", "hanging", "hangingChars"}.intersection(indent):
        add("paragraphs", "first_line_cm", round(int(value) * 2.54 / 1440, 5),
            f"word/styles.xml {style_id}/w:pPr/w:ind")
    return {"kind": kind, "id": f"{kind}-docx", "source": str(path), "sha256": report["sha256"],
            "fields": fields, "provenance": provenance, "inspection_unresolved": report["unresolved"]}


def serialize(node):
    return etree.tostring(node, xml_declaration=True, encoding="UTF-8", standalone=True)
