"""Command-line interface for nepal-tender-watcher."""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from tender_watcher.adapters import ADAPTERS
from tender_watcher.browser import capture_failure_artifacts, chrome_driver
from tender_watcher.config import Settings
from tender_watcher.db import TenderDatabase
from tender_watcher.exporters import export_csv, send_smtp_digest, write_digest_files
from tender_watcher.robots import check_robots

logger = logging.getLogger("tender_watcher")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="tender-watcher",
        description="Watch public procurement notices with Selenium 4, diff via SQLite, and export CSV/email digests.",
    )
    parser.add_argument("--env-file", default=".env", help="Path to optional .env file")
    parser.add_argument("--verbose", action="store_true", help="Enable debug logging")

    sub = parser.add_subparsers(dest="command", required=True)

    run_p = sub.add_parser("run", help="Scrape a source, diff against SQLite, export CSV & digest")
    run_p.add_argument("--source", choices=sorted(ADAPTERS.keys()), required=True)
    run_p.add_argument("--url", default=None, help="Override the adapter's default target URL")
    run_p.add_argument("--db", default=None, help="Override SQLite database path")
    run_p.add_argument("--output-dir", default=None, help="Override output directory for CSV/digest")
    run_p.add_argument("--headed", action="store_true", help="Run visible Chrome instead of headless")
    run_p.add_argument("--dry-run", action="store_true", help="Compute diff without modifying SQLite")
    run_p.add_argument("--send-email", action="store_true", help="Send SMTP digest if configured in .env")
    run_p.add_argument("--no-robots", action="store_true", help="Skip robots.txt check (local tests only)")

    csv_p = sub.add_parser("export-csv", help="Export stored notices from SQLite to CSV")
    csv_p.add_argument("--source", default=None, help="Optional source filter")
    csv_p.add_argument("--db", default=None)
    csv_p.add_argument("--out", default="output/notices.csv")

    hist_p = sub.add_parser("history", help="Show recent watcher run history")
    hist_p.add_argument("--db", default=None)
    hist_p.add_argument("--limit", type=int, default=10)

    rob_p = sub.add_parser("check-robots", help="Check robots.txt rules for a target URL")
    rob_p.add_argument("url")

    return parser


def cmd_run(args: argparse.Namespace, settings: Settings) -> int:
    db_path = Path(args.db) if args.db else settings.db_path
    out_dir = Path(args.output_dir) if args.output_dir else settings.output_dir
    headless = False if args.headed else settings.headless
    adapter = ADAPTERS[args.source](target_url=args.url)

    with TenderDatabase(db_path) as db:
        run_id = None if args.dry_run else db.start_run(adapter.name)
        try:
            with chrome_driver(
                headless=headless,
                user_agent=settings.user_agent,
                page_load_timeout=max(settings.timeout_seconds + 25, 45),
            ) as driver:
                try:
                    notices = adapter.fetch(
                        driver,
                        user_agent=settings.user_agent,
                        timeout=settings.timeout_seconds,
                        default_crawl_delay=settings.default_crawl_delay,
                        respect_robots=not args.no_robots,
                    )
                except Exception:
                    saved = capture_failure_artifacts(driver, out_dir / "errors", prefix=adapter.name)
                    if saved:
                        logger.error("Saved failure artifacts: %s", {k: str(v) for k, v in saved.items()})
                    raise
        except Exception as exc:
            if run_id is not None:
                db.fail_run(run_id, str(exc))
            logger.error("Run failed for %s: %s", adapter.name, exc)
            return 1

        diff = db.apply_notices(adapter.name, notices, run_id=run_id, dry_run=args.dry_run)
        csv_path = export_csv(db.list_notices(source=adapter.name), out_dir / f"notices_{adapter.name}.csv")
        digest_files = write_digest_files(diff, out_dir, settings=settings)

        sent = False
        if args.send_email:
            sent = send_smtp_digest(diff, settings)

        print(
            f"[{adapter.name}] fetched={diff.fetched_count} new={len(diff.new)} "
            f"updated={len(diff.updated)} unchanged={diff.unchanged_count} dry_run={args.dry_run}"
        )
        print(f"CSV:    {csv_path}")
        print(f"Digest: {digest_files['html']} (email_sent={sent})")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(levelname)s %(name)s: %(message)s",
    )
    settings = Settings.from_env(args.env_file)

    if args.command == "run":
        return cmd_run(args, settings)
    if args.command == "export-csv":
        db_path = Path(args.db) if args.db else settings.db_path
        with TenderDatabase(db_path) as db:
            out = export_csv(db.list_notices(source=args.source), args.out)
        print(f"Exported CSV to {out}")
        return 0
    if args.command == "history":
        db_path = Path(args.db) if args.db else settings.db_path
        with TenderDatabase(db_path) as db:
            for r in db.list_runs(limit=args.limit):
                print(
                    f"#{r['id']} {r['source']} [{r['status']}] "
                    f"fetched={r['fetched_count']} new={r['new_count']} "
                    f"updated={r['updated_count']} unchanged={r['unchanged_count']} "
                    f"started={r['started_at']}"
                )
        return 0
    if args.command == "check-robots":
        res = check_robots(args.url, user_agent=settings.user_agent)
        print(
            f"url={res.url} allowed={res.allowed} crawl_delay={res.crawl_delay} "
            f"reachable={res.reachable} note={res.note}"
        )
        return 0 if res.allowed else 2

    return 1


if __name__ == "__main__":
    sys.exit(main())
