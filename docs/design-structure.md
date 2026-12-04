# Agent-Scaffold 架构规划

> 定位：Python 实现的通用 Agent 脚手架，对标 Pi、DSH（DeepSeek Harness）等极简 agent harness。
>
> 状态：M1–M6 已实现，S0–S12 已完成。本文同时记录当前实现与后续演进；未实现能力明确标记为“后续”。
>
> 约束：循环可读、每一步决策可见。兑现方式：**每一层都是小模块，参考实现单文件可通读，示例展示完整组装**。

---

## 名词解释

| 名词 | 含义 | 相关契约或位置 |
| :--- | :--- | :--- |
| Agent | 驱动一次任务的执行器，负责模型调用、日志、工具调度和停止判断。 | `Agent.send()` |
| turn | 一次用户输入到最终结果的完整执行周期，可包含多个 step。 | `send()` → `TurnResult` |
| step | 一次模型交互，可包含零到多个工具调用；结束后决定继续或终止 turn。 | `send()` 内的模型循环 |
| handoff | 父 Agent 把子任务委托给具名 SubAgent，子任务输出再回灌父会话。 | `delegate` 工具 / `Run` |
| SubAgent | 复用 Agent 驱动与工具管线，但拥有子 SessionLog、工具作用域和委托预算。 | `agent/subagent.py` |
| Session | 一次运行的根上下文概念；当前直接用带 `parent_id` 的 `SessionLog` 表示会话树。 | `SessionLog.parent_id` |
| SessionLog | 每个 Agent 独占的 append-only 事件日志，是模型历史的唯一来源。 | `append()` / `history()` |
| HistoryItem | 模型历史投影中的一项，用于保留消息、工具调用和结果的顺序与关联。 | `Message \| ToolCall \| ToolResult` |
| ToolCall | 一次工具调用请求，包含工具名、规范 JSON 参数和稳定调用 ID。 | `name / args / call_id` |
| ToolResult | 一次工具调用的统一结果，成功或失败都使用同一形态。 | `call_id / name / is_error / content` |
| StepPolicy | loops 提供的 step 策略，只准备上下文和观察结果，不拥有 turn 生命周期。 | `prepare()` / `observe()` |
| Wiring | 显式组装各层依赖的普通 dataclass，不使用自动扫描或隐式注入。 | `examples/base/common.py` |
| Run | SubAgent 任务句柄，用于请求取消、查询完成状态和读取最终输出。 | `cancel()` / `done()` / `read_output()` |
| drain | turn 结束前等待已派发 worker 退出或确认取消的过程。 | scheduler / `done()` |
| registry + undo | registry 保存可注册能力；undo 撤销一次注册，插件按逆序卸载。 | tools / skills / prompts / plugins |

## 一、设计原则

1. **分层单一职责。** 一层只干一类事，每个模块小到可以一口气读完。
2. **显式组装。** 示例与用户代码自己把各层接起来（一个 `Wiring` 结构），没有隐式注入、没有自动扫描。
3. **扩展点先有使用方。** Protocol + registry + undo 是扩展机制；每个扩展点至少有一个真实实现。
4. **决策可见。** trace 横切所有层：每轮思考、工具调用、观察、提示词版本都可观察；敏感内容先脱敏。
5. **离线可跑。** fake LLM 是模型层的一等公民，没有 API key 也能跑通示例和测试。
6. **安全默认开启。** 迭代上限、模型请求超时、重试默认生效；危险工具默认确认。
7. **日志先行。** 先写 log 再运行：历史从 session log 推导，每个工具调用必有对应结果。
8. **注册可撤销。** 任何注册都返回幂等 undo；plugin 卸载按逆序撤销，活跃 turn 使用注册快照。
9. **故障边界明确。** 工具异常、遥测异常、取消和进程信号分别处理，不混为一谈。
10. **承诺与能力一致。** 进程内日志不宣称可崩溃重放；协作式取消不宣称可强制杀死线程。

## 二、分层总览

| 层 | 目录 | 回答的问题 | 依赖 |
| :--- | :--- | :--- | :--- |
| L4 驱动与循环层 | `agent/` `loops/` `plugins/` | 下一步干什么、何时停、能力由谁提供 | L3 全部 + L2 + L1 + L0 |
| L3 能力层 | `context/` `memory/` `tools/` `skills/` `prompts/` `subagents/` | 看到什么、记得什么、能做什么、会做什么、话怎么说、能委托谁 | L2 / L1 / L0，互不 import |
| L2 安全防护层 | `safety/` | 这一步允不允许做 | 仅 L0 |
| L1 模型层 | `protocols/` | 怎么和模型说话、模型什么能力、调用怎么可靠 | 仅 L0 |
| L0 核心层 | `core/` | 数据长什么样、契约是什么、会话记在哪 | 零依赖（仅标准库） |
| 横切 | `trace.py` / `tracing.py` | 每一步怎么被看见 | OTel SDK；redactor 由组装注入 |

## 三、整体架构设计图

### 分层与依赖

