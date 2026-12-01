"""Diagnose interpreter, package, platform and renderer availability."""
import importlib.util
import shutil
import sys

from common import cli
from resolve_upstream import audited, search_roots

ESSENTIAL = ("docx", "lxml", "yaml", "jsonschema", "pypdf", "tzdata", "defusedxml")
OPTIONS = ("pdfplumber", "pandas", "numpy", "scipy", "matplotlib", "openpyxl", "win32com")


def execute(args):
    dependencies = {key: importlib.util.find_spec(key) is not None for key in (*ESSENTIAL, *OPTIONS)}
    tools = {key: shutil.which(key) for key in ("git", "codex", "claude", "pdftoppm", "tesseract")}
    engines = {"word_com": False, "libreoffice": None}
    if dependencies["pypdf"] and dependencies["lxml"]:
        from rendering import libreoffice, word_available
        engines = {"word_com": word_available(), "libreoffice": libreoffice()}
    supported = (3, 12) <= sys.version_info[:2] < (3, 15)
    skills = audited(args.workspace) if dependencies["yaml"] else {"status": "UNVERIFIED", "reason": "缺少 PyYAML"}
    return {"status": "PASS" if supported and all(dependencies[key] for key in ESSENTIAL) else "FAIL",
            "python": sys.version.split()[0], "executable": sys.executable,
            "python_supported": supported, "dependencies": dependencies, "tools": tools, "renderers": engines,
            "discovery_paths": [str(path) for path in search_roots(args.workspace)], "upstream": skills,
            "note": "偵測到工具代表執行檔可見，視覺與技能載入仍須實測"}


if __name__ == "__main__":
    raise SystemExit(cli(__doc__, execute, lambda parser: None))
