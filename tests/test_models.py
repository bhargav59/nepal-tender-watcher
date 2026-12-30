from tender_watcher.models import Notice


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
