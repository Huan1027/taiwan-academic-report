"""Verify public bibliographic records and track claim support separately."""
import re
import time
import unicodedata
from datetime import datetime
from pathlib import Path
from urllib.parse import quote, urlencode

from common import cli, json_bytes, load, now, plain_path, save, sha, target
from public_http import PublicClient

HOSTS = ("api.crossref.org", "api.datacite.org", "eutils.ncbi.nlm.nih.gov", "export.arxiv.org")
DOI = re.compile(r"10\.\d{4,9}/[^\s<>]+", re.I)
FIELDS = ("title", "authors", "year", "journal", "volume", "issue", "pages", "article_number")


def normalize(value):
    original = unicodedata.normalize("NFKC", str(value)).casefold()
    return "".join(c for c in original if c.isalnum())


def clean_doi(value):
    value = re.sub(r"^(?:https?://(?:dx\.)?doi\.org/|doi:\s*)", "", str(value).strip(), flags=re.I)
    return value.casefold() if (len(value) <= 250 and DOI.fullmatch(value)
                                and not any(part in ("", ".", "..") for part in value.split("/"))) else None


def first(sequence):
    return next(iter(sequence or ()), None)


def crossref(value):
    item = value["message"]
    publisher_date = next((item[key] for key in ("published", "published-print", "published-online", "issued")
                           if key in item), {})
    date = first(publisher_date.get("date-parts")) or []
    updates = item.get("update-to", []) + item.get("updated-by", [])
    return {"doi": clean_doi(item["DOI"]), "title": first(item.get("title")),
            "authors": [author.get("name") or " ".join(filter(None, (author.get("given"), author.get("family"))))
                        for author in item.get("author", [])],
            "year": first(date), "journal": first(item.get("container-title")), "volume": item.get("volume"),
            "issue": item.get("issue"), "pages": item.get("page"), "article_number": item.get("article-number"),
            "retracted": any("retract" in str(update.get("type", "")).lower() for update in updates)}


def datacite(value):
    item = value["data"]["attributes"]
    container = item.get("container") or {}
    pages = container.get("firstPage")
    if pages and container.get("lastPage"):
        pages = f"{pages}-{container['lastPage']}"
    titles = item.get("titles") or []
    title = next((entry["title"] for entry in titles if not entry.get("titleType")), None)
    return {"doi": clean_doi(item["doi"]), "title": title, "authors": [
                " ".join(filter(None, (creator.get("givenName"), creator.get("familyName")))) or creator.get("name", "")
                for creator in item.get("creators", [])], "year": item.get("publicationYear"),
            "journal": container.get("title"), "volume": container.get("volume"), "issue": container.get("issue"),
            "pages": pages, "article_number": container.get("identifier") if container.get("identifierType") == "Article number" else None,
            "retracted": any(related.get("relationType") == "IsRetractedBy"
                             for related in item.get("relatedIdentifiers", []))}