```text
┌────────────────────────────────────────────────────────────────┐
│  examples/          用户代码：显式 Wiring 组装，无隐式注入        │
└──────────────────────────────┬─────────────────────────────────┘
                               ▼
┌────────────────────────────────────────────────────────────────┐
│  L4  plugins/ ──► agent/（send + SubAgent）  loops/（策略）       │
└──────────────────────────────┬─────────────────────────────────┘
                               ▼
┌────────────────────────────────────────────────────────────────┐
│  L3  context │ memory │ tools │ skills │ prompts │ subagents    │
│      （六层互不 import，协作由 L4 接线；tools → safety 唯一例外） │
└──────────────────────────────┬─────────────────────────────────┘
                               ▼
┌────────────────────────────────────────────────────────────────┐
│  L2  safety/        允不允许：policy / guards / sandbox / redact │
└──────────────────────────────┬─────────────────────────────────┘
                               ▼
┌────────────────────────────────────────────────────────────────┐
│  L1  protocols/     模型：openai_compat │ anthropic_compat │ fake│
└──────────────────────────────┬─────────────────────────────────┘
                               ▼
┌────────────────────────────────────────────────────────────────┐
│  L0  core/          类型 + 契约 + Session（唯一历史来源）         │
└────────────────────────────────────────────────────────────────┘
        tracing.py 横切所有层（OpenTelemetry，与 session 事件流同源）
        trace 不 import safety；脱敏函数由 Wiring 注入
```

### 一个 turn 的运行时序

```mermaid
sequenceDiagram
    participant U as 用户
    participant A as Agent（loop 线程）
    participant L as SessionLog
    participant M as LLM（client）
    participant S as scheduler
    participant W as worker 线程

    U->>A: send(user_text)
    A->>L: append 用户消息
    loop 每个 step，直到明确结束原因
        A->>L: history() 推导 HistoryItem
        A->>M: chat_stream(history, tool schemas)
        M-->>A: 文本 / 工具调用事件
        A->>L: append 模型事件（完整调用后才可 dispatch）
        alt step 含工具调用
            A->>L: append 全部 tool/call（dispatch 前）
            A->>S: dispatch 批次
            S->>W: 安全批并行 / 互斥批 barrier
            W-->>S: ToolExecutionRecord（结果 + 真实起止时间）
            S-->>A: 按模型调用顺序返回
            A->>L: append tool/result（顺序写回）
        else 无工具调用
            A->>L: 结束本轮 step（无独立事件）
        end
    end
    A->>L: append turn/end
    A-->>U: TurnResult
```

### handoff 委托

```text
父 Agent ──delegate 工具──► handoff registry（依名称找 provider）
                              │  provider(LaunchRequest) -> Run
                              ▼
                        SubAgent（继承 Agent）
                        ├─ 子 SessionLog（parent_id 关联）
                        ├─ 自己的工具作用域层（覆写 global）
                        └─ Run 包装：cancel / done / read_output
                              │
                              ▼
                  输出以 tool/result 回灌父 SessionLog
```

## 四、目录结构

以下为当前已落地的结构（省略各包的 `__init__.py`）：

```text
agent-scaffold/
├── AGENT.md                   # 编码代理工作约定与架构不变量
├── check_readme.mjs           # README 本地链接与示例命令校验
├── README.md / README.zh-CN.md / LICENSE / .gitignore
├── pyproject.toml / uv.lock   # 元数据、依赖与锁文件
├── .env.example               # OPENAI_* / ANTHROPIC_* / DEEPSEEK_* / OTEL_*
├── .github/workflows/ci.yml   # 离线 lint、test、README 校验
├── docs/
│   ├── design-structure.md    # 架构设计与实现边界
│   └── vibe-coding-plan.md    # S0–S12 实施记录
├── src/
│   ├── core/                  # L0：类型、事件、SessionLog、错误、纯配置
│   ├── protocols/             # L1：Protocol、fake、OpenAI/Anthropic、画像、可靠调用
│   ├── safety/                # L2：guards、policy、sandbox、redact
│   ├── context/               # L3：assemble、window
│   ├── memory/                # L3：base、session、markdown（JSONL）、sqlite
│   ├── tools/                 # L3：base、registry、pipeline、scheduler、MCP、builtin/weather
│   ├── skills/                # L3：loader、providers、tool（SkillLoader）、library/my-coffee
│   ├── prompts/               # L3：render、registry、templates/system.react.md
│   ├── subagents/             # L3：handoff（LaunchRequest / Run / HandoffRegistry）
│   ├── agent/                 # L4：agent、subagent、registry
│   ├── loops/                 # L4：react、plan_execute、reflection
│   ├── plugins/               # L4：base、delegate、skill_tool
│   ├── trace.py               # 兼容 shim
│   └── tracing.py             # OTel 实现，避开标准库 trace 名称
├── examples/
│   ├── base/                  # 脚本化 fake LLM 示例（01/03 的 weather 需要网络）
│   │   ├── common.py
│   │   ├── 01_minimal_agent.py
│   │   ├── 02_tool_calling.py
│   │   ├── 03_session_turns.py
│   │   ├── 04_scheduler_batches.py
│   │   ├── 05_prompt_skill_providers.py
│   │   └── 06_subagent_handoff.py
│   ├── deepseek/
│   │   ├── stream_demo.py       # OpenAI 兼容协议接入 DeepSeek，默认流式
│   │   └── non_stream_demo.py   # OpenAI 兼容协议接入 DeepSeek，非流式
│   └── coffee/
│       └── deepseek_skill_demo.py # DeepSeek + my-coffee skill + 真实 MCP
├── tests/                     # 离线单元、集成与架构测试
└── runs/                      # 脱敏 trace JSONL，不是 Session 重放源，gitignore
```

## 五、各层设计

### core（L0）

