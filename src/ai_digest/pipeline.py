from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from ai_digest.config import RuntimeSettings
from ai_digest.dedupe import deduplicate_articles
from ai_digest.delivery import write_delivery_artifacts
from ai_digest.extractor import enrich_articles
from ai_digest.fetcher import fetch_all_sources
from ai_digest.mailer import build_message, send_message
from ai_digest.models import AppConfig, Article, Digest, FetchStats, ModelDigest
from ai_digest.renderer import render_html, render_text
from ai_digest.state import build_updated_state, load_state, save_state
from ai_digest.summarizer import DigestSummarizer, materialize_digest


class PipelineError(RuntimeError):
    """Raised when a run cannot safely produce a digest."""


@dataclass
class RunResult:
    digest: Digest
    stats: FetchStats
    output_path: Path
    delivered: bool


KEYWORDS = {
    "api",
    "agent",
    "benchmark",
    "cuda",
    "dataset",
    "inference",
    "llm",
    "model",
    "open source",
    "release",
    "sdk",
    "training",
    "transformer",
    "推理",
    "模型",
    "开源",
}


def preselect_candidates(
    articles: list[Article], config: AppConfig, *, now: datetime
) -> list[Article]:
    def score(article: Article) -> tuple[float, datetime]:
        text = f"{article.title} {article.summary}".casefold()
        keyword_score = sum(keyword in text for keyword in KEYWORDS) * 3
        age_seconds = (
            now.astimezone(UTC) - article.published_at.astimezone(UTC)
        ).total_seconds()
        age_hours = max(0.0, age_seconds / 3600)
        recency_score = max(0.0, config.lookback_hours - age_hours) / config.lookback_hours * 10
        return article.priority + keyword_score + recency_score, article.published_at

    ranked = sorted(articles, key=score, reverse=True)
    arxiv_pool_limit = max(config.max_arxiv_items * 4, 4)
    chosen: list[Article] = []
    arxiv_count = 0
    for article in ranked:
        if article.source_kind == "arxiv":
            if arxiv_count >= arxiv_pool_limit:
                continue
            arxiv_count += 1
        chosen.append(article)
        if len(chosen) >= config.max_candidates:
            break
    return chosen


async def run_pipeline(
    config: AppConfig,
    settings: RuntimeSettings,
    *,
    state_path: Path,
    output_path: Path,
    dry_run: bool,
    now: datetime | None = None,
    summarizer: DigestSummarizer | None = None,
) -> RunResult:
    timezone = ZoneInfo(config.timezone)
    generated_at = (now or datetime.now(tz=timezone)).astimezone(timezone)
    state = load_state(state_path)
    batch = await fetch_all_sources(config, now=generated_at)
    if batch.healthy_sources < config.min_healthy_sources:
        raise PipelineError(
            f"健康来源只有 {batch.healthy_sources} 个，低于要求的 {config.min_healthy_sources} 个"
        )

    unique = deduplicate_articles(batch.articles, state)
    candidates = preselect_candidates(unique, config, now=generated_at)
    enriched = await enrich_articles(candidates, max_chars=config.max_article_chars)

    if enriched:
        engine = summarizer or DigestSummarizer(
            api_key=settings.api_key,
            base_url=settings.api_base_url,
            model=settings.api_model,
        )
        model_digest = engine.summarize(
            enriched,
            digest_count=config.digest_count,
            max_arxiv_items=config.max_arxiv_items,
        )
    else:
        model_digest = ModelDigest(intro="过去 30 小时内暂无符合条件且未发送过的新内容。", items=[])

    digest, selected_articles = materialize_digest(
        model_digest,
        enriched,
        digest_count=config.digest_count,
        max_arxiv_items=config.max_arxiv_items,
        generated_at=generated_at,
        date_label=generated_at.strftime("%Y年%m月%d日"),
    )
    stats = FetchStats(
        healthy_sources=batch.healthy_sources,
        failed_sources=batch.failed_sources,
        fetched_articles=len(batch.articles),
        unique_articles=len(unique),
        candidate_articles=len(candidates),
        selected_articles=len(digest.items),
    )
    html_body = render_html(digest, stats)
    text_body = render_text(digest, stats)
    write_delivery_artifacts(output_path, html_body, digest, delivered=False)

    if dry_run:
        return RunResult(digest=digest, stats=stats, output_path=output_path, delivered=False)

    message = build_message(
        subject=f"AI 开发者日报 · {digest.date_label}",
        text_body=text_body,
        html_body=html_body,
        settings=settings,
    )
    send_message(message, settings)
    write_delivery_artifacts(output_path, html_body, digest, delivered=True)
    updated_state = build_updated_state(state, selected_articles, now=generated_at)
    save_state(state_path, updated_state)
    return RunResult(digest=digest, stats=stats, output_path=output_path, delivered=True)