class Lookup:
    def __init__(self, online, cache, workspace):
        self.online = online
        self.cache = target(cache, workspace) if cache else None
        self.workspace = workspace
        self.client = PublicClient(HOSTS)

    def get(self, url, is_json=True):
        key = sha(url.encode())
        prefix = self.cache / key if self.cache else None
        bucket = int(time.time() // (2 * 60 * 60))
        for offset in range(13):
            if prefix is None:
                break
            file = plain_path(prefix.with_name(f"{prefix.name}-{bucket - offset}.json"))
            if not file.exists():
                continue
            saved = load(file)
            age = time.time() - datetime.fromisoformat(saved["checked_at"]).timestamp()
            ttl = 24 * 60 * 60 if saved["status"] == "ok" else 2 * 60 * 60
            if 0 <= age < ttl and saved["status"] in ("ok", "not-found"):
                return saved["status"], saved["value"], {"endpoint": url, "cached": True,
                                                         "checked_at": saved["checked_at"]}
        if not self.online:
            return "offline", None, {"endpoint": url, "cached": False, "checked_at": None}
        status, value = self.client.json(url) if is_json else self.client.get(url, max_bytes=1024 * 1024)
        checked = now()
        if prefix and is_json and status in ("ok", "not-found"):
            path = prefix.with_name(f"{prefix.name}-{bucket}.json")
            try:
                save(path, json_bytes({"status": status, "value": value, "checked_at": checked}), self.workspace)
            except FileExistsError:
                pass
        return status, value, {"endpoint": url, "cached": False, "checked_at": checked}


def compare_metadata(reference, data):
    issues = []
    missing = []
    for key in FIELDS:
        expected = reference.get(key)
        if expected is None or expected == "":
            continue
        actual = data.get(key)
        if not actual:
            missing.append(key)
        elif key == "authors":
            # API spellings and initials are kept visible for a human comparison.
            if [normalize(name) for name in expected] != [normalize(name) for name in actual]:
                issues.append({"field": key, "expected": expected, "actual": actual})
        elif normalize(expected) != normalize(actual):
            issues.append({"field": key, "expected": expected, "actual": actual})
    return issues, missing


def claim_status(reference):
    claim = reference.get("claim_review")
    if not claim:
        return {"status": "Unverified", "scope": None, "reason": "需要查閱摘要或全文並記錄支持證據"}
    if claim["scope"] not in ("abstract", "full-text") or claim["status"] not in (
        "Supported", "Partially supported", "Unsupported claim", "Unverified"
    ) or any(not isinstance(claim.get(key), str) or not claim[key].strip()
             for key in ("claim", "location", "source", "reason")):
        raise ValueError("主張查證需提供範圍、主張、來源位置、支持狀態與判斷理由")
    return {**claim, "method": "使用者或審查代理提供的查閱紀錄"}


def validate_reference(item):
    for key in FIELDS:
        value = item.get(key)
        if value is None:
            continue
        if key == "authors":
            if not isinstance(value, list) or any(not isinstance(author, str) or len(author) > 200 for author in value):
                raise ValueError("authors 須為作者姓名字串陣列")
        elif key == "year":
            if type(value) is not int or not 1000 <= value <= 9999:
                raise ValueError("year 須為四位數整年")
        elif not isinstance(value, str) or len(value) > 500:
            raise ValueError(f"{key} 須為 500 字元內的書目欄位")


def auxiliary(reference, lookup):
    if reference.get("pmid"):
        pmid = str(reference["pmid"])
        if not re.fullmatch(r"[1-9]\d{0,10}", pmid):
            raise ValueError("PMID 格式錯誤")
        url = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esummary.fcgi?" + urlencode(
            {"db": "pubmed", "id": pmid, "retmode": "json"})
        status, raw, event = lookup.get(url)
        event.update(provider="PubMed", status=status)
        if status == "ok":
            record = raw.get("result", {}).get(pmid, {})
            if str(record.get("uid")) != pmid or not record.get("title"):
                return None, [dict(event, status="invalid-response")]
            event["metadata"] = {"title": record["title"], "authors": [a["name"] for a in record.get("authors", [])],
                                 "year": (record.get("pubdate") or "")[:4], "journal": record.get("fulljournalname"),
                                 "volume": record.get("volume"), "issue": record.get("issue"),
                                 "pages": record.get("pages")}
            discovered = next((clean_doi(value["value"]) for value in record.get("articleids", [])
                               if value.get("idtype") == "doi"), None)
            return discovered, [event]
        return None, [event]
    if reference.get("arxiv"):
        identifier = str(reference["arxiv"])
        if not re.fullmatch(r"(?:\d{4}\.\d{4,5}|[a-z.-]+/\d{7})(?:v[1-9]\d*)?", identifier):
            raise ValueError("arXiv ID 格式錯誤")
        url = "https://export.arxiv.org/api/query?" + urlencode({"id_list": identifier, "max_results": 1})
        status, raw, event = lookup.get(url, is_json=False)
        event.update(provider="arXiv", status=status)
        if status == "ok":
            from defusedxml.ElementTree import fromstring
            ns = {"a": "http://www.w3.org/2005/Atom", "arxiv": "http://arxiv.org/schemas/atom"}
            try:
                node = not_none(fromstring(raw).find("a:entry", ns))
                actual = node.findtext("a:id", "", ns).partition("/abs/")[2]
                if identifier != actual and not re.fullmatch(re.escape(identifier) + r"v\d+", actual):
                    raise ValueError("arXiv ID 不符")
                event["metadata"] = {"title": " ".join(node.findtext("a:title", "", ns).split()),
                                     "authors": [a.findtext("a:name", "", ns) for a in node.findall("a:author", ns)],
                                     "year": node.findtext("a:published", "", ns)[:4]}
                return clean_doi(node.findtext("arxiv:doi", "", ns)), [event]
            except (SyntaxError, ValueError):
                event["status"] = "invalid-response"
        return None, [event]
    return None, []


