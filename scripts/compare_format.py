"""Compare actual DOCX formatting to a validated format profile."""
from pathlib import Path

from common import cli, load, save
from docx_tools import format_source
from profiles import leaves, section_value, validate_profile


def project_sections(sections, profile=None):
    result = []
    for item in sections:
        values = {"page.width_cm": item.get("width_cm"), "page.height_cm": item.get("height_cm"),
                  "page.orientation": item.get("orientation"), "sections.columns": item.get("columns"),
                  **{f"page.margins_cm.{edge}": item.get("margins_cm", {}).get(edge)
                      for edge in ("top", "left", "bottom", "right")}}
        if profile is not None:
            values = {key: section_value(profile, key, origin["value"] if origin.get("status") != "unresolved"
                                         else None, value) if (origin := profile["provenance"].get(key)) else value
                      for key, value in values.items()}
        result.append({key: round(value, 2) if isinstance(value, float) else value
                       for key, value in values.items()})
    return result


def compare(path, profile):
    fields = dict(leaves(format_source(path, "existing")["fields"]))
    rows = []
    for field, origin in profile["provenance"].items():
        if field.startswith("preservation."):
            continue
        intended = origin["value"] if origin["status"] != "unresolved" else None
        actual = fields.get(field)
        if field == "sections.items" and intended and actual:
            intended, actual = project_sections(intended, profile), project_sections(actual)
        if field.startswith("page.") and intended is not None and actual is None and fields.get("sections.items"):
            actual = [item.get(field) for item in project_sections(fields["sections.items"])]
            if isinstance(intended, (int, float)):
                intended = round(intended, 2)
            actual = intended if all(value == intended for value in actual) else actual
        if isinstance(intended, (int, float)) and isinstance(actual, (int, float)):
            matches = abs(intended - actual) < 0.01
        else:
            matches = intended == actual
        if intended is None or actual is None:
            status = "UNVERIFIED"
        elif matches:
            status = "PASS"
        else:
            status = "FAIL"
        rows.append({"field": field, "actual": actual, "expected": intended, "status": status, "source": origin})
    return rows


def markdown(rows):
    lines = ["# 格式差異", "", "| 欄位 | 狀態 | 實際 | 目標 | 來源 |", "|---|---|---|---|---|"]
    def cell(value):
        return str(value).replace("|", r"\|").replace("\n", " ").replace("<", "&lt;").replace(">", "&gt;")
    for row in rows:
        lines.append("| " + " | ".join(cell(value) for value in
            (row["field"], row["status"], row["actual"], row["expected"], row["source"]["source"])) + " |")
    return "\n".join(lines) + "\n"


def execute(args):
    rows = compare(args.input, validate_profile(load(args.profile)))
    if args.markdown:
        save(args.markdown, markdown(rows).encode(), args.workspace)
    return {"status": "FAIL" if any(row["status"] == "FAIL" for row in rows) else
            "UNVERIFIED" if any(row["status"] == "UNVERIFIED" for row in rows) else "PASS", "differences": rows}


def setup(parser):
    parser.add_argument("input", type=Path)
    parser.add_argument("profile", type=Path)
    parser.add_argument("--markdown", type=Path)


if __name__ == "__main__":
    raise SystemExit(cli(__doc__, execute, setup))
