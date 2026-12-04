# Agent-Scaffold Vibe Coding 开发计划

> 目标：把 `docs/design-structure.md` 的架构规划拆成可独立执行、可验证、可回滚的开发步骤。
>
> 适用方式：每个步骤对应一次或多次专注的 AI 结对会话。一次会话只完成一个步骤，不跨层预建，不静默扩范围。

## 1. 当前基线

| 项目 | 当前状态 |
| :--- | :--- |
| 仓库 | `Agent-Scaffold`，分支 `main` |
| 实现代码 | S0–S12 已完成，M1–M6 已实现 |
| 规划文档 | `docs/design-structure.md` |
| Python | 本机 3.12.7；项目要求 >=3.11 |
| uv | 本机 0.6.12 |
| GitHub CLI | 未安装，计划使用 direct mode |
| Git 状态 | 实现、测试、示例和文档均在本地工作树；尚未提交 |
| 提交策略 | 用户未明确要求时，不执行 `git commit` |

**Direct mode 含义：** 直接在仓库中修改文件，不依赖 `gh`、分支自动化或 PR 模板。若以后安装 `gh`，可以为每个步骤建立分支和 PR，但步骤边界不变。

## 2. 全局约束

1. 先读 `AGENT.md` 和 `docs/design-structure.md` 的对应章节。
2. 每个步骤先写失败测试，再写最小实现。
3. `core` 只使用标准库，供应商 SDK 只能出现在 `protocols/`。
4. 六个能力层互不 import；`tools -> safety` 是唯一例外。
5. `SessionLog` 是唯一历史来源，`ToolCall.args` 与事件 payload 使用规范 JSON。
6. 工具固定走 `pre -> ask -> guard -> execute -> post`；M1 的 ask/post 可为 no-op。
7. `examples/base/` 和 tests 离线运行，使用 fake LLM；真实供应商示例显式启用，不进入离线校验。
8. trace 默认只记录元数据，内容记录必须显式开启。
9. 不提交代码，除非用户明确要求。
10. 公共契约变化必须同步更新规划、`AGENT.md`、测试和示例。

## 3. 全局完成定义

一个步骤只有满足以下条件才算完成：

- 该步骤的测试全部通过。
- `uv run ruff check .` 无错误。
- `uv run pytest` 离线通过。
- 对应示例可按文档命令运行。
- 没有引入未记录的依赖或目录。
- 没有破坏 import 方向和 core 零依赖。
- README、规划文档和 `AGENT.md` 与实现一致。
- 变更范围仍在该步骤内。

## 4. 步骤总览

| 步骤 | 里程碑 | 交付物 | 依赖 | 建议模型 |
| :--- | :--- | :--- | :--- | :--- |
| S0 | M1 准备 | 工程底座、测试骨架、文档入口 | 无 | 默认 |
| S1 | M1 | core 契约与 SessionLog | S0 | 强推理 |
| S2 | M1 | fake LLM 与最小 ReAct 垂直切片 | S1 | 默认 |
| S3 | M1 | 五段工具管线与 weather | S1、S2 | 强推理 |
| S4 | M1 | prompts、context、trace | S2、S3 | 强推理 |
| S5 | M1 | OpenAI 适配与 client | S1；合流需 S3 | 强推理 |
| S6 | M2 | 作用域 registry、policy、sandbox | S3、S5 | 强推理 |
| S7 | M3 | 上下文预算与 memory 三后端 | S4、S6 | 强推理 |
| S8 | M4 | Agent、流式、Anthropic、plugins | S5、S6、S7 | 强推理 |
| S9 | M5 | scheduler、取消与 drain | S8 | 强推理 |
| S10 | M5 | 四类 prompt provider 与 skills | S8、S9 | 默认 |
| S11 | M6 | SubAgent 与 handoff | S8、S9、S10 | 强推理 |
| S12 | 收尾 | 全量验证、文档、校验脚本、可选 CI | S0-S11 | 默认 |

## 5. 依赖与并行策略

```text
S0 -> S1 -> S2 -> S3 -> S4 -> S6 -> S7 -> S8 -> S9 -> S10 -> S11 -> S12
             \-> S5 -/
```

- S5 只依赖 S1 的 core 契约，可与 S2-S4 并行。
- S7 的 memory 三后端可在 Protocol 冻结后并行，但合流前不修改 Protocol。
- S10 的 prompts 与 skills 可在 registry 契约冻结后并行。
- 其他步骤共享核心驱动或示例文件，默认串行，避免上下文冲突。

