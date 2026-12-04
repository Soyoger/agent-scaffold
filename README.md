<h1 align="center">Agent-Scaffold</h1>

<p align="center"><b>A Python agent scaffold, in the spirit of Pi and DSH.<br>Every layer is small enough to read. Assembly is always explicit.</b></p>

<p align="center">
  <img src="https://img.shields.io/badge/status-early%20stage-orange?style=flat-square&labelColor=16181d" alt="Status: early stage">
  <img src="https://img.shields.io/badge/python-3776ab?style=flat-square&labelColor=16181d&logo=python&logoColor=white" alt="Python">
</p>

<p align="center"><a href="#what-is-this">What is this</a> · <a href="docs/design-structure.md">Architecture</a> · <a href="docs/vibe-coding-plan.md">Development plan</a> · <a href="AGENT.md">Agent guide</a> · <a href="#install">Install</a> · <a href="#roadmap">Roadmap</a> · <a href="README.zh-CN.md">简体中文</a></p>

> **M1–M6 implemented.** The scaffold now has a runnable Agent loop, tool pipeline, model adapters, memory, scheduling, skills, and delegation. The [architecture doc](docs/design-structure.md) describes the design, the [development plan](docs/vibe-coding-plan.md) records the completed steps, and the base examples run offline with `--fake`. Opt-in DeepSeek examples demonstrate real model calls.

## What is this

A general-purpose Python agent scaffold, in the spirit of minimal harnesses like Pi and DSH (DeepSeek Harness). The implemented core:

- **The session log is the only history source.** History comes from an append-only log; tool calls keep their full correlation.
- **Tools run a fixed pipeline.** pre → ask → guard → execute → post; every failure becomes a uniform result.
- **Capabilities are registered, and registration is undoable.** Tools, skills, prompts, and subagents join through registries.
- **Subtasks are delegated.** A SubAgent inherits the main Agent, takes a handoff, and feeds output back into the parent session.
- **Offline execution is a first-class path.** The fake LLM covers text, tool calls, streaming, and failures.

Everything serves one loop:

```text
task → think → act → observe → think → … → answer
       └────────── the loop ──────────┘
```

Layer details, architecture diagrams, and the build checklist live in the [architecture doc](docs/design-structure.md). Read [AGENT.md](AGENT.md) before contributing.

## Why another scaffold?

LangChain works, and for shipping a product you probably should use it. Pi and DSH have proven the minimal-harness path, but they are not Python.

This project implements the same design in Python: an append-only session log, undoable registries, a five-stage tool pipeline, and a batch scheduler. The goal is to show the exact prompt, tool-call correlation, and log when an agent stalls or calls the wrong tool.

## Install

