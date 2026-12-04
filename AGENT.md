# AGENT.md

本文件指导编码代理在本仓库中工作。项目名称为 **Agent-Scaffold**。

## 1. 项目状态

- S0–S12 已完成，M1–M6 的参考实现和离线示例均已落地。
- 架构事实以 `docs/design-structure.md` 为准；文档明确区分已实现能力与后续演进。
- 分步骤实施记录以 `docs/vibe-coding-plan.md` 为准。
- README 只描述已经存在或明确标记为后续演进的能力。

## 2. 目标与边界

这是一个 Python 实现的通用 Agent 脚手架，对标 Pi、DSH 的极简 harness 思路。

核心目标是：

- 每一层小到可以读完。
- 组装路径显式可见。
- fake LLM 让示例和测试离线运行。
- 会话历史、工具调用和提示词版本可以调试。

明确不做：

- DI 容器、插件自动扫描、隐式注入。
- 没有真实用例的抽象。
- 多 Agent 编排器或 DAG。
- 默认向量库、Web UI、生产级部署。
- `utils/` 杂物抽屉。

## 3. 不可破坏的架构不变量

### 3.1 分层与依赖

- `core` 只使用标准库。
- 依赖方向：`examples → plugins → agent/loops → L3 → safety → protocols → core`。
- 六个能力层互不 import；`tools → safety` 是唯一例外。
- 供应商 SDK 只能出现在 `protocols/`，且必须 lazy import。
- `src/trace.py` 是兼容 shim，实际实现位于 `src/tracing.py`，避免与标准库 `trace` 冲突；它只依赖 core 和 OTel，脱敏函数由 Wiring 注入。
- 新增依赖必须归属于明确层，不能放进 core。

### 3.2 包布局

- `src/` 下直接放 `core/`、`protocols/`、`safety/` 等顶层包。
- 不创建 `agent_loop/` 中间包。
- import 形式为 `from core.session import SessionLog`。
- 修改 `pyproject.toml` 时显式配置 src 包根。

### 3.3 Session 与历史

- 每个 Agent 持有自己的 `SessionLog`。
- 根 Session 表示运行时上下文；子 SessionLog 通过 `parent_id` 关联。
- 每个 SessionLog 只有一个写入者，即对应 Agent 的调用线程；worker 只返回 `ToolExecutionRecord`，不能 append。
- `history()` 返回 `HistoryItem` 序列，不能降级成只有 role/content 的列表。
- `Message` 保持冻结，仅含 `role` 和 `content`。
- `Response` 必须能承载零到多个 `ToolCall`。
- `ToolCall.args` 与 `SessionEvent.payload` 只保存规范 JSON 文本。
- M1 结束原因固定为 `completed / guard_tripped / error / cancelled`。
- `StepOutcome` 包含最终消息、`StepEnd` 和本步 usage。
- `TurnResult` 返回 session_id、最终消息、结束原因、累计 usage 和 step 数。
- 事件必须包含 `seq / timestamp / session_id / type / payload / schema_version`。
- M1–M6 的 SessionLog 是进程内存储；`runs/` 中的脱敏 trace 不是重放源。

### 3.4 工具执行

- 工具固定走 `pre → ask → guard → execute → post`。
- M1 的 ask/post 允许是 no-op，但五个阶段不可省略。
- 所有失败统一为 `ToolResult {call_id, name, is_error, content}`。
- pre 投票只能收紧：`deny > ask > allow`。
- ask 默认关闭；危险工具默认要求确认。
- 审批必须绑定 `call_id` 和规范化参数哈希。
- 工具默认互斥；只有 `is_concurrency_safe=True` 才能并行。
- 所有 `tool/call` 在 dispatch 前写入；`tool/result` 按模型顺序写回。
- 取消只在批间生效；turn 结束前必须等待 worker drain。
- 进程内工具只承诺协作式取消；硬超时只用于 sandbox 子进程。
- 捕获 `Exception`，不要吞掉 `KeyboardInterrupt` 或 `SystemExit`。

### 3.5 上下文与提示词

- prompts 管措辞，context 管组装。
- 稳定 system 前缀、当前 runtime-context 快照、HistoryItem 序列分开处理。
- 旧 runtime-context 快照保留在 log 中，但不进入当前历史投影。
- 不重复注入 skill 列表、记忆或 observation。
- 无状态模型 API 每次仍发送完整当前上下文；不要承诺手动缓存命中。
- 修改提示词必须升 version。

### 3.6 记忆

- 记忆必须有 scope、id、source 和时间。
- 支持 `remember / recall / update / forget`。
- `MarkdownMemory` 当前以 `memory.jsonl` 持久化，类名保留 Markdown 记忆目录的兼容含义，不宣称标准 Markdown 文件格式。
- SubAgent 默认不能读取父 Agent 的私有长期记忆。
- SQLite 中文检索使用明确的分词策略，并有中文测试。
- 不引 ORM，不默认引入向量库。

