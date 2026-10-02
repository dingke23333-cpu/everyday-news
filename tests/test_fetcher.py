from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from ai_digest.fetcher import parse_feed
from ai_digest.models import SourceConfig

SOURCE = SourceConfig(
    name="Fixture",
    url="https://example.com/feed.xml",
    kind="official",
    priority=100,
    max_items=10,
)


def test_parse_rss_filters_old_entries() -> None:
    now = datetime(2026, 10, 2, 0, 0, tzinfo=UTC)
    payload = b"""<?xml version="1.0"?>
    <rss version="2.0"><channel><title>Fixture</title>
      <item><title>Fresh</title><link>https://example.com/fresh</link>
        <pubDate>Thu, 01 Oct 2026 12:00:00 GMT</pubDate><description>New</description></item>
      <item><title>Old</title><link>https://example.com/old</link>
        <pubDate>Mon, 28 Sep 2026 12:00:00 GMT</pubDate></item>
    </channel></rss>"""
    result = parse_feed(payload, SOURCE, fetched_at=now, cutoff=now - timedelta(hours=30))
    assert [item.title for item in result] == ["Fresh"]


def test_missing_date_uses_fetch_time() -> None:
    now = datetime(2026, 10, 2, tzinfo=UTC)
    payload = b"""<rss version="2.0"><channel><title>X</title>
    <item><title>No date</title><link>https://example.com/no-date</link></item>
    </channel></rss>"""
    result = parse_feed(payload, SOURCE, fetched_at=now, cutoff=now - timedelta(hours=30))
    assert result[0].published_at == now


def test_malformed_empty_feed_raises() -> None:
    now = datetime(2026, 10, 2, tzinfo=UTC)
    with pytest.raises(ValueError, match="无法解析"):
        parse_feed(b"<not-closed", SOURCE, fetched_at=now, cutoff=now - timedelta(hours=30))

