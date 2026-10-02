from __future__ import annotations

from datetime import UTC, datetime

import httpx
import pytest

from ai_digest.extractor import _extract_one
from ai_digest.models import Article


class FailingClient:
    async def get(self, url: str):
        raise httpx.ConnectTimeout("timeout")


@pytest.mark.asyncio
async def test_extraction_timeout_falls_back_to_rss_summary(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def no_sleep(seconds: float) -> None:
        return None

    monkeypatch.setattr("ai_digest.extractor.asyncio.sleep", no_sleep)
    article = Article(
        candidate_id="a1",
        source_name="Test",
        source_kind="official",
        priority=100,
        title="Title",
        url="https://example.com/article",
        published_at=datetime(2026, 10, 2, tzinfo=UTC),
        summary="<p>RSS <strong>summary</strong></p>",
    )
    result = await _extract_one(
        FailingClient(),
        __import__("asyncio").Semaphore(1),
        article,
        max_chars=100,
    )
    assert result.content == "RSS summary"