### 3.7 委托

- SubAgent 继承 Agent，不另写循环。
- handoff registry 只存 callable provider。
- `Run` 面向调用方提供 `cancel / done / read_output`；`done` 是 `threading.Event`，provider 用 `finish()` 标记完成。
- `read_output()` 在完成前抛出明确错误。
- 默认最大委托深度为 4，并检测 parent 链循环。
- 子任务共享父级剩余预算。

### 3.8 可观测性

- OTel 是出口，不是历史来源。
- 默认 console + JSONL；OTLP 可选。
- 所有 trace 通道默认只记录元数据；内容记录必须显式开启。
- exporter 故障、队列满和超时不能改变 Agent 结果。
- 工具 span 使用 `ToolExecutionRecord` 的真实起止时间。
- SDK 和 semconv 版本通过 `uv.lock` 锁定。

## 4. 开发流程

1. 先读 `docs/design-structure.md` 的对应层、当前里程碑和 `docs/vibe-coding-plan.md` 的当前步骤。
2. 先写失败测试，再写最小实现。
3. 只实现当前里程碑范围；不为未来预留空目录。
4. 修改公共契约时，同时更新规划、AGENT.md、测试和示例。
5. 每个里程碑交付可运行示例和离线测试。
6. 不提交代码，除非用户明确要求 commit。

## 5. 测试要求

- 所有测试必须离线，使用 fake LLM。
- session 测试覆盖规范 JSON、事件信封、单写入者、历史投影和结束原因。
- 工具测试覆盖未知工具、畸形参数、拒绝、异常和统一结果。
- pipeline 测试覆盖五段顺序、投票收紧和 M1 的 ask/post no-op。
- scheduler 测试覆盖 barrier、顺序写回、取消、drain 和合成错误。
- 协议测试覆盖 OpenAI/Anthropic 历史回放和流式畸形工具 JSON。
- memory 测试覆盖作用域、更新、删除和中文检索。
- trace 测试覆盖默认元数据、脱敏、真实 span 时序和 exporter 故障隔离。
- 架构测试检查 import 方向与 core 零依赖。

## 6. 代码风格

- Python >=3.11。
- 使用类型注解、冻结 dataclass 和 Protocol。
- 单文件优先；超过约 300 行先按职责拆分。
- 不自动扫描插件，不使用 entry-point 魔法。
- registry 注册必须返回幂等 undo。
- 共享代码进入语义所属层，不创建 `utils/`。

## 7. 文档与命名

- 英文主 README 与中文 README 同步修改。
- README 中的命令必须真实可运行；未实现能力保持 planned。
- 项目名称统一使用 `Agent-Scaffold`；仓库 clone URL 和本地目录名保留实际的小写 `agent-scaffold`。
- 修改 README 后运行 `check_readme.mjs`。
- 不创建修订版本号或修订记录章节。

## 8. 当前实施入口

S0–S12 已完成。后续工作先提 issue，确认真实用例后再扩展；不要重新执行已完成步骤。

脚本化 LLM 示例位于 `examples/base/`；其中 01 和 03 会通过 weather 工具访问高德真实天气 HTTP 接口，需要网络和 `AMAP_KEY`（Web 服务类型 key），示例入口会加载 `.env`。天气工具本身只读取进程环境变量，直接使用时由调用方负责加载 `.env`。`examples/coffee/deepseek_skill_demo.py` 只提供真实路径，通过 `tools/mcp.py` 动态加载瑞幸 MCP 工具 schema，需要 `DEEPSEEK_API_KEY` 和 `LUCKIN_MCP_TOKEN`，并遵循 skill 的门店、商品、预览和下单确认约束；不传 prompt 时进入交互式多轮会话，复用同一个 Agent 历史，输入 `/exit` 或 `/quit` 退出。`examples/weather/stream_demo.py` 和 `examples/weather/non_stream_demo.py` 是显式启用的真实调用示例，需要 `DEEPSEEK_API_KEY`，不进入离线验收命令。Anthropic 配置用于调用方显式构造 `AnthropicClient`。

全量验收命令：

```bash
uv sync
uv run ruff check .
uv run pytest
node check_readme.mjs
uv run examples/base/01_minimal_agent.py --fake
uv run examples/base/02_tool_calling.py --fake
uv run examples/base/03_session_turns.py --fake
uv run examples/base/04_scheduler_batches.py --fake
uv run examples/base/05_prompt_skill_providers.py --fake
uv run examples/base/06_subagent_handoff.py --fake
```
