"""Opt-in, local Codex discovery check. Does not start a model turn."""
import argparse
import json
import queue
import shutil
import subprocess
import threading
from pathlib import Path


def discover(workspace):
    executable = shutil.which("codex")
    if executable is None:
        raise RuntimeError("未安裝 Codex CLI")
    state = json.dumps(str(workspace / ".local-codex-state"), ensure_ascii=False)
    with subprocess.Popen([executable, "app-server", "--listen", "stdio://", "-c",
                          "analytics.enabled=false", "-c", f"sqlite_home={state}", "-c", f"log_dir={state}"],
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                          cwd=workspace, encoding="utf-8", text=True) as process:
        messages = queue.Queue()

        def reader():
            for line in process.stdout:
                try:
                    messages.put(json.loads(line))
                except ValueError:
                    continue
            messages.put(None)

        threading.Thread(target=reader, daemon=True).start()

        def send(value):
            process.stdin.write(json.dumps(value) + "\n")
            process.stdin.flush()

        def response(id_):
            for _ in range(100):
                answer = messages.get(timeout=10)
                if answer is None:
                    raise RuntimeError("Codex app-server 已關閉")
                if answer.get("id") == id_:
                    if "error" in answer:
                        raise RuntimeError(answer["error"])
                    return answer["result"]
            raise RuntimeError("Codex app-server 尚無預期的回應")

        try:
            send({"jsonrpc": "2.0", "id": 1, "method": "initialize",
                  "params": {"clientInfo": {"name": "academic-skill-check", "version": "1.0.0"}}})
            initialized = response(1)
            send({"jsonrpc": "2.0", "method": "initialized"})
            send({"jsonrpc": "2.0", "id": 2, "method": "skills/list",
                  "params": {"cwds": [str(workspace)], "forceReload": True}})
            found = response(2)
            expected = workspace / ".agents/skills/taiwan-academic-report/SKILL.md"
            for context in found["data"]:
                for skill in context["skills"]:
                    if (skill["name"] == "taiwan-academic-report" and Path(skill["path"]) == expected
                        and skill["enabled"] and skill["scope"] == "repo"):
                        return {"status": "PASS", "path": str(expected), "scope": skill["scope"],
                                "enabled": skill["enabled"], "client": initialized.get("userAgent")}
            raise RuntimeError("Codex 未列出隔離專案的技能入口")
        finally:
            if process.poll() is None:
                process.terminate()
            process.wait(timeout=5)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path)
    args = parser.parse_args()
    try:
        print(json.dumps(discover(args.project.resolve()), ensure_ascii=True, indent=2))
    except (OSError, RuntimeError, queue.Empty, ValueError) as error:
        print(json.dumps({"status": "UNVERIFIED", "reason": str(error)}, ensure_ascii=True))
        raise SystemExit(2)
