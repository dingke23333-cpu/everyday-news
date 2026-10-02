from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import yaml
from pydantic import ValidationError

from ai_digest.models import AppConfig


class ConfigError(ValueError):
    """Raised when application configuration is invalid."""


@dataclass(frozen=True)
class RuntimeSettings:
    api_key: str
    api_base_url: str
    api_model: str
    smtp_host: str = ""
    smtp_port: int = 0
    smtp_username: str = ""
    smtp_password: str = ""
    mail_from: str = ""
    mail_to: str = ""


def load_config(path: Path) -> AppConfig:
    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise ConfigError(f"配置文件不存在: {path}") from exc
    except yaml.YAMLError as exc:
        raise ConfigError(f"YAML 无法解析: {exc}") from exc

    try:
        config = AppConfig.model_validate(raw)
    except ValidationError as exc:
        raise ConfigError(f"配置内容无效:\n{exc}") from exc

    overrides: dict[str, int | str] = {}
    int_overrides = {
        "DIGEST_COUNT": "digest_count",
        "LOOKBACK_HOURS": "lookback_hours",
        "MAX_CANDIDATES": "max_candidates",
        "MAX_ARTICLE_CHARS": "max_article_chars",
        "MIN_HEALTHY_SOURCES": "min_healthy_sources",
    }
    for env_name, field_name in int_overrides.items():
        if value := os.getenv(env_name):
            try:
                overrides[field_name] = int(value)
            except ValueError as exc:
                raise ConfigError(f"{env_name} 必须是整数") from exc
    if value := os.getenv("TIMEZONE"):
        overrides["timezone"] = value

    if overrides:
        merged = config.model_dump()
        merged.update(overrides)
        try:
            config = AppConfig.model_validate(merged)
        except ValidationError as exc:
            raise ConfigError(f"环境变量覆盖值无效:\n{exc}") from exc

    try:
        ZoneInfo(config.timezone)
    except ZoneInfoNotFoundError as exc:
        raise ConfigError(f"未知时区: {config.timezone}") from exc

    enabled_count = sum(source.enabled for source in config.sources)
    if enabled_count < config.min_healthy_sources:
        raise ConfigError("启用的来源数量不能少于 min_healthy_sources")
    return config


def load_runtime_settings(*, require_smtp: bool) -> RuntimeSettings:
    required = ["DEEPSEEK_API_KEY"]
    if require_smtp:
        required.extend(
            [
                "SMTP_HOST",
                "SMTP_PORT",
                "SMTP_USERNAME",
                "SMTP_PASSWORD",
                "MAIL_FROM",
                "MAIL_TO",
            ]
        )
    missing = [name for name in required if not os.getenv(name)]
    if missing:
        raise ConfigError("缺少环境变量: " + ", ".join(missing))

    port_text = os.getenv("SMTP_PORT", "0")
    try:
        port = int(port_text)
    except ValueError as exc:
        raise ConfigError("SMTP_PORT 必须是整数") from exc
    if require_smtp and not 1 <= port <= 65535:
        raise ConfigError("SMTP_PORT 必须在 1 到 65535 之间")

    return RuntimeSettings(
        api_key=os.environ["DEEPSEEK_API_KEY"],
        api_base_url=os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com"),
        api_model=os.getenv("DEEPSEEK_MODEL", "deepseek-flash"),
        smtp_host=os.getenv("SMTP_HOST", ""),
        smtp_port=port,
        smtp_username=os.getenv("SMTP_USERNAME", ""),
        smtp_password=os.getenv("SMTP_PASSWORD", ""),
        mail_from=os.getenv("MAIL_FROM", ""),
        mail_to=os.getenv("MAIL_TO", ""),
    )
