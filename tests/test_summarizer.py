from __future__ import annotations

from datetime import UTC, datetime
from types import SimpleNamespace

import pytest

from ai_digest.models import Article, ModelDigest, ModelDigestItem
from ai_digest.summarizer import DigestSummarizer, SummaryError, materialize_digest


def make_article(candidate_id: str = "abc", kind: str = "official") -> Article:
    return Article(
        candidate_id=candidate_id,
        source_name="Official",
        source_kind=kind,
        priority=100,
        title="Model release",
        url=f"https://example.com/{candidate_id}",
        published_at=datetime(2026, 10, 2, tzinfo=UTC),
        content="A model was released with a new API.",
    )


def make_item(candidate_id: str = "abc", event_key: str = "model-release") -> ModelDigestItem:
    return ModelDigestItem(
        candidate_id=candidate_id,
        chinese_title="新模型发布",
        category="模型与 API",
        summary_points=["要点一", "要点二", "要点三"],
        why_it_matters="开发者可以使用新的 API。",
        event_key=event_key,
    )


class FakeResponses:
    def __init__(self, result: ModelDigest) -> None:
        self.result = result
        self.kwargs = None

    def parse(self, **kwargs):
        self.kwargs = kwargs
        return SimpleNamespace(output_parsed=self.result)


def test_summarizer_configures_deepseek_base_url() -> None:
    summarizer = DigestSummarizer(
        api_key="test",
        base_url="https://api.deepseek.com",
        model="deepseek-flash",
    )
    assert str(summarizer.client.base_url) == "https://api.deepseek.com"
    assert summarizer.model == "deepseek-flash"


def test_summarizer_uses_structured_responses_api() -> None:
    responses = FakeResponses(ModelDigest(intro="今日重点", items=[make_item()]))
    client = SimpleNamespace(responses=responses)
    result = DigestSummarizer(
        api_key="test",
        base_url="https://api.deepseek.com",
        model="deepseek-flash",
        client=client,
    ).summarize([make_article()], digest_count=8, max_arxiv_items=2)
    assert result.items[0].candidate_id == "abc"
    assert responses.kwargs["text_format"] is ModelDigest
    assert responses.kwargs["store"] is False


def test_summarizer_rejects_unknown_candidate_id() -> None:
    responses = FakeResponses(ModelDigest(intro="今日重点", items=[make_item("invented")]))
    client = SimpleNamespace(responses=responses)
    with pytest.raises(SummaryError, match="candidate_id"):
        DigestSummarizer(
            api_key="test",
            base_url="https://api.deepseek.com",
            model="deepseek-flash",
            client=client,
        ).summarize([make_article()], digest_count=8, max_arxiv_items=2)


def test_materialize_caps_arxiv_and_duplicate_events() -> None:
    articles = [make_article("a", "arxiv"), make_article("b", "arxiv"), make_article("c")]
    model = ModelDigest(
        intro="今日重点",
        items=[make_item("a", "paper"), make_item("b", "paper-2"), make_item("c", "model")],
    )
    digest, selected = materialize_digest(
        model,
        articles,
        digest_count=8,
        max_arxiv_items=1,
        generated_at=datetime(2026, 10, 2, tzinfo=UTC),
        date_label="2026年10月02日",
    )
    assert [item.source_url for item in digest.items] == [
        "https://example.com/a",
        "https://example.com/c",
    ]
    assert [item.candidate_id for item in selected] == ["a", "c"]

