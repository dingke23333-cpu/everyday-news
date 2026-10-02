from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

from ai_digest.models import Article, SentRecord, StateData
from ai_digest.state import build_updated_state, load_state, save_state


def test_state_prunes_old_entries_and_round_trips(tmp_path: Path) -> None:
    now = datetime(2026, 10, 2, tzinfo=UTC)
    state = StateData(
        entries=[
            SentRecord(url_hash="old", title_hash="old", sent_at=now - timedelta(days=31)),
            SentRecord(url_hash="new", title_hash="new", sent_at=now - timedelta(days=2)),
        ]
    )
    article = Article(
        candidate_id="a1",
        source_name="Test",
        source_kind="release",
        priority=90,
        title="Release",
        url="https://example.com/release",
        published_at=now,
    )
    updated = build_updated_state(state, [article], now=now)
    assert len(updated.entries) == 2
    assert all(entry.url_hash != "old" for entry in updated.entries)

    path = tmp_path / "state" / "sent.json"
    save_state(path, updated)
    assert load_state(path) == updated


def test_missing_state_is_empty(tmp_path: Path) -> None:
    assert load_state(tmp_path / "missing.json") == StateData()

