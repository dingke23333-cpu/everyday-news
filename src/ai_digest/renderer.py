from __future__ import annotations

from pathlib import Path

from jinja2 import Environment, FileSystemLoader

from ai_digest.models import Digest, FetchStats


def _environment() -> Environment:
    template_dir = Path(__file__).parent / "templates"
    return Environment(
        loader=FileSystemLoader(template_dir),
        autoescape=True,
        trim_blocks=True,
        lstrip_blocks=True,
    )


def render_html(digest: Digest, stats: FetchStats) -> str:
    template = _environment().get_template("digest.html.j2")
    return template.render(digest=digest, stats=stats)


def render_text(digest: Digest, stats: FetchStats) -> str:
    lines = [
        f"AI 开发者日报 · {digest.date_label}",
        "",
        digest.intro,
        "",
    ]
    if not digest.items:
        lines.extend(["今日暂无符合条件的新内容。", ""])
    for index, item in enumerate(digest.items, start=1):
        lines.extend(
            [
                f"{index}. {item.chinese_title}",
                f"分类：{item.category}",
                *(f"- {point}" for point in item.summary_points),
                f"为什么重要：{item.why_it_matters}",
                f"来源：{item.source_name} · {item.source_url}",
                "",
            ]
        )
    lines.extend(
        [
            "运行统计",
            f"健康来源 {stats.healthy_sources}；抓取 {stats.fetched_articles}；"
            f"去重后 {stats.unique_articles}；入选 {stats.selected_articles}。",
            f"生成时间：{digest.generated_at.isoformat()}",
        ]
    )
    return "\n".join(lines)