def not_none(value):
    if value is None:
        raise ValueError("缺少書目紀錄")
    return value


def verify(reference, lookup):
    validate_reference(reference)
    supplied = reference.get("doi")
    doi = clean_doi(supplied)
    support = claim_status(reference)
    event_list = []
    result = {"id": reference.get("id"), "doi": doi, "status": "Unverified", "checks": event_list,
              "claim_support": support}
    if supplied and doi is None:
        return dict(result, status="DOI mismatch", reason="DOI 格式無效")
    if doi is None:
        doi, events = auxiliary(reference, lookup)
        event_list.extend(events)
        if doi is None:
            for event in events:
                if event.get("metadata"):
                    issues, missing = compare_metadata(reference, event["metadata"])
                    if issues or missing:
                        return dict(result, status="Metadata mismatch" if issues else "No DOI",
                                    metadata=event["metadata"], differences=issues, missing=missing)
            return dict(result, status="No DOI", reason="未提供 DOI，仍可依其他識別碼或正式來源查證")
        result["doi"] = doi
        result["doi_origin"] = "PMID / arXiv 記錄"
    encoded = quote(doi, safe="/")
    result["manual_sources"] = {"doi": f"https://doi.org/{encoded}",
                                "openalex": f"https://openalex.org/works?page=1&search={quote(doi, safe='')}"}
    for provider, url, parser in (
        ("Crossref", f"https://api.crossref.org/works/{encoded}", crossref),
        ("DataCite", f"https://api.datacite.org/dois/{encoded}", datacite)
    ):
        status, raw, event = lookup.get(url)
        event_list.append(dict(event, provider=provider, status=status))
        if status != "ok":
            continue
        try:
            value = parser(raw)
            if not value["doi"] or not value["title"]:
                raise ValueError("回應缺識別碼或標題")
        except (TypeError, ValueError, KeyError, AttributeError):
            event_list[-1]["status"] = "invalid-response"
            continue
        issues, missing = compare_metadata(reference, value)
        if value["doi"] != doi:
            status = "DOI mismatch"
        elif value["retracted"]:
            status = "Retracted"
        elif issues:
            status = "Metadata mismatch"
        elif missing or not reference.get("title") or not (reference.get("authors") or reference.get("year")):
            status = "Unverified"
        else:
            status = "Verified"
        return dict(result, status=status, metadata=value, differences=issues, missing=missing, provider=provider)
    if event_list[-2:] and all(event["status"] == "not-found" for event in event_list[-2:]):
        return dict(result, status="Not found", reason="目前兩個已查詢的 DOI 註冊機構無此紀錄")
    return dict(result, reason="離線、查詢失敗、額度耗盡或無相符回應")


def execute(args):
    if args.online and not args.public_bibliography:
        raise ValueError("連線查詢需確認 --public-bibliography，僅傳送公開識別碼")
    items = load(args.input)
    if not isinstance(items, list) or len(items) > 100:
        raise ValueError("單次輸入須為最多 100 筆書目陣列")
    lookup = Lookup(args.online, args.cache, args.workspace)
    results = [verify(item, lookup) for item in items]
    return {"status": "UNVERIFIED" if any(row["status"] in ("Unverified", "No DOI") for row in results) else "PASS",
            "online": args.online, "items": results}


def setup(parser):
    parser.add_argument("input", type=Path)
    parser.add_argument("--online", action="store_true")
    parser.add_argument("--public-bibliography", action="store_true")
    parser.add_argument("--cache", type=Path, help="獨立本機快取目錄，離線亦可讀取")


if __name__ == "__main__":
    raise SystemExit(cli(__doc__, execute, setup))
