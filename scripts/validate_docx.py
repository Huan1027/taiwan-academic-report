"""Verify package, compare a format-only copy and record per-page visual review."""
from pathlib import Path

from lxml import etree

from common import cli, load, read, save, sha
from extract_pdf import reader
from ooxml import all_relationships, docx_package, q, risk_items, xml, xpath

VISUAL = ("blank_pages", "text_overflow", "tables", "images", "sections", "captions",
          "headers_footers_fonts", "page_breaks")
STATUSES = {"PASS", "FAIL", "UNVERIFIED", "N/A"}


def canonical_filtered(data, document):
    root = xml(data)
    if document:
        sections = xpath(root, "./w:body/w:p/w:pPr/w:sectPr | ./w:body/w:sectPr")
        for section in sections:
            for name in ("pgSz", "pgMar", "cols"):
                node = section.find(q(name))
                if node is not None:
                    section.remove(node)
    else:
        normals = xpath(root, "./w:style[@w:type='paragraph' and (@w:default='1' or @w:default='true' or @w:default='on')]")
        for style in normals:
            for group, names in {"pPr": ("spacing", "ind", "jc"), "rPr": ("rFonts", "sz")}.items():
                props = style.find(q(group))
                if props is not None:
                    for name in names:
                        node = props.find(q(name))
                        if node is not None:
                            props.remove(node)
                    if not len(props) and not props.attrib:
                        style.remove(props)
    return etree.tostring(root, method="c14n")


def preservation(before, after):
    changed = [key for key in sorted(before.keys() | after.keys()) if before.get(key) != after.get(key)]
    differences = []
    for key in changed:
        if key in ("word/document.xml", "word/styles.xml") and key in before and key in after:
            try:
                if canonical_filtered(before[key], key.endswith("document.xml")) == canonical_filtered(
                    after[key], key.endswith("document.xml")):
                    continue
            except (ValueError, etree.LxmlError):
                pass
        differences.append(key)
    return {"status": "FAIL" if differences else "PASS", "changed_parts": changed,
            "unapproved_changes": differences}


def visual(report_path, checklist_path, input_hash):
    if report_path is None:
        return {"status": "N/A" if checklist_path is None else "FAIL", "reason": "尚無渲染紀錄"}
    report = load(report_path)
    if report.get("status") != "PASS":
        return {"status": "UNVERIFIED", "reason": "渲染工具未產生可檢驗結果"}
    pdf = read(report["rendered_pdf"])
    if report["input_sha256"] != input_hash or sha(pdf) != report["pdf_sha256"]:
        return {"status": "FAIL", "reason": "PDF 或 DOCX 與渲染記錄不符"}
    doc = reader(pdf)
    pages = len(doc.pages)
    if pages < 1 or pages != report["page_count"]:
        return {"status": "FAIL", "reason": "PDF 頁數與渲染記錄不符"}
    result = {"status": "UNVERIFIED", "pages": pages,
              "pages_without_text": [index for index, page in enumerate(doc.pages, 1) if not page.extract_text().strip()]}
    if checklist_path is None:
        return result
    previews = report.get("previews", [])
    marks = load(checklist_path)
    if [item["page"] for item in previews] != list(range(1, pages + 1)) or not marks.get("reviewer"):
        raise ValueError("逐頁複核需要所有渲染圖及檢查者")
    if set(marks["pages"]) != {str(index) for index in range(1, pages + 1)}:
        raise ValueError("逐頁檢查表有缺頁或多頁")
    statuses = []
    for item in previews:
        entry = marks["pages"][str(item["page"])]
        if (sha(read(item["path"])) != item["sha256"] or entry.get("sha256") != item["sha256"]
            or set(entry.get("checks", {})) != set(VISUAL) or not entry.get("notes")):
            raise ValueError("檢查表須附頁面雜湊、所有檢查項目及觀察紀錄")
        statuses.extend(entry["checks"].values())
    if not set(statuses) <= STATUSES or any(
        all(value == "N/A" for value in page["checks"].values()) for page in marks["pages"].values()
    ):
        raise ValueError("逐頁檢查狀態不合法或全為不適用")
    result.update(status="FAIL" if "FAIL" in statuses else "UNVERIFIED" if "UNVERIFIED" in statuses else "PASS",
                  report=marks)
    return result


def execute(args):
    data, parts = docx_package(args.input)
    document = xml(parts["word/document.xml"])
    dangling = [item for item in all_relationships(parts) if item["exists"] is False]
    structure = {"status": "FAIL" if dangling or document.tag != q("document") or
                 document.find(q("body")) is None else "PASS", "missing_relationships": dangling,
                 "render_blockers": risk_items(parts)}
    integrity = preservation(docx_package(args.original)[1], parts) if args.original else {"status": "N/A"}
    vision = visual(args.render_report, args.visual_checklist, sha(data))
    values = {item["status"] for item in (structure, integrity, vision)}
    status = "FAIL" if "FAIL" in values else "UNVERIFIED" if "UNVERIFIED" in values else "PASS"
    result = {"status": status, "sha256": sha(data), "structural": structure, "preservation": integrity,
              "visual": vision}
    if args.markdown:
        lines = ["# 文件驗證", "", f"- 整體 {status}", f"- 套件 {structure['status']}",
                 f"- 格式修改保留檢查 {integrity['status']}", f"- 版面 {vision['status']}",
                 f"- DOCX SHA-256 {result['sha256']}"]
        if vision["status"] == "N/A":
            lines.append("- 本次未提供渲染結果，未完成視覺驗證。")
        if structure["render_blockers"]:
            lines.extend(["", "## 渲染限制", "", *[f"- {item}" for item in structure["render_blockers"]]])
        save(args.markdown, ("\n".join(lines) + "\n").encode(), args.workspace)
    return result


def setup(parser):
    parser.add_argument("input", type=Path)
    parser.add_argument("--original", type=Path, help="Format 原始 DOCX，用於比對非格式的部件與內容")
    parser.add_argument("--render-report", type=Path)
    parser.add_argument("--visual-checklist", type=Path)
    parser.add_argument("--markdown", type=Path)


if __name__ == "__main__":
    raise SystemExit(cli(__doc__, execute, setup))