纯数据与契约，只用标准库。关键类型：

```python
from dataclasses import dataclass
from datetime import datetime
from typing import Literal

@dataclass(frozen=True)
class ToolCall:
    name: str
    args: str                 # 规范 JSON 对象文本；入 log 前序列化
    call_id: str

@dataclass(frozen=True)
class ToolResult:
    call_id: str
    name: str
    is_error: bool
    content: str

@dataclass(frozen=True)
class Message:
    role: str                 # "user" | "assistant" | "tool"
    content: str
    reasoning_content: str | None = None

@dataclass(frozen=True)
class Usage:
    input_tokens: int
    output_tokens: int
    cost: float

@dataclass(frozen=True)
class Response:
    message: Message
    tool_calls: tuple[ToolCall, ...]
    usage: Usage

EndReason = Literal["completed", "guard_tripped", "error", "cancelled"]

@dataclass(frozen=True)
class StepEnd:
    reason: EndReason
    detail: str | None = None

@dataclass(frozen=True)
class StepOutcome:
    message: Message
    end: StepEnd
    usage: Usage

@dataclass(frozen=True)
class TurnResult:
    session_id: str
    message: Message
    end_reason: EndReason
    usage: Usage
    steps: int

@dataclass(frozen=True)
class SessionEvent:
    seq: int
    timestamp: datetime
    session_id: str
    type: str
    payload: str              # 规范 JSON 文本；入 log 前序列化
    schema_version: int = 1

HistoryItem = Message | ToolCall | ToolResult
```

`LaunchRequest` 位于 `subagents/handoff.py`，`MemoryRecord`、`MemoryScope` 位于 `memory/base.py`，`SkillSummary` 位于 `skills/providers.py`；它们都是冻结 dataclass。`Wiring` 是普通 dataclass，不是 DI 容器。

**规范 JSON 与不可变性（D23）**

- `ToolCall.args` 与 `SessionEvent.payload` 只保存规范 JSON 文本。
- 规范 JSON 使用 UTF-8、键排序、紧凑分隔符、保留中文且禁止 NaN。
- 入 log 前完成序列化；后续读取只解析，不改写原始文本。
- 审批哈希、trace 和协议回放都使用同一份规范 JSON。

**Message 格式（D18）**

- `Message` 仍是冻结 dataclass，只有 `role` 和 `content`。
- 工具调用与结果不是 Message 字段，而是 session log 事件。
- `Response.message` 只承载文本；`Response.tool_calls` 承载零到多个完整调用。
- 供应商特有字段只在适配文件组装，不进 core。

**统一历史投影（D22）**

- `SessionLog.history()` 返回 `tuple[HistoryItem, ...]`，不是只剩 role/content 的消息列表。
- `HistoryItem` 保留调用顺序、call_id、工具名和结果，供适配层无损回放。
- OpenAI 的 assistant tool_calls、tool_call_id，Anthropic 的 tool_use、tool_result 都在适配层生成。
- 被后续 `runtime-context` 快照取代的旧快照仍留在 log 中，但不进入模型历史投影。

**事件信封与持久化边界（D23）**

- 每个事件包含 `seq / timestamp / session_id / type / payload / schema_version`。
- `seq` 在单个 SessionLog 内严格递增；payload 入 log 前序列化为规范 JSON。
- M1–M6 的 SessionLog 默认进程内存储，core 不做 IO。
- `runs/` 下的 trace JSONL 经过脱敏，且格式是 OTel span，不是 Session 重放源。
- 崩溃重放需要后续新增 `SessionStore`，必须有真实用例后才实现。

**全局 Session（`session.py`，D11）**

- 当前实现直接使用 `SessionLog(session_id, parent_id)` 表示会话树；没有独立的根 `Session` 对象。
- 每个 Agent 持有自己的 `SessionLog`；子 Agent 的 log 通过 `parent_id` 关联父 Agent。
- SessionLog 是唯一历史来源：模型历史从 log 推导，不维护第二份对话状态。
- 单写入者：每个 log 只有对应 Agent 的调用线程调用 `append()`；worker 只返回记录。
- 当前事件类型：`user/message`、`model/response`、`tool/call`、`tool/result`、`runtime-context`、`turn/end`；没有独立 `turn/start` 或 `step/end` 事件。
- SessionLog 负责历史事实；trace 是独立出口，负责打印、脱敏和导出，不是重放源。

边界：只做数据、契约与最小日志操作（append / 推导），不做 IO。

### protocols（L1 模型层）

三件事，一个边界——全部模型相关知识都在这层，供应商 SDK 只出现在各适配文件。

**1. 协议适配（一协议一文件，D19）**

- `openai_compat.py`：OpenAI 兼容格式互转；`OpenAIClient` 可传入 `base_url` 切换兼容端点。
- `anthropic_compat.py`：Anthropic Messages 格式互转；`AnthropicClient` 支持非流式与流式工具调用。
- 共同输入：`Sequence[HistoryItem]` + 当前工具 schema；共同输出：`Response`。
- 新协议 = 新适配文件实现同一 Protocol，并由调用方显式实例化 client；没有隐式 provider 映射。
- DeepSeek 使用 OpenAI 兼容协议，因此 `examples/weather/stream_demo.py` 和 `examples/weather/non_stream_demo.py` 复用 `OpenAIClient`，仅替换 model、api_key 和 base_url。
- OpenAI 兼容适配保留并回放 thinking 模式的 `reasoning_content`；工具调用时与 `tool_calls` 合并到同一 assistant 消息。
- `.env.example` 提供配置模板；包本身不自动读取 `.env` 或按协议名选择 client。`examples/weather/stream_demo.py` 和 `examples/weather/non_stream_demo.py` 显式调用 `load_dotenv()`，仅在示例入口加载配置。

