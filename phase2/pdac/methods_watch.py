"""Watch one published attachment index without downloading any attachment."""
from hashlib import sha256
import html
from html.parser import HTMLParser
from pathlib import Path
import re
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from .common import atomic, key_for, read

ARTICLE = "PMC6936689"
DOI = "10.1073/pnas.1911273116"
HOST = "pmc.ncbi.nlm.nih.gov"
INDEX_URL = f"https://{HOST}/articles/{ARTICLE}/"
MAX_INDEX_BYTES = 2_000_000
ATTACHMENTS = {
    "pnas.1911273116.sapp.pdf": "methods_appendix_listing",
    "pnas.1911273116.sd01.xlsx": "supplementary_workbook_listing",
    "pnas.1911273116.sd02.pdf": "supplementary_report_listing",
}
METHODS_FILE = "pnas.1911273116.sapp.pdf"
PMC_PATHS = (f"/articles/{ARTICLE}/bin/", "/articles/instance/6936689/bin/")


class WatchUnavailable(ValueError):
    """The source failed its bounded metadata check."""


def attachment_link(href):
    if not isinstance(href, str) or len(href) > 400:
        return None
    url = urljoin(INDEX_URL, href)
    parts = urlsplit(url)
    if (parts.scheme != "https" or parts.query or parts.fragment
            or (parts.netloc not in (HOST, "cdn.ncbi.nlm.nih.gov"))):
        return None
    name = parts.path.rsplit("/", 1)[-1]
    if name not in ATTACHMENTS:
        return None
    if parts.netloc == HOST and parts.path not in {path + name for path in PMC_PATHS}:
        return None
    if parts.netloc == "cdn.ncbi.nlm.nih.gov" and not re.fullmatch(
            r"/pmc/blobs/[a-f0-9]+/[0-9]+/[a-f0-9]+/" + re.escape(name), parts.path):
        return None
    if parts.netloc == "cdn.ncbi.nlm.nih.gov" and parts.path.split("/")[4] != ARTICLE.removeprefix("PMC"):
        return None
    return name, url


