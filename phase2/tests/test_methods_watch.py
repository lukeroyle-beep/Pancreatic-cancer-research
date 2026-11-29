from hashlib import sha256

import pytest

from pdac import methods_watch as watch
from pdac.common import read


def index_html(chrome="old index boilerplate"):
    links = "".join(
        f'<a data-cite="some {index} > others" HREF="/articles/instance/6936689/bin/{name}">{index}</a>'
        for index, name in enumerate(watch.ATTACHMENTS)
    )
    return (
        f"<html><head><title>{watch.ARTICLE}</title></head><body>{links}"
        f"<span>{chrome}</span></body></html>"
    ).encode()


def response(body=b"", kind="text/html", status=200):
    return {"body": body, "content_type": kind, "status_code": status}


def test_watch_lists_three_types_and_heads_only_the_methods_appendix(tmp_path):
    requests = []

    def fetch(method, url):
        requests.append((method, url))
        return response(index_html()) if method == "GET" else response(kind="application/pdf")

    report = watch.scan(tmp_path, fetch)
    assert report["status"] == "inventory_verified"
    assert report["index_response_sha256"] == sha256(index_html()).hexdigest()
    assert requests == [
        ("GET", watch.INDEX_URL),
        ("HEAD", "https://pmc.ncbi.nlm.nih.gov/articles/instance/6936689/bin/" + watch.METHODS_FILE),
    ]
    assert {item["filename"]: item["classification"] for item in report["inventory"]} == watch.ATTACHMENTS
    assert report["methods_head"]["status"] == "pdf_headers_declared"
    assert report["attachment_bodies_downloaded"] == 0
    assert report["file_rights"] == report["scientific_suitability"] == "unresolved"
    assert read(tmp_path / "methods-watch/latest.json") == report


def test_changed_boilerplate_and_dates_do_not_signal_inventory_change(tmp_path):
    outcomes = [
        response(index_html("retrieved on the first day")), response(kind="application/pdf"),
        response(index_html("retrieved on the second day")), response(kind="application/pdf"),
    ]
    first = watch.scan(tmp_path, lambda *_: outcomes.pop(0))
    second = watch.scan(tmp_path, lambda *_: outcomes.pop(0))
    assert first["index_response_sha256"] != second["index_response_sha256"]
    assert first["semantic_sha256"] == second["semantic_sha256"]
    assert first["changed"] is True and second["changed"] is False


def test_challenge_html_200_preserves_previous_good_and_probes_no_appendix(tmp_path):
    good = watch.scan(tmp_path, lambda method, _: response(index_html()) if method == "GET" else response())
    requests = []

    def challenged(method, url):
        requests.append((method, url))
        return response(b"<title>Checking your browser - reCAPTCHA</title>")

    result = watch.scan(tmp_path, challenged)
    assert requests == [("GET", watch.INDEX_URL)]
    assert result["status"] == "unavailable"
    assert result["reason"] == "provider_browser_challenge"
    assert result["changed"] is False
    assert result["last_good_semantic_sha256"] == good["semantic_sha256"]
    assert read(tmp_path / "methods-watch" / result["last_good_receipt"]) == good


def test_known_listing_excludes_off_origin_same_basename_and_ignores_script():
    appendix = watch.METHODS_FILE
    additions = (
        f'<a href="https://outside.example/articles/instance/6936689/bin/{appendix}">file</a>'
        f'<a href="https://pmc.ncbi.nlm.nih.gov/articles/instance/999/bin/{appendix}">file</a>'
        f'<script>const payload=\'<a href="/articles/{watch.ARTICLE}/bin/{appendix}">file</a>\';</script>'
    )
    assert watch.inventory(index_html(additions)) == watch.inventory(index_html())


@pytest.mark.parametrize("method,filename", [
    ("GET", watch.METHODS_FILE),
    ("GET", "pnas.1911273116.sd01.xlsx"),
    ("HEAD", "pnas.1911273116.sd01.xlsx"),
    ("HEAD", "pnas.1911273116.sd02.pdf"),
])
def test_attachment_request_policy_rejects_data_and_body_fetch(method, filename):
    url = "https://pmc.ncbi.nlm.nih.gov/articles/instance/6936689/bin/" + filename
    with pytest.raises(watch.WatchUnavailable, match="unregistered_methods_watch_request"):
        watch.request(method, url)


def test_reader_disagreement_blocks_inventory(tmp_path, monkeypatch):
    subset = watch.regex_links(index_html().decode("utf-8"))
    subset.pop()
    monkeypatch.setattr(watch, "regex_links", lambda _: subset)
    result = watch.scan(tmp_path, lambda *_: response(index_html()))
    assert result["status"] == "unavailable"
    assert result["reason"] == "independent_index_reader_disagreement"


def test_header_failure_variants_do_not_change_inventory(tmp_path):
    first = watch.scan(tmp_path, lambda method, _: response(index_html()) if method == "GET" else response(status=503))
    second = watch.scan(tmp_path, lambda method, _: response(index_html()) if method == "GET" else response(status=429))
    assert first["methods_head"]["status_code"] == 503
    assert second["methods_head"]["status_code"] == 429
    assert second["status"] == "inventory_verified" and second["changed"] is False
    assert second["semantic_sha256"] == first["semantic_sha256"]


def test_oversized_index_stops_before_attachment_headers(tmp_path):
    requests = []

    def fetch(method, url):
        requests.append((method, url))
        return response(b" " * (watch.MAX_INDEX_BYTES + 1))

    report = watch.scan(tmp_path, fetch)
    assert report["status"] == "unavailable" and report["reason"] == "index_size_limit"
    assert report["index_response_hash_scope"] == "bounded_prefix"
    assert requests == [("GET", watch.INDEX_URL)]
