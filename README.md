# 每日 AI 中文新闻简报

每天采集面向开发者和开源生态的 AI 资讯，通过 OpenAI 兼容 SDK 调用 DeepSeek Responses API，选择、翻译并总结最多 8 条重要内容，然后通过 SMTP 发送中文 HTML 邮件。

## 工作流程

1. 并发读取 `config/sources.yaml` 中的 RSS/Atom 来源，只保留最近 30 小时的内容。
2. 规范化链接和标题，与 `state/sent.json` 中最近 30 天的记录去重。
3. 按来源优先级、时效性和开发者关键词预筛最多 30 条，并提取公开网页正文；提取失败时使用 RSS 摘要。
4. 通过 DeepSeek `deepseek-flash` 的 Structured Outputs 选择新闻并生成中文标题、三个要点和“为什么重要”。
5. 渲染 HTML 与纯文本邮件。SMTP 成功投递后才更新去重状态。
6. GitHub Actions 把状态保存到独立的 `digest-state` 分支，代码分支不会产生每日状态提交。

程序不会绕过登录或付费墙，也不会保存文章全文。模型只返回候选 ID 和摘要内容，链接、来源及发布时间由程序从原始数据回填。

## 本地安装

需要 Python 3.12：

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"
```

程序不会自动读取 `.env`。本地运行前，请在 PowerShell 中设置环境变量：

```powershell
$env:DEEPSEEK_API_KEY = "新生成的 DeepSeek API Key"
$env:DEEPSEEK_BASE_URL = "https://api.deepseek.com"
$env:DEEPSEEK_MODEL = "deepseek-flash"
$env:SMTP_HOST = "smtp.qq.com"
$env:SMTP_PORT = "465"
$env:SMTP_USERNAME = "发送邮箱地址"
$env:SMTP_PASSWORD = "SMTP 授权码"
$env:MAIL_FROM = "发送邮箱地址"
$env:MAIL_TO = "接收邮箱地址"
```

QQ、163 等邮箱应填写 SMTP 授权码，不要填写网页登录密码。端口 `465` 使用隐式 TLS；其他端口使用 STARTTLS。

## 命令

检查全部配置：

```powershell
python -m ai_digest validate-config
```

仅检查生成日报所需的配置，不要求 SMTP：

```powershell
python -m ai_digest validate-config --dry-run
```

生成预览但不发信、不更新去重历史：

```powershell
python -m ai_digest run --dry-run
```

预览保存在 `artifacts/digest.html`，旁边的 `digest.meta.json` 记录日期、摘要、条目数与邮件投递状态，供“知识递送”桌面应用导入。两者均原子写入；真实投递成功后更新投递标记。真实投递：

```powershell
python -m ai_digest run
```

## GitHub 部署

1. 在 GitHub 创建一个私有仓库，将本项目推送到默认分支。
2. 打开仓库的 **Settings → Secrets and variables → Actions**，添加：
   - `DEEPSEEK_API_KEY`（请使用重新生成、未在聊天中暴露的 Key）
   - `SMTP_HOST`
   - `SMTP_PORT`
   - `SMTP_USERNAME`
   - `SMTP_PASSWORD`
   - `MAIL_FROM`
   - `MAIL_TO`
3. 打开 **Actions → Daily AI Digest → Run workflow**，保留 `dry_run=true` 运行一次。
4. 从该次运行的 Artifacts 下载 HTML 并检查内容。
5. 再次手动运行并设置 `dry_run=false`，确认邮件送达。

HTML 和元数据作为同一份 Actions 产物保留 90 天，供“知识递送”回补历史。桌面应用使用该仓库 Actions 只读 Token 下载，已下载内容持续本地保留。已过期的旧产物无法恢复。

DeepSeek 的 API 地址和模型已经在工作流中设置为 `https://api.deepseek.com` 与 `deepseek-flash`，无需把这两项作为 Secrets。工作流每天按 `Asia/Shanghai` 的 08:00 触发，也支持手动运行。GitHub 的定时任务并不保证在整点精确启动，繁忙时可能延迟。

工作流声明了最小范围的 `contents: write`，只用于推送 `digest-state` 分支。如果组织策略禁止写入，需在 **Settings → Actions → General → Workflow permissions** 中允许写入。

## 调整内容

- 编辑 `config/sources.yaml` 可启用、禁用或增加 RSS/Atom 来源。
- 环境变量 `DIGEST_COUNT`、`LOOKBACK_HOURS`、`MAX_CANDIDATES`、`MAX_ARTICLE_CHARS`、`MIN_HEALTHY_SOURCES` 可覆盖同名配置。
- `max_arxiv_items` 控制每封邮件最多出现多少篇论文。
- 任何单一来源失败不会中断运行；健康来源少于 `min_healthy_sources` 时停止发信，防止把抓取故障误报成“今日无新闻”。

## 测试

```powershell
ruff check .
pytest
```

测试全部使用固定样本和模拟客户端，不会访问真实 RSS、OpenAI 或 SMTP 服务。