## 6. 详细步骤

### S0 工程底座与文档入口

**目标：** 让仓库可以安装、运行测试，并建立最小架构护栏。

**上下文 brief：** 当前只有规划文档。创建 Python 项目底座，但不实现业务层。保留 `src/` 直挂分层包的布局，不创建 `agent_loop/` 中间包。

**任务：**

- [x] 创建 `pyproject.toml`，要求 Python >=3.11，配置 src 包根。
- [x] 添加模型与 trace 依赖：openai、anthropic、python-dotenv、jsonschema、opentelemetry-api、opentelemetry-sdk。
- [x] 添加 dev 依赖：pytest、pytest-cov、ruff。
- [x] 创建 `.env.example`，列出 LLM 与 OTel 环境变量。
- [x] 创建最小 `src/core/__init__.py` 和 `tests/conftest.py`。
- [x] 创建 `tests/test_architecture.py`，先检查 core 不导入第三方包。
- [x] 更新双语 README 的安装段和文档入口。
- [x] 确认 `docs/design-structure.md` 目录树包含本计划。

**验证命令：**

```bash
uv sync
uv run ruff check .
uv run pytest
```

**退出标准：** `uv sync`、ruff、pytest 均通过；README 命令与真实项目状态一致。

**回滚：** 删除本步新增的工程文件，保留规划文档；不触碰后续业务代码。

### S1 core 契约与 SessionLog

**目标：** 实现唯一历史来源和稳定数据契约。

**上下文 brief：** 以 `docs/design-structure.md` 的 core 章节为唯一契约。所有类型冻结；`ToolCall.args` 和 `SessionEvent.payload` 保存规范 JSON 文本。

**任务：**

- [x] 实现 `core/types.py` 中的 Message、ToolCall、ToolResult、Usage、Response、EndReason、StepEnd、StepOutcome、TurnResult。
- [x] 实现 `core/events.py` 中的 SessionEvent、事件类型和规范 JSON 序列化。
- [x] 实现 `core/session.py` 中的 Session、SessionLog、append、history 和快照过滤。
- [x] 实现 `core/errors.py` 的最小错误类型。
- [x] 实现 `core/config.py` 的纯 stdlib 配置对象。
- [x] 编写 `tests/test_session.py`，覆盖规范 JSON、seq、单写入者、历史投影和快照替换。

**验证命令：**

```bash
uv run pytest tests/test_session.py
uv run pytest tests/test_architecture.py
```

**退出标准：** 双工具历史可表示为 `HistoryItem` 序列；旧 runtime-context 不进入当前投影；core 无第三方 import。

**回滚：** 保留 S0；删除 core 实现和对应测试，不修改协议层。

### S2 fake LLM 与最小 ReAct 垂直切片

**目标：** 先跑通一次纯文本 turn，证明 SessionLog、模型协议和循环策略可以闭合。

**上下文 brief：** 不引入真实网络请求。fake LLM 与真实适配器实现同一 Protocol；loops 只提供 StepPolicy，不拥有第二个 turn 循环。

**任务：**

- [x] 实现 `protocols/base.py` 的 LLM Protocol 和 StreamEvent。
- [x] 实现 `protocols/fake.py`，支持脚本化文本、usage、工具调用和流式分片。
- [x] 实现 `loops/react.py` 的 prepare/observe 最小策略。
- [x] 创建 `examples/base/common.py` 和 `examples/base/01_minimal_agent.py` 的纯文本版本。
- [x] 在 `tests/test_client.py` 中覆盖 fake Protocol 和流式分片。

**验证命令：**

```bash
uv run examples/base/01_minimal_agent.py --fake
uv run pytest tests/test_client.py
```

**退出标准：** 一次 fake 文本请求返回 `TurnResult`，日志中包含 turn/start、step/end、turn/end。

**回滚：** 保留 S1；删除 protocols、loops 和示例改动。

### S3 五段工具管线与 weather

**目标：** 打通模型工具调用到统一 ToolResult 的最小闭环。

**上下文 brief：** 工具必须走完整五段管线；M1 的 ask/post 是 no-op，但不可省略。所有失败都转成 ToolResult，进程级信号不吞。

**任务：**

