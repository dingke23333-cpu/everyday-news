from __future__ import annotations

import json
from datetime import datetime
from typing import Any

from openai import OpenAI
from tenacity import retry, stop_after_attempt, wait_exponential

from ai_digest.models import Article, Digest, DigestItem, ModelDigest


class SummaryError(RuntimeError):
    """Raised when the model cannot produce a usable digest."""


SYSTEM_INSTRUCTIONS = """
你是面向 AI 开发者的中文新闻编辑。请从给定候选中选择真正重要的新动态，并输出简体中文。

严格规则：
1. 只能使用输入候选提供的事实，不得补充、猜测或改写数字、版本号、日期与实体名称。
2. candidate_id 必须原样返回；不要生成 URL、来源名称或发布时间。
3. 优先模型/API 发布、重要开源版本、开发工具、推理基础设施和高影响研究。
4. 同一事件只保留一条，并用相同语义事件生成简短 event_key。
5. 每条必须恰好给出三个简洁要点；产品名、模型名、项目名和代码标识保留原文。
6. "为什么重要" 应说明对开发者的实际影响，不使用营销措辞。
7. 论文类条目不得超过用户给出的上限，总条目不得超过用户给出的数量。
8. 如果材料不足以支持某个结论，就不要写该结论。
""".strip()


class DigestSummarizer:
    def __init__(
        self,
        *,
        api_key: str,
        base_url: str,
        model: str,
        client: Any | None = None,
    ) -> None:
        self.model = model
        self.client = client or OpenAI(
            api_key=api_key,
            base_url=base_url,
            timeout=45.0,
            max_retries=0,
        )

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=1, max=8),
        reraise=True,
    )
    def _request(self, payload: str) -> ModelDigest:
        response = self.client.responses.parse(
            model=self.model,
            reasoning={"effort": "low"},
            instructions=SYSTEM_INSTRUCTIONS,
            input=payload,
            text_format=ModelDigest,
            store=False,
        )
        parsed = response.output_parsed
        if parsed is None:
            raise SummaryError("模型没有返回结构化结果，可能是拒绝或输出不完整")
        return parsed

    def summarize(
        self,
        articles: list[Article],
        *,
        digest_count: int,
        max_arxiv_items: int,
    ) -> ModelDigest:
        candidates = [
            {
                "candidate_id": article.candidate_id,
                "source_kind": article.source_kind,
                "title": article.title,
                "published_at": article.published_at.isoformat(),
                "text": (article.content or article.summary)[:10_000],
            }
            for article in articles
        ]
        payload = json.dumps(
            {
                "task": "选择并生成今日 AI 开发者新闻摘要",
                "maximum_items": digest_count,
                "maximum_arxiv_items": max_arxiv_items,
                "candidates": candidates,
            },
            ensure_ascii=False,
        )
        result = self._request(payload)
        valid_ids = {article.candidate_id for article in articles}
        if any(item.candidate_id not in valid_ids for item in result.items):
            raise SummaryError("模型返回了不存在的 candidate_id")
        if articles and not result.items:
            raise SummaryError("模型没有选出任何新闻")
        return result


def materialize_digest(
    model_digest: ModelDigest,
    articles: list[Article],
    *,
    digest_count: int,
    max_arxiv_items: int,
    generated_at: datetime,
    date_label: str,
) -> tuple[Digest, list[Article]]:
    by_id = {article.candidate_id: article for article in articles}
    items: list[DigestItem] = []
    selected: list[Article] = []
    seen_ids: set[str] = set()
    seen_events: set[str] = set()
    arxiv_count = 0

    for generated in model_digest.items:
        article = by_id.get(generated.candidate_id)
        event_key = " ".join(generated.event_key.casefold().split())
        if article is None or generated.candidate_id in seen_ids or event_key in seen_events:
            continue
        if article.source_kind == "arxiv":
            if arxiv_count >= max_arxiv_items:
                continue
            arxiv_count += 1
        items.append(
            DigestItem(
                chinese_title=generated.chinese_title,
                category=generated.category,
                summary_points=generated.summary_points,
                why_it_matters=generated.why_it_matters,
                source_name=article.source_name,
                source_url=article.url,
                published_at=article.published_at,
                source_kind=article.source_kind,
            )
        )
        selected.append(article)
        seen_ids.add(generated.candidate_id)
        seen_events.add(event_key)
        if len(items) >= digest_count:
            break

    if articles and not items:
        raise SummaryError("结构化结果经校验后没有可用条目")
    return (
        Digest(
            date_label=date_label,
            generated_at=generated_at,
            intro=model_digest.intro,
            items=items,
        ),
        selected,
    )

