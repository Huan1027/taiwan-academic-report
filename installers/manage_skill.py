"""Install verified copies from a single skill source, or remove tracked files only."""
import argparse
import hashlib
import json
import os
import shutil
import stat
import sys
import tempfile
from pathlib import Path, PurePosixPath

SOURCE = Path(__file__).resolve().parents[1]
NAME = "taiwan-academic-report"
OWNER = ".taiwan-academic-report-install.json"
PLATFORMS = {"codex": ".agents", "claude": ".claude"}
UPSTREAM = ("research-writing-skill", "office-academic-skill", "scientific-toolkit-skill")
TOP = {"SKILL.md", "README.md", "CHANGELOG.md", "LICENSE", "THIRD_PARTY_NOTICES.md", "upstream.lock.yaml",
       "pyproject.toml", "requirements.txt", "requirements-test.txt", "requirements-lock.txt", "acceptance.md", ".gitignore", "__init__.py",
       "__main__.py"}
AREAS = {"references", "profiles", "schemas", "scripts", "assets", "installers", "tests/evals"}
EXTENSIONS = {".py", ".md", ".json", ".yaml", ".txt", ".csv", ".ps1", ".sh", ".svg"}


def safe(path):
    for item in (*reversed(path.parents), path):
        try:
            info = item.lstat()
        except FileNotFoundError:
            continue
        if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & 0x400:
            raise ValueError(f"不能使用連結或重新解析點 {item}")
    return path


def digest(data):
    return hashlib.sha256(data).hexdigest()


def tracked(path):
    if any(part in ("", ".", "..") or part.startswith(".") for part in path.parts):
        return path.as_posix() == ".gitignore"
    if len(path.parts) == 1:
        return path.name in TOP
    if path.parts[0] == "tests":
        return path.as_posix() in ("tests/evals/README.md", "tests/evals/probe_codex.py")
    if path.parts[0] not in AREAS or path.suffix.lower() not in EXTENSIONS:
        return False
    if path.parts[0] == "profiles":
        return path.as_posix() in ("profiles/default.yaml", "profiles/custom.example.yaml",
                                   "profiles/schools/README.md")
    # Only release fixtures under documented paths are installable.
    if path.parts[0] == "assets":
        return len(path.parts) == 3 and path.parts[1] in ("examples", "templates")
    return True


def payload():
    files = {}
    for area in [*(SOURCE / name for name in AREAS), *(SOURCE / name for name in TOP)]:
        safe(area)
        if area.is_dir():
            iterator = area.rglob("*")
        elif area.is_file():
            iterator = (area,)
        else:
            continue
        for path in iterator:
            relative = PurePosixPath(path.relative_to(SOURCE).as_posix())
            if tracked(relative) and safe(path).is_file():
                files[relative.as_posix()] = path.read_bytes()
    return files


def state(dest):
    manifest = safe(dest / OWNER)
    if not manifest.is_file() or manifest.stat().st_size > 512 * 1024:
        raise ValueError(f"找不到本套件安裝清單 {dest}")
    obj = json.loads(manifest.read_text(encoding="utf-8"))
    if obj.get("skill") != NAME or obj.get("manifest_version") != 1 or not isinstance(obj.get("files"), dict):
        raise ValueError(f"不接受未知的安裝清單 {dest}")
    for name, hash_value in obj["files"].items():
        relative = PurePosixPath(name)
        if (not tracked(relative) or relative.is_absolute() or relative.as_posix() != name
            or ":" in name or "\\" in name or not isinstance(hash_value, str) or len(hash_value) != 64):
            raise ValueError(f"安裝清單檔案路徑或雜湊無效 {name}")
    return obj["files"]


def current(dest, hashes):
    modified = []
    for name, expected in hashes.items():
        try:
            path = safe(dest / name)
            if (not path.is_file() or path.stat().st_size > 4 * 1024**2 or digest(path.read_bytes()) != expected):
                modified.append(name)
        except (OSError, ValueError):
            modified.append(name)
    return modified


def extras(dest, hashes):
    directory_names = {str(parent).replace(os.sep, "/") for name in hashes for parent in Path(name).parents
                       if str(parent) != "."}
    out = []
    for path in dest.rglob("*"):
        name = path.relative_to(dest).as_posix()
        allowed = name in (directory_names if path.is_dir() and not path.is_symlink() else set(hashes) | {OWNER})
        if not allowed:
            out.append(name)
    return out


