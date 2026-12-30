import csv

from tender_watcher.db import TenderDatabase
from tender_watcher.exporters import export_csv, write_digest_files
from tender_watcher.models import Notice


def test_export_csv_neutralizes_formula_injection(tmp_path):
    rows = [
        {
            "uid": "fixture:1",
            "source": "fixture",
            "notice_id": "1",
            "title": "=HYPERLINK(\"http://evil.example\")",
            "organization": "+SUM(A1:A2)",
            "published_date": "2026-12-30",
            "deadline": "2027-01-15",
            "status": "Open",
            "url": "https://example.org/1",
            "first_seen_at": "2026-12-30T00:00:00+00:00",
            "last_seen_at": "2026-12-30T00:00:00+00:00",
            "last_changed_at": "2026-12-30T00:00:00+00:00",
        }
    ]
    out = export_csv(rows, tmp_path / "notices.csv")
    with out.open(encoding="utf-8", newline="") as fh:
        parsed = list(csv.DictReader(fh))
    assert parsed[0]["title"].startswith("'=")
    assert parsed[0]["organization"].startswith("'+")


def test_write_digest_files_creates_html_and_eml(tmp_path):
    with TenderDatabase(":memory:") as db:
        n1 = Notice(
            source="fixture",
            notice_id="D-1",
            title="Firewall Upgrade <Phase 1>",
            url="https://example.org/d1",
            organization="Test Agency",
            deadline="2027-01-31",
            status="Open",
        )
        diff = db.apply_notices("fixture", [n1])
    files = write_digest_files(diff, tmp_path)
    assert files["html"].exists()
    assert files["eml"].exists()
    html_text = files["html"].read_text(encoding="utf-8")
    assert "Firewall Upgrade &lt;Phase 1&gt;" in html_text
    assert "1 new" in files["eml"].read_text(encoding="utf-8")
