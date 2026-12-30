"""robots.txt compliance guard and crawl-delay enforcement."""

from __future__ import annotations

import logging
import urllib.error
import urllib.parse
import urllib.request
import urllib.robotparser
from dataclasses import dataclass

logger = logging.getLogger(__name__)


class RobotsDisallowedError(RuntimeError):
    """Raised when a target URL is disallowed by the site's robots.txt."""


@dataclass(frozen=True)
class RobotsCheck:
    url: str
    robots_url: str
    allowed: bool
    crawl_delay: float | None
    reachable: bool
    note: str = ""


def _robots_url_for(url: str) -> str:
    parsed = urllib.parse.urlsplit(url)
    if parsed.scheme not in {"http", "https"}:
        raise ValueError(f"Unsupported URL scheme for robots.txt check: {url}")
    return f"{parsed.scheme}://{parsed.netloc}/robots.txt"


def check_robots(
    url: str,
    user_agent: str,
    timeout: int = 10,
    robots_text_override: str | None = None,
) -> RobotsCheck:
    """Fetch and evaluate robots.txt for ``url``.

    When ``robots_text_override`` is supplied, no network request is made (useful
    for deterministic unit tests).
    """
    parsed = urllib.parse.urlsplit(url)
    # Local loopback fixtures are explicitly allowed in tests.
    if robots_text_override is None and parsed.hostname in {"127.0.0.1", "localhost"}:
        return RobotsCheck(
            url=url,
            robots_url=_robots_url_for(url),
            allowed=True,
            crawl_delay=0.0,
            reachable=False,
            note="localhost test target",
        )

    robots_url = _robots_url_for(url)
    parser = urllib.robotparser.RobotFileParser()
    parser.set_url(robots_url)

    if robots_text_override is not None:
        parser.parse(robots_text_override.splitlines())
        delay = parser.crawl_delay(user_agent)
        if delay is None:
            delay = parser.crawl_delay("*")
        return RobotsCheck(
            url=url,
            robots_url=robots_url,
            allowed=parser.can_fetch(user_agent, url),
            crawl_delay=float(delay) if delay is not None else None,
            reachable=True,
        )

    req = urllib.request.Request(robots_url, headers={"User-Agent": user_agent})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            status = getattr(resp, "status", 200)
            body = resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        if exc.code in {404, 410}:
            return RobotsCheck(
                url=url,
                robots_url=robots_url,
                allowed=True,
                crawl_delay=None,
                reachable=False,
                note=f"robots.txt returned HTTP {exc.code}; treating as no restrictions",
            )
        logger.warning("robots.txt fetch returned HTTP %s for %s", exc.code, robots_url)
        return RobotsCheck(
            url=url,
            robots_url=robots_url,
            allowed=False,
            crawl_delay=None,
            reachable=False,
            note=f"robots.txt returned HTTP {exc.code}; failing closed",
        )
    except Exception as exc:  # pragma: no cover - network edge case
        logger.warning("Could not fetch %s: %s", robots_url, exc)
        return RobotsCheck(
            url=url,
            robots_url=robots_url,
            allowed=False,
            crawl_delay=None,
            reachable=False,
            note=f"robots.txt unreachable ({exc}); failing closed",
        )

    if status >= 400:
        return RobotsCheck(
            url=url,
            robots_url=robots_url,
            allowed=False,
            crawl_delay=None,
            reachable=False,
            note=f"robots.txt returned HTTP {status}; failing closed",
        )

    parser.parse(body.splitlines())
    delay = parser.crawl_delay(user_agent)
    if delay is None:
        delay = parser.crawl_delay("*")
    return RobotsCheck(
        url=url,
        robots_url=robots_url,
        allowed=parser.can_fetch(user_agent, url),
        crawl_delay=float(delay) if delay is not None else None,
        reachable=True,
    )


def ensure_allowed(url: str, user_agent: str, timeout: int = 10) -> RobotsCheck:
    """Raise :class:`RobotsDisallowedError` when ``url`` is not permitted."""
    result = check_robots(url, user_agent=user_agent, timeout=timeout)
    if not result.allowed:
        reason = result.note or f"Disallowed by {result.robots_url}"
        raise RobotsDisallowedError(f"Blocked by robots.txt for {url}: {reason}")
    return result
