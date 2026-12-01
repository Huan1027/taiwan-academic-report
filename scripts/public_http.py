"""Bounded public API requests with no redirects or credential forwarding."""
import json
import time
from email.utils import parsedate_to_datetime
from datetime import datetime, timezone
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class PublicClient:
    def __init__(self, hosts, interval=1.1, budget=30):
        self.hosts = frozenset(hosts)
        self.opener = build_opener(NoRedirect())
        self.interval = interval
        self.last = 0.0
        self.budget = budget

    def get(self, url, max_bytes=2 * 1024 * 1024):
        parsed = urlsplit(url)
        if parsed.scheme != "https" or parsed.netloc not in self.hosts:
            raise ValueError("公開查詢端點超出允許範圍")
        for attempt in range(2):
            if self.budget <= 0:
                return "request-budget", None
            self.budget -= 1
            time.sleep(max(0, self.interval - (time.monotonic() - self.last)))
            self.last = time.monotonic()
            request = Request(url, headers={"User-Agent": "taiwan-academic-report/1.0"})
            delay = 1
            try:
                with self.opener.open(request, timeout=8) as response:
                    data = response.read(max_bytes + 1)
                return ("ok", data) if len(data) <= max_bytes else ("oversize", None)
            except HTTPError as error:
                status = error.code
                retry_after = error.headers.get("Retry-After")
                error.close()
                if status == 404:
                    return "not-found", None
                if status not in (429, 500, 502, 503, 504) or attempt:
                    return f"http-{status}", None
                if retry_after:
                    try:
                        delay = float(retry_after)
                    except ValueError:
                        try:
                            delay = (parsedate_to_datetime(retry_after) - datetime.now(timezone.utc)).total_seconds()
                        except (ValueError, TypeError, OverflowError):
                            return f"http-{status}", None
                    if not 0 <= delay <= 5:
                        return f"http-{status}", None
            except (URLError, TimeoutError, OSError):
                if attempt:
                    return "network-error", None
            time.sleep(delay)
        return "network-error", None

    def json(self, url, max_bytes=2 * 1024 * 1024):
        status, data = self.get(url, max_bytes)
        if status != "ok":
            return status, None
        try:
            value = json.loads(data)
        except (UnicodeError, ValueError):
            return "invalid-response", None
        return ("ok", value) if isinstance(value, dict) else ("invalid-response", None)
