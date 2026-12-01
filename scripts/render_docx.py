"""Render a safe DOCX to PDF and optionally export page previews."""
from pathlib import Path

from common import cli
from rendering import render


def execute(args):
    return render(args.input, args.out, args.workspace, args.engine, args.previews)


def setup(parser):
    parser.add_argument("input", type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--engine", choices=("auto", "word", "libreoffice"), default="auto")
    parser.add_argument("--previews", type=Path)


if __name__ == "__main__":
    raise SystemExit(cli(__doc__, execute, setup))