- [x] 实现 `tools/base.py` 的 Tool、ToolContext、ToolExecutionRecord。
- [x] 实现 `tools/registry.py` 的 M1 最小注册表。
- [x] 实现 `tools/pipeline.py` 的 pre -> ask -> guard -> execute -> post。
- [x] 实现 `safety/guards.py` 的迭代、预算和协作式截止时间最小集。
- [x] 实现 `tools/builtin/weather.py`，初始为 fake 数据源；后续替换为 `amap_city_adcode.json` 城市匹配与高德真实天气 HTTP 接口，key 从 `AMAP_KEY` 读取。
- [x] 扩展 `examples/base/01_minimal_agent.py`，展示至少一次工具调用。
- [x] 编写 `tests/test_tools.py`、`tests/test_pipeline.py`、`tests/test_guards.py`。

**验证命令：**

```bash
uv run examples/base/01_minimal_agent.py --fake
uv run pytest tests/test_tools.py tests/test_pipeline.py tests/test_guards.py
```

**退出标准：** 未知工具、畸形参数、拒绝和运行异常都返回统一结果；每个 tool/call 都有对应 tool/result。

**回滚：** 保留 S2 的纯文本闭环；移除工具接入，不回滚 core 契约。

### S4 prompts、context 与 trace

**目标：** 让提示词版本、上下文快照和可观测性在 M1 可见且安全。

**上下文 brief：** prompts 管措辞，context 管组装。trace 是出口，不是历史来源；默认只记元数据，exporter 故障不能影响 Agent。

**任务：**

- [x] 实现 `prompts/render.py` 和最小 `prompts/registry.py`。
- [x] 创建 `prompts/templates/system.react.md`，包含 name/version/description/variables。
- [x] 实现 `context/assemble.py`，组装稳定 system、当前快照和 HistoryItem。
- [x] 实现 `safety/redact.py`。
- [x] 实现 `src/trace.py` 的 OTel 接线、span 映射、console/JSONL 和故障隔离。
- [x] 编写 `tests/test_prompts.py`、`tests/test_context.py`、`tests/test_trace.py`。

**验证命令：**

```bash
uv run pytest tests/test_prompts.py tests/test_context.py tests/test_trace.py
uv run examples/base/01_minimal_agent.py --fake
```

**退出标准：** 输出包含 prompt 版本；默认 trace 不含 prompt 或工具内容；模拟 exporter 抛异常时示例仍正常结束。

**回滚：** 保留 S3；移除 trace 和 context 接入，不改变工具契约。

### S5 OpenAI 适配与 client

**目标：** 让统一历史投影无损翻译为 OpenAI 请求形状，并建立真实 client 边界。

**上下文 brief：** 供应商 SDK 只能出现在 protocols。适配器输入是 HistoryItem，输出是 Response；流式中断不自动重试。

**任务：**

- [x] 实现 `protocols/profiles.py` 的 ModelProfile 和保守默认画像。
- [x] 实现 `protocols/openai_compat.py` 的 HistoryItem <-> OpenAI 消息转换。
- [x] 实现 `protocols/client.py` 的超时、用量和最小错误边界。
- [x] 编写 `tests/test_protocols.py`，覆盖双工具历史回放和畸形工具 JSON。
- [x] 扩展 `tests/test_client.py`，覆盖超时、usage 和流式中断。

**验证命令：**

```bash
uv run pytest tests/test_protocols.py tests/test_client.py
uv run pytest tests/test_architecture.py
```

**退出标准：** 同一段双工具历史可生成无歧义的 OpenAI assistant tool_calls 和 tool 消息；fake 路径仍离线可用。

**回滚：** 保留 S1-S4；移除 OpenAI 适配，不影响 fake 垂直切片。

### S6 作用域 registry、policy 与 sandbox

**目标：** 完成 M2 的工具作用域、安全策略和硬超时边界。

**上下文 brief：** 先更新契约，再写实现。Tool 增加 `execution_mode: Literal["in_process", "subprocess"] = "in_process"`；不可信或危险工具由 policy 强制 subprocess。进程内工具不承诺硬超时；不支持取消的进程内工具可以运行，但取消后必须等待其自然结束并完成 drain。

**任务：**

- [x] 在 `design-structure.md` 中补充 Tool 执行模式和 drain 边界决策。
- [x] 扩展 `tools/registry.py`，支持 global + agent 覆写、undo 和 turn 快照。
- [x] 实现 `safety/policy.py` 的白名单、危险工具确认和审批绑定。
- [x] 实现 `safety/sandbox.py` 的路径校验、子进程隔离、环境白名单和硬超时。
- [x] 扩展 `protocols/client.py` 的限流重试。
- [x] 创建 `examples/base/02_tool_calling.py`，展示作用域覆写、危险工具确认和 sandbox。
- [x] 更新 `tests/test_tools.py`、`tests/test_pipeline.py`、`tests/test_guards.py`、`tests/test_client.py`。

