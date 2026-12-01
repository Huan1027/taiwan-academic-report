"""Index GitHub or local research files as read-only, traceable observations."""
import base64
import hashlib
import os
import re
import subprocess
from pathlib import Path, PurePosixPath
from urllib.parse import quote, urlsplit

from common import cli, input_path, load, plain_path, read, run_cmd, schema, sha
from public_http import PublicClient

EXTENSIONS = {".md", ".rst", ".txt", ".py", ".m", ".ipynb", ".json", ".yaml", ".yml", ".toml", ".ini",
              ".csv", ".tsv", ".c", ".cpp", ".h", ".js", ".ts", ".tsx", ".java", ".tex", ".pdf", ".docx",
              ".xlsx", ".mat", ".log", ".svg", ".png", ".jpg", ".rs", ".go", ".r", ".sh", ".ps1"}
BINARY = {".pdf", ".docx", ".xlsx", ".mat", ".png", ".jpg"}
PRIVATE = re.compile(r"(?:^|[._-])(?:tokens?|secrets?|credentials?|passwords?|private|id_rsa|id_ed25519)(?:[._-]|$)", re.I)


def eligible(path):
    if "\\" in path or ":" in path:
        return False
    name = PurePosixPath(path)
    return not any(not part or part.startswith(".") or PRIVATE.search(part) for part in name.parts) and (
        name.suffix.lower() in EXTENSIONS or name.name in ("README", "Makefile", "Dockerfile"))


def git(repo, *args, allowed=False):
    env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull, GIT_TERMINAL_PROMPT="0",
               GIT_OPTIONAL_LOCKS="0", GIT_NO_LAZY_FETCH="1")
    try:
        return run_cmd(["git", "--no-replace-objects", "-C", str(repo), *args], env=env).stdout
    except subprocess.CalledProcessError:
        if allowed:
            return None
        raise


def remote_url(value):
    if not value:
        return None
    match = re.fullmatch(r"(?:https://github\.com/|git@github\.com:)([a-zA-Z0-9-]+/[a-zA-Z0-9_.-]+?)(?:\.git)?/?", value)
    if match and match.group(1).split("/")[1] not in (".", ".."):
        return "https://github.com/" + match.group(1)
    return None


def entry(path, data, url, branch, commit):
    extension = PurePosixPath(path).suffix.lower()
    tested_file = any(part.lower() in ("test", "tests") for part in PurePosixPath(path).parts) or PurePosixPath(path).name.startswith("test_")
    is_source = extension in (".py", ".m", ".c", ".cpp", ".h", ".js", ".ts", ".tsx", ".java", ".rs", ".go", ".r")
    lines = None if extension in BINARY else data.decode("utf-8-sig", errors="replace").splitlines()
    return {"path": path, "sha256": sha(data), "bytes": len(data), "source_url": url, "branch": branch,
            "commit": commit, "kind": "test-source" if tested_file else "source" if is_source else "data-or-document",
            "range": [1, len(lines)] if lines else None, "text": "\n".join(lines) if lines is not None else None}


def classify(items, root):
    findings = []
    for index, item in enumerate(items, 1):
        first_last = item["range"]
        location = item["path"] + (f":{first_last[0]}-{first_last[1]}" if first_last else "")
        kind = "implemented" if item["kind"] == "source" else "original"
        summary = {"test-source": "有測試原始碼，執行結果尚未證實",
                   "source": "可讀取實作原始碼，功能細節與實機成果仍待查驗",
                   "data-or-document": "有原始檔，內容主張與成果仍待驗證"}[item["kind"]]
        if not item["text"] and kind == "implemented":
            kind = "unverified"
        findings.append({"id": f"E{index:04d}", "type": kind, "source": root, "location": location,
                         "summary": summary, "status": "observed", "sha256": item["sha256"], "url": item["source_url"],
                         "branch": item["branch"], "commit": item["commit"]})
    return schema("evidence", {"schema_version": 1, "items": findings})


def local(root, limit):
    target = plain_path(root)
    if not target.is_dir():
        raise ValueError("需要 Git 專案或研究資料目錄")
    revision = git(target, "rev-parse", "HEAD", allowed=True) if plain_path(target / ".git").exists() else None
    commit = revision.decode().strip() if revision else None
    ref = git(target, "symbolic-ref", "--short", "-q", "HEAD", allowed=True) if commit else None
    branch = ref.decode("utf-8", "replace").strip() if ref else None
    origin = git(target, "config", "--local", "--get", "remote.origin.url", allowed=True) if commit else None
    url = remote_url(origin.decode("utf-8", "replace").strip()) if origin else None
    rows = []
    skipped = []
    visited = 0
    total = 0
    tree_complete = True
    for folder, directories, names in os.walk(target, followlinks=False):
        safe = []
        for name in sorted(directories):
            if name.startswith(".") or PRIVATE.search(name) or name in ("node_modules", "__pycache__", "venv"):
                continue
            try:
                plain_path(Path(folder) / name)
            except ValueError:
                continue
            safe.append(name)
        directories[:] = safe
        for filename in sorted(names):
            path = Path(folder) / filename
            relative = path.relative_to(target).as_posix()
            visited += 1
            if visited > 5000 or len(rows) >= limit or total >= 8 * 1024**2:
                tree_complete = False
                break
            if not eligible(relative):
                continue
            try:
                if input_path(path).stat().st_size > 512 * 1024:
                    raise ValueError("超過逐檔 512 KiB")
                payload = read(path)
            except (ValueError, OSError) as error:
                skipped.append({"path": relative, "reason": str(error)})
                continue
            if commit:
                recorded = git(target, "rev-parse", "--verify", "--end-of-options", f"{commit}:{relative}", allowed=True)
                # Git object hashes are computed directly from raw blob bytes to avoid checkout filters.
                blob = f"blob {len(payload)}\0".encode() + payload
                actual = hashlib.new("sha256" if len(commit) == 64 else "sha1", blob).hexdigest()
                matched = recorded is not None and recorded.decode().strip() == actual
            else:
                matched = False
            origin_url = url + f"/blob/{commit}/{quote(relative)}" if url and matched else None
            row = entry(relative, payload, origin_url, branch, commit if matched else None)
            row["matches_head"] = matched if commit else None
            rows.append(row)
            total += len(payload)
        if not tree_complete:
            break
    return {"source": str(target), "url": url, "commit": commit, "branch": branch, "items": rows,
            "skipped": skipped, "complete": tree_complete}


