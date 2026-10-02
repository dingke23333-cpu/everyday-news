from __future__ import annotations

from datetime import UTC, datetime

from ai_digest.dedupe import article_hashes, canonicalize_url, deduplicate_articles
from ai_digest.models import Article, SentRecord, StateData


def article(title: str, url: str, *, priority: int = 90) -> Article:
    return Article(
        candidate_id=title,
        source_name="Test",
        source_kind="official",
        priority=priority,
        title=title,
        url=url,
        published_at=datetime(2026, 10, 1, tzinfo=UTC),
    )


def test_canonicalize_url_removes_tracking_and_fragment() -> None:
    assert canonicalize_url("HTTPS://Example.COM/post/?utm_source=x&b=2&a=1#part") == (
        "https://example.com/post?a=1&b=2"
    )


def test_deduplicates_similar_titles_and_prefers_priority() -> None:
    low = article("Introducing Model X 2.0!", "https://media.test/x", priority=70)
    high = article("Introducing Model X 2.0", "https://official.test/x", priority=100)
    result = deduplicate_articles([low, high], StateData())
    assert [item.url for item in result] == ["https://official.test/x"]


def test_filters_article_already_in_state() -> None:
    value = article("New SDK", "https://example.com/sdk")
    url_hash, title_hash = article_hashes(value)
    state = StateData(
        entries=[
            SentRecord(
                url_hash=url_hash,
                title_hash=title_hash,
                sent_at=datetime(2026, 10, 1, tzinfo=UTC),
            )
        ]
    )
    assert deduplicate_articles([value], state) == []