You need Git, Python 3.11+, and [uv](https://docs.astral.sh/uv/). Clone and install the project:

```bash
git clone git@github.com:Soyoger/agent-scaffold.git
cd agent-scaffold
uv sync
```

No LLM API key is needed for the base examples below. Examples 01 and 03 call the live AMap weather endpoint and therefore need network access and a Web service key in `AMAP_KEY`; their LLM responses remain scripted. For real model requests, copy `.env.example` to `.env`; it includes AMap, OpenAI, Anthropic, and DeepSeek configuration. The package itself does not select a provider implicitly.

To use the weather tool, apply for an [AMap Web service key](https://lbs.amap.com/dev/key/app), set `AMAP_KEY` in the environment or `.env`, and call `load_dotenv()` in your application entry point. The tool matches the user's query against `amap_city_adcode.json`, passes the matched `adcode` as the AMap `city` parameter, and returns whichever current conditions (`lives`) and forecasts (`forecasts`) the API provides. If your application uses the tool directly without an example's `.env` loading, it must load the environment itself.

## Scripted LLM examples

Each example is self-contained and uses a scripted fake LLM:

```bash
uv run examples/base/01_minimal_agent.py --fake
uv run examples/base/02_tool_calling.py --fake
uv run examples/base/03_session_turns.py --fake
uv run examples/base/04_scheduler_batches.py --fake
uv run examples/base/05_prompt_skill_providers.py --fake
uv run examples/base/06_subagent_handoff.py --fake
```

| Example | What to inspect |
| :--- | :--- |
| 01 | Minimal ReAct loop, weather tool, prompt and trace output |
| 02 | Scoped registry, approval binding, and subprocess sandbox |
| 03 | Agent turns, streaming, context budget, and memory |
| 04 | Safe parallel batches, mutual-exclusion barriers, cancellation, and drain |
| 05 | Four prompt provider kinds and on-demand skill loading |
| 06 | SubAgent handoff, child session, depth and budget limits |

## DeepSeek example

DeepSeek exposes an OpenAI-compatible API, so this example uses `OpenAIClient` with the DeepSeek endpoint. It also runs a real Agent turn and is excluded from offline verification. Thinking-mode `reasoning_content` is preserved and replayed during tool follow-ups.

```bash
cp .env.example .env
# Set DEEPSEEK_API_KEY in .env, then choose a model:
uv run examples/weather/stream_demo.py --model deepseek-chat "杭州天气怎么样？"
```

For non-streaming calls, use the corresponding script:

```bash
uv run examples/weather/non_stream_demo.py --model deepseek-chat "杭州天气怎么样？"
```

Configuration priority is CLI argument > environment variable / `.env` > default:

- `DEEPSEEK_API_KEY`: required; never hardcode it in source.
- `DEEPSEEK_MODEL`: the example code defaults to `deepseek-flash`; `.env.example` provides `deepseek-chat`; override with `--model`.
- `DEEPSEEK_BASE_URL`: defaults to `https://api.deepseek.com/v1`; override with `--base-url`.
- Streaming is enabled by default; `--stream` remains available for explicit use.

## Coffee skill example

`examples/coffee/deepseek_skill_demo.py` combines DeepSeek with the built-in `my-coffee` skill and the real Luckin Coffee MCP server. At startup it reads the MCP tool descriptors and exposes their schemas to the agent. The skill controls the flow: query shops, confirm a shop and product, preview the order, then create it only after explicit confirmation. Each model round's message input, text output, and tool calls are printed to stderr as indented JSON; the final answer stays on stdout.

Run it with DeepSeek and the real Luckin MCP server:

```bash
cp .env.example .env
# Set DEEPSEEK_API_KEY and LUCKIN_MCP_TOKEN in .env.
uv run examples/coffee/deepseek_skill_demo.py --model deepseek-chat "帮我点一杯大杯热拿铁，少糖，1杯"
```

Omit the prompt to start an interactive multi-turn session. Follow-up replies reuse the same Agent and session history, so you can answer location or confirmation questions without restarting the process. Enter `/exit` or `/quit` to leave:

```bash
uv run examples/coffee/deepseek_skill_demo.py --model deepseek-chat
```

`LUCKIN_MCP_URL` defaults to `https://gwmcp.lkcoffee.com/order/user/mcp`. The token is read only from the environment / `.env`; the example never saves or prints it.

`ANTHROPIC_API_KEY` and `ANTHROPIC_MODEL` are also present in `.env.example` for explicit `AnthropicClient` wiring; no provider is selected automatically.

Run the full offline verification suite:

```bash
uv run ruff check .
uv run pytest
node check_readme.mjs
```

## Five questions about AI agents

**1. Everyone is a builder now. So who is the user?** Both. At first, builders build for themselves; over time, users grow into builders.

**2. How far is a demo from production?** Reliability, observability, cost control, safety, and continuous evaluation stand in between. This scaffold will add them layer by layer.

**3. Your business still runs without AI. So why AI?** AI can open new models and markets that were previously out of reach.

**4. How should you price yourself in the AI era?** By the result and business value you create, not by the hour.

**5. Do you have to use the best AI?** No. The best model is the one that fits the scenario and solves the problem at a reasonable cost.

These answers map to three choices: layered engineering, a provider-neutral model layer, and a fake LLM that everyone can read and change.

## Roadmap

All six milestones are implemented and covered by offline tests.

| Milestone | What it delivers | Status |
| :--- | :--- | :--- |
| M1 Minimal loop | SessionLog + ReAct + five-stage pipeline (ask/post no-op) + weather, offline with a fake LLM | implemented |
| M2 Tool pipeline | Scoped registry + policy / sandbox + client retries | implemented |
| M3 Context & memory | Budget trimming, plan / reflection policies, in-memory / JSONL file / SQLite | implemented |
| M4 Session & driver | Agent send, streaming, OpenAI / Anthropic clients, plugin services | implemented |
| M5 Scheduling & providers | Batch scheduler, four prompt provider kinds, on-demand skills | implemented |
| M6 Delegation | SubAgent inheritance, handoff, child sessions, depth and budget limits | implemented |

Have a capability in mind? Open an issue.

## License

[MIT](LICENSE) © 2026 Soyoger
