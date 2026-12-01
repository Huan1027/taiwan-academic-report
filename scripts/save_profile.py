"""Save a user-confirmed reusable format with institution and scope metadata."""
from datetime import date
from pathlib import Path

from common import cli, identifier, load, save, yaml_bytes
from profiles import validate_profile

KEYS = ("school", "department", "academic_year", "source", "version", "scope", "confirmed_on")


def execute(args):
    if not args.confirm:
        raise ValueError("儲存可重用格式需要 --confirm")
    metadata = load(args.metadata)
    if set(metadata) != set(KEYS) or any(not isinstance(value, str) or not value.strip() for value in metadata.values()):
        raise ValueError("機構、版本、來源、範圍與確認日均須明確提供")
    date.fromisoformat(metadata["confirmed_on"])
    profile = validate_profile(load(args.profile))
    destination = args.directory / (identifier(args.name) + ".yaml")
    path = save(destination, yaml_bytes({"metadata": metadata, "profile": profile}), args.workspace)
    return {"status": "PASS", "saved_profile": path}


def setup(parser):
    parser.add_argument("profile", type=Path)
    parser.add_argument("metadata", type=Path)
    parser.add_argument("--name", required=True)
    parser.add_argument("--directory", type=Path, default=Path("profiles/schools"))
    parser.add_argument("--confirm", action="store_true")


if __name__ == "__main__":
    raise SystemExit(cli(__doc__, execute, setup))