class IndexLinks(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.links = set()

    def handle_starttag(self, tag, attrs):
        if tag != "a":
            return
        values = [value for name, value in attrs if name == "href"]
        if len(values) == 1:
            accept = attachment_link(values[0])
            if accept is not None:
                self.links.add(accept)


def regex_links(document):
    document = re.sub(r"<!--.*?-->|<(script|style)\b[^>]*>.*?</\1\s*>", "", document, flags=re.I | re.S)
    anchors = re.finditer(r"""<a(?=\s)(?:"[^"]*"|'[^']*'|[^'">])*>""", document, flags=re.I | re.S)
    inventory = set()
    attributes = re.compile(r"""([^\s/=<>'"]+)(?:\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s"'=<>\x60]+)))?""")
    for anchor in anchors:
        hrefs = [next((value for value in match.groups()[1:] if value is not None), "")
                 for match in attributes.finditer(anchor.group()[2:-1])
                 if match.group(1).lower() == "href"]
        if len(hrefs) == 1:
            accept = attachment_link(html.unescape(hrefs[0]))
            if accept is not None:
                inventory.add(accept)
    return inventory


def inventory(payload):
    if len(payload) > MAX_INDEX_BYTES:
        raise WatchUnavailable("index_size_limit")
    try:
        document = payload.decode("utf-8")
    except UnicodeDecodeError as error:
        raise WatchUnavailable("index_encoding") from error
    normalized = document.lower()
    challenge = (
        "<title>checking your browser" in normalized
        or "checking your browser before accessing" in normalized
        or "please complete the security check" in normalized
        or "enable javascript and cookies to continue" in normalized
    )
    if challenge:
        raise WatchUnavailable("provider_browser_challenge")
    if DOI not in normalized and ARTICLE.lower() not in normalized:
        raise WatchUnavailable("article_identity_not_established")
    primary = IndexLinks()
    primary.feed(document)
    primary.close()
    verified = regex_links(document)
    if primary.links != verified:
        raise WatchUnavailable("independent_index_reader_disagreement")
    if not verified:
        raise WatchUnavailable("registered_attachment_inventory_absent")
    return [{"filename": name, "classification": ATTACHMENTS[name], "url": url}
            for name, url in sorted(verified)]


def validate_operation(method, url):
    if method == "GET" and url == INDEX_URL:
        return
    link = attachment_link(url)
    if (method == "HEAD" and link is not None and link == (METHODS_FILE, url)
            and urlsplit(url).netloc == HOST):
        return
    raise WatchUnavailable("unregistered_methods_watch_request")


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def request(method, url):
    validate_operation(method, url)
    req = Request(url, method=method, headers={
        "User-Agent": "PDAC-public-metadata/1.0 (local noncommercial research)",
        "Accept": "text/html" if method == "GET" else "application/pdf",
    })
    try:
        with build_opener(NoRedirect).open(req, timeout=10) as response:
            if response.geturl() != url:
                raise WatchUnavailable("unregistered_methods_watch_redirect")
            status = response.status
            content_type = response.headers.get_content_type()
            body = response.read(MAX_INDEX_BYTES + 1) if method == "GET" else b""
    except HTTPError as error:
        status, content_type, body = error.code, error.headers.get_content_type(), b""
        error.close()
    return {"status_code": status, "content_type": content_type, "body": body}


def observe(requester):
    index = requester("GET", INDEX_URL)
    payload = index["body"]
    body_read = index["status_code"] == 200
    result = {
        "index_url": INDEX_URL,
        "status_code": index["status_code"],
        "content_type": index["content_type"],
        "index_response_sha256": sha256(payload).hexdigest() if body_read else None,
        "index_response_bytes": len(payload) if body_read else None,
        "index_response_hash_scope": (
            "not_read" if not body_read else "bounded_prefix" if len(payload) > MAX_INDEX_BYTES else "complete_body"
        ),
    }
    if index["status_code"] != 200:
        return dict(result, status="unavailable", reason="provider_http_status")
    if index["content_type"] not in ("text/html", "application/xhtml+xml"):
        return dict(result, status="unavailable", reason="unexpected_index_content_type")
    try:
        attachments = inventory(payload)
    except WatchUnavailable as error:
        return dict(result, status="unavailable", reason=str(error))
    result.update(status="inventory_verified", inventory=attachments)
    appendix = next((item["url"] for item in attachments if item["filename"] == METHODS_FILE
                     and urlsplit(item["url"]).netloc == HOST), None)
    if appendix is not None:
        validate_operation("HEAD", appendix)
        try:
            reply = requester("HEAD", appendix)
            pdf_headers = reply["status_code"] == 200 and reply["content_type"] == "application/pdf"
            result["methods_head"] = {
                "url": appendix, "status_code": reply["status_code"], "content_type": reply["content_type"],
                "status": "pdf_headers_declared" if pdf_headers else "unavailable",
            }
        except (URLError, OSError, WatchUnavailable) as error:
            result["methods_head"] = {"url": appendix, "status": "unavailable", "reason": type(error).__name__}
    else:
        result["methods_head"] = {"status": "unavailable", "reason": "approved_appendix_locator_absent"}
    result["semantic_sha256"] = key_for({
        "attachments": attachments,
        "methods_pdf_header_status": result["methods_head"]["status"],
    })
    return result


def scan(root, requester=request):
    folder = Path(root) / "methods-watch"
    latest = folder / "latest.json"
    previous = read(latest) if latest.is_file() else {}
    started = time.time_ns()
    try:
        observation = observe(requester)
    except (URLError, OSError, WatchUnavailable) as error:
        observation = {"status": "unavailable", "reason": type(error).__name__, "index_url": INDEX_URL}
    good = observation["status"] == "inventory_verified"
    changed = good and observation["semantic_sha256"] != previous.get("last_good_semantic_sha256")
    receipt = {
        **observation,
        "source_id": ARTICLE,
        "stream": "PCR-004",
        "observed_utc_epoch_ns": started,
        "changed": changed,
        "last_good_semantic_sha256": observation["semantic_sha256"] if good else previous.get("last_good_semantic_sha256"),
        "last_good_receipt": f"{started}.json" if good else previous.get("last_good_receipt"),
        "file_rights": "unresolved",
        "scientific_suitability": "unresolved",
        "attachment_bodies_downloaded": 0,
        "next_action": "Review any changed appendix locator and obtain terms before opening the appendix.",
    }
    atomic(folder / f"{started}.json", receipt)
    atomic(latest, receipt)
    return receipt
