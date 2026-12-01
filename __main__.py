"""Expose the bundled local tools as python -m taiwan_academic_report."""
import argparse
import runpy
import sys
from pathlib import Path

TOOLS = (
    "doctor", "resolve_upstream", "inspect_docx", "extract_pdf", "resolve_profile", "compare_format",
    "edit_docx", "verify_citations", "inspect_repository", "analyze_data", "generate_figures",
    "render_docx", "validate_docx", "create_manifest", "save_profile", "records", "check_terminology",
)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tool", choices=TOOLS)
    parser.add_argument("args", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    scripts = Path(__file__).resolve().parent / "scripts"
    original_argv = sys.argv[:]
    sys.path.insert(0, str(scripts))
    script = str(scripts / (args.tool + ".py"))
    try:
        sys.argv[:] = [script, *args.args]
        runpy.run_path(script, run_name="__main__")
    finally:
        sys.path.pop(0)
        sys.argv[:] = original_argv


if __name__ == "__main__":
    main()