**2. 流式契约**

- `chat_stream()` 产生类型化 `StreamEvent`：文本增量、工具调用增量、usage、结束。
- 适配层在内部累积完整工具参数；只有完整并通过校验的 `ToolCall` 才能交给 loop。
- 已提交流式输出后发生中断，不自动重试整段请求；记录 partial 事件并结束本次 step。
- 非流式请求可对限流和瞬时错误指数退避；重试不执行工具。

**3. 模型画像（`profiles.py`）**

```python
@dataclass(frozen=True)
class ModelProfile:
    name: str
    protocol: str
    context_window: int
    output_reserve: int
    supports_tools: bool
    supports_parallel_tools: bool
    input_cost_per_1k: float
    output_cost_per_1k: float
```

- 已知模型一个字典 + 保守默认画像；未知模型用默认并打印警告。
- 成本是按画像单价估算，不是账单实测。

**4. 调用客户端（`client.py`）**

- `ReliableClient` 只对非流式 `chat()` 的 `TimeoutError` / `ConnectionError` 重试，使用指数退避和 jitter；流式请求原样透传。
- 请求超时由供应商 SDK 配置；脚手架不额外承诺进程内硬超时。
- 用量上报：返回 `Response.usage`；**只上报，不执法**，预算裁决在 guards。
- trace 由调用方通过 `Tracing.span()` 显式接入；内容是否记录由 trace 策略控制。
- `fake.py` 实现同一 Protocol，返回脚本化 usage 和工具调用。

工具并行用线程（M5），async/await 属后续演进。

### safety（L2）

只依赖 core，「允不允许」的纯决策 + 执行隔离。

- `policy.py`：工具白名单；危险工具执行前确认；为 ask 阶段提供核准者。
- 审批绑定 `call_id + 规范化参数哈希`，不能只批准工具名。
- 没有核准者时 ask 视为 deny；ask 默认关闭，但危险工具默认要求确认。
- `guards.py`：最大迭代数、token/成本预算、模型请求超时、工具协作式截止时间。
- `sandbox.py`：路径解析后校验工作目录，防符号链接绕过；子进程默认不走 shell、带超时、环境变量白名单。
- 进程内工具只能协作式取消；危险或不可信工具必须进 sandbox 子进程以获得硬超时。
- `redact.py`：trace 与日志导出前脱敏 API key 等敏感串。
- 提示注入：观察结果带显式不可信标记；深入防护属后续演进。

### context（L3 上下文组装）

管「这轮给模型看哪些块、什么顺序、超预算裁谁」，不管措辞。

```text
稳定 system 前缀 → 当前 runtime-context 快照 → HistoryItem 序列
工具 schema 作为独立请求字段，不重复塞进 messages
```

- 输入是 prompts 渲染好的 system blocks、当前快照和 `HistoryItem` 序列。
- `runtime-context` 是带 revision 的单一替换块；旧快照留在 log，但不进入当前历史投影。
- skill 列表、当前记忆等动态内容都进入当前快照，不逐轮追加重复块。
- 最新观察已经是 `tool/result` 历史项，不再额外复制一份 observation block。
- 预算来自 `context_window - output_reserve`，并为工具 schema 预留空间。
- token 计数先用保守字符估算；中文按更高 token 密度估算，后续再换 tokenizer。
- 超预算按 priority + 新旧裁剪；`compact.py` 后续按需实现。
- 不 import prompts / memory / skills；块由 agent/loops 备好递进来。

### memory（L3 后端化）

**Memory Protocol 是唯一扩展点（D20、D26）**，三个后端起步。

```python
class Memory(Protocol):
    def remember(self, fact: str, scope: MemoryScope, source: str) -> str: ...
    def recall(self, query: str, k: int, scope: MemoryScope) -> list[MemoryRecord]: ...
    def update(self, memory_id: str, fact: str, scope: MemoryScope) -> None: ...
    def forget(self, memory_id: str, scope: MemoryScope) -> None: ...
```

`MemoryRecord` 包含 `memory_id / scope / content / source / created_at / updated_at`。

| 后端 | 文件 | 形态 | 适用 |
| :--- | :--- | :--- | :--- |
| 内存 | `session.py` | 进程内列表 + 索引 | 当前会话事实 |
| MarkdownMemory | `markdown.py` | 以 `memory.jsonl` 持久化；目录名保留 Markdown 记忆约定 | 长期、可 diff |
| SQLite | `sqlite.py` | stdlib sqlite3 + FTS5 trigram | 长期、查询、中文关键词 |

- scope 至少区分 `session / agent / global`；global 必须显式授权。
- SubAgent 默认不能读取父 Agent 的私有长期记忆。
- 扩展其他数据库 = 新文件实现同一 Protocol，组装代码显式接线。
- 与 `core/session.py` 的分界：后者是事件日志，这里是提炼出的事实记忆。
- 默认不做向量库；检索先关键词，中文检索必须有专门测试。

### tools（L3）

