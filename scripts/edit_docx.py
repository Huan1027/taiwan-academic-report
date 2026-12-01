"""Create a DOCX draft or edit a guarded copy of an existing DOCX."""
from pathlib import Path

from common import cli, load, save
from records import escape
from word_edit import edit


def execute(args):
    if args.out.suffix.lower() != ".docx":
        raise ValueError("輸出須為 .docx")
    draft = load(args.draft) if args.draft else None
    if args.markdown and draft is None:
        raise ValueError("Markdown 輸出需要同一份結構化新稿")
    payload, results = edit(args.input, args.mode, load(args.profile) if args.profile else None,
                            load(args.plan) if args.plan else None, draft)
    markdown = draft_markdown(draft) if args.markdown else None
    changes = change_log(results) if args.change_log else None
    results["output"] = save(args.out, payload, args.workspace)
    if markdown is not None:
        results["markdown"] = save(args.markdown, markdown.encode(), args.workspace)
    if changes is not None:
        results["change_log"] = save(args.change_log, changes.encode(), args.workspace)
    return results


def draft_markdown(draft):
    lines = ["# " + escape(draft["title"]), ""]
    for block in draft["blocks"]:
        if block["type"] == "heading":
            lines.extend(["#" * min(6, block.get("level", 1) + 1) + " " + escape(block["text"]), ""])
        elif block["type"] in ("paragraph", "caption"):
            lines.extend([escape(block["text"]), ""])
        elif block["type"] == "table":
            rows = ["| " + " | ".join(escape(item) for item in row) + " |" for row in block["rows"]]
            rule = "| " + " | ".join("---" for _ in block["rows"][0]) + " |"
            lines.extend([rows[0], rule, *rows[1:], ""])
        else:
            # The report identifies the exact source; Word embeds the copy.
            lines.extend(["圖片來源　" + escape(block["path"]), ""])
    return "\n".join(lines)


def change_log(results):
    lines = ["# 文件修改紀錄", "", f"- 原件 SHA-256　{results['original_sha256'] or '新稿'}",
             f"- 輸出 SHA-256　{results['sha256']}"]
    for operation in results["text_changes"]:
        lines.extend(["", "## " + escape(operation["paragraph"]),
                      "", "- 原文　" + escape(operation["before"]), "- 改為　" + escape(operation["after"])])
        if operation["advisor_id"]:
            lines.append("- 教師意見　" + escape(operation["advisor_id"]))
    if results["formatting"]:
        lines.extend(["", "## 格式欄位", "",
                      *["- " + escape(item) for item in results["formatting"]["applied"]]])
    return "\n".join(lines) + "\n"


def setup(parser):
    parser.add_argument("--mode", choices=("write", "revise", "format", "full"), required=True)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--input", type=Path)
    source.add_argument("--draft", type=Path)
    parser.add_argument("--profile", type=Path)
    parser.add_argument("--plan", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--markdown", type=Path, help="由相同新稿另存可編輯 Markdown")
    parser.add_argument("--change-log", type=Path, help="輸出 Markdown 修改紀錄")


if __name__ == "__main__":
    raise SystemExit(cli(__doc__, execute, setup))
