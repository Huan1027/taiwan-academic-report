"""Create a task and immutable input or final output manifest."""
from pathlib import Path

from common import MODES, cli, identifier, input_path, json_bytes, load, now, read, save, schema, sha, target


def record(path):
    value = input_path(path)
    data = read(value)
    return {"path": str(value), "sha256": sha(data), "bytes": len(data)}


def execute(args):
    base = target(Path(".academic-report/runs") / identifier(args.task_id), args.workspace)
    start = base / "task-manifest.json"
    if args.finalize:
        manifest = schema("task-manifest", load(start))
        if args.mode or args.input:
            raise ValueError("結案沿用原先任務模式與輸入")
        if manifest["task_id"] != args.task_id:
            raise ValueError("任務 ID 與原 manifest 不合")
        if any(record(item["path"]) != item for item in manifest["inputs"]):
            raise ValueError("原始檔雜湊有變更，停止結案")
        paths = [target(path, base) for path in args.output]
        manifest.update(outputs=[record(path) for path in paths], changes=args.change, version=2)
        if args.upstream:
            manifest["upstream"] = load(args.upstream)
        destination = base / "task-manifest-v002.json"
    else:
        if not args.mode or args.output or args.change:
            raise ValueError("初始化需指定模式，輸出及變更紀錄應於結案提供")
        if base.exists():
            raise FileExistsError(f"任務目錄已存在 {base}")
        manifest = {"schema_version": 1, "task_id": args.task_id, "mode": args.mode, "created_at": now(),
                    "inputs": [record(path) for path in args.input], "outputs": [], "changes": [],
                    "upstream": load(args.upstream) if args.upstream else {}, "version": 1}
        destination = start
    path = save(destination, json_bytes(schema("task-manifest", manifest)), args.workspace)
    return {"status": "PASS", "manifest": path, "run_dir": str(base)}


def setup(parser):
    parser.add_argument("task_id")
    parser.add_argument("--mode", choices=MODES)
    parser.add_argument("--input", action="append", type=Path, default=[])
    parser.add_argument("--output", action="append", type=Path, default=[], help="相對任務目錄的產出")
    parser.add_argument("--change", action="append", default=[])
    parser.add_argument("--upstream", type=Path)
    parser.add_argument("--finalize", action="store_true")


if __name__ == "__main__":
    raise SystemExit(cli(__doc__, execute, setup))
