"""Build a provenance-aware task profile from explicitly normalized sources."""
from copy import deepcopy

from common import ROOT, TYPES, load, schema

PRIORITY = ("formal", "explicit", "template", "existing", "confirmed-profile", "default")
GROUPS = ("page", "sections", "typography", "headings", "paragraphs", "tables", "figures",
          "captions", "equations", "citations", "bibliography", "headers_footers", "numbering", "preservation")


def leaves(obj, prefix=()):
    for key, value in obj.items():
        if not isinstance(key, str) or "." in key or not key:
            raise ValueError("格式欄位須為非空且不含點的字串")
        path = (*prefix, key)
        if isinstance(value, dict):
            yield from leaves(value, path)
        else:
            yield ".".join(path), value


def set_leaf(obj, key, value):
    *parents, leaf = key.split(".")
    for part in parents:
        cursor = obj.setdefault(part, {})
        if not isinstance(cursor, dict):
            raise ValueError(f"格式欄位同時為物件與純值 {key}")
        obj = cursor
    if isinstance(obj.get(leaf), dict):
        raise ValueError(f"格式欄位同時為物件與純值 {key}")
    obj[leaf] = deepcopy(value)


def resolve(profile_name, report_type, sources):
    if report_type not in TYPES:
        raise ValueError("報告類型無效")
    default = load(ROOT / "profiles/default.yaml")
    defaults = dict(leaves({key: default[key] for key in GROUPS}))
    from collections import defaultdict
    candidates = defaultdict(list)
    for key, value in defaults.items():
        candidates[key].append({"kind": "default", "id": "skill-default", "source": "profiles/default.yaml",
                                "location": key, "method": "備援格式", "status": "default", "value": value})
    identifiers = set()
    for source in sources:
        kind = source["kind"]
        if kind not in PRIORITY[:-1] or source["id"] in identifiers:
            raise ValueError("來源種類無效或 ID 重複")
        identifiers.add(source["id"])
        fields = source["fields"]
        if any(name not in GROUPS for name in fields):
            raise ValueError("來源含不支援的格式群組")
        for key, value in leaves(fields):
            metadata = source.get("provenance", {}).get(key, {})
            location = metadata.get("location") or source.get("location")
            method = metadata.get("method") or source.get("method")
            status = metadata.get("status", source.get("status", "unresolved"))
            if not all(isinstance(item, str) and item.strip()
                       for item in (source["id"], source["source"], location, method)):
                raise ValueError(f"格式欄位缺少來源、位置或解析方式 {key}")
            if status not in ("confirmed", "observed", "unresolved"):
                raise ValueError(f"格式欄位確認狀態無效 {key}")
            if kind in ("formal", "explicit", "confirmed-profile") and status == "observed":
                status = "unresolved"
            candidates[key].append({"kind": kind, "id": source["id"], "source": source["source"],
                                    "location": location, "method": method, "status": status, "value": value})
    profile = {"schema_version": 1, "profile_name": profile_name, "report_type": report_type,
               "language": "zh-TW", **{key: {} for key in GROUPS},
               "provenance": {}, "unresolved": [], "conflicts": []}
    for key, options in candidates.items():
        options.sort(key=lambda item: PRIORITY.index(item["kind"]))
        supplied = [o for o in options if o["kind"] != "default"]
        first = options[0]
        rank = PRIORITY.index(first["kind"])
        peers = [o for o in options if PRIORITY.index(o["kind"]) == rank]
        unresolved = any(o["status"] == "unresolved" or o["value"] is None or
                         o["value"] != first["value"] for o in peers)
        if unresolved:
            profile["unresolved"].append(key)
        if supplied and any(o["value"] != first["value"] for o in supplied[1:]):
            profile["conflicts"].append({"field": key, "candidates": supplied,
                                         "selected": None if unresolved else first["id"],
                                         "reason": "同順位矛盾或最高順位待確認" if unresolved else "依格式來源優先序",
                                         "needs_confirmation": unresolved})
        set_leaf(profile, key, None if unresolved else first["value"])
        profile["provenance"][key] = {**first, "status": "unresolved" if unresolved else first["status"]}
    return validate_profile(profile)


def validate_profile(profile):
    schema("report-profile", profile)
    fields = dict(leaves({key: profile[key] for key in GROUPS}))
    if set(fields) != set(profile["provenance"]):
        raise ValueError("格式欄位與溯源記錄不一致")
    for key, value in fields.items():
        provenance = profile["provenance"][key]
        if (value is None) != (key in profile["unresolved"]) or (
            value is not None and (value != provenance["value"] or provenance["status"] == "unresolved")
        ):
            raise ValueError(f"格式欄位與確認狀態不一致 {key}")
    if set(profile["unresolved"]) - set(fields):
        raise ValueError("待釐清欄位不在格式內")
    return profile


def section_value(profile, key, current, per_section):
    recorded = profile["provenance"]
    if current is None:
        origin = recorded.get(key)
        section = recorded.get("sections.items")
        if origin and section and origin["status"] == "unresolved" and (
            PRIORITY.index(origin["kind"]) < PRIORITY.index(section["kind"])
        ):
            return None
        return per_section
    if per_section is None or "sections.items" not in recorded:
        return current
    uniform_rank = PRIORITY.index(recorded[key]["kind"])
    section_rank = PRIORITY.index(recorded["sections.items"]["kind"])
    return current if uniform_rank < section_rank else per_section