**验证命令：**

```bash
uv run examples/base/02_tool_calling.py --fake
uv run pytest tests/test_tools.py tests/test_pipeline.py tests/test_guards.py tests/test_client.py
uv run pytest tests/test_architecture.py
```

**退出标准：** 审批绑定 call_id 和规范参数哈希；活跃 turn 不受 registry 变更影响；sandbox 子进程可被硬超时终止。

**回滚：** 保留 M1 工具管线；移除 policy/sandbox 接入，不改变已发布的 core 类型。

### S7 上下文预算与 memory 三后端

**目标：** 完成 M3 的上下文裁剪、规划/反思策略和可持久化事实记忆。

**上下文 brief：** Memory 与 SessionLog 分工明确：前者存提炼事实，后者存事件。中文检索不能只依赖 trigram 的长词匹配。

**任务：**

- [x] 实现 `context/window.py` 的输入预算、输出预留和保守中文估算。
- [x] 实现 `memory/base.py` 的 Memory Protocol、MemoryRecord、MemoryScope。
- [x] 实现 `memory/session.py` 内存后端。
- [x] 实现 `memory/markdown.py` 文件后端。
- [x] 实现 `memory/sqlite.py`：长度 >=3 的中文关键词使用 FTS5 trigram，1-2 字关键词使用 LIKE 回退，并记录该策略；若 SQLite 构建不支持 trigram，测试必须明确失败而不是静默降级。
- [x] 实现 `loops/plan_execute.py` 和 `loops/reflection.py`。
- [x] 创建 `examples/base/03_session_turns.py` 的 context/memory 版本，S8 再扩展为完整 Agent 示例。
- [x] 编写 `tests/test_context.py`、`tests/test_memory.py`，覆盖作用域、更新、删除、并发和中文短词。

**验证命令：**

```bash
uv run examples/base/03_session_turns.py --fake
uv run pytest tests/test_context.py tests/test_memory.py tests/test_prompts.py
```

**退出标准：** 三种后端行为一致；SubAgent 默认隔离父级私有记忆；中文 1-2 字关键词有测试。

**回滚：** 保留 M2；移除 memory 和预算裁剪，不影响已有工具与协议。

### S8 Agent、流式、Anthropic 与 plugins

**目标：** 完成 M4 的通用驱动、流式协议和第二供应商适配。

**上下文 brief：** Agent 拥有 turn 生命周期，loops 只提供策略。先定并发契约：同一 Agent 不允许并发 send；活跃 turn 期间的第二次 send 返回 `AgentBusyError`，空闲时调用串行执行。

**任务：**

- [x] 实现 `agent/agent.py` 的 send 内部 step 循环、TurnResult 和结束原因。
- [x] 实现 `agent/registry.py` 的 AgentRegistry。
- [x] 实现 `plugins/base.py` 的 Plugin、Ctx、Undo。
- [x] 实现 `protocols/anthropic_compat.py` 的 HistoryItem 转换，以及 `AnthropicClient` 的非流式与流式边界。
- [x] 扩展 `protocols/client.py` 和 fake LLM 的流式路径。
- [x] 扩展 `examples/base/03_session_turns.py`，替换 M1 演示驱动为完整 Agent 示例。
- [x] 编写 `tests/test_client.py`、`tests/test_protocols.py`、`tests/test_plugins.py`。

**验证命令：**

```bash
uv run examples/base/03_session_turns.py --fake
uv run pytest tests/test_client.py tests/test_protocols.py tests/test_plugins.py
uv run pytest tests/test_architecture.py
```

**退出标准：** Agent 取代 M1 演示驱动；OpenAI 与 Anthropic 均可回放双工具历史；插件 undo 幂等且逆序执行。

**回滚：** 保留 M1-M3；移除 Agent 和 Anthropic 接入，不改变 SessionLog 格式。

### S9 scheduler、取消与 drain

**目标：** 完成 M5 的批次调度和确定性取消语义。

**上下文 brief：** worker 不写 SessionLog；loop 线程按模型顺序写回结果。测试必须使用真正卡住的 fake 工具，不能只测立即返回。

**任务：**

