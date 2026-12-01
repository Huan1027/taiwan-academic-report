"""Identify installed upstream skills and verify the audited snapshot, without running them."""
import os
import re
from pathlib import Path

from common import ROOT, cli, load, plain_path, read, sha

PLATFORMS = {"codex": ".agents", "claude": ".claude"}


def search_roots(workspace):
    project = plain_path(workspace)
    user = Path.home()
    return [directory / folder / "skills" for directory in (project, user) for folder in PLATFORMS.values()]


def audited(workspace, roots=()):
    lock = load(ROOT / "upstream.lock.yaml")
    roots = [*(plain_path(directory) for directory in roots), *search_roots(workspace)]
    result = {}
    for name, detail in lock["skills"].items():
        candidates = []
        for root in dict.fromkeys(roots):
            try:
                skill = plain_path(root / name)
                if not skill.is_dir():
                    continue
                mismatch = [key for key, digest in detail["files"].items()
                            if not plain_path(skill / key).is_file() or sha(read(skill / key)) != digest]
                extras = []
                for base, dirs, files in os.walk(skill, followlinks=False):
                    for item in [*(Path(base) / file for file in files),
                                 *(Path(base) / d for d in dirs if (Path(base) / d).is_symlink())]:
                        if item.relative_to(skill).as_posix() not in detail["files"]:
                            extras.append(item.relative_to(skill).as_posix())
                status = "verified-content" if not mismatch and not extras else "version-mismatch"
                candidates.append({"path": str(skill), "status": status, "mismatch": mismatch, "untracked": extras,
                                   "loadable_entry": str(skill / "SKILL.md") if status == "verified-content" else None})
            except (OSError, ValueError) as error:
                candidates.append({"path": str(root / name), "status": "unavailable", "reason": str(error)})
        chosen = next((item for item in candidates if item["status"] == "verified-content"), None)
        result[name] = {"status": "verified-content" if chosen else "unavailable" if candidates else "missing",
                        "approved_entry": chosen["loadable_entry"] if chosen else None,
                        "candidates": candidates}
    return {"status": "PASS" if all(item["approved_entry"] for item in result.values()) else "UNVERIFIED",
            "audited_commit": lock["commit"], "repository": lock["url"],
            "release": lock["version"], "skills": result, "automatic_execution": False,
            "baseline": "references/upstream-integration.md"}


def execute(args):
    return audited(args.workspace, args.root)


def setup(parser):
    parser.add_argument("--root", type=Path, action="append", default=[], help="另搜尋三個技能的共同父目錄")


if __name__ == "__main__":
    raise SystemExit(cli(__doc__, execute, setup))
