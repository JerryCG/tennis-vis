"""The downloader is tested against a local server, never the real sources."""

import http.client
import http.server
import os
import threading
import urllib.error

import pytest

from tennisvis.pipeline import fetch

STAMP = "Wed, 09 Dec 2026 22:05:28 GMT"


@pytest.fixture
def server():
    class Handler(http.server.BaseHTTPRequestHandler):
        hits = []

        def do_GET(self):
            self.hits.append(self.path)
            code = {"/gone.csv": 404, "/refused.csv": 403}.get(self.path, 200)
            if code == 200 and self.headers.get("If-Modified-Since") == STAMP:
                code = 304
            self.send_response(code)
            body = b"" if code != 200 else b"PAR1 lists PAR1" if self.path == "/undated" else b"a,b\n1,2\n"
            if code == 200 and self.path != "/undated":
                self.send_header("Last-Modified", STAMP)
            if code != 304:
                self.send_header("Content-Length", str(len(body) + (5 if self.path == "/short.csv" else 0)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    s = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{s.server_port}", Handler.hits
    s.shutdown()


def test_second_download_is_skipped_when_unchanged(server, tmp_path):
    url, _ = server
    dest = tmp_path / "sub" / "x.csv"
    assert fetch.download(f"{url}/x.csv", dest) == "updated"
    assert dest.read_bytes() == b"a,b\n1,2\n"
    assert fetch.download(f"{url}/x.csv", dest) == "unchanged"


def test_new_ranking_lists_are_news_and_old_ones_are_not(server, tmp_path, monkeypatch):
    """GitHub names no date. If it does not answer, the lists at hand stay, and the results are looked for all the same."""
    url, hits = server
    monkeypatch.setattr(fetch.time, "sleep", lambda s: None)
    monkeypatch.setattr(fetch, "PUBLISHED", tmp_path / "published.parquet")
    monkeypatch.setattr(fetch, "PUBLISHED_URL", f"{url}/undated")
    before = fetch.state()
    fetch.fetch_lists()
    assert fetch.PUBLISHED.read_bytes() == b"PAR1 lists PAR1" and fetch.state() != before
    os.utime(fetch.PUBLISHED, (1e9, 1e9))
    before = fetch.state()
    fetch.fetch_lists()
    for bad in (f"{url}/gone.csv", f"{url}/refused.csv", f"{url}/another.file", "http://127.0.0.1:9/"):
        monkeypatch.setattr(fetch, "PUBLISHED_URL", bad)
        fetch.fetch_lists()
    assert fetch.state() == before and hits.count("/undated") == 2


def test_missing_file_is_reported_and_leaves_old_copy(server, tmp_path):
    dest = tmp_path / "gone.csv"
    dest.write_text("old")
    assert fetch.download(f"{server[0]}/gone.csv", dest) == "missing"
    assert dest.read_text() == "old"


def test_refusal_is_not_retried(server, tmp_path):
    url, hits = server
    with pytest.raises(urllib.error.HTTPError):
        fetch.download(f"{url}/refused.csv", tmp_path / "r.csv")
    assert hits.count("/refused.csv") == 1


def test_truncated_download_is_retried_and_never_replaces_the_file(server, tmp_path, monkeypatch):
    monkeypatch.setattr(fetch.time, "sleep", lambda s: None)
    dest = tmp_path / "short.csv"
    dest.write_text("old")
    url, hits = server
    hits.clear()
    with pytest.raises((OSError, http.client.HTTPException)):
        fetch.download(f"{url}/short.csv", dest, timeout=5)
    assert hits.count("/short.csv") == 3
    assert dest.read_text() == "old" and not list(tmp_path.glob("*.part"))
