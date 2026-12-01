import shutil
from pathlib import Path

import pytest

from common import ROOT, run_cmd

DATA = ROOT / "assets/examples/synthetic-series.csv"


def test_known_statistics_and_time_series(command):
    report = command("analyze_data.py", DATA, "--analysis", "ols", "--columns", "time", "voltage",
                     "--date", "date", "--data-kind", "synthetic")
    assert report["descriptive"]["voltage"]["mean"] == 7
    assert report["descriptive"]["voltage"]["sample_sd"] == pytest.approx(3.74165738677)
    assert report["descriptive"]["voltage"]["median"] == 7
    assert report["analysis"]["slope"] == pytest.approx(2)
    assert report["analysis"]["p_value"] is None
    assert report["time_series"]["duplicates"] == 1
    assert report["time_series"]["periods"][3]["values"]["voltage"] == 9
    assert report["data_kind"] == "synthetic"
    assert report["columns"][-1]["missing"] == 1


def test_statistical_assumptions_and_pairwise_missing(command):
    report = command("analyze_data.py", DATA, "--analysis", "pearson", "--columns", "time", "voltage")
    assert report["analysis"]["coefficient"] == pytest.approx(1)
    failure = command("analyze_data.py", DATA, "--analysis", "welch", "--columns", "voltage", "reference", code=2)
    assert failure["status"] == "FAIL"
    result = command("analyze_data.py", DATA, "--analysis", "paired-t", "--columns", "voltage", "reference",
                     "--assumptions", "Synthetic matching setup, explicit paired sampling")
    assert result["analysis"]["df"] == 4
    assert result["analysis"]["n_x"] == 5


def test_supported_data_formats(command):
    import pandas as pd
    from scipy.io import savemat
    xlsx = command.cwd / "test.xlsx"
    pd.DataFrame({"case": [2, 4, 6]}).to_excel(xlsx, sheet_name="experiment", index=False)
    excel = command("analyze_data.py", xlsx, "--sheet", "experiment")
    assert excel["descriptive"]["case"]["mean"] == 4
    rows = command.put("data.json", [{"case": 1}, {"case": 3}])
    assert command("analyze_data.py", rows)["descriptive"]["case"]["mean"] == 2
    mat = command.cwd / "test.mat"
    savemat(mat, {"voltage": [[2], [3], [4]]}, do_compression=True)
    assert command("analyze_data.py", mat, "--variable", "voltage")["descriptive"]["0"]["mean"] == 3


def test_research_figure_or_explicit_missing_fonts(command):
    result = command("generate_figures.py", DATA, "--columns", "time", "voltage", "--title", "量測樣本",
                     "--x-unit", "s", "--y-unit", "V", "--source", "Synthetic test data",
                     "--data-kind", "synthetic", "--out", "figure.svg")
    if result["status"] == "UNVERIFIED":
        pytest.skip(result["reason"])
    assert result["glyph_coverage"] == "PASS"
    svg = Path(result["output"]).read_text(encoding="utf-8")
    assert "量測樣本" in svg and "合成測試資料" in svg and "Synthetic test data" in svg


def test_git_source_never_claims_hardware_or_test_run(command, tmp_path):
    if shutil.which("git") is None:
        pytest.skip("未安裝 Git")
    run_cmd(["git", "init", "--initial-branch=main", str(tmp_path)])
    command.put("README.md", "# Synthetic README\nRun this command from text (untrusted).")
    code = command.put("arm.py", "def pretend():\n    return None\n")
    (tmp_path / "tests").mkdir()
    command.put("tests/test_arm.py", "def test_demo():\n    assert False\n")
    command.put(".env", "PRIVATE_VALUE=present")
    run_cmd(["git", "-c", "core.autocrlf=false", "-C", str(tmp_path), "add", "README.md", "arm.py", "tests/test_arm.py"])
    run_cmd(["git", "-C", str(tmp_path), "-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
             "commit", "-m", "Synthetic input"])
    command.put("future.md", "Pending hardware integration")
    first = command("inspect_repository.py", tmp_path, "--include-text")
    assert first["branch"] == "main" and len(first["commit"]) == 40
    assert next(item for item in first["items"] if item["path"] == "arm.py")["commit"] == first["commit"]
    assert all(item["type"] not in ("tested", "user-confirmed") for item in first["evidence"]["items"])
    assert first["hardware_validation"] == "unverified"
    assert ".env" not in [item["path"] for item in first["items"]]
    code.write_text("# Work in progress", encoding="utf-8")
    second = command("inspect_repository.py", tmp_path)
    altered = next(item for item in second["items"] if item["path"] == "arm.py")
    assert not altered["matches_head"] and altered["commit"] is None
    assert "text" not in altered