```python
@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    parameters: Mapping[str, Any]     # JSON schema
    fn: Callable[[ToolContext], str]
    dangerous: bool = False
    is_concurrency_safe: bool = False
    supports_cancellation: bool = False
```

`ToolContext` 提供 `call_id / session / cancel_event / deadline`。`ToolExecutionRecord` 包含结果、真实起止时间和 pipeline 事件。

**作用域 registry（`registry.py`，D13）**

- 两层作用域：global + 每个 agent 一层；agent 层可覆写同名 global 工具。
- 可见集 = global ∪ agent 覆写；policy 限制与可见集取交集。
- 每次注册返回幂等 undo；plugin 卸载按逆序调用。
- 活跃 turn 使用注册快照；注册、覆写和 undo 从下一 turn 生效。
- schema 由 `parameters` 生成；执行前用 `jsonschema` 校验参数。

**五段 pipeline（`pipeline.py`，D13）**

```text
pre → ask → guard → execute → post
```

- 每次调用固定走完整流程；任何阶段都可以拒绝。
- M1 实现完整五段，ask 与 post 允许是 no-op，但阶段不可省略。
- 未知工具、参数错误、政策拒绝、运行例外统一转成 `ToolResult`。
- pre 的 allow / ask / deny 投票只能收紧：deny > ask > allow。
- ask 默认关闭；投票为 ask 但没有核准者时视为 deny。
- guard 接 safety：预算、截止时间、沙箱裁决在这。
- 捕获 `Exception`，不吞 `KeyboardInterrupt / SystemExit` 等进程级信号。
- `Tool.execution_mode` 为 `in_process`（默认）或 `subprocess`；subprocess 工具通过 `subprocess_command` 显式提供命令，由 sandbox 执行。

**批次 scheduler（`scheduler.py`，D14、D24）**

- 所有 `tool/call` 在 dispatch 前 append。
- `tool/result` 固定按模型调用顺序写入，不受线程完成顺序影响。
- 只有声明 `is_concurrency_safe=True` 的调用可并行；未声明一律互斥。
- 连续安全调用合成一批；互斥调用各自成批，前一批完成才开始下一批。
- 取消只在批间生效；批内设置 cancel_event，并等待 worker 退出或确认取消。
- 已 dispatch 的协作式任务必须完成 drain 后，本次 turn 才能结束。
- dispatch 前被中止的调用取得合成错误结果；每个调用都有对应结果。
- Agent 调用线程负责 append；worker 只返回 `ToolExecutionRecord`。
- 软超时不保证杀死线程；硬超时只用于 sandbox 子进程。

`builtin/`：weather 从用户原始 query 中匹配 `amap_city_adcode.json` 的 `city`（地级市同时兼容省略“市”的简称），优先选择更长、更靠后的具体地区名；未命中时返回澄清提示，不请求接口。命中后读取环境变量 `AMAP_KEY`，调用 `https://restapi.amap.com/v3/weather/weatherInfo?city={adcode}&extensions=all&key={key}`，将 `lives` 作为实况、`forecasts` 作为预报返回；两者允许仅存在一种，缺失的一方返回 `null`，同时为空才报错。缺少 key 时直接报错，不发起请求。工具声明并发安全并支持协作式取消；HTTP 请求使用标准库 `urllib`，超时为 10 秒。上游失败时，异常保留 HTTP status、`status`、`info`、`infocode`、`error_msg`、`message` 以及原始响应体，但不会主动记录 key；DeepSeek 示例会将工具错误详情打印到 stderr。

### skills（L3）

skill 与 tool 的边界（D6）：

| | tool | skill |
| :--- | :--- | :--- |
| 形态 | 可调用函数 | `SKILL.md`（+ 可选脚本） |
| 进入模型的方式 | function calling schema | 列表摘要常驻 + 完整内容按需加载 |
| 回答的问题 | 「我能调用什么」 | 「这类任务该怎么做」 |
| 执行 | pipeline 执行 | 模型按步骤推理，调用 tool 落地 |

**Provider registry（`providers.py`，D16）**

```python
class SkillProvider(Protocol):
    def list(self) -> list[SkillSummary]: ...
    def get(self, name: str) -> str: ...
```

- registry 保存 provider，不保存 skill 内容。
- provider 分层：后注册的同名项目覆写先前版本；每次注册返回 undo。
- `list()` 摘要进入当前 runtime-context 快照；列表变更才重新生成快照。
- 完整内容通过 skill 工具按需加载，以一般 `tool/result` 写入历史。
- 名称不存在返回一般 `is_error` 结果。
- `loader.py` 扫描 `library/` 的 SKILL.md；frontmatter 只读取顶层 `name` 和 `description`，忽略外部 skill 的 `keywords`、`metadata` 等附加字段及其嵌套内容。
- `library/` 内置 my-coffee skill；点单动作本身是 MCP tool，skill 不执行代码。
- `tools/mcp.py` 通过 Streamable HTTP 调用 MCP，读取 `tools/list` 描述并注册真实 tool schema；token 仅从环境变量读取，不写入日志。
- `examples/coffee/deepseek_skill_demo.py` 只演示真实链路：DeepSeek 先调用 `skill_my-coffee` 加载知识，再调用瑞幸 MCP 工具，并遵循门店确认、商品确认、`previewOrder`、`createOrder` 顺序。示例从 SessionLog 还原并打印每轮模型的消息输入、文本输出和工具调用，便于观察多轮工具协作；不传 prompt 时进入交互式会话，后续回复复用同一个 Agent 和会话历史。

