# Nepal Tender Watcher

[![CI](https://github.com/bhargav59/nepal-tender-watcher/actions/workflows/ci.yml/badge.svg)](https://github.com/bhargav59/nepal-tender-watcher/actions/workflows/ci.yml)

A Python and Selenium 4 watcher for public procurement notices in Nepal. It checks `robots.txt` before loading any page, stops immediately if a CAPTCHA or anti-bot gate appears, diffs scraped notices against SQLite, and writes a CSV report plus an HTML and `.eml` email digest.

## What it does

- **Respects `robots.txt` and crawl delays:** Reads the target site's `robots.txt` via `urllib.robotparser`, refuses disallowed paths, and fails closed when `robots.txt` returns an unexpected HTTP error.
- **No CAPTCHA bypass:** Aborts cleanly with `CaptchaDetectedError` if the page shows a reCAPTCHA, hCaptcha, Turnstile, or similar check, and saves screenshot, HTML, and browser console logs for debugging.
- **Handles JS-rendered pages with Selenium 4:** Uses headless Chrome via Selenium Manager with explicit `WebDriverWait` conditions (no `sleep`-based waits for DOM loading).
- **Tracks changes in SQLite:** Classifies each notice as `new`, `updated` (with field-level diffs such as deadline or status changes), or `unchanged`, and records every run in a `runs` audit table.
- **Safe exports and digests:** Escapes leading formula characters (`=`, `+`, `-`, `@`) in CSV exports, escapes HTML in email digests, and writes local `.html` and `.eml` previews by default. SMTP delivery is optional via `.env`.

## Supported sources

| Adapter | Target | Notes |
|---|---|---|
| `ppmo` | `https://ppmo.gov.np/` | Public Procurement Monitoring Office notices (`robots.txt` sets `Crawl-delay: 10`) |
| `bolpatra` | `https://bolpatra.gov.np/projects` | Client-side React SPA for public projects only (never touches disallowed `/api`, `/auth`, `/dashboard`, or `/login`) |
| `fixture` | Local HTML file/server | Used by automated Selenium E2E tests and offline demos |

## Architecture

```text
CLI (tender-watcher)
  -> robots.txt guard (allow/deny + Crawl-delay)
  -> Selenium 4 headless Chrome (explicit waits + CAPTCHA abort)
  -> Source Adapter (ppmo | bolpatra | fixture)
  -> SQLite diff engine (new / updated / unchanged + run audit log)
  -> Outputs: CSV (formula-safe) + HTML/.eml digest (+ optional SMTP)
```

## Quick start

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env
```

Check `robots.txt` for a live site:

```bash
tender-watcher check-robots https://ppmo.gov.np/
tender-watcher check-robots https://bolpatra.gov.np/projects
```

Run against a live public source:

```bash
tender-watcher run --source ppmo
tender-watcher run --source bolpatra
tender-watcher history
```

Run the test suite (unit tests plus real headless Chrome Selenium E2E tests against a local HTTP fixture server):

```bash
ruff check src tests
pytest
```

## Docker

```bash
docker build -t nepal-tender-watcher .
docker run --rm -v "$(pwd)/data:/app/data" -v "$(pwd)/output:/app/output" nepal-tender-watcher run --source ppmo
```

## Configuration

Copy `.env.example` to `.env`. Leave SMTP variables blank to generate local `.html` and `.eml` digest files only. Never commit `.env`.

## Ethics and legal notice

This tool only reads public notice pages permitted by each site's `robots.txt`. It never logs into accounts, accesses private APIs, or attempts to solve or bypass CAPTCHAs and anti-bot systems. Always confirm the target site's current terms of service before scheduling automated runs.

## License

MIT
