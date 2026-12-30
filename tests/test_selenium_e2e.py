"""Real headless Chrome Selenium 4 end-to-end tests against a local fixture server."""

from __future__ import annotations

import functools
import http.server
import threading
from pathlib import Path

import pytest

from tender_watcher.adapters import CaptchaDetectedError, FixtureAdapter
from tender_watcher.browser import capture_failure_artifacts, chrome_driver
from tender_watcher.db import TenderDatabase
from tender_watcher.exporters import export_csv, write_digest_files


def _render_page(rows: list[tuple[str, str, str, str, str, str]], extra_html: str = "") -> str:
    body_rows = "\n".join(
        f'<tr data-id="{nid}">'
        f'<td class="title"><a href="/detail/{nid}">{title}</a></td>'
        f'<td class="org">{org}</td>'
        f'<td class="published">{pub}</td>'
        f'<td class="deadline">{deadline}</td>'
        f'<td class="status">{status}</td>'
        f"</tr>"
        for nid, title, org, pub, deadline, status in rows
    )
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>Public Notices Fixture</title></head>
<body>
  <h1>Public Procurement Notices</h1>
  {extra_html}
  <table id="notices">
    <thead><tr><th>Title</th><th>Org</th><th>Published</th><th>Deadline</th><th>Status</th></tr></thead>
    <tbody>{body_rows}</tbody>
  </table>
</body></html>"""


@pytest.fixture()
def fixture_server(tmp_path: Path):
    root = tmp_path / "www"
    root.mkdir()
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(root))

    class QuietHandler(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, directory=str(root), **kwargs)

        def end_headers(self):
            self.send_header("Cache-Control", "no-store")
            super().end_headers()

        def log_message(self, format, *args):  # noqa: A002
            pass

    _ = handler
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), QuietHandler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield root, f"http://127.0.0.1:{port}"
    finally:
        server.shutdown()
        server.server_close()


@pytest.mark.e2e
def test_selenium_full_lifecycle_diff_csv_and_digest(fixture_server, tmp_path: Path):
    root, base_url = fixture_server
    page = root / "notices.html"
    db_path = tmp_path / "tenders.db"
    out_dir = tmp_path / "out"

    # Run 1: two initial notices
    page.write_text(
        _render_page(
            [
                ("IFB-01", "Campus Wi-Fi Upgrade", "Tribhuvan University", "2026-12-28", "2027-01-15", "Open"),
                ("IFB-02", "Backup Power Inverter", "NEA", "2026-12-29", "2027-01-20", "Open"),
            ]
        ),
        encoding="utf-8",
    )
    adapter = FixtureAdapter(target_url=f"{base_url}/notices.html")

    with TenderDatabase(db_path) as db, chrome_driver(headless=True) as driver:
        n1 = adapter.fetch(driver, user_agent="TestBot/1.0", respect_robots=False)
        d1 = db.apply_notices("fixture", n1)
        assert len(d1.new) == 2
        assert len(d1.updated) == 0

        # Run 2: same page -> all unchanged
        n2 = adapter.fetch(driver, user_agent="TestBot/1.0", respect_robots=False)
        d2 = db.apply_notices("fixture", n2)
        assert d2.unchanged_count == 2
        assert d2.changed_count == 0

        # Run 3: IFB-01 deadline extended + IFB-03 newly published
        page.write_text(
            _render_page(
                [
                    ("IFB-01", "Campus Wi-Fi Upgrade", "Tribhuvan University", "2026-12-28", "2027-01-25", "Extended"),
                    ("IFB-02", "Backup Power Inverter", "NEA", "2026-12-29", "2027-01-20", "Open"),
                    ("IFB-03", "Core Router Supply", "NTC", "2026-12-30", "2027-02-05", "Open"),
                ]
            ),
            encoding="utf-8",
        )
        n3 = adapter.fetch(driver, user_agent="TestBot/1.0", respect_robots=False)
        d3 = db.apply_notices("fixture", n3)
        assert [x.notice_id for x in d3.new] == ["IFB-03"]
        assert len(d3.updated) == 1
        assert d3.unchanged_count == 1

        csv_path = export_csv(db.list_notices("fixture"), out_dir / "notices.csv")
        digest = write_digest_files(d3, out_dir)
        assert csv_path.exists()
        assert "Core Router Supply" in csv_path.read_text(encoding="utf-8")
        assert "Extended" in digest["html"].read_text(encoding="utf-8")


@pytest.mark.e2e
def test_captcha_page_aborts_and_saves_diagnostics(fixture_server, tmp_path: Path):
    root, base_url = fixture_server
    (root / "blocked.html").write_text(
        _render_page([], extra_html='<div class="g-recaptcha">Verify you are human</div>'),
        encoding="utf-8",
    )
    adapter = FixtureAdapter(target_url=f"{base_url}/blocked.html")

    with chrome_driver(headless=True) as driver:
        with pytest.raises(CaptchaDetectedError):
            adapter.fetch(driver, user_agent="TestBot/1.0", respect_robots=False)
        saved = capture_failure_artifacts(driver, tmp_path / "errors", prefix="captcha")
        assert "screenshot" in saved and saved["screenshot"].exists()
        assert "html" in saved and saved["html"].exists()
