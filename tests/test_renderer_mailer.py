from __future__ import annotations

from datetime import UTC, datetime
from types import SimpleNamespace

import pytest

from ai_digest.config import RuntimeSettings
from ai_digest.mailer import _send_once, build_message, send_message
from ai_digest.models import Digest, DigestItem, FetchStats
from ai_digest.renderer import render_html, render_text


def test_render_and_build_multipart_email() -> None:
    digest = Digest(
        date_label="2026年10月02日",
        generated_at=datetime(2026, 10, 2, tzinfo=UTC),
        intro="今日重点包括模型与开源项目。",
        items=[
            DigestItem(
                chinese_title="模型 <X> 发布",
                category="模型与 API",
                summary_points=["第一点", "第二点", "第三点"],
                why_it_matters="便于开发者集成。",
                source_name="Official",
                source_url="https://example.com/post?a=1&b=2",
                published_at=datetime(2026, 10, 2, tzinfo=UTC),
                source_kind="official",
            )
        ],
    )
    stats = FetchStats(
        healthy_sources=3,
        fetched_articles=10,
        unique_articles=8,
        selected_articles=1,
    )
    html = render_html(digest, stats)
    text = render_text(digest, stats)
    assert "模型 &lt;X&gt; 发布" in html
    assert "https://example.com/post?a=1&amp;b=2" in html
    assert "为什么重要" in text

    settings = RuntimeSettings(
        api_key="x",
        api_base_url="https://api.deepseek.com",
        api_model="deepseek-flash",
        smtp_host="smtp.example.com",
        smtp_port=465,
        smtp_username="from@example.com",
        smtp_password="secret",
        mail_from="from@example.com",
        mail_to="to@example.com",
    )
    message = build_message(subject="日报", text_body=text, html_body=html, settings=settings)
    assert message.is_multipart()
    assert message["To"] == "to@example.com"
    assert len(message.get_payload()) == 2


class FakeSmtp:
    def __init__(self, *args, **kwargs) -> None:
        self.calls: list[str] = []

    def __enter__(self):
        return self

    def __exit__(self, *args) -> None:
        return None

    def ehlo(self) -> None:
        self.calls.append("ehlo")

    def starttls(self, **kwargs) -> None:
        self.calls.append("starttls")

    def login(self, *args) -> None:
        self.calls.append("login")

    def send_message(self, message) -> None:
        self.calls.append("send")


@pytest.mark.parametrize("port,expected_class", [(465, "ssl"), (587, "starttls")])
def test_smtp_tls_modes(
    port: int,
    expected_class: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    instances: dict[str, FakeSmtp] = {}

    def make_ssl(*args, **kwargs):
        instances["ssl"] = FakeSmtp()
        return instances["ssl"]

    def make_starttls(*args, **kwargs):
        instances["starttls"] = FakeSmtp()
        return instances["starttls"]

    monkeypatch.setattr("ai_digest.mailer.smtplib.SMTP_SSL", make_ssl)
    monkeypatch.setattr("ai_digest.mailer.smtplib.SMTP", make_starttls)
    settings = RuntimeSettings(
        api_key="x",
        api_base_url="https://api.deepseek.com",
        api_model="deepseek-flash",
        smtp_host="smtp.example.com",
        smtp_port=port,
        smtp_username="from@example.com",
        smtp_password="secret",
        mail_from="from@example.com",
        mail_to="to@example.com",
    )
    _send_once(SimpleNamespace(), settings)
    instance = instances[expected_class]
    assert "login" in instance.calls
    assert "send" in instance.calls
    assert ("starttls" in instance.calls) is (port == 587)


def test_smtp_retries_three_times(monkeypatch: pytest.MonkeyPatch) -> None:
    attempts = []

    def fail(*args, **kwargs):
        attempts.append(1)
        raise OSError("offline")

    monkeypatch.setattr("ai_digest.mailer._send_once", fail)
    monkeypatch.setattr("ai_digest.mailer.time.sleep", lambda seconds: None)
    with pytest.raises(RuntimeError, match="3 次"):
        send_message(SimpleNamespace(), SimpleNamespace())
    assert len(attempts) == 3


