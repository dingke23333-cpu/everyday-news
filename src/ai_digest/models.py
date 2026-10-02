from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, field_validator

SourceKind = Literal["official", "release", "arxiv", "media"]
DigestCategory = Literal["模型与 API", "开源项目", "开发工具", "研究进展", "基础设施", "其他"]


class SourceConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1)
    url: HttpUrl
    kind: SourceKind
    priority: int = Field(default=80, ge=0, le=100)
    max_items: int = Field(default=8, ge=1, le=50)
    enabled: bool = True


class AppConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    lookback_hours: int = Field(default=30, ge=1, le=168)
    max_candidates: int = Field(default=30, ge=1, le=100)
    digest_count: int = Field(default=8, ge=1, le=20)
    max_arxiv_items: int = Field(default=2, ge=0, le=10)
    max_article_chars: int = Field(default=10_000, ge=500, le=50_000)
    min_healthy_sources: int = Field(default=3, ge=1)
    timezone: str = "Asia/Shanghai"
    sources: list[SourceConfig] = Field(min_length=1)

    @field_validator("sources")
    @classmethod
    def unique_source_names(cls, value: list[SourceConfig]) -> list[SourceConfig]:
        names = [source.name.casefold() for source in value]
        if len(names) != len(set(names)):
            raise ValueError("source names must be unique")
        return value


class Article(BaseModel):
    model_config = ConfigDict(extra="forbid")

    candidate_id: str
    source_name: str
    source_kind: SourceKind
    priority: int
    title: str
    url: str
    published_at: datetime
    summary: str = ""
    content: str = ""


class ModelDigestItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    candidate_id: str
    chinese_title: str = Field(min_length=1, max_length=160)
    category: DigestCategory
    summary_points: list[str] = Field(min_length=3, max_length=3)
    why_it_matters: str = Field(min_length=1, max_length=500)
    event_key: str = Field(min_length=1, max_length=120)


class ModelDigest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    intro: str = Field(min_length=1, max_length=500)
    items: list[ModelDigestItem] = Field(default_factory=list, max_length=20)


class DigestItem(BaseModel):
    chinese_title: str
    category: DigestCategory
    summary_points: list[str]
    why_it_matters: str
    source_name: str
    source_url: str
    published_at: datetime
    source_kind: SourceKind


class Digest(BaseModel):
    date_label: str
    generated_at: datetime
    intro: str
    items: list[DigestItem]


class FetchStats(BaseModel):
    healthy_sources: int = 0
    failed_sources: list[str] = Field(default_factory=list)
    fetched_articles: int = 0
    unique_articles: int = 0
    candidate_articles: int = 0
    selected_articles: int = 0


class SentRecord(BaseModel):
    url_hash: str
    title_hash: str
    sent_at: datetime


class StateData(BaseModel):
    version: int = 1
    entries: list[SentRecord] = Field(default_factory=list)

