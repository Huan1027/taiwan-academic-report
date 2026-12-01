"""Validate and publish academic review, evidence and advisor tracking records."""
import re
from pathlib import Path

from common import cli, json_bytes, load, read, save, schema, target
from docx_tools import paragraph_nodes, text
from ooxml import docx_package, q, xml, xpath

FEEDBACK = ("未處理", "已修改", "部分完成", "需確認", "不適用")


def escape(value):
    return re.sub(r"([\\\x60*_{}\[\]<>#+.!|~-])", r"\\\1", str(value)).replace("\n", " ")


def ids(items):
    values = [item["id"] for item in items]
    if len(values) != len(set(values)):
        raise ValueError("識別碼重複")


def review_md(document):
    items = document["items"]
    lines = ["# 學術審查", ""]
    if document.get("coverage"):
        lines.extend(["## 審查範圍", "", f"- 已檢查　{escape(document['coverage']['reviewed'])}",
                      f"- 未能檢查　{escape(document['coverage']['limitations'] or '無列出限制')}", ""])
    if not items:
        lines.append("本次審查紀錄無列出的問題。")
    for item in items:
        location = "／".join(str(value) for value in item["location"].values() if value is not None)
        if not location:
            raise ValueError("審查項目需提供章節、頁碼或段落")
        basis = item["basis"]
        lines.extend([f"## {escape(item['id'])}　{escape(item['severity'])}", "",
                      f"- 位置　{escape(location)}",
                      f"- 原文　{escape(item['original'])}",
                      f"- 問題　{escape(item['issue'])}",
                      f"- 類別　{escape(item['category'])}",
                      f"- 依據　{escape(basis['source'])}／{escape(basis['location'])}"
                      + (f"／{escape(basis['version'])}" if basis["version"] else "")
                      + (f"／{escape(basis['url'])}" if basis["url"] else ""),
                      f"- 證據狀態　{escape(item['confirmation'])}；{escape('、'.join(item['evidence']))}",
                      f"- 建議　{escape(item['suggestion'])}",
                      f"- 需要確認　{'是' if item['needs_confirmation'] else '否'}", ""])
    return "\n".join(lines)


def feedback_text(path):
    def row(value, position):
        return {"id": "", "original": value, "source_location": position, "scope": None,
                "handling": None, "modified_locations": [], "status": "未處理"}

    if Path(path).suffix.lower() == ".docx":
        _, parts = docx_package(path)
        roots = {part: xml(parts[part]) for part in parts if part.startswith("word/") and part.endswith(".xml")}
        anchors = {}
        root = roots["word/document.xml"]
        for index, paragraph in enumerate(paragraph_nodes(root), 1):
            for node in xpath(paragraph, ".//w:commentRangeStart | .//w:commentRangeEnd | .//w:commentReference"):
                anchors.setdefault(node.get(q("id")), set()).add(f"p{index}")
        comments = []
        for part, doc in roots.items():
            if doc.tag == q("comments"):
                for node in xpath(doc, "./w:comment"):
                    if value := "\n".join(text(p) for p in xpath(node, "./w:p")).strip():
                        key = node.get(q("id"))
                        where = f"{part}#comment-{key}"
                        if key in anchors:
                            where += " " + ", ".join(sorted(anchors[key]))
                        comments.append(row(value, where))
        if comments:
            return comments
        return [row(text(p), f"p{index}") for index, p in enumerate(paragraph_nodes(root), 1) if text(p).strip()]
    if Path(path).suffix.lower() == ".pdf":
        from extract_pdf import reader
        return [row(value, f"頁 {index}") for index, page in enumerate(reader(read(path)).pages, 1)
                if (value := page.extract_text().strip())]
    return [row(value, f"第 {index} 行") for index, line in enumerate(read(path).decode("utf-8-sig").splitlines(), 1)
            if (value := line.strip())]


def check_feedback(rows):
    ids(rows)
    for row in rows:
        if row["status"] not in FEEDBACK or not row["original"] or not row["source_location"]:
            raise ValueError("教師意見需有原文、來源與有效狀態")
        if row["status"] in ("已修改", "部分完成") and not all(
            row.get(key) for key in ("scope", "handling", "modified_locations")
        ):
            raise ValueError("已修改意見需記錄範圍、處理方式及修改位置")
        if row["status"] in ("需確認", "不適用") and not row.get("handling"):
            raise ValueError("需記錄待確認或不適用的原因")
    return rows


def changes_feedback(rows, edit_results):
    source_ids = {item["id"] for item in rows}
    implemented = {}
    for change in edit_results["text_changes"]:
        if change.get("advisor_id"):
            if change["advisor_id"] not in source_ids:
                raise ValueError("修改計畫使用未知的教師意見 ID")
            implemented.setdefault(change["advisor_id"], []).append(change["paragraph"])
    for item in rows:
        if item["status"] in ("已修改", "部分完成") and not set(item["modified_locations"]) <= set(
            implemented.get(item["id"], [])
        ):
            raise ValueError(f"教師意見與實際修改位置不符 {item['id']}")


def execute(args):
    document = None
    markup = None
    if args.kind == "advisor-extract":
        rows = feedback_text(args.input)
        if not rows:
            return {"status": "UNVERIFIED", "reason": "未擷取可讀取的教師意見"}
        for index, item in enumerate(rows, 1):
            item["id"] = f"A{index:03d}"
        document = {"schema_version": 1, "items": rows}
    elif args.kind == "advisor":
        document = load(args.input)
        rows = check_feedback(document["items"])
        if args.edit_result:
            changes_feedback(rows, load(args.edit_result))
    else:
        document = schema("review-result" if args.kind == "review" else "evidence", load(args.input))
        ids(document["items"])
    if args.kind == "review":
        markup = review_md(document)
    elif args.kind.startswith("advisor"):
        lines = ["# 教師意見追蹤", ""]
        for item in document["items"]:
            lines.extend([f"## {escape(item['id'])}　{escape(item['status'])}", "",
                          *[f"- {label}　{escape(item.get(name) or '待確認')}" for name, label in (
                              ("original", "原文"), ("source_location", "來源"),
                              ("scope", "範圍"), ("handling", "處理情形"),
                              ("modified_locations", "修改位置"))], ""])
        markup = "\n".join(lines)
    if args.markdown and markup is None:
        raise ValueError("本類型提供 JSON 輸出")
    for name in (args.out, args.markdown):
        if name and target(name, args.workspace).exists():
            raise FileExistsError(name)
    output = save(args.out, json_bytes(document), args.workspace)
    if args.markdown:
        save(args.markdown, (markup + "\n").encode(), args.workspace)
    return {"status": "PASS", "output": output, "item_count": len(document["items"])}


def setup(parser):
    parser.add_argument("kind", choices=("review", "evidence", "advisor", "advisor-extract"))
    parser.add_argument("input", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--markdown", type=Path)
    parser.add_argument("--edit-result", type=Path)


if __name__ == "__main__":
    raise SystemExit(cli(__doc__, execute, setup))
