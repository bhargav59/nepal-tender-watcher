"""CSV export (formula-injection safe), HTML/.eml digest builder, and optional SMTP delivery."""

from __future__ import annotations

import csv
import html
import smtplib
from email.message import EmailMessage
from pathlib import Path
from typing import Any

from tender_watcher.config import Settings
from tender_watcher.models import DiffResult, Notice, utc_now_iso

CSV_COLUMNS = (
    "uid",
    "source",
    "notice_id",
    "title",
    "organization",
    "published_date",
    "deadline",
    "status",
    "url",
    "first_seen_at",
    "last_seen_at",
    "last_changed_at",
)

_DANGEROUS_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def _safe_csv_cell(value: Any) -> str:
    """Neutralize spreadsheet formula injection when exporting scraped text."""
    text = "" if value is None else str(value)
    if text and text.startswith(_DANGEROUS_PREFIXES):
        return "'" + text
    return text


def export_csv(notices: list[dict[str, Any]], output_path: str | Path) -> Path:
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(CSV_COLUMNS)
        for row in notices:
            writer.writerow([_safe_csv_cell(row.get(col, "")) for col in CSV_COLUMNS])
    return path


def _render_notice_text(notice: Notice, changes: dict[str, tuple[str, str]] | None = None) -> str:
    parts = [f"- [{notice.source.upper()}] {notice.title}"]
    if notice.organization:
        parts.append(f"  Org: {notice.organization}")
    if notice.deadline:
        parts.append(f"  Deadline: {notice.deadline}")
    if notice.status:
        parts.append(f"  Status: {notice.status}")
    if changes:
        diff_line = "; ".join(f"{k}: {old!r} -> {new!r}" for k, (old, new) in changes.items())
        parts.append(f"  Changed: {diff_line}")
    parts.append(f"  URL: {notice.url}")
    return "\n".join(parts)


def build_digest_message(
    diff: DiffResult,
    sender: str = "tender-watcher@localhost",
    recipient: str = "digest@localhost",
) -> EmailMessage:
    generated_at = utc_now_iso()
    subject = (
        f"[Tender Watcher] {diff.source.upper()}: "
        f"{len(diff.new)} new, {len(diff.updated)} updated"
    )

    text_lines = [
        f"Public Tender / Notice Digest ({diff.source.upper()})",
        f"Generated: {generated_at}",
        f"Fetched: {diff.fetched_count} | New: {len(diff.new)} | "
        f"Updated: {len(diff.updated)} | Unchanged: {diff.unchanged_count}",
        "",
    ]
    if diff.new:
        text_lines.append("NEW NOTICES")
        text_lines.extend(_render_notice_text(n) for n in diff.new)
        text_lines.append("")
    if diff.updated:
        text_lines.append("UPDATED NOTICES")
        text_lines.extend(_render_notice_text(n, changes) for n, changes in diff.updated)
        text_lines.append("")
    if not diff.new and not diff.updated:
        text_lines.append("No new or updated notices in this run.")

    html_parts = [
        "<!doctype html><html><head><meta charset='utf-8'>",
        "<style>body{font-family:Georgia,serif;color:#000;background:#fff;margin:24px;}",
        "table{border-collapse:collapse;width:100%;margin-top:12px;}",
        "th,td{border-top:1px solid #000;border-bottom:1px solid #bfbfbf;padding:6px 8px;text-align:left;vertical-align:top;}",
        "th{border-bottom:1px solid #000;}</style></head><body>",
        f"<h2>Public Tender Digest: {html.escape(diff.source.upper())}</h2>",
        f"<p>Generated: {html.escape(generated_at)} | Fetched: {diff.fetched_count} | "
        f"New: {len(diff.new)} | Updated: {len(diff.updated)} | Unchanged: {diff.unchanged_count}</p>",
    ]

    if diff.new:
        html_parts.append("<h3>New Notices</h3><table><thead><tr>"
                          "<th>ID</th><th>Title</th><th>Organization</th><th>Deadline</th><th>Status</th>"
                          "</tr></thead><tbody>")
        for n in diff.new:
            html_parts.append(
                f"<tr><td>{html.escape(n.notice_id)}</td>"
                f"<td><a href='{html.escape(n.url, quote=True)}'>{html.escape(n.title)}</a></td>"
                f"<td>{html.escape(n.organization)}</td>"
                f"<td>{html.escape(n.deadline)}</td>"
                f"<td>{html.escape(n.status)}</td></tr>"
            )
        html_parts.append("</tbody></table>")

    if diff.updated:
        html_parts.append("<h3>Updated Notices</h3><table><thead><tr>"
                          "<th>ID</th><th>Title</th><th>Changes</th><th>Deadline</th><th>Status</th>"
                          "</tr></thead><tbody>")
        for n, changes in diff.updated:
            change_txt = "; ".join(
                f"{html.escape(k)}: {html.escape(old)} &rarr; {html.escape(new)}"
                for k, (old, new) in changes.items()
            )
            html_parts.append(
                f"<tr><td>{html.escape(n.notice_id)}</td>"
                f"<td><a href='{html.escape(n.url, quote=True)}'>{html.escape(n.title)}</a></td>"
                f"<td>{change_txt}</td>"
                f"<td>{html.escape(n.deadline)}</td>"
                f"<td>{html.escape(n.status)}</td></tr>"
            )
        html_parts.append("</tbody></table>")

    if not diff.new and not diff.updated:
        html_parts.append("<p>No new or updated notices in this run.</p>")

    html_parts.append("</body></html>")

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = sender
    msg["To"] = recipient
    msg.set_content("\n".join(text_lines))
    msg.add_alternative("".join(html_parts), subtype="html")
    return msg


def write_digest_files(diff: DiffResult, output_dir: str | Path, settings: Settings | None = None) -> dict[str, Path]:
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    sender = (settings.digest_from if settings and settings.digest_from else "tender-watcher@localhost")
    recipient = (settings.digest_to if settings and settings.digest_to else "digest@localhost")
    msg = build_digest_message(diff, sender=sender, recipient=recipient)

    eml_path = out / f"digest_{diff.source}.eml"
    eml_path.write_bytes(msg.as_bytes())

    html_part = msg.get_body(preferencelist=("html",))
    html_path = out / f"digest_{diff.source}.html"
    html_path.write_text(html_part.get_content() if html_part else "", encoding="utf-8")
    return {"eml": eml_path, "html": html_path}


def send_smtp_digest(diff: DiffResult, settings: Settings) -> bool:
    """Send digest via SMTP when configured; otherwise return False safely."""
    if not settings.smtp_configured:
        return False
    msg = build_digest_message(diff, sender=settings.digest_from, recipient=settings.digest_to)
    with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=20) as client:
        if settings.smtp_use_tls:
            client.starttls()
        if settings.smtp_user and settings.smtp_password:
            client.login(settings.smtp_user, settings.smtp_password)
        client.send_message(msg)
    return True