def write_install(dest, files, hashes, existing=None):
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".taiwan-academic-report-", dir=dest.parent) as folder:
        staged = Path(folder) / "release"
        staged.mkdir()
        for name, data in files.items():
            path = staged / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        if current(staged, hashes):
            raise ValueError("安裝副本雜湊驗證失敗")
        (staged / OWNER).write_text(json.dumps({"skill": NAME, "manifest_version": 1, "files": hashes},
                                             indent=2, sort_keys=True), encoding="utf-8")
        if existing is None:
            if dest.exists():
                raise FileExistsError(dest)
            staged.rename(dest)
        else:
            if current(dest, existing) or extras(dest, existing) or state(dest) != existing:
                raise ValueError("既有安裝在讀取期間變更")
            backup = Path(folder) / "previous"
            dest.rename(backup)
            try:
                staged.rename(dest)
            except OSError:
                backup.rename(dest)
                raise


def uninstall(dest, previous, release):
    removable = {name: value for name, value in previous.items() if release.get(name) == value}
    changed = current(dest, removable)
    filenames = sorted(set(removable) - set(changed))
    for name in filenames:
        safe(dest / name).unlink()
    kept = sorted(set(previous) - set(filenames))
    if not kept:
        safe(dest / OWNER).unlink()
    for parent in sorted({parent for name in filenames for parent in (dest / name).parents
                          if parent.is_relative_to(dest)}, key=lambda item: (len(item.parts), str(item)), reverse=True):
        if parent.is_dir() and not any(parent.iterdir()):
            safe(parent).rmdir()
    return filenames, kept


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("install", "uninstall"))
    parser.add_argument("--platform", choices=("codex", "claude", "both"), default="both")
    parser.add_argument("--scope", choices=("project", "user"), default="project")
    parser.add_argument("--project", type=Path, default=Path.cwd())
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--replace", action="store_true", help="明確授權更新本套件已驗證的既有安裝")
    args = parser.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    try:
        base = safe(Path(os.path.abspath(args.project if args.scope == "project" else Path.home())))
        if not base.is_dir():
            raise ValueError("安裝範圍須為已存在的目錄")
        files = payload()
        hashes = {path: digest(data) for path, data in files.items()}
        if "SKILL.md" not in hashes:
            raise ValueError("缺少技能發布檔")
        platforms = PLATFORMS if args.platform == "both" else (args.platform,)
        plans = []
        for platform in platforms:
            dest = safe(base / PLATFORMS[platform] / "skills" / NAME)
            if dest == SOURCE or dest.is_relative_to(SOURCE):
                raise ValueError("安裝目錄不能位於原始技能目錄")
            existing = state(dest) if dest.exists() else None
            if args.action == "install" and existing is not None:
                if existing == hashes and not current(dest, hashes):
                    decision = "already-installed"
                elif not args.replace:
                    raise ValueError(f"既有技能需明確授權 --replace {dest}")
                elif current(dest, existing) or extras(dest, existing):
                    raise ValueError(f"既有技能含本機修改或未追蹤檔案 {dest}")
                else:
                    decision = "replace"
            elif args.action == "install":
                decision = "install"
            else:
                decision = "uninstall" if existing else "absent"
            plans.append((dest, existing, decision))
        results = []
        for dest, existing, plan in plans:
            upstream = {}
            for name in UPSTREAM:
                siblings = [base / folder / "skills" / name / "SKILL.md" for folder in PLATFORMS.values()]
                upstream[name] = [str(path) for path in siblings if path.is_file()]
            entry = {"path": str(dest), "action": plan, "dry_run": args.dry_run,
                     "upstream_detected": upstream, "file_count": len(hashes)}
            if not args.dry_run and plan in ("install", "replace"):
                write_install(dest, files, hashes, existing)
            elif not args.dry_run and plan == "uninstall":
                entry["removed"], entry["kept"] = uninstall(dest, existing, hashes)
            results.append(entry)
        print(json.dumps({"status": "PASS", "operations": results}, indent=2, ensure_ascii=False))
        return 0
    except (OSError, ValueError, KeyError) as error:
        print(json.dumps({"status": "FAIL", "error": str(error)}, ensure_ascii=False))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
