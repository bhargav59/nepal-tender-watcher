from tender_watcher.db import TenderDatabase
from tender_watcher.models import Notice


def test_db_detects_new_unchanged_and_updated():
    with TenderDatabase(":memory:") as db:
        n1 = Notice(
            source="fixture",
            notice_id="T-1",
            title="Road Maintenance",
            url="http://example.local/t1",
            organization="DoR",
            deadline="2027-01-10",
            status="Open",
        )
        r1 = db.apply_notices("fixture", [n1])
        assert len(r1.new) == 1
        assert len(r1.updated) == 0
        assert r1.unchanged_count == 0

        r2 = db.apply_notices("fixture", [n1])
        assert len(r2.new) == 0
        assert len(r2.updated) == 0
        assert r2.unchanged_count == 1

        n1_ext = Notice(
            source="fixture",
            notice_id="T-1",
            title="Road Maintenance",
            url="http://example.local/t1",
            organization="DoR",
            deadline="2027-01-20",
            status="Extended",
        )
        n2 = Notice(
            source="fixture",
            notice_id="T-2",
            title="Network Switch Procurement",
            url="http://example.local/t2",
            organization="PPMO",
            deadline="2027-02-01",
            status="Open",
        )
        r3 = db.apply_notices("fixture", [n1_ext, n2])
        assert [n.notice_id for n in r3.new] == ["T-2"]
        assert len(r3.updated) == 1
        updated_notice, changes = r3.updated[0]
        assert updated_notice.notice_id == "T-1"
        assert changes["deadline"] == ("2027-01-10", "2027-01-20")
        assert changes["status"] == ("Open", "Extended")
        assert len(db.list_runs()) == 3


def test_dry_run_does_not_mutate_db():
    with TenderDatabase(":memory:") as db:
        n1 = Notice(source="fixture", notice_id="T-9", title="Laptops", url="http://example.local/t9")
        r1 = db.apply_notices("fixture", [n1], dry_run=True)
        assert len(r1.new) == 1
        assert db.list_notices() == []
        assert db.list_runs() == []
