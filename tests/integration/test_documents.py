import hashlib
from pathlib import Path

import pytest

from common import ROOT, load
from docx_tools import inspect
from ooxml import docx_package
from rendering import libreoffice, word_available
from synthetic import docx_fixture
from validate_docx import VISUAL

EXAMPLES = ROOT / "assets/examples"


def run_setup(command, mode, *sources, task="format-case"):
    result = command("create_manifest.py", task, "--mode", mode)
    profile = Path(result["run_dir"]) / "report-profile.yaml"
    command("resolve_profile.py", "--mode", mode, "--report-type", "technical-report", "--name",
            task, "--out", profile, *sources)
    return profile


def test_word_single_and_dotx_template(command):
    original = docx_fixture(command.cwd / "single.docx")
    report = inspect(original)
    assert report["sections"][0]["columns"] == 1
    assert report["python_docx"]["section_count"] == 1
    assert report["paragraphs"][1]["runs"][0]["effective"]["rFonts"]["attributes"]["ascii"] == "Times New Roman"
    template = docx_fixture(command.cwd / "fixture.dotx", template=True)
    src = command("inspect_docx.py", template, "--as-source", "template")
    assert src["fields"]["typography"]["east_asia"] == "新細明體"
    assert src["fields"]["sections"]["columns"] == 1


def test_complex_word_inspection(complex_docx, command):
    found = command("inspect_docx.py", complex_docx)
    assert [s["columns"] for s in found["sections"]] == [1, 2]
    assert found["object_counts"]["inline"] == 1
    assert found["object_counts"]["fields"] >= 1
    assert found["object_counts"]["equations"] == 1
    assert found["object_counts"]["comments"] >= 2
    assert "word/header1.xml" in found["objects"]
    assert "word/footer1.xml" in found["objects"]
    assert found["tables"][0]["rows"][0]["properties"]["tblHeader"]
    assert found["tables"][0]["rows"][0]["cells"][0]["gridSpan"]["attributes"]["val"] == "2"


def test_pdf_text_geometry_tables_and_unresolved(pdf_rules, command):
    found = command("extract_pdf.py", pdf_rules)
    page, = found["pages"]
    assert "2.54 cm" in page["text"]
    assert page["page"] == 1 and abs(page["media_box_pt"][2] - 595.3) < 1
    assert page["tables"][0]["rows"][1] == ["Body font", "12 pt"]
    assert found["unresolved"]
    from pypdf import PdfWriter
    writer = PdfWriter()
    writer.add_blank_page(200, 300)
    blank = command.cwd / "blank.pdf"
    writer.write(blank)
    assert command("extract_pdf.py", blank)["status"] == "UNVERIFIED"


def test_review_preserves_all_sources_and_manifest(complex_docx, command):
    initial = hashlib.sha256(complex_docx.read_bytes()).hexdigest()
    run = Path(command("create_manifest.py", "review", "--mode", "review", "--input", complex_docx)["run_dir"])
    command("inspect_docx.py", complex_docx)
    command("records.py", "review", EXAMPLES / "review.example.json",
            "--out", run / "review-result.json", "--markdown", run / "review-report.md")
    final = command("create_manifest.py", "review", "--finalize", "--output", "review-result.json")
    record = load(final["manifest"])
    assert record["inputs"][0]["sha256"] == initial == hashlib.sha256(complex_docx.read_bytes()).hexdigest()
    assert record["outputs"][0]["path"].endswith("review-result.json")
    assert not list(run.glob("*.docx"))


def test_format_preserves_objects_and_source_hash(complex_docx, command):
    initial = complex_docx.read_bytes()
    profile = run_setup(command, "format", "--source", ROOT / "profiles/custom.example.yaml",
                        "--existing", complex_docx)
    edited = command.cwd / "output/report-v001.docx"
    execution = command("edit_docx.py", "--mode", "format", "--input", complex_docx,
                        "--profile", profile, "--out", edited)
    assert execution["text_changes"] == []
    structure = command("validate_docx.py", edited, "--original", complex_docx)
    assert structure["preservation"]["status"] == "PASS"
    assert [s["columns"] for s in inspect(edited)["sections"]] == [1, 2]
    assert inspect(edited)["object_counts"] == inspect(complex_docx)["object_counts"]
    assert docx_package(edited)[1]["word/media/image1.png"] == docx_package(complex_docx)[1]["word/media/image1.png"]
    assert initial == complex_docx.read_bytes()
    result = command("compare_format.py", edited, profile)
    assert next(row for row in result["differences"] if row["field"] == "typography.body_pt")["status"] == "PASS"


