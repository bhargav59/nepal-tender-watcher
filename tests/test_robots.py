from tender_watcher.robots import check_robots


def test_robots_allows_public_path_and_reads_crawl_delay():
    robots_txt = """
    User-agent: *
    Crawl-delay: 10
    Disallow: /dashboard
    Disallow: /api
    """
    allowed = check_robots(
        "https://example.gov.np/projects",
        user_agent="NepalTenderWatcher/1.0",
        robots_text_override=robots_txt,
    )
    assert allowed.allowed is True
    assert allowed.crawl_delay == 10.0

    blocked = check_robots(
        "https://example.gov.np/api/tenders",
        user_agent="NepalTenderWatcher/1.0",
        robots_text_override=robots_txt,
    )
    assert blocked.allowed is False
