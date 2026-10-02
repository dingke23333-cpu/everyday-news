from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from ai_digest.config import RuntimeSettings
from ai_digest.fetcher import FetchBatch
from ai_digest.models import AppConfig, Article, ModelDigest, ModelDigestItem, SourceConfig
from ai_digest.pipeline import run_pipeline
from ai_digest.state import load_state

NOW = datetime(2026, 10, 2, 8, 0, tzinfo=UTC)


def config() -> AppConfig:
    return AppConfig(
        min_healthy_sources=3,
        sources=[
            SourceConfig(name=f"Source {i}", url=f"https://example.com/{i}.xml", kind="official")
            for i in range(3)
        ],
    )


def settings() -> RuntimeSettings:
    return RuntimeSettings(
        api_key="test",
        api_base_url="https://api.deepseek.com",
        api_model="deepseek-flash",
        smtp_host="smtp.example.com",
        smtp_port=465,
        smtp_username="from@example.com",
        smtp_password="secret",
        mail_from="from@example.com",
        mail_to="to@example.com",
    )


def fixture_article() -> Article:
    return Article(
        candidate_id="a1",
        source_name="Source 0",
        source_kind="official",
        priority=100,
        title="New API",
        url="https://example.com/api",
        published_at=NOW,
        summary="A new API was released.",
    )


class FakeSummarizer:
    def summarize(self, articles, *, digest_count, max_arxiv_items):
        assert articles
        return ModelDigest(
            intro="今日发布了一项重要 API 更新。",
            items=[
                ModelDigestItem(
                    candidate_id="a1",
                    chinese_title="新 API 发布",
                    category="模型与 API",
                    summary_points=["接口更新", "面向开发者", "提供新能力"],
                    why_it_matters="可以用于新的集成场景。",
                    event_key="new-api",
                )
            ],
        )


@pytest.mark.asyncio
async def test_dry_run_writes_preview_but_not_state(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def fake_fetch(*args, **kwargs):
        return FetchBatch([fixture_article()], 3, [])

    async def fake_enrich(articles, *, max_chars):
        return articles

    monkeypatch.setattr("ai_digest.pipeline.fetch_all_sources", fake_fetch)
    monkeypatch.setattr("ai_digest.pipeline.enrich_articles", fake_enrich)
    state_path = tmp_path / "state.json"
    output_path = tmp_path / "digest.html"
    result = await run_pipeline(
        config(),
        settings(),
        state_path=state_path,
        output_path=output_path,
        dry_run=True,
        now=NOW,
        summarizer=FakeSummarizer(),
    )
    assert result.delivered is False
    assert output_path.exists()
    assert not state_path.exists()
    metadata = json.loads(output_path.with_suffix(".meta.json").read_text(encoding="utf-8"))
    assert metadata["delivered"] is False
    assert metadata["itemCount"] == 1


@pytest.mark.asyncio
async def test_live_run_updates_state_only_after_send(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def fake_fetch(*args, **kwargs):
        return FetchBatch([fixture_article()], 3, [])

    async def fake_enrich(articles, *, max_chars):
        return articles

    sent = []
    monkeypatch.setattr("ai_digest.pipeline.fetch_all_sources", fake_fetch)
    monkeypatch.setattr("ai_digest.pipeline.enrich_articles", fake_enrich)
    monkeypatch.setattr(
        "ai_digest.pipeline.send_message", lambda message, runtime: sent.append(message)
    )
    state_path = tmp_path / "state.json"
    result = await run_pipeline(
        config(),
        settings(),
        state_path=state_path,
        output_path=tmp_path / "digest.html",
        dry_run=False,
        now=NOW,
        summarizer=FakeSummarizer(),
    )
    assert result.delivered is True
    assert len(sent) == 1
    assert len(load_state(state_path).entries) == 1
    metadata = json.loads((tmp_path / "digest.meta.json").read_text(encoding="utf-8"))
    assert metadata["delivered"] is True
    assert metadata["date"] == "2026-10-02"


@pytest.mark.asyncio
async def test_send_failure_does_not_write_state(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def fake_fetch(*args, **kwargs):
        return FetchBatch([fixture_article()], 3, [])

    async def fake_enrich(articles, *, max_chars):
        return articles

    def fail_send(*args, **kwargs):
        raise RuntimeError("SMTP down")

    monkeypatch.setattr("ai_digest.pipeline.fetch_all_sources", fake_fetch)
    monkeypatch.setattr("ai_digest.pipeline.enrich_articles", fake_enrich)
    monkeypatch.setattr("ai_digest.pipeline.send_message", fail_send)
    state_path = tmp_path / "state.json"
    with pytest.raises(RuntimeError, match="SMTP down"):
        await run_pipeline(
            config(),
            settings(),
            state_path=state_path,
            output_path=tmp_path / "digest.html",
            dry_run=False,
            now=NOW,
            summarizer=FakeSummarizer(),
        )
    assert not state_path.exists()
    metadata = json.loads((tmp_path / "digest.meta.json").read_text(encoding="utf-8"))
    assert metadata["delivered"] is False