- [x] 扩展 `tools/base.py` 的 ToolExecutionRecord，记录真实起止时间和 pipeline 事件。
- [x] 实现 `tools/scheduler.py` 的安全批并行、互斥批 barrier、顺序写回、取消和 drain。
- [x] 创建 `examples/base/04_scheduler_batches.py`。
- [x] 编写 `tests/test_scheduler.py`，覆盖卡住工具、批间取消、合成错误和乱序完成。

**验证命令：**

```bash
uv run examples/base/04_scheduler_batches.py --fake
uv run pytest tests/test_scheduler.py
```

**退出标准：** 并发完成顺序不影响写回顺序；取消请求有确定结果；turn 结束前完成 drain。

**回滚：** 保留 M4；移除 scheduler，Agent 可暂时使用串行工具执行。

### S10 四类 prompt provider 与 skills

**目标：** 完成 M5 的动态提示词能力和按需技能加载。

**上下文 brief：** 确定采用 L4 适配：skills 不 import tools；skill 工具由 agent/loops 或插件层注册到工具管线。这样保持六个能力层互不 import。

**任务：**

- [x] 扩展 `prompts/registry.py`，支持 system、dynamic、variables、tool schemas 四类 provider。
- [x] 实现 `skills/providers.py` 的 SkillProvider registry。
- [x] 实现 `skills/loader.py` 的 SKILL.md 和受限 frontmatter 解析。
- [x] 实现 `skills/tool.py` 的 SkillLoader，并在 L4 `plugins/skill_tool.py` 实现按需加载工具适配。
- [x] 创建 `skills/library/my-coffee/SKILL.md`。
- [x] 创建 `examples/base/05_prompt_skill_providers.py`。
- [x] 新增 `tests/test_skills.py`，覆盖覆写、undo、快照去重和不存在名称。

**验证命令：**

```bash
uv run examples/base/05_prompt_skill_providers.py --fake
uv run pytest tests/test_prompts.py tests/test_skills.py
uv run pytest tests/test_architecture.py
```

**退出标准：** skill 摘要进入当前快照；全文按需加载；能力层之间没有新增 import。

**回滚：** 保留 M4；移除 skills 和四类 provider 扩展，不影响基础 prompt 渲染。

### S11 SubAgent 与 handoff

**目标：** 完成 M6 的委托、子会话和预算隔离。

**上下文 brief：** SubAgent 继承 Agent，不另写循环。handoff registry 只存 callable provider；Run 只暴露 cancel/done/read_output。

**任务：**

- [x] 实现 `subagents/handoff.py` 的 provider registry、LaunchRequest 和 Run 契约。
- [x] 实现 `agent/subagent.py` 的子 SessionLog、工具作用域和预算继承。
- [x] 在 L4 实现并注册 delegate 工具，接入现有 pipeline；`subagents/` 不反向 import `tools/`。
- [x] 创建 `examples/base/06_subagent_handoff.py`。
- [x] 编写 `tests/test_handoff.py`，覆盖深度、parent 链循环、预算和 Run 状态。

**验证命令：**

```bash
uv run examples/base/06_subagent_handoff.py --fake
uv run pytest tests/test_handoff.py tests/test_architecture.py
```

**退出标准：** 子输出以 tool/result 回灌父 SessionLog；默认深度为 4；子任务不能绕过父级剩余预算。

**回滚：** 保留 M5；移除 SubAgent 和 delegate，不影响主 Agent。

### S12 全量验证与文档收尾

**目标：** 让 M1-M6 成为可复现、可阅读、可发布的工程状态。

**上下文 brief：** 只做验证、文档和工程收尾。`check_readme.mjs` 已补齐；本步同时补上 S8 遗漏的 AnthropicClient 非流式与流式边界，并保持供应商 SDK 仅位于 protocols。

**任务：**

- [x] 运行全量 ruff、pytest 和所有示例。
- [x] 实现 `check_readme.mjs`，或把 `AGENT.md` 改成真实存在的校验命令。
- [x] 更新双语 README 的安装、路线状态和示例命令。
- [x] 更新 `docs/design-structure.md` 的目录树和里程碑状态。
- [x] 检查 import 方向、core 零依赖和敏感内容默认关闭。
- [x] 如启用 GitHub，添加最小 CI workflow；当前无 `gh` 时不强制。
- [ ] 由用户决定是否提交代码或打 tag。

**验证命令：**

