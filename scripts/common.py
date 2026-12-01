"""Shared IO, validation and CLI error handling."""
import argparse
import hashlib
import io
import json
import os
import re
import stat
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
LIMIT = 64 * 1024 * 1024
MODES = ("review", "write", "revise", "format", "full")
TYPES = ("capstone", "competition", "course-report", "master-thesis", "journal-paper",
         "technical-report", "research-proposal", "experiment-report")


def now():
    return datetime.now(ZoneInfo("Asia/Taipei")).isoformat(timespec="seconds")


def plain_path(value):
    path = Path(os.path.abspath(value))
    for item in (*reversed(path.parents), path):
        try:
            info = item.lstat()
        except FileNotFoundError:
            continue
        if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & 0x400:
            raise ValueError(f"不接受符號連結或重新解析點 {item}")
    return path


def input_path(value):
    path = plain_path(value)
    if not path.is_file() or path.stat().st_size > LIMIT:
        raise ValueError(f"輸入必須是 64 MiB 內的一般檔案 {path}")
    return path


def read(value):
    with input_path(value).open("rb") as handle:
        data = handle.read(LIMIT + 1)
    if len(data) > LIMIT:
        raise ValueError("輸入檔超過大小上限")
    return data


def sha(data):
    return hashlib.sha256(data).hexdigest()


def target(value, workspace):
    base = plain_path(workspace)
    given = Path(value)
    parts = given.parts[1:] if given.anchor else given.parts
    for part in (part for part in parts if part not in (".", "..")):
        if (re.search(r'[:\\<>|*?"\x00-\x1f]', part) or part.endswith((" ", "."))
            or re.fullmatch(r"CON|PRN|AUX|NUL|(?:COM|LPT)[0-9]", part.partition(".")[0], re.I)):
            raise ValueError(f"輸出路徑含特殊檔名 {part}")
    path = plain_path(base / given)
    if path == base or not path.is_relative_to(base) or not base.is_dir():
        raise ValueError(f"輸出必須位於已存在的工作區內 {base}")
    return path


def save(value, data, workspace):
    """Publish a complete new file without overwriting an existing pathname."""
    path = target(value, workspace)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix=".academic-", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
        destination = target(path, workspace)
        if os.name == "nt":
            os.rename(name, destination)
        else:
            os.link(name, destination)
    finally:
        Path(name).unlink(missing_ok=True)
    return str(path)


def json_bytes(value):
    return (json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n").encode()


def load(value):
    data = read(value)
    if len(data) > 4 * 1024 * 1024:
        raise ValueError("JSON/YAML 超過 4 MiB")
    if Path(value).suffix.lower() == ".json":
        def invalid_constant(token):
            raise ValueError(f"不接受 JSON 非有限值 {token}")
        def unique_pairs(pairs):
            result = dict(pairs)
            if len(result) != len(pairs):
                raise ValueError("JSON 欄位重複")
            return result
        return json.loads(data, parse_constant=invalid_constant, object_pairs_hook=unique_pairs)
    import yaml

    class StrictLoader(yaml.SafeLoader):
        def compose_node(self, parent, index):
            if self.check_event(yaml.AliasEvent):
                raise ValueError("YAML 不接受別名")
            return super().compose_node(parent, index)

        def construct_mapping(self, node, deep=False):
            result = {}
            for key_node, value_node in node.value:
                key = self.construct_object(key_node, deep=deep)
                if not isinstance(key, str) or key in result:
                    raise ValueError("YAML 鍵需為唯一字串")
                result[key] = self.construct_object(value_node, deep=deep)
            return result

    return yaml.load(data, Loader=StrictLoader)


def yaml_bytes(value):
    import yaml
    return yaml.safe_dump(value, allow_unicode=True, sort_keys=False).encode()


def schema(name, value):
    from jsonschema import Draft202012Validator, FormatChecker
    validator = Draft202012Validator(load(ROOT / "schemas" / f"{name}.schema.json"),
                                     format_checker=FormatChecker())
    error = next(validator.iter_errors(value), None)
    if error:
        location = ".".join(map(str, error.absolute_path))
        raise ValueError(f"{name} 結構錯誤 {location} {error.message}")
    return value


def identifier(value):
    stem = re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}", value)
    if not stem or re.fullmatch(r"CON|PRN|AUX|NUL|(?:COM|LPT)[0-9]", value, re.I):
        raise ValueError("識別碼須為 1–64 字元的英數、連字號或底線")
    return value


def run_cmd(args, **kwargs):
    return subprocess.run(args, check=True, capture_output=True, timeout=kwargs.pop("timeout", 30),
                          stdin=kwargs.pop("stdin", subprocess.DEVNULL), **kwargs)


def cli(description, handler, setup):
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("--workspace", type=Path, default=Path.cwd(), help="允許寫入的工作區")
    parser.add_argument("--json-out", type=Path, help="另存結構化結果，不覆寫現有檔")
    setup(parser)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    args = parser.parse_args()
    try:
        explicit = [target(path, args.workspace) for key in ("out", "markdown", "json_out", "change_log")
                    if (path := getattr(args, key, None)) is not None]
        if len(set(explicit)) != len(explicit):
            raise ValueError("各輸出必須使用不同路徑")
        for file in explicit:
            if file.exists():
                raise FileExistsError(f"結果檔已存在 {file}")
        result = handler(args)
        data = json_bytes(result)
        if args.json_out:
            save(args.json_out, data, args.workspace)
        sys.stdout.write(data.decode())
        return 2 if result.get("status") == "FAIL" else 0
    except Exception as error:
        sys.stdout.write(json_bytes({"status": "FAIL", "error": str(error),
                                     "error_type": type(error).__name__}).decode())
        return 2
