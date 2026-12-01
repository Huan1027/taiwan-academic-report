import hashlib
import os
import subprocess
from pathlib import Path

import pytest

from common import ROOT, load


def install(command, action="install", *options, code=0):
    return command("manage_skill.py", action, "--platform", "both", "--scope", "project", *options,
                   installer=True, code=code)


def test_installer_dry_run_repeat_and_uninstall_preserves_stuff(command):
    dry = install(command, "install", "--dry-run")
    assert not (command.cwd / ".agents").exists()
    assert len(dry["operations"]) == 2
    results = install(command)
    paths = [Path(op["path"]) for op in results["operations"]]
    assert (paths[0] / "requirements-lock.txt").is_file()
    for path in paths:
        marker = load(path / ".taiwan-academic-report-install.json")
        assert hashlib.sha256((path / "SKILL.md").read_bytes()).hexdigest() == marker["files"]["SKILL.md"]
    assert all(op["action"] == "already-installed" for op in install(command)["operations"])
    special = paths[0] / "custom-notes.md"
    special.write_text("personal research notes", encoding="utf-8")
    (paths[0] / "README.md").write_text("personal version", encoding="utf-8")
    assert install(command, "install", "--replace", code=2)["status"] == "FAIL"
    assert install(command, "uninstall", "--dry-run")["status"] == "PASS"
    assert all(path.exists() for path in paths)
    assert install(command, "uninstall")["status"] == "PASS"
    assert special.exists() and (paths[0] / "README.md").read_text() == "personal version"
    assert not paths[1].exists()


def test_never_overwrite_unowned_install_and_check_upstream(command):
    dest = command.cwd / ".agents/skills/taiwan-academic-report"
    dest.mkdir(parents=True)
    (dest / "SKILL.md").write_text("unowned", encoding="utf-8")
    assert install(command, "install", "--replace", code=2)["status"] == "FAIL"
    assert (dest / "SKILL.md").read_text() == "unowned"
    result = command("resolve_upstream.py", "--root", command.cwd)
    assert result["status"] == "UNVERIFIED"
    assert all(item["approved_entry"] is None for item in result["skills"].values())
    candidate = command.cwd / "research-writing-skill"
    candidate.mkdir()
    (candidate / "SKILL.md").write_text("# modified", encoding="utf-8")
    result = command("resolve_upstream.py", "--root", command.cwd)
    assert result["skills"]["research-writing-skill"]["candidates"][0]["status"] == "version-mismatch"


@pytest.mark.skipif(os.name != "nt", reason="Windows PowerShell wrapper")
def test_powershell_dry_run(command):
    import sys
    script = ROOT / "installers/install.ps1"
    result = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script),
                             "-Platform", "codex", "-Scope", "project", "-Project", str(command.cwd),
                             "-Python", sys.executable, "-DryRun"], cwd=command.cwd,
                            capture_output=True, timeout=30)
    assert result.returncode == 0, result.stderr
    assert b"dry_run" in result.stdout
    assert not (command.cwd / ".agents").exists()
