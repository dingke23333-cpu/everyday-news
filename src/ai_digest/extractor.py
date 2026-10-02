from __future__ import annotations

import asyncio
import logging
import re

import httpx
import trafilatura

from ai_digest.models import Article

LOGGER = logging.getLogger(__name__)
USER_AGENT = "ai-digest/0.1 (+personal RSS reader)"


def _plain_text(value: str) -> str:
    value = re.sub(r"<[^>]+>", " ", value)
    return " ".join(value.split())


async def _extract_one(
    client: httpx.AsyncClient,
    semaphore: asyncio.Semaphore,
    article: Article,
    *,
    max_chars: int,
) -> Article:
    fallback = _plain_text(article.summary)[:max_chars]
    async with semaphore:
        for attempt in range(3):
            try:
                response = await client.get(article.url)
                response.raise_for_status()
                content_type = response.headers.get("content-type", "")
                if "html" not in content_type.lower():
                    break
                extracted = trafilatura.extract(
                    response.text,
                    include_comments=False,
                    include_tables=False,
                    output_format="txt",
                )
                if extracted:
                    article.content = extracted[:max_chars]
                    return article
                break
            except (httpx.HTTPError, httpx.TimeoutException) as exc:
                if attempt == 2:
                    LOGGER.info("正文提取失败，使用 RSS 摘要 %s: %s", article.url, exc)
                else:
                    await asyncio.sleep(0.5 * (2**attempt))
            except Exception as exc:
                LOGGER.info("正文解析失败，使用 RSS 摘要 %s: %s", article.url, exc)
                break
    article.content = fallback
    return article


async def enrich_articles(articles: list[Article], *, max_chars: int) -> list[Article]:
    timeout = httpx.Timeout(20.0, connect=10.0)
    headers = {"User-Agent": USER_AGENT, "Accept": "text/html,application/xhtml+xml"}
    semaphore = asyncio.Semaphore(8)
    async with httpx.AsyncClient(timeout=timeout, headers=headers, follow_redirects=True) as client:
        return list(
            await asyncio.gather(
                *(
                    _extract_one(client, semaphore, article, max_chars=max_chars)
                    for article in articles
                )
            )
        )
