from __future__ import annotations

import asyncio
import calendar
import logging
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from time import struct_time
from typing import Any

import feedparser
import httpx

from ai_digest.dedupe import canonicalize_url, stable_hash
from ai_digest.models import AppConfig, Article, SourceConfig

LOGGER = logging.getLogger(__name__)
USER_AGENT = "ai-digest/0.1 (+personal RSS reader)"


@dataclass
class FeedFetchResult:
    source: SourceConfig
    articles: list[Article]
    error: str | None = None


@dataclass
class FetchBatch:
    articles: list[Article]
    healthy_sources: int
    failed_sources: list[str]


def _parsed_datetime(entry: Any, fallback: datetime) -> datetime:
    parsed: struct_time | None = entry.get("published_parsed") or entry.get("updated_parsed")
    if parsed:
        return datetime.fromtimestamp(calendar.timegm(parsed), tz=UTC)
    return fallback.astimezone(UTC)


def parse_feed(
    payload: bytes,
    source: SourceConfig,
    *,
    fetched_at: datetime,
    cutoff: datetime,
) -> list[Article]:
    parsed = feedparser.parse(payload)
    if parsed.bozo and not parsed.entries:
        raise ValueError(f"无法解析订阅: {parsed.bozo_exception}")

    articles: list[Article] = []
    for entry in parsed.entries[: source.max_items]:
        title = str(entry.get("title", "")).strip()
        link = str(entry.get("link", "")).strip()
        if not title or not link:
            continue
        published_at = _parsed_datetime(entry, fetched_at)
        if published_at < cutoff:
            continue
        summary = str(entry.get("summary", entry.get("description", ""))).strip()
        canonical_url = canonicalize_url(link)
        candidate_id = stable_hash(f"{source.name}\n{canonical_url}")[:16]
        articles.append(
            Article(
                candidate_id=candidate_id,
                source_name=source.name,
                source_kind=source.kind,
                priority=source.priority,
                title=title,
                url=canonical_url,
                published_at=published_at,
                summary=summary,
            )
        )
    return articles


async def _get_with_retry(client: httpx.AsyncClient, url: str) -> httpx.Response:
    last_error: Exception | None = None
    for attempt in range(3):
        try:
            response = await client.get(url)
            response.raise_for_status()
            return response
        except (httpx.HTTPError, httpx.TimeoutException) as exc:
            last_error = exc
            if attempt < 2:
                await asyncio.sleep(0.5 * (2**attempt))
    assert last_error is not None
    raise last_error


async def fetch_source(
    client: httpx.AsyncClient,
    source: SourceConfig,
    *,
    now: datetime,
    lookback_hours: int,
) -> FeedFetchResult:
    try:
        response = await _get_with_retry(client, str(source.url))
        articles = parse_feed(
            response.content,
            source,
            fetched_at=now,
            cutoff=now.astimezone(UTC) - timedelta(hours=lookback_hours),
        )
        return FeedFetchResult(source=source, articles=articles)
    except Exception as exc:  # one broken source must not cancel the batch
        LOGGER.warning("来源抓取失败 %s: %s", source.name, exc)
        return FeedFetchResult(source=source, articles=[], error=str(exc))


async def fetch_all_sources(config: AppConfig, *, now: datetime) -> FetchBatch:
    timeout = httpx.Timeout(20.0, connect=10.0)
    limits = httpx.Limits(max_connections=12, max_keepalive_connections=6)
    headers = {"User-Agent": USER_AGENT, "Accept": "application/rss+xml, application/atom+xml, */*"}
    enabled = [source for source in config.sources if source.enabled]
    async with httpx.AsyncClient(
        timeout=timeout,
        limits=limits,
        headers=headers,
        follow_redirects=True,
    ) as client:
        results = await asyncio.gather(
            *(
                fetch_source(client, source, now=now, lookback_hours=config.lookback_hours)
                for source in enabled
            )
        )
    failed = [result.source.name for result in results if result.error]
    articles = [article for result in results for article in result.articles]
    return FetchBatch(
        articles=articles,
        healthy_sources=len(results) - len(failed),
        failed_sources=failed,
    )

