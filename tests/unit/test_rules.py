import re
from pathlib import Path

import pytest

from check_terminology import suggestions
from common import ROOT, load, schema
from profiles import resolve, validate_profile

LINK = re.compile(r"\]\(([^)]+)\)")


def test_skill_card_links_and_schemas():
    text = (ROOT / "SKILL.md").read_text(encoding="utf-8")
    card = text.split("---", 2)[1]
    import yaml
    meta = yaml.safe_load(card)
    assert meta["name"] == ROOT.name
    assert len(meta["description"]) <= 1024
    assert meta["metadata"]["version"] == "1.0.0"
    assert len(text.splitlines()) <= 300
    for path in [ROOT / "SKILL.md", *ROOT.joinpath("references").rglob("*.md"), ROOT / "README.md"]:
        for link in LINK.findall(path.read_text(encoding="utf-8")):
            if not link.startswith(("http:", "https:", "#")):
                assert (path.parent / link.partition("#")[0]).is_file(), (path, link)
    from jsonschema import Draft202012Validator
    for path in ROOT.joinpath("schemas").glob("*.json"):
        Draft202012Validator.check_schema(load(path))


def source(kind, name, value, status="confirmed"):
    return {"fields": {"typography": {"body_pt": value}}, "kind": kind, "id": name,
            "source": name, "location": "p. 8", "method": "讀取條文", "status": status}


def test_default_profile_and_isolation():
    default = resolve("first", "capstone", [])
    other = resolve("second", "master-thesis", [source("explicit", "course", 11)])
    assert default["page"]["paper"] == "A4"
    assert default["page"]["margins_cm"]["left"] == 2.54
    assert default["typography"] == {"east_asia": "新細明體", "latin": "Times New Roman", "body_pt": 12}
    assert default["paragraphs"]["line_multiple"] == 1.5
    assert default["sections"]["columns"] == 1
    assert other["typography"]["body_pt"] == 11
    assert default["provenance"]["typography.body_pt"]["status"] == "default"
    assert resolve("third", "capstone", [])["typography"] == default["typography"]


def test_profile_priority_and_same_priority_conflict():
    formal = source("formal", "official", 14)
    explicit = source("explicit", "teacher", 11)
    assert (found := resolve("test", "capstone", [explicit, formal]))["typography"]["body_pt"] == 14
    assert found["provenance"]["typography.body_pt"]["location"] == "p. 8"
    conflict, = found["conflicts"]
    assert conflict["selected"] == "official"
    unresolved = resolve("test", "capstone", [formal, source("formal", "other", 10), explicit])
    assert unresolved["typography"]["body_pt"] is None
    assert unresolved["conflicts"][0]["needs_confirmation"]
    assert "typography.body_pt" in unresolved["unresolved"]


def test_unconfirmed_formal_field_cannot_use_lower_candidate():
    found = resolve("test", "capstone", [source("formal", "pending", 14, "unresolved"),
                                        source("explicit", "teacher", 11)])
    assert found["typography"]["body_pt"] is None


def test_profile_tampering_detected():
    result = resolve("test", "capstone", [])
    result["sections"]["columns"] = 3
    with pytest.raises(ValueError, match="不一致"):
        validate_profile(result)


def test_subjective_or_evidence_gap_not_a_formal_violation():
    report = load(ROOT / "assets/examples/review.example.json")
    schema("review-result", report)
    record = report["items"][0]
    record["category"] = "A"
    with pytest.raises(ValueError):
        schema("review-result", report)
    record.update(category="F", confirmation="subjective", severity="必要修改")
    with pytest.raises(ValueError):
        schema("review-result", report)
    record["severity"] = "選擇性修改"
    schema("review-result", report)


def test_terminology_protects_codes_quotations_and_names():
    content = """软件需接收图像與串口資料。
> 引文：软件
「人工智能」與 “深度学习” 保留。
@软件@、@接口@、$算法$、机械臂.py、x_软件、https://example.org/软件
@@@python
# 软件
@@@
硬件需配合算法。
""".replace("@", chr(96))
    mapping = load(ROOT / "references/core/terminology.yaml")["suggestions"]
    got = suggestions(content, mapping)
    assert [item["suggestion"] for item in got] == ["軟體", "影像", "串列埠", "硬體", "演算法"]
    assert "graph" not in mapping
