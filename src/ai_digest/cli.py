from __future__ import annotations

import argparse
import asyncio
import logging
import sys
from pathlib import Path

from ai_digest.config import ConfigError, load_config, load_runtime_settings
from ai_digest.pipeline import run_pipeline


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="每日 AI 中文新闻简报")
    parser.add_argument("--config", type=Path, default=Path("config/sources.yaml"))
    subparsers = parser.add_subparsers(dest="command", required=True)

    validate = subparsers.add_parser("validate-config", help="检查配置和环境变量")
    validate.add_argument(
        "--dry-run",
        action="store_true",
        help="仅要求 OpenAI 配置，不检查 SMTP 配置",
    )

    run = subparsers.add_parser("run", help="生成并投递日报")
    run.add_argument("--dry-run", action="store_true", help="只生成 HTML，不发信或写状态")
    run.add_argument("--state", type=Path, default=Path("state/sent.json"))
    run.add_argument("--output", type=Path, default=Path("artifacts/digest.html"))
    return parser


def main(argv: list[str] | None = None) -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        config = load_config(args.config)
        if args.command == "validate-config":
            load_runtime_settings(require_smtp=not args.dry_run)
            print(f"配置有效：{sum(source.enabled for source in config.sources)} 个已启用来源")
            return

        settings = load_runtime_settings(require_smtp=not args.dry_run)
        result = asyncio.run(
            run_pipeline(
                config,
                settings,
                state_path=args.state,
                output_path=args.output,
                dry_run=args.dry_run,
            )
        )
        action = "已发送" if result.delivered else "预览已生成"
        print(f"{action}：{len(result.digest.items)} 条新闻；{result.output_path}")
    except (ConfigError, RuntimeError, OSError) as exc:
        logging.error("运行失败: %s", exc)
        raise SystemExit(1) from exc


if __name__ == "__main__":
    main(sys.argv[1:])