```bash
uv sync
uv run ruff check .
uv run pytest
uv run examples/base/01_minimal_agent.py --fake
uv run examples/base/02_tool_calling.py --fake
uv run examples/base/03_session_turns.py --fake
uv run examples/base/04_scheduler_batches.py --fake
uv run examples/base/05_prompt_skill_providers.py --fake
uv run examples/base/06_subagent_handoff.py --fake
node check_readme.mjs
```

**验证结果：** 天气改造前，`uv sync --locked`、ruff、pytest、README 校验和 01–06 离线示例全部通过；pytest 为 109 passed，覆盖率为 87%。后续天气改造的相关 18 个测试通过；全量复测为 111 passed / 5 failed，5 个失败均因工作区缺少 `order-coffee` skill（当时仅存在 `my-coffee`），与天气改造无关；后续已统一迁移到 `my-coffee`。`.env.example` 已提供 OpenAI、Anthropic 和 DeepSeek 配置，`examples/openai/` 与 `examples/deepseek/` 真实调用示例仅显式启用，不进入离线校验。OpenAI 兼容工具 schema 转换、真实示例 `end_reason` 处理，以及 DeepSeek thinking 模式 `reasoning_content` 的聚合与回放均有离线回归测试；OpenAI 和 DeepSeek 的流式、非流式脚本均覆盖成功/失败退出路径。`examples/coffee/deepseek_skill_demo.py --fake` 覆盖 skill 加载与演示下单的完整离线链路，skill 工具名会规范化为 OpenAI 兼容格式，并打印每轮模型的消息输入、文本输出和工具调用。CI workflow 已添加，但尚未在 GitHub Actions 远端执行。

**退出标准：** 全部命令通过；README 与实际行为一致；没有未跟踪的临时文件进入提交范围。

**回滚：** 只回滚文档和 CI 改动，不回滚已通过验证的业务实现。

## 7. 每次 Vibe Coding 会话的固定流程

1. 粘贴本计划中的步骤编号和上下文 brief。
2. Agent 先读 `AGENT.md`、`docs/design-structure.md` 对应章节和本步骤。
3. Agent 列出将修改的文件，确认不超出步骤范围。
4. 先写失败测试并展示失败原因。
5. 实现最小可运行版本。
6. 运行该步骤的验证命令。
7. 更新受影响的文档和示例。
8. 停在退出标准处，不自动进入下一步。

**推荐会话提示词模板：**

```text
你在 Agent-Scaffold 仓库执行 Sx。
先读 AGENT.md、docs/design-structure.md 对应章节、docs/vibe-coding-plan.md 的 Sx。
只完成 Sx；先写失败测试；保持 core 零依赖；不要提交。
完成后运行 Sx 的验证命令，并报告修改文件、测试结果和未决问题。
```

## 8. 计划变更协议

出现以下情况时，先更新本计划，再改代码：

- 需要新增公共类型或修改已有字段。
- 需要新增第三方依赖。
- 需要跨越两个以上步骤才能完成。
- 需要改变 import 方向或核心不变量。
- 某步骤连续两次验证失败，且原因不在当前范围内。

变更时记录：原因、影响的步骤、新增依赖、回滚方式和验收标准。不要静默把下一步的工作塞进当前会话。

## 9. 风险与止损

| 风险 | 预防 | 止损 |
| :--- | :--- | :--- |
| 一次会话做太多 | 一次只执行一个 Sx | 未完成部分留到下一步 |
| 工具线程卡死 | 真实卡住 fake 工具测试；沙箱硬超时 | 不承诺进程内硬超时 |
| 协议历史失真 | 双工具回放测试先行 | 不允许降级为 role/content |
| 依赖方向腐化 | 每步运行 architecture test | 立即移除反向 import |
| 文档与实现漂移 | 每步更新文档和示例 | 不放宽退出标准 |
| 敏感内容落盘 | trace 默认元数据；显式开启内容 | 删除 runs 中的敏感输出 |

## 10. 最终验收清单

- [x] S0-S12 全部完成。
- [x] M1-M6 的示例均可离线运行。
- [x] OpenAI 与 Anthropic 双工具历史回放测试通过。
- [x] scheduler 的取消、drain 和顺序写回测试通过。
- [x] memory 的作用域、生命周期和中文检索测试通过。
- [x] trace 默认不含内容，exporter 故障不影响 Agent。
- [x] import 方向和 core 零依赖测试通过。
- [x] 双语 README、设计文档和本计划一致。
- [ ] 用户明确决定是否提交、打 tag 或发布。