### prompts（L3 提示词管理与构建）

管「话怎么说」：模板、变量、版本。与 context 的分界是 D9；单一 registry 管四类 provider（D15）。

| provider 类型 | 内容 | 进入模型的时机 |
| :--- | :--- | :--- |
| system sections | 固定系统段 | 稳定，跨 turn 不变 |
| dynamic context | 当前 runtime-context 快照 | 变更才重新生成并记录 |
| variables | `{{name}}` 占位符取值 | 渲染时解析 |
| tool schemas | 当前可见工具的 schema | 随作用域快照变化 |

- 组装时产出稳定 system + 当前动态快照；旧快照不进入当前历史投影。
- “变更才重发”指不重复生成旧快照；无状态模型 API 每次仍发送当前完整上下文。
- 稳定前缀用于利用供应商 prompt caching；脚手架不承诺手动缓存命中。
- frontmatter 必含 `name / version / description / variables`；git 即版本历史。
- `render.py` 用 stdlib 渲染 `{{name}}`，并校验无残留占位符。
- 构建流水线：provider 快照 → render → Block → 交给 context 组装。
- skill 列表摘要作为 dynamic context 的一部分；完整内容仍按需加载。
- trace 记录 prompt name + version；改提示词必须升版本。

### subagents（L3 任务交接）

handoff = 委托：父 Agent 把子任务交给具名 SubAgent（D17）。

```python
class Run:
    done: Event
    def cancel(self) -> None: ...
    def read_output(self) -> str: ...
    def finish(self, output: str, error: str | None = None) -> None: ...
```

- `cancel()` 设置取消标记；provider 负责把取消传播给子 Agent，不承诺立即杀死线程。
- provider 在子任务结束且相关 worker drain 后调用 `finish()`，将 `done` 设为完成。
- `read_output()` 在完成前抛出 `RunNotReadyError`；失败或取消完成后抛出 `RuntimeError`。
- `LaunchRequest` 包含 target、task、parent_chain、depth、used_budget、remaining_steps 和 parent 引用。
- provider 依名称注册；registry 不假设线程、子进程或远程实现。
- 委托走 delegate 工具 pipeline；子输出以 `tool/result` 回灌父 SessionLog。
- 默认最大委托深度为 4；沿 parent 链检测循环；子任务不能超过父级剩余预算。
- 参考实现 `agent/subagent.py`：SubAgent(Agent) 复用 send 与 pipeline。
- 不做编排器、不做 DAG 调度。

### loops（L4 循环策略）

loops 只提供 `StepPolicy`，不拥有 turn 生命周期。

- `prepare(session, wiring) -> tuple[str, ...]`：提供可显式组装的 system 文本。
- `observe(session, step, wiring) -> str | None`：根据 step 结果给出 runtime-context 注释。
- Agent 负责模型调用、日志、工具调度、预算与停止；当前 `Agent` 调用 `observe()`，`prepare()` 由示例或调用方按需使用。
- `react / plan_execute / reflection` 策略之间不互相 import。

### agent（L4 通用驱动器）

```python
class Agent:
    def send(self, user_text: str, *, stream: bool = False) -> TurnResult: ...
    def cancel(self) -> None: ...
```

**send() 负责一个 turn（D12）**

1. 非阻塞获取 turn 锁；同一 Agent 并发调用抛 `AgentBusyError`；
2. append 用户消息，创建当前 turn 的工具快照；
3. 在 step 上限内推导历史、裁剪上下文、调用模型并累计 usage；
4. 有工具调用时先写全部 `tool/call`，再执行，最后按模型顺序写 `tool/result`；
5. 根据预算、取消或结束条件退出，append `turn/end` 并返回 `TurnResult`。

- 当前实现没有独立的 `_step()` 方法；一个 step 是 `send()` 内的一次模型交互。
- 结束原因：`completed / guard_tripped / error / cancelled`。
- Agent 调用线程是 SessionLog 唯一写入者；scheduler worker 只返回执行记录。
- 默认工具串行执行；调用方可注入 scheduler executor。
- AgentRegistry 保存 Agent 工厂，`get()` 时显式构造实例。

**SubAgent 继承主 Agent（D21）**

- SubAgent(Agent) 复用 send 与 pipeline。
- 差异：子 SessionLog、复制父级可见工具、独立记忆作用域、委托深度与预算。
- provider 将 SubAgent 的最终输出写入 Run；Run 语义见 subagents 层。

### plugins（L4 显式组装）

```python
class Plugin(Protocol):
    def register(self, ctx: Ctx) -> Undo: ...
```

- `Ctx` 是普通 dataclass：tool registry、prompt registry、SessionLog 和可选 agent_id。
- `PluginManager` 显式 add/load/unload；也接受 callable plugin。
- 卸载按逆序执行 undo，每个 undo 幂等；加载后不能继续 add。
- plugin 由组装代码显式安装；卸载按注册逆序调用 undo 链。
- undo 必须幂等；覆盖注册按栈式规则恢复。
- 活跃 turn 使用快照，registry 变更从下一 turn 生效。
- 不自动扫描、不读 entry-point、不做隐式注入。

### trace（横切，OpenTelemetry）

基于 OpenTelemetry：`Tracing.span()` 是显式出口，不自动消费 session 事件流。**OTel 是可观测性出口，不是历史来源**。

