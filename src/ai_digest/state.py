from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

from pydantic import ValidationError

from ai_digest.dedupe import article_hashes
from ai_digest.models import Article, SentRecord, StateData


class StateError(ValueError):
    """Raised when persisted state is malformed."""


def load_state(path: Path) -> StateData:
    if not path.exists():
        return StateData()
    try:
        return StateData.model_validate_json(path.read_text(encoding="utf-8"))
    except (OSError, ValidationError, json.JSONDecodeError) as exc:
        raise StateError(f"状态文件无效: {path}") from exc


def build_updated_state(
    current: StateData,
    sent_articles: list[Article],
    *,
    now: datetime,
    retention_days: int = 30,
) -> StateData:
    if now.tzinfo is None:
        now = now.replace(tzinfo=UTC)
    cutoff = now.astimezone(UTC) - timedelta(days=retention_days)
    entries = [entry for entry in current.entries if entry.sent_at.astimezone(UTC) >= cutoff]
    known_urls = {entry.url_hash for entry in entries}
    for article in sent_articles:
        url_hash, title_hash = article_hashes(article)
        if url_hash in known_urls:
            continue
        entries.append(SentRecord(url_hash=url_hash, title_hash=title_hash, sent_at=now))
        known_urls.add(url_hash)
    entries.sort(key=lambda entry: entry.sent_at)
    return StateData(entries=entries)


def save_state(path: Path, state: StateData) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(
        state.model_dump_json(indent=2),
        encoding="utf-8",
    )
    temporary.replace(path)

