"""Inspect a Word document or template without changing it."""
from pathlib import Path

from common import cli
from docx_tools import format_source, inspect


def execute(args):
    return format_source(args.input, args.as_source) if args.as_source else inspect(args.input)


def setup(parser):
    parser.add_argument("input", type=Path)
    parser.add_argument("--as-source", choices=("template", "existing"))


if __name__ == "__main__":
    raise SystemExit(cli(__doc__, execute, setup))
