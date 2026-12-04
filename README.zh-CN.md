<h1 align="center">Agent-Scaffold</h1>

<p align="center"><b>一个用 Python 写的 Agent 脚手架，对标 Pi、DSH。<br>每一层都小到能读完，组装永远显式。</b></p>

<p align="center">
  <img src="https://img.shields.io/badge/status-early%20stage-orange?style=flat-square&labelColor=16181d" alt="Status: early stage">
  <img src="https://img.shields.io/badge/python-3776ab?style=flat-square&labelColor=16181d&logo=python&logoColor=white" alt="Python">
</p>

<p align="center"><a href="#这是什么">这是什么</a> · <a href="docs/design-structure.md">架构规划</a> · <a href="docs/vibe-coding-plan.md">开发计划</a> · <a href="AGENT.md">代理指南</a> · <a href="#安装">安装</a> · <a href="#路线图">路线图</a> · <a href="README.md">English</a></p>

> **M1–M6 已实现。** 项目现在包含可运行的 Agent 循环、工具管线、模型适配器、记忆、调度、技能和委托。[架构设计](docs/design-structure.md)说明设计，[开发计划](docs/vibe-coding-plan.md)记录已完成步骤，基础示例都可用 `--fake` 离线运行；另有显式启用的 DeepSeek 真实调用示例。

## 这是什么

一个用 Python 实现的通用 Agent 脚手架，对标 Pi、DSH（DeepSeek Harness）等极简 agent harness。已实现的核心设计：

- **会话日志是唯一历史来源。** 历史从 append-only log 推导，工具调用保留完整关联。
- **工具走固定管线。** pre → ask → guard → execute → post，任何失败都变成统一结果。
- **能力靠注册，注册可撤销。** 工具、技能、提示词、子 Agent 都经 registry 接入。
- **子任务靠委托。** SubAgent 继承主 Agent，通过 handoff 交接，输出回灌父会话。
- **离线运行是一等路径。** fake LLM 覆盖文本、工具调用、流式和错误场景。

所有能力围绕同一个循环：

```text
任务 → 思考 → 行动 → 观察 → 思考 → … → 答案
       └────────── 循环 ──────────┘
```

分层细节、架构图和落地清单见[架构规划](docs/design-structure.md)。参与开发前先读 [AGENT.md](AGENT.md)。

## 为什么再造一个脚手架？

LangChain 能用，交付产品多半应该用；Pi 和 DSH 已经验证了极简 harness 这条路，但它们不是 Python。

这个项目用 Python 实现同一套设计：append-only 会话日志、可撤销注册表、五段工具管线、批次调度器。目标是让 Agent 卡住或调错工具时，你能看到确切的 prompt、调用关联和日志，而不是隔着五层抽象去调试。

## 安装

