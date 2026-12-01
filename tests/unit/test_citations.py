import os

import pytest

from verify_citations import Lookup, verify


DOI = "10.5555/academic-test"
REF = {"doi": DOI, "title": "Synthetic Reference", "authors": ["A Balan"], "year": 2022,
       "journal": "Synthetic Journal", "volume": "4", "issue": "3", "pages": "12–14", "article_number": "42"}
CROSSREF = {"message": {"DOI": DOI, "title": ["Synthetic Reference"], "author": [{"given": "A", "family": "Balan"}],
                       "published": {"date-parts": [[2022, 1, 1]]}, "container-title": ["Synthetic Journal"],
                       "volume": "4", "issue": "3", "page": "12-14", "article-number": "42"}}


class Mock:
    def __init__(self, *results):
        self.results = iter(results)

    def get(self, url, **opts):
        status, value = next(self.results)
        return status, value, {"endpoint": url, "cached": False, "checked_at": "test"}


def test_verified_does_not_imply_claim_support():
    outcome = verify(REF, Mock(("ok", CROSSREF)))
    assert outcome["status"] == "Verified"
    assert outcome["claim_support"]["status"] == "Unverified"


@pytest.mark.parametrize(("state", "response", "want"), [
    ("ok", {"message": {**CROSSREF["message"], "issue": "2"}}, "Metadata mismatch"),
    ("ok", {"message": {**CROSSREF["message"], "DOI": "10.5555/other"}}, "DOI mismatch"),
    ("ok", {"message": {**CROSSREF["message"], "update-to": [{"type": "retraction"}]}}, "Retracted"),
    ("network-error", None, "Unverified"),
    ("not-found", None, "Not found"),
    ("ok", {"message": {"title": ["Not enough fields"]}}, "Unverified"),
])
def test_statuses(state, response, want):
    assert verify(REF, Mock((state, response), ("not-found", None)))["status"] == want


def test_no_doi_or_explicit_claim_assessment():
    plain = {"title": "Synthetic"}
    assert verify(plain, Mock())["status"] == "No DOI"
    plain["claim_review"] = {"scope": "abstract", "status": "Unsupported claim", "claim": "Broad claim",
                             "location": "Abstract p. 1", "source": "Case fixture", "reason": "Different population"}
    assert verify(plain, Mock())["claim_support"]["status"] == "Unsupported claim"


def test_datacite_and_cache_offline(tmp_path, monkeypatch):
    lookup = Lookup(True, "cache", tmp_path)
    catalog = {"data": {"attributes": {"doi": DOI, "titles": [{"title": REF["title"]}],
                           "creators": [{"givenName": "A", "familyName": "Balan"}], "publicationYear": 2022,
                           "container": {"title": "Synthetic Journal", "volume": "4", "issue": "3",
                                         "firstPage": "12", "lastPage": "14", "identifier": "42",
                                         "identifierType": "Article number"}}}}
    monkeypatch.setattr(lookup.client, "json", lambda url: ("not-found", None) if "crossref" in url else ("ok", catalog))
    first = verify(REF, lookup)
    cached = verify(REF, Lookup(False, "cache", tmp_path))
    assert first["status"] == cached["status"] == "Verified"
    assert first["provider"] == "DataCite" and cached["checks"][-1]["cached"]


@pytest.mark.live
@pytest.mark.skipif(os.getenv("ACADEMIC_REPORT_LIVE") != "1", reason="選配公開網路測試")
def test_public_crossref():
    outcome = verify({"doi": "10.1038/171737a0", "title": "Molecular Structure of Nucleic Acids",
                      "year": 1953}, Lookup(True, None, "."))
    assert outcome["provider"] == "Crossref"
    assert outcome["status"] in {"Verified", "Metadata mismatch"}
    assert outcome["metadata"]["year"] == 1953