def public(url, ref, limit):
    parsed = urlsplit(url)
    normalized = remote_url(url)
    if not normalized or parsed.scheme != "https" or parsed.netloc != "github.com" or parsed.query or parsed.fragment:
        raise ValueError("使用 https://github.com/擁有者/儲存庫，另以 --ref 指定參照")
    if ref and (len(ref) > 200 or not re.fullmatch(r"[a-zA-Z0-9._/-]+", ref)):
        raise ValueError("Git 參照格式錯誤")
    client = PublicClient(("api.github.com",), budget=limit * 2 + 8)
    base = "https://api.github.com/repos/" + normalized.removeprefix("https://github.com/")
    def query(path):
        status, result = client.json(base + path, max_bytes=4 * 1024**2)
        if status != "ok":
            raise ValueError(f"GitHub 查詢未完成 {status}")
        return result

    repo = query("")
    if repo.get("private") is not False:
        raise ValueError("GitHub 研究來源須為公開儲存庫")
    selected = ref or repo["default_branch"]
    head = query(f"/commits/{quote(selected, safe='')}")
    commit = head["sha"]
    tree = head["commit"]["tree"]["sha"]
    if any(not re.fullmatch(r"[0-9a-f]{40}", value) for value in (commit, tree)):
        raise ValueError("GitHub commit/tree 雜湊異常")
    manifest = query(f"/git/trees/{tree}?recursive=1")
    files = [item for item in manifest["tree"] if item["type"] == "blob" and
             item["mode"] in ("100644", "100755") and eligible(item["path"])]
    rows = []
    skipped = []
    total = 0
    for item in files:
        if len(rows) + len(skipped) >= limit or total >= 8 * 1024**2:
            break
        name, blob = item["path"], item["sha"]
        if item.get("size", 0) > 512 * 1024 or not re.fullmatch(r"[0-9a-f]{40}", blob):
            skipped.append({"path": name, "reason": "超過逐檔上限或 blob 格式不符"})
            continue
        try:
            data = query(f"/git/blobs/{blob}")
            if data["sha"] != blob or data["encoding"] != "base64":
                raise ValueError("GitHub blob 不符")
            payload = base64.b64decode("".join(data["content"].splitlines()), validate=True)
            if len(payload) > 512 * 1024 or hashlib.sha1(f"blob {len(payload)}\0".encode() + payload).hexdigest() != blob:
                raise ValueError("GitHub blob 完整性不符")
        except (KeyError, ValueError) as error:
            skipped.append({"path": name, "reason": str(error)})
            continue
        rows.append(entry(name, payload, f"{normalized}/blob/{commit}/{quote(name)}", selected, commit))
        total += len(payload)
    return {"source": normalized, "url": normalized, "branch": selected, "commit": commit,
            "items": rows, "skipped": skipped, "complete": not manifest.get("truncated") and len(rows) == len(files)}


def execute(args):
    if not 1 <= args.limit <= 50:
        raise ValueError("每次索引上限為 1–50 檔")
    if args.source.startswith("https://"):
        if not args.online:
            return {"status": "UNVERIFIED", "reason": "GitHub 遠端索引需要 --online"}
        result = public(args.source, args.ref, args.limit)
    else:
        if args.ref:
            raise ValueError("本機索引總是讀取實際工作檔與 HEAD")
        result = local(args.source, args.limit)
    result["evidence"] = classify(result["items"], result["source"])
    if args.evidence:
        supplied = schema("evidence", load(args.evidence))
        used = {item["id"] for item in result["evidence"]["items"]}
        if used.intersection(item["id"] for item in supplied["items"]) or len(
            {item["id"] for item in supplied["items"]}) != len(supplied["items"]):
            raise ValueError("證據 ID 重複")
        result["evidence"]["items"].extend(supplied["items"])
    if not args.include_text:
        for item in result["items"]:
            item.pop("text")
    return {"status": "PASS" if result["complete"] and not result["skipped"] else "UNVERIFIED", **result,
            "execution": "none", "hardware_validation": "unverified"}


def setup(parser):
    parser.add_argument("source")
    parser.add_argument("--online", action="store_true")
    parser.add_argument("--ref")
    parser.add_argument("--limit", type=int, default=20)
    parser.add_argument("--evidence", type=Path, help="另附人工確認或測試成果證據 JSON")
    parser.add_argument("--include-text", action="store_true", help="只寫在本機結果的原始內容")


if __name__ == "__main__":
    raise SystemExit(cli(__doc__, execute, setup))