需要 Git、Python 3.11+ 和 [uv](https://docs.astral.sh/uv/)。克隆并安装项目：

```bash
git clone git@github.com:Soyoger/agent-scaffold.git
cd agent-scaffold
uv sync
```

下面的基础示例不需要大模型 API key。示例 01 和 03 会调用高德真实天气接口，因此需要网络，并在 `AMAP_KEY` 中配置 Web 服务 key；它们的 LLM 响应仍是脚本化的。真实模型请求可将 `.env.example` 复制为 `.env`，其中包含高德、OpenAI、Anthropic 和 DeepSeek 配置；包本身不会隐式选择供应商。

使用天气工具前，请先在[高德开放平台](https://lbs.amap.com/dev/key/app)申请 Web 服务 key，在环境变量或 `.env` 中设置 `AMAP_KEY`，并在应用入口调用 `load_dotenv()`。工具会将用户 query 与 `amap_city_adcode.json` 匹配，把命中的 `adcode` 作为高德接口的 `city` 参数，并返回接口提供的实况天气 `lives` 和预报 `forecasts`（允许仅返回其中一种）。如果直接使用工具而不经过示例的 `.env` 加载逻辑，应用需要自行加载环境变量。

## 脚本化 LLM 示例

每个示例都使用脚本化 fake LLM，可独立运行：

```bash
uv run examples/base/01_minimal_agent.py --fake
uv run examples/base/02_tool_calling.py --fake
uv run examples/base/03_session_turns.py --fake
uv run examples/base/04_scheduler_batches.py --fake
uv run examples/base/05_prompt_skill_providers.py --fake
uv run examples/base/06_subagent_handoff.py --fake
```

| 示例 | 观察重点 |
| :--- | :--- |
| 01 | 最小 ReAct 循环、weather 工具、提示词与 trace 输出 |
| 02 | 作用域注册表、审批绑定和子进程 sandbox |
| 03 | Agent turn、流式、上下文预算和记忆 |
| 04 | 安全并行批、互斥 barrier、取消和 drain |
| 05 | 四类提示词 provider 和技能按需加载 |
| 06 | SubAgent handoff、子会话、深度与预算限制 |

## 天气 Tool 示例

DeepSeek 提供 OpenAI 兼容 API，因此示例使用 `OpenAIClient` 连接 DeepSeek 端点。它同样执行真实 Agent turn，不属于离线校验套件。工具跟进请求会保留并回放 thinking 模式的 `reasoning_content`。

```bash
cp .env.example .env
# 在 .env 中设置 DEEPSEEK_API_KEY，然后选择模型：
uv run examples/weather/stream_demo.py --model deepseek-chat "杭州天气怎么样？"
```

非流式调用使用对应脚本：

```bash
uv run examples/weather/non_stream_demo.py --model deepseek-chat "杭州天气怎么样？"
```

配置优先级为：命令行参数 > 环境变量 / `.env` > 默认值。

- `DEEPSEEK_API_KEY`：必填；不要硬编码到源码。
- `DEEPSEEK_MODEL`：示例代码默认 `deepseek-flash`，`.env.example` 提供 `deepseek-chat`，可用 `--model` 覆盖。
- `DEEPSEEK_BASE_URL`：默认 `https://api.deepseek.com/v1`，可用 `--base-url` 覆盖。
- 默认启用流式调用；`--stream` 保留用于显式指定。

## 点咖啡 skill 示例

`examples/coffee/deepseek_skill_demo.py` 将 DeepSeek、内置 `my-coffee` skill 和瑞幸咖啡真实 MCP 服务组合使用。启动时会读取 MCP 工具描述，并把真实 schema 暴露给 Agent。Skill 负责约束完整流程：查询门店、确认门店和商品、预览订单，只有在用户明确确认后才创建订单。每轮模型的消息输入、文本输出和工具调用会以缩进 JSON 打印到 stderr，最终答案仍输出到 stdout。

使用 DeepSeek 和瑞幸真实 MCP 服务运行：

```bash
cp .env.example .env
# 在 .env 中设置 DEEPSEEK_API_KEY 和 LUCKIN_MCP_TOKEN。
uv run examples/coffee/deepseek_skill_demo.py --model deepseek-chat "帮我点一杯大杯热拿铁，少糖，1杯"
```

不传 prompt 时会进入交互式多轮会话。后续回复复用同一个 Agent 和会话历史，可以直接回答位置或确认问题，无需重启进程。输入 `/exit` 或 `/quit` 退出：

```bash
uv run examples/coffee/deepseek_skill_demo.py --model deepseek-chat
```

`LUCKIN_MCP_URL` 默认是 `https://gwmcp.lkcoffee.com/order/user/mcp`。Token 只从环境变量或 `.env` 读取，示例不会保存或打印它。

`.env.example` 同时提供 `ANTHROPIC_API_KEY` 和 `ANTHROPIC_MODEL`，用于显式构造 `AnthropicClient`；包不会自动选择供应商。

运行完整离线校验：

```bash
uv run ruff check .
uv run pytest
node check_readme.mjs
```

## 关于 AI Agent 的五个问题

**1、人人都是 Builder 了，那谁是 User？** 两者都有。初期 Builder 为自己造工具；长远看，User 成长为 Builder。

**2、Demo 离生产到底有多远？** 隔着可靠性、可观测性、成本控制、安全防护和持续评测。这个脚手架要逐层兑现这些工程。

**3、业务离了 AI 还转不转，为什么要 AI？** AI 的价值不是替代旧引擎，而是探索以前做不到的新模式和新市场。

**4、AI 时代应该怎么给自己定价？** 按创造的结果和商业价值，而不是按工时。

**5、一定需要用最好的 AI 吗？** 不一定。最适合场景、能以合理成本解决问题的模型才是最好的。

这五个答案对应三项设计：分层兑现工程、模型层不绑供应商、fake LLM 让每个人都能读和改。

## 路线图

六个里程碑均已实现，并有离线测试覆盖。

| 里程碑 | 交付什么 | 状态 |
| :--- | :--- | :--- |
| M1 最小循环 | SessionLog + ReAct + 五段管线（ask/post no-op）+ weather，fake LLM 离线跑通 | 已实现 |
| M2 工具管线 | 作用域注册表 + 安全策略 / 沙箱 + client 重试 | 已实现 |
| M3 上下文与记忆 | 预算裁剪、规划 / 反思策略、内存 / JSONL 文件 / SQLite | 已实现 |
| M4 会话与驱动 | Agent send、流式、OpenAI / Anthropic client、plugin 服务 | 已实现 |
| M5 调度与供给 | 批次调度器、四类提示词 provider、技能按需加载 | 已实现 |
| M6 任务委托 | SubAgent 继承、handoff、子会话、深度与预算限制 | 已实现 |

有想做的能力？欢迎提 issue。

## 许可证

[MIT](LICENSE) © 2026 Soyoger
