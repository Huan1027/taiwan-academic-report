"""Read an Office package as bounded, inert data."""
import io
import posixpath
import re
import stat
import zipfile
from pathlib import PurePosixPath
from urllib.parse import unquote

from lxml import etree

from common import read, sha

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
NS = {"w": W, "m": "http://schemas.openxmlformats.org/officeDocument/2006/math",
      "wp": "http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing",
      "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
      "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships"}


def q(name):
    return f"{{{W}}}{name}"


def xml(data):
    parser = etree.XMLParser(resolve_entities=False, no_network=True, load_dtd=False, huge_tree=False)
    node = etree.fromstring(data, parser)
    if node.getroottree().docinfo.doctype:
        raise ValueError("Office XML 不接受 DTD")
    return node


def xpath(node, expression):
    return node.xpath(expression, namespaces=NS)


def local(name):
    return etree.QName(name).localname


def attributes(node):
    return {local(key): value for key, value in node.attrib.items()} if node is not None else {}


def describe(node):
    return {"name": local(node.tag), "attributes": attributes(node),
            "children": [describe(child) for child in node if isinstance(child.tag, str)]}


def val(node, field, default=None):
    found = node.find(q(field)) if node is not None else None
    return found.get(q("val"), default) if found is not None else default


def package(payload, required=()):
    data = {}
    seen = set()
    with zipfile.ZipFile(io.BytesIO(payload)) as archive:
        total = 0
        parts = archive.infolist()
        if len(parts) > 4096:
            raise ValueError("Office ZIP 內容項目過多")
        for info in parts:
            name = info.filename.rstrip("/")
            if (not name or info.orig_filename != info.filename or re.search(r'[\x00-\x1f\\:%]', name) or
                    any(part in ("", ".", "..") or part.endswith((" ", ".")) for part in name.split("/"))):
                raise ValueError(f"Office ZIP 路徑無效 {info.filename}")
            if name.casefold() in seen or stat.S_ISLNK(info.external_attr >> 16) or info.flag_bits & 1:
                raise ValueError(f"Office ZIP 含重複、加密或連結項目 {name}")
            seen.add(name.casefold())
            total += info.file_size
            if total > 128 * 1024**2 or info.file_size > 32 * 1024**2 or (
                info.file_size > max(2 * 1024**2, info.compress_size * 150)
            ):
                raise ValueError("Office ZIP 超過解壓上限")
            if not info.is_dir():
                data[name] = archive.read(info)
                if name.lower().endswith((".xml", ".rels", ".vml")):
                    xml(data[name])
    if any(name not in data for name in required):
        raise ValueError("Office 套件缺少必要部件")
    return data


def docx_package(path):
    payload = read(path)
    return payload, package(payload, ("word/document.xml", "[Content_Types].xml", "_rels/.rels"))


def archive_bytes(data):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, payload in data.items():
            if len(payload) > 2 * 1024**2:
                archive.writestr(name, payload, compress_type=zipfile.ZIP_STORED)
            else:
                archive.writestr(name, payload)
    return buffer.getvalue()


def all_relationships(parts):
    results = []
    for name, payload in parts.items():
        if not name.endswith(".rels"):
            continue
        folder = "" if name == "_rels/.rels" else str(PurePosixPath(name).parent.parent)
        for element in xml(payload):
            if not isinstance(element.tag, str):
                continue
            attrs = attributes(element)
            raw = attrs.get("Target", "")
            external = attrs.get("TargetMode", "").casefold() == "external"
            location = None
            if not external:
                stem = unquote(raw.partition("#")[0])
                location = posixpath.normpath(stem.lstrip("/") if stem.startswith("/")
                                              else posixpath.join(folder, stem))
            results.append({"part": name, "id": attrs.get("Id"), "type": attrs.get("Type"),
                            "target": raw, "external": external, "resolved_part": location,
                            "exists": None if external else location in parts})
    return results


def risk_items(parts):
    blocked = [name for name in parts if any(token in name.casefold() for token in (
        "vbaproject", "/activex/", "/embeddings/", "_xmlsignatures/"))]
    types = parts.get("[Content_Types].xml", b"").lower()
    if any(token in types for token in (b"macroenabled", b"vbaproject", b"activex", b"oleobject")):
        blocked.append("[Content_Types].xml")
    for rel in all_relationships(parts):
        # Ordinary hyperlinks stay inert during render. All external data/template links are blocked.
        if rel["external"] and (rel["type"] != NS["r"] + "/hyperlink"
                                or not re.match(r"^(https?://|mailto:)", rel["target"], re.I)):
            blocked.append(f'{rel["part"]}:{rel["id"]}')
    for name, data in parts.items():
        if not name.startswith("word/") or not name.endswith(".xml"):
            continue
        root = xml(data)
        if xpath(root, ".//w:object | .//w:altChunk | .//w:attachedTemplate"):
            blocked.append(f"{name}:active-object")
        for instruction in field_codes(root):
            # Only permit field classes with no command or external-file semantics.
            first_word = re.match(r"\s*([A-Z]+)\b", instruction.upper())
            if not first_word or first_word.group(1) not in {
                "PAGE", "NUMPAGES", "SECTION", "SECTIONPAGES", "TOC", "PAGEREF", "REF", "NOTEREF",
                "SEQ", "STYLEREF", "HYPERLINK", "DATE", "TIME", "AUTHOR", "TITLE", "DOCPROPERTY",
                "CITATION", "BIBLIOGRAPHY", "CREATEDATE", "SAVEDATE", "XE", "TC", "INDEX"
            }:
                blocked.append(f"{name}:field")
    return sorted(set(blocked))


def field_codes(root):
    simple = [node.get(q("instr"), "") for node in xpath(root, ".//w:fldSimple")]
    stack = []
    complex_codes = []
    for node in xpath(root, ".//w:fldChar | .//w:instrText"):
        if node.tag == q("instrText"):
            if stack:
                stack[-1].append(node.text or "")
            else:
                complex_codes.append(node.text or "")
        elif node.get(q("fldCharType")) == "begin":
            stack.append([])
        elif node.get(q("fldCharType")) == "end" and stack:
            complex_codes.append("".join(stack.pop()))
    return simple + complex_codes + ["".join(parts) for parts in stack]


def inventory(parts):
    checks = {}
    for key, data in parts.items():
        if key.endswith((".xml", ".rels", ".vml")) or key.startswith("word/media/"):
            checks[key] = sha(data)
    return checks
