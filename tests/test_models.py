from tender_watcher.config import Settings
from tender_watcher.models import Notice


def test_settings_handles_empty_env_vars(monkeypatch):
    monkeypatch.setenv("SMTP_PORT", "")
    monkeypatch.setenv("TENDER_TIMEOUT_SECONDS", "")
    monkeypatch.setenv("TENDER_DEFAULT_CRAWL_DELAY", "  ")
    settings = Settings.from_env(env_file=None)
    assert settings.smtp_port == 587
    assert settings.timeout_seconds == 20
    assert settings.default_crawl_delay == 5.0
    assert settings.smtp_configured is False


def test_notice_normalizes_whitespace_and_hashes():
    a = Notice(
        source="PPMO",
        notice_id="N-001",
        title="  Supply   of  Servers  ",
        url="https://example.org/n/1",
        organization="  Ministry   of  Finance ",
        deadline="2027-01-15",
    )
    b = Notice(
        source="ppmo",
        notice_id="N-001",
        title="Supply of Servers",
        url="https://example.org/n/1",
        organization="Ministry of Finance",
        deadline="2027-01-15",
    )
    assert a.uid == "ppmo:N-001"
    assert a.raw_hash == b.raw_hash


def test_notice_generates_stable_fallback_id():
    a = Notice(source="ppmo", notice_id="", title="Tender A", url="https://example.org/a")
    b = Notice(source="ppmo", notice_id="", title="Tender A", url="https://example.org/a")
    assert a.notice_id == b.notice_id
    assert len(a.notice_id) == 16
