"""Resolve task format from normalized instructions or a DOCX template."""
from pathlib import Path

from common import MODES, TYPES, cli, load, save, yaml_bytes, json_bytes
from profiles import GROUPS, leaves, resolve, validate_profile


def execute(args):
    sources = [load(path) for path in args.source]
    if args.template or args.existing:
        from docx_tools import format_source
        for kind in ("template", "existing"):
            value = getattr(args, kind)
            if value:
                sources.append(format_source(value, kind))
    for index, path in enumerate(args.confirmed_profile, 1):
        stored = load(path)
        selected = validate_profile(stored["profile"])
        for key in ("school", "department", "academic_year", "source", "version", "scope", "confirmed_on"):
            if not stored.get("metadata", {}).get(key):
                raise ValueError(f"已儲存 Profile 缺少適用資訊 {key}")
        if selected["report_type"] != args.report_type:
            raise ValueError("已確認 Profile 的報告類型與本次任務不同")
        fields = {key: selected[key] for key in GROUPS}
        sources.append({"kind": "confirmed-profile", "id": f"saved-{index}", "source": str(path),
                        "fields": fields, "provenance": {
                            key: {"location": f"profile.{key} ← {selected['provenance'][key]['location']}",
                                  "method": "使用者明確選用；原方法 " + selected["provenance"][key]["method"],
                                  "status": "confirmed" if value is not None else "unresolved"}
                            for key, value in leaves(fields)}})
    if args.mode == "format" and not any(source["kind"] != "existing" for source in sources):
        raise ValueError("Format 模式需要指定格式要求、範本或已確認 Profile")
    profile = resolve(args.name, args.report_type, sources)
    sources_out = args.out.with_name("format-sources.json")
    from common import target
    for path in (args.out, sources_out):
        if target(path, args.workspace).exists():
            raise FileExistsError(path)
    output = save(args.out, yaml_bytes(profile), args.workspace)
    inventory = save(sources_out, json_bytes(sources), args.workspace)
    return {"status": "PASS", "profile": output, "format_sources": inventory, "conflicts": profile["conflicts"],
            "unresolved": profile["unresolved"]}


def setup(parser):
    parser.add_argument("--report-type", choices=TYPES, required=True)
    parser.add_argument("--mode", choices=MODES, required=True)
    parser.add_argument("--name", required=True)
    parser.add_argument("--source", action="append", type=Path, default=[])
    parser.add_argument("--template", type=Path)
    parser.add_argument("--existing", type=Path)
    parser.add_argument("--confirmed-profile", action="append", type=Path, default=[])
    parser.add_argument("--out", required=True, type=Path)


if __name__ == "__main__":
    raise SystemExit(cli(__doc__, execute, setup))