| 调用方提供的 span 名称 | 用途 |
| :--- | :--- |
| `agent.turn` | 一次 send 的生命周期 |
| `agent.step` | 一次模型交互 |
| `llm.chat` | 模型请求与 usage |
| `tool.<name>` | 工具执行；调用方传入真实起止时间 |

**导出通道**

- 支持 console、JSONL 和注入自定义 exporter；默认不开启任何 exporter。
- 所有通道默认只记录元数据。
- 设置 `OTEL_CAPTURE_CONTENT=true` 后，传入的 content 经 redactor 脱敏才记录。
- OTLP 需要后续显式接入 `opentelemetry-exporter-otlp-proto-http`，当前未实现自动配置。
- `runs/` 保存脱敏 trace JSONL，不承担 Session 持久化。

**故障与依赖边界（D25）**

- trace 只依赖 core + OTel SDK；redactor 由 Wiring 注入，不 import safety。
- 每个 Wiring 创建独立 tracer provider；测试不修改进程级全局 provider。
- exporter 异常、队列满、超时都不能改变 Agent 的返回结果。
- 使用有界队列和导出超时；遥测写入必须是 no-throw。
- SDK 与 semconv 版本通过 uv.lock 锁定。
- 不做 UI、不做数据库。

## 六、依赖方向

```text
examples ──► plugins ──► agent / loops ──► context / memory / tools / skills / prompts / subagents ──► safety ──► protocols ──► core
                     └──────────────────── 任意层 ─────────────────────► trace（core + OTel SDK）
```

硬规则：

1. **只许向下**：反向 import 一律禁止。
2. **能力层互不 import**：协作由 agent/loops 接线；tools → safety 是唯一例外。
3. **供应商 SDK 只出 protocols**：其他第三方依赖随语义层声明；core 保持零依赖。
4. **trace 不 import 上层**：脱敏通过注入，不形成 safety → trace → safety 环。
5. **log 只有一个写入者**：每个 SessionLog 只有对应 Agent 的调用线程 append。
6. **registry 不假设实现**：存工厂、provider 或 callable；运行方式由 plugin / 用户代码决定。
7. **测试架构边界**：用 import 检查防止依赖回退和通用顶层包冲突。

## 七、关键决策

按一个 turn 的流水线顺序排列。D 编号是稳定 ID，不代表顺序。

**① 会话基础**

- **D11：SessionLog 是唯一历史来源。** 每个 Agent 持有自己的 log；子 log 用 parent_id 关联；单写入者。
- **D18：Message 不与 provider 绑定。** 冻结 dataclass，仅 role + content；工具调用与结果是 log 事件。
- **D22：历史投影保留工具事件。** `history()` 返回 `HistoryItem` 序列；适配层负责供应商形状。
- **D23：事件有信封，持久化边界明确。** seq、时间、schema_version 必填；M1–M6 进程内存储，trace 不是重放源。

**② 驱动**

- **D12：send 管 turn。** Agent 拥有生命周期；send 内部按 step 循环，当前没有独立 `_step()` 方法。
- **D1：loops 只提供 step 策略。** 组装永远显式；策略不拥有第二个 turn 循环。

**③ 组装**

- **D9：prompts 管措辞，context 管组装。** 模板渲染产出 Block；两者互不 import。
- **D15：单一 registry 管四类 provider。** 当前动态快照可替换；旧快照不进历史投影；网络请求仍发送完整当前上下文。
- **D16：skills 存 provider 不存内容。** 列表摘要进入当前快照；全文经 skill 工具按需加载。
- **D6：skill 是知识，tool 是函数。** skill 不执行代码。

**④ 模型调用**

- **D3：适配、画像、调用分开。** 都住 protocols；供应商 SDK 只在适配文件。
- **D19：一协议一文件。** 新协议 = 新文件 + 调用方显式选择 client。
- **D4：fake LLM 一等公民。** 同一 Protocol，含脚本化 usage、工具调用和流式。
- **D10：调用只上报，不执法。** client 报 usage，guards 裁预算；流式中断不自动重试。

**⑤ 工具执行**

- **D13：作用域 registry + 五段 pipeline。** global + agent 覆写；投票只收紧；审批绑定调用与参数；注册可撤销。
- **D14：scheduler 先写 log 再 dispatch。** 顺序写回；安全批并行；互斥批 barrier；批间取消；合成错误。
- **D24：超时与取消分级。** 进程内工具协作式取消；硬超时只用于 sandbox 子进程；turn 结束前必须 drain。

**⑥ 安全**

- **D7：安全默认开启。** guards 默认生效；危险工具默认确认；不可信工具进沙箱。

**⑦ 记忆**

- **D8：记忆后端化。** 内存 / JSONL 文件 / SQLite 起步；向量库后续演进。
- **D20：Memory Protocol 可扩展。** 其他数据库显式接线，不引 ORM。
- **D26：记忆有作用域和生命周期。** 支持 update / forget；SubAgent 默认隔离；中文检索单独测试。

**⑧ 委托**

- **D17：handoff 即委托。** callable provider + Run；限制深度、循环和预算。
- **D21：SubAgent 继承主 Agent。** 复用 send；差异是子 log、工具作用域、记忆作用域和 provider。

**⑨ 观测**

- **D5：trace 基于 OpenTelemetry。** 支持 console + JSONL，OTLP 可后续接入；OTel 不是历史来源。
- **D25：遥测隔离且默认保护内容。** redactor 注入；exporter 故障不影响 Agent；所有通道的内容记录默认关闭。

