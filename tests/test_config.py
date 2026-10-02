from __future__ import annotations

from pathlib import Path

import pytest

from ai_digest.config import ConfigError, load_config, load_runtime_settings

VALID_YAML = """
lookback_hours: 30
max_candidates: 30
digest_count: 8
max_arxiv_items: 2
max_article_chars: 10000
min_healthy_sources: 1
timezone: Asia/Shanghai
sources:
  - name: Test
    url: https://example.com/feed.xml
    kind: official
    priority: 100
    max_items: 5
"""


def test_load_config_and_environment_override(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "sources.yaml"
    path.write_text(VALID_YAML, encoding="utf-8")
    monkeypatch.setenv("DIGEST_COUNT", "5")
    config = load_config(path)
    assert config.digest_count == 5
    assert config.sources[0].name == "Test"


def test_duplicate_source_names_are_rejected(tmp_path: Path) -> None:
    path = tmp_path / "sources.yaml"
    path.write_text(VALID_YAML + VALID_YAML.split("sources:\n", 1)[1], encoding="utf-8")
    with pytest.raises(ConfigError):
        load_config(path)


def test_runtime_settings_require_only_deepseek_for_dry_run(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("DEEPSEEK_API_KEY", "test-key")
    settings = load_runtime_settings(require_smtp=False)
    assert settings.api_base_url == "https://api.deepseek.com"
    assert settings.api_model == "deepseek-flash"
    with pytest.raises(ConfigError):
        load_runtime_settings(require_smtp=True)


def test_runtime_settings_reject_invalid_port(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in [
        "DEEPSEEK_API_KEY",
        "SMTP_HOST",
        "SMTP_USERNAME",
        "SMTP_PASSWORD",
        "MAIL_FROM",
        "MAIL_TO",
    ]:
        monkeypatch.setenv(name, "value")
    monkeypatch.setenv("SMTP_PORT", "not-a-number")
    with pytest.raises(ConfigError, match="SMTP_PORT"):
        load_runtime_settings(require_smtp=True)


def test_deepseek_endpoint_and_model_can_be_overridden(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("DEEPSEEK_API_KEY", "test-key")
    monkeypatch.setenv("DEEPSEEK_BASE_URL", "https://gateway.example.com")
    monkeypatch.setenv("DEEPSEEK_MODEL", "custom-model")
    settings = load_runtime_settings(require_smtp=False)
    assert settings.api_base_url == "https://gateway.example.com"
    assert settings.api_model == "custom-model"


def test_invalid_environment_override_is_rejected(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "sources.yaml"
    path.write_text(VALID_YAML, encoding="utf-8")
    monkeypatch.setenv("DIGEST_COUNT", "0")
    with pytest.raises(ConfigError, match="覆盖值无效"):
        load_config(path)