def test_revise_and_track_advisor(complex_docx, command):
    track = command("records.py", "advisor-extract", complex_docx, "--out", "teacher.json")
    advisor = load(track["output"])
    item, = advisor["items"]
    assert item["original"] == "Clarify the sample scope."
    assert item["source_location"].endswith("p2")
    action = {"approved": True, "allowed_paragraphs": ["p2"], "operations": [{
        "paragraph": "p2", "before": "source evidence", "after": "the synthetic source evidence", "advisor_id": item["id"]
    }]}
    plan = command.put("plan.json", action)
    result = command("edit_docx.py", "--mode", "revise", "--input", complex_docx, "--plan", plan,
                     "--out", "copy.docx", "--json-out", "changes.json")
    before = inspect(complex_docx)
    after = inspect(result["output"])
    assert before["paragraphs"][1]["text"] != after["paragraphs"][1]["text"]
    assert before["paragraphs"][2:] == after["paragraphs"][2:]
    assert result["changed_parts"] == ["word/document.xml"]
    item.update(scope="方法段", handling="明示來源為合成資料", modified_locations=["p2"], status="已修改")
    record = command.put("teacher-result.json", advisor)
    command("records.py", "advisor", record, "--out", "teacher-checked.json", "--markdown", "advisor-feedback.md",
            "--edit-result", "changes.json")
    action["allowed_paragraphs"] = ["p3"]
    bad = command.put("wrong.json", action)
    assert command("edit_docx.py", "--mode", "revise", "--input", complex_docx, "--plan", bad,
                   "--out", "wrong.docx", code=2)["status"] == "FAIL"
    assert not (command.cwd / "wrong.docx").exists()


def test_write_full_and_profiles_reusable(command):
    profile = run_setup(command, "write", task="new")
    result = command("edit_docx.py", "--mode", "write", "--draft", ROOT / "assets/templates/draft.example.json",
                     "--profile", profile, "--out", "draft.docx", "--markdown", "draft.md",
                     "--change-log", "change-log.md")
    inspected = inspect(result["output"])
    assert "待補充" in " ".join(value["text"] for value in inspected["paragraphs"])
    assert "待補充" in (command.cwd / "draft.md").read_text(encoding="utf-8")
    assert result["sha256"] in (command.cwd / "change-log.md").read_text(encoding="utf-8")
    assert inspected["sections"][0]["width_cm"] == pytest.approx(21, abs=.003)
    metadata = EXAMPLES / "school-confirmation.example.json"
    saved = command("save_profile.py", profile, metadata, "--name", "sample", "--confirm")
    selected = run_setup(command, "full", "--confirmed-profile", saved["saved_profile"], task="new-full")
    resolved = load(selected)
    assert resolved["provenance"]["typography.body_pt"]["kind"] == "confirmed-profile"
    draft = ROOT / "assets/templates/draft.example.json"
    command("edit_docx.py", "--mode", "full", "--draft", draft, "--profile", selected, "--out", "full-v001.docx")
    assert load(profile)["provenance"]["typography.body_pt"]["kind"] == "default"
    snapshot = command("edit_docx.py", "--mode", "full", "--input", result["output"],
                       "--profile", profile, "--out", "full-copy.docx")
    assert snapshot["original_sha256"] == snapshot["sha256"]


@pytest.mark.visual
def test_real_render_when_installed(complex_docx, command):
    if not (word_available() or libreoffice()):
        pytest.skip("未安裝安全可用的 Word COM 或 LibreOffice")
    found = command("render_docx.py", complex_docx, "--out", "report.pdf", "--previews", "renders",
                    "--json-out", "render.json")
    assert found["status"] == "PASS"
    assert found["visual_status"] == "UNVERIFIED"
    checked = command("validate_docx.py", complex_docx, "--render-report", "render.json")
    assert checked["visual"]["status"] == "UNVERIFIED"


def test_candidate_render_status_can_never_verify_without_inspection(complex_docx, pdf_rules, command):
    from common import sha
    shadow = command.put("render.json", {"status": "PASS", "input_sha256": sha(complex_docx.read_bytes()),
                    "pdf_sha256": sha(pdf_rules.read_bytes()), "rendered_pdf": str(pdf_rules), "page_count": 1,
                    "previews": []})
    status = command("validate_docx.py", complex_docx, "--render-report", shadow)
    assert status["visual"]["status"] == "UNVERIFIED"
    template = command.put("fake.json", {"reviewer": "Fixture", "pages": {"1": {
        "sha256": "0" * 64, "checks": {name: "PASS" for name in VISUAL}, "notes": "mock"}}})
    command("validate_docx.py", complex_docx, "--render-report", shadow, "--visual-checklist", template, code=2)
