"""Suggest zh-TW terminology while skipping quoted and technical spans."""
import re
from pathlib import Path

from common import ROOT, cli, load, read

EXCLUDED = re.compile(
    r"(?ms:^[ \t]*(?P<fence>(" + chr(96) + r"{3,}|~{3,}))[^\n]*\n.*?(?:^[ \t]*(?P=fence)[ \t]*$|\Z))"
    r"|(?m:^[ \t]*>.*$)"
    r"|(?s:" + chr(96) + r"+[^" + chr(96) + "]+" + chr(96) + r"+|\$\$.*?\$\$|\$[^$\n]+\$)"
    r"|「[^」\n]*」|『[^』\n]*』|“[^”\n]*”|\"[^\"\n]*\""
    r"|https?://[^\s<>()]+"
    r"|[^\s「」『』\"“”<>()]+\.(?:py|m|json|yaml|csv|docx|pdf|xlsx|txt|md)\b"
)


def suggestions(content, mapping):
    protected = list(EXCLUDED.finditer(content))
    parts = []
    start = 0
    for span in protected:
        parts.append((start, span.start()))
        start = span.end()
    parts.append((start, len(content)))
    regex = re.compile("|".join(re.escape(term) for term in sorted(mapping, key=len, reverse=True)))
    result = []
    for first, last in parts:
        for match in regex.finditer(content, first, last):
            if ((match.start() and re.match(r"[a-zA-Z0-9_]", content[match.start()-1]))
                or (match.end() < len(content) and re.match(r"[a-zA-Z0-9_]", content[match.end()]))):
                continue
            result.append({"original": match.group(), "suggestion": mapping[match.group()],
                           "line": content.count("\n", 0, match.start()) + 1,
                           "offset": match.start(), "status": "需依語境確認"})
    return result


def execute(args):
    mapping = load(ROOT / "references/core/terminology.yaml")["suggestions"]
    return {"status": "PASS", "locale": "zh-TW", "items": suggestions(read(args.input).decode("utf-8-sig"), mapping)}


def setup(parser):
    parser.add_argument("input", type=Path)


if __name__ == "__main__":
    raise SystemExit(cli(__doc__, execute, setup))