**⑩ 工程底座**

- **D2：src 直挂分层包 + uv，Python >=3.11。** 无中间包；PyPI 发布前需重新加命名空间。

## 八、命名约定

- 离线示例：`examples/base/NN_snake_case.py`，编号只增不改。
- 真实供应商示例：`examples/<provider>/`，显式配置、显式启用，不进入离线校验套件。
- import：层即顶层包，不写 `agent_loop.` 前缀。
- `examples/base/` 必须能离线跑（`--fake`），与 tests 共用 fake fixture。
- 提示词：`prompts/templates/角色.用途.md`，frontmatter 含 version。
- 技能：`skills/library/<skill-name>/SKILL.md`。
- session 事件：`域/动作`；事件信封字段固定。
- trace：`runs/<session-id>/trace.jsonl`，不是 Session 重放源。
- span：`agent.turn / agent.step / llm.chat / tool.<name>`。
- 模块单文件优先，超过约 300 行先问能否拆职责。

## 九、落地路线

每个里程碑交付可运行示例 + 离线测试。

| 里程碑 | 交付 | 点亮的层 / 模块 | 状态 |
| :--- | :--- | :--- | :--- |
| M1 | `examples/base/01_minimal_agent.py` | 最小 SessionLog、core 契约、OpenAI/fake/client、prompts 最小、context 组装最小、weather、五段 pipeline（ask/post no-op）、guards、redact、trace、react StepPolicy | 已实现 |
| M2 | `examples/base/02_tool_calling.py` | 作用域 registry、policy、sandbox、client 重试 | 已实现 |
| M3 | `examples/base/03_session_turns.py` 前半 | context/window、plan/reflection StepPolicy、memory 三后端、提示词模板扩展 | 已实现 |
| M4 | `examples/base/03_session_turns.py` | Agent send、流式、OpenAI/Anthropic client、plugins、AgentRegistry、Session 树 | 已实现 |
| M5 | `examples/base/04_scheduler_batches.py` + `examples/base/05_prompt_skill_providers.py` | scheduler、四类 prompt provider、skills provider + skill 工具 | 已实现 |
| M6 | `examples/base/06_subagent_handoff.py` | handoff、SubAgent、delegate、子 SessionLog、深度与预算限制 | 已实现 |

后续演进：持久化 SessionStore、任意进程内工具硬超时、上下文摘要、MCP、提示注入防护、向量记忆、async/await、Jinja2、提示词评测、skill 语义匹配。

M1–M6 的双语 README 状态已同步为已实现，并附真实离线命令。

## 十、演进规则与反目标

**演进规则**

- 目录按需创建，不预建空目录。
- 新能力先有真实用例，再进层；扩展点至少有一个实现。
- 新想法先进 issue，确认假设后再建文件。
- 修改架构契约时，先更新规划与 AGENT.md，再改代码和测试。

**反目标**

- DI 容器、自动扫描、配置框架。
- 没有当前用例的抽象接口。
- 远程模型目录、提示词数据库。
- 默认向量库。
- Web UI、生产级部署、编排器 / DAG。
- `utils/` 杂物抽屉。
- 把脱敏 trace 当作可重放 Session。
- 用线程取消承诺硬超时。
- 在 core 引入第三方依赖。

## 十一、M1 初始落地清单（已完成）

1. `pyproject.toml`：Python >=3.11；依赖 openai、anthropic、python-dotenv、jsonschema、opentelemetry-api、opentelemetry-sdk；dev 组 pytest、pytest-cov、ruff；src 为包根。
2. `uv sync` 生成 `uv.lock`，纳入版本控制范围；`.gitignore` 包含 `runs/` 与 `.tmp/`。
3. `core/types.py`：Message、ToolCall、ToolResult、Response、HistoryItem、EndReason、StepOutcome、StepEnd、TurnResult。
4. `core/events.py`：SessionEvent 信封与事件类型。
5. `core/session.py`：进程内 SessionLog、append、history 投影、快照过滤。
6. `protocols/`：base、profiles、openai_compat、fake、client 最小集。
7. `prompts/`：render、registry 最小集、system.react。
8. `context/assemble.py`：稳定 system + 当前快照 + HistoryItem；不做预算裁剪。
9. `tools/`：base、registry 最小集、完整五段 pipeline（ask/post 为 no-op）、参数校验、weather fake 数据源。
10. `safety/`：guards 最小集 + redact。
11. `trace.py`：OTel 接线、span 映射、console/JSONL 默认元数据、注入 redactor、故障隔离。
12. `loops/react.py`：StepPolicy；示例内提供最小演示驱动。
13. `examples/base/common.py` 与 `examples/base/01_minimal_agent.py`：显式 Wiring，`--fake` 离线跑通。
14. `tests/`：session、tools、pipeline、guards、client、prompts、context、trace、architecture 全绿。
15. 同步双语 README：安装命令、路线状态、定位措辞。

**验收标准**

- `uv sync` 通过。
- `uv run examples/base/01_minimal_agent.py --fake` 无需 API key。
- 输出展示提示词版本、模型步骤、工具调用与结果。
- 双工具历史可投影为 OpenAI 请求形状。
- `uv run pytest` 离线全绿。
- trace exporter 抛异常时，示例仍正常结束。
- trace 默认输出不含 prompt 或工具内容；显式开启后才包含脱敏内容。
