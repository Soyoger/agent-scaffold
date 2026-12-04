"""示例脚本离线测试；通过替身隔离网络并验证 CLI 与会话行为。"""

from __future__ import annotations

import os
import runpy
import subprocess
import sys
from dataclasses import replace
from io import StringIO
from pathlib import Path
from types import SimpleNamespace

import pytest

from core.session import SessionLog
from core.types import Message, Response, ToolCall, ToolResult, TurnResult, Usage
from protocols.fake import FakeLLM
from tools.registry import ToolRegistry

ROOT = Path(__file__).parents[1]
DEEPSEEK_EXAMPLE = ROOT / "examples" / "weather" / "stream_demo.py"
DEEPSEEK_NON_STREAM_EXAMPLE = ROOT / "examples" / "weather" / "non_stream_demo.py"
COFFEE_EXAMPLE = ROOT / "examples" / "coffee" / "deepseek_skill_demo.py"


def test_base_examples_are_grouped_under_base_directory() -> None:
    for name in (
        "common.py",
        "01_minimal_agent.py",
        "02_tool_calling.py",
        "03_session_turns.py",
        "04_scheduler_batches.py",
        "05_prompt_skill_providers.py",
        "06_subagent_handoff.py",
    ):
        assert (ROOT / "examples" / "base" / name).is_file()
        assert not (ROOT / "examples" / name).exists()


def test_env_template_lists_real_provider_configuration() -> None:
    template = (ROOT / ".env.example").read_text(encoding="utf-8")
    for name in (
        "OPENAI_API_KEY",
        "OPENAI_MODEL",
        "OPENAI_BASE_URL",
        "ANTHROPIC_API_KEY",
        "ANTHROPIC_MODEL",
        "DEEPSEEK_API_KEY",
        "DEEPSEEK_MODEL",
        "DEEPSEEK_BASE_URL",
        "LUCKIN_MCP_TOKEN",
        "LUCKIN_MCP_URL",
    ):
        assert f"{name}=" in template


def test_deepseek_example_uses_default_model_and_endpoint() -> None:
    namespace = runpy.run_path(str(DEEPSEEK_EXAMPLE))
    settings = namespace["resolve_settings"](environ={"DEEPSEEK_API_KEY": "test-key"})
    assert settings.api_key == "test-key"
    assert settings.model == namespace["DEFAULT_MODEL"]
    assert settings.base_url == "https://api.deepseek.com/v1"


def test_deepseek_example_resolves_environment_and_cli_overrides() -> None:
    namespace = runpy.run_path(str(DEEPSEEK_EXAMPLE))
    settings = namespace["resolve_settings"](
        model="cli-model",
        base_url="https://cli.example/v1",
        environ={
            "DEEPSEEK_API_KEY": "test-key",
            "DEEPSEEK_MODEL": "env-model",
            "DEEPSEEK_BASE_URL": "https://env.example/v1",
        },
    )
    assert settings.model == "cli-model"
    assert settings.base_url == "https://cli.example/v1"


def test_deepseek_example_builds_openai_compatible_agent() -> None:
    namespace = runpy.run_path(str(DEEPSEEK_EXAMPLE))
    settings = namespace["resolve_settings"](environ={"DEEPSEEK_API_KEY": "test-key"})
    created = {}

    def fake_client(model, api_key, base_url):
        """记录客户端构造参数，并返回无需网络的占位对象。"""
        created.update(model=model, api_key=api_key, base_url=base_url)
        return object()

    namespace["build_agent"].__globals__["OpenAIClient"] = fake_client
    agent = namespace["build_agent"](settings)
    assert created == {
        "model": namespace["DEFAULT_MODEL"],
        "api_key": "test-key",
        "base_url": "https://api.deepseek.com/v1",
    }
    assert "weather" in agent.registry.snapshot()


@pytest.mark.parametrize("example", [DEEPSEEK_EXAMPLE, DEEPSEEK_NON_STREAM_EXAMPLE])
def test_deepseek_example_prints_detailed_tool_errors(
    example: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    namespace = runpy.run_path(str(example))
    log = SessionLog("deepseek-test")
    log.append(
        "tool/result",
        {
            "result": ToolResult(
                "weather-1",
                "weather",
                True,
                "RuntimeError: weather API error=500 error_msg='server busy'",
            )
        },
    )

    namespace["print_tool_errors"](SimpleNamespace(log=log))

    captured = capsys.readouterr()
    assert "tool error: weather call_id=weather-1" in captured.err
    assert "error=500" in captured.err
    assert "error_msg='server busy'" in captured.err
    assert captured.out == ""


def test_deepseek_example_missing_key_exits_before_network(tmp_path: Path) -> None:
    env = os.environ.copy()
    env.pop("DEEPSEEK_API_KEY", None)
    env["PYTHON_DOTENV_DISABLED"] = "1"
    result = subprocess.run(
        [sys.executable, str(DEEPSEEK_EXAMPLE)],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
        check=False,
        timeout=10,
    )
    assert result.returncode == 2
    assert "DEEPSEEK_API_KEY" in result.stderr
    assert "Traceback" not in result.stderr


def test_coffee_example_resolves_deepseek_configuration() -> None:
    namespace = runpy.run_path(str(COFFEE_EXAMPLE))
    settings = namespace["resolve_settings"](
        model="cli-model",
        base_url="https://cli.example/v1",
        environ={
            "DEEPSEEK_API_KEY": "test-key",
            "DEEPSEEK_MODEL": "env-model",
            "DEEPSEEK_BASE_URL": "https://env.example/v1",
            "LUCKIN_MCP_TOKEN": "luckin-test-token",
            "LUCKIN_MCP_URL": "https://coffee.example/mcp",
        },
    )
    assert settings.api_key == "test-key"
    assert settings.model == "cli-model"
    assert settings.base_url == "https://cli.example/v1"
    assert settings.mcp_token == "luckin-test-token"
    assert settings.mcp_url == "https://coffee.example/mcp"


def test_coffee_example_registers_skill_and_real_mcp_tools() -> None:
    namespace = runpy.run_path(str(COFFEE_EXAMPLE))
    settings = namespace["resolve_settings"](
        environ={"DEEPSEEK_API_KEY": "test-key", "LUCKIN_MCP_TOKEN": "luckin-test-token"}
    )
    created = {}
    created_mcp = {}

    class FakeMCP:
        """提供门店查询和下单工具描述，用于验证远端工具注册。"""

        def list_tools(self) -> tuple[dict, ...]:
            """返回普通查询工具与需要危险操作审批的下单工具。"""
            return (
                {
                    "name": "queryShopList",
                    "description": "Find shops",
                    "inputSchema": {"type": "object"},
                },
                {
                    "name": "createOrder",
                    "description": "Create order",
                    "inputSchema": {"type": "object"},
                },
            )

    def fake_client(model, api_key, base_url):
        """记录客户端构造参数，并返回无需网络的占位对象。"""
        created.update(model=model, api_key=api_key, base_url=base_url)
        return object()

    def fake_mcp(endpoint, token):
        """记录 MCP 构造参数，并返回固定工具描述替身。"""
        created_mcp.update(endpoint=endpoint, token=token)
        return FakeMCP()

    namespace["build_agent"].__globals__["OpenAIClient"] = fake_client
    namespace["build_agent"].__globals__["MCPClient"] = fake_mcp
    agent = namespace["build_agent"](settings)
    assert created_mcp == {
        "endpoint": namespace["DEFAULT_MCP_URL"],
        "token": "luckin-test-token",
    }
    assert created == {
        "model": namespace["DEFAULT_MODEL"],
        "api_key": "test-key",
        "base_url": "https://api.deepseek.com/v1",
    }
    assert {"skill_my-coffee", "queryShopList", "createOrder"} <= set(agent.registry.snapshot())
    assert agent.registry.snapshot()["createOrder"].dangerous is True


def test_coffee_example_round_logs_include_prior_tool_results() -> None:
    namespace = runpy.run_path(str(COFFEE_EXAMPLE))

    class FakeMCP:
        """返回单个门店查询描述符和固定门店数据的 MCP 替身。"""

        def list_tools(self) -> tuple[dict, ...]:
            """提供空参数的门店查询工具描述。"""
            return (
                {
                    "name": "queryShopList",
                    "description": "Find shops",
                    "inputSchema": {"type": "object"},
                },
            )

        def call_tool(self, name: str, arguments: dict) -> dict:
            """返回固定门店结果，供 Agent 历史回放测试使用。"""
            return {"structuredContent": {"shops": [{"deptName": "Test shop"}]}}

    llm = FakeLLM(
        [
            Response(Message("assistant", ""), (ToolCall("skill_my-coffee", "{}", "skill-1"),)),
            Response(
                Message("assistant", ""),
                (ToolCall("queryShopList", "{}", "shops-1"),),
            ),
            Response(Message("assistant", "请选择门店。")),
        ]
    )
    agent = namespace["Agent"]("coffee-test", llm, namespace["build_registry"](FakeMCP()))
    agent.send("查询门店")
    output = StringIO()

    namespace["print_model_rounds"](agent, file=output)

    first, remaining = output.getvalue().split("=== model round 2 ===")
    second, third = remaining.split("=== model round 3 ===")
    first_input = first.split("output:", 1)[0]
    second_input = second.split("output:", 1)[0]
    third_input = third.split("output:", 1)[0]
    assert '"role": "user"' in first_input
    assert '"name": "skill_my-coffee"' in second_input
    assert '"name": "queryShopList"' in third_input
    assert "Test shop" in third_input
    assert "请选择门店" in third.split("output:", 1)[1]


def test_coffee_example_round_logs_can_skip_prior_rounds() -> None:
    namespace = runpy.run_path(str(COFFEE_EXAMPLE))
    llm = FakeLLM(
        [
            Response(Message("assistant", "first answer")),
            Response(Message("assistant", "second answer")),
        ]
    )
    agent = namespace["Agent"]("coffee-test", llm, ToolRegistry())
    agent.send("first question")
    assert namespace["print_model_rounds"](agent, file=StringIO()) == 1

    agent.send("second question")
    output = StringIO()

    assert namespace["print_model_rounds"](agent, file=output, start_round=1) == 2

    logged = output.getvalue()
    assert "=== model round 1 ===" not in logged
    assert "=== model round 2 ===" in logged
    assert "first question" in logged
    assert "second answer" in logged


def test_coffee_example_interactive_reuses_agent_history() -> None:
    namespace = runpy.run_path(str(COFFEE_EXAMPLE))
    llm = FakeLLM(
        [
            Response(Message("assistant", "请提供位置。")),
            Response(Message("assistant", "已找到门店。")),
        ]
    )
    agent = namespace["Agent"]("coffee-test", llm, ToolRegistry())
    output = StringIO()

    exit_code = namespace["run_interactive"](
        agent,
        "test-model",
        input_stream=StringIO("查询附近门店\n中关村\n/exit\n"),
        output_stream=output,
    )

    assert exit_code == 0
    user_messages = [
        item.content
        for item in agent.log.history()
        if isinstance(item, Message) and item.role == "user"
    ]
    assert len(user_messages) == 2
    assert user_messages[0].endswith("查询附近门店")
    assert user_messages[1].endswith("中关村")
    assert "请提供位置。" in output.getvalue()
    assert "已找到门店。" in output.getvalue()


def test_coffee_example_main_uses_real_agent(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    namespace = runpy.run_path(str(COFFEE_EXAMPLE))
    main = namespace["main"]
    settings = namespace["resolve_settings"](
        environ={"DEEPSEEK_API_KEY": "test-key", "LUCKIN_MCP_TOKEN": "luckin-test-token"}
    )
    result = TurnResult("session", Message("assistant", "real answer"), "completed", Usage(), 1)
    created = {}

    class FakeAgent:
        """记录发送内容并返回预设 turn 结果的单次执行替身。"""

        log = SessionLog("session")

        def send(self, content: str) -> TurnResult:
            """保存用户输入，供测试断言 main 是否把提示词传给 Agent。"""
            created["content"] = content
            return result

    def build_agent(configured):
        """记录解析后的配置，并返回固定 Agent 替身。"""
        created["settings"] = configured
        return FakeAgent()

    monkeypatch.setitem(main.__globals__, "load_dotenv", lambda: None)
    monkeypatch.setitem(
        main.__globals__,
        "resolve_settings",
        lambda **kwargs: replace(settings, prompt=kwargs["prompt"]),
    )
    monkeypatch.setitem(main.__globals__, "build_agent", build_agent)

    assert main(["查询附近门店，不要下单"]) == 0

    captured = capsys.readouterr()
    assert created["settings"].prompt == "查询附近门店，不要下单"
    assert created["settings"].mcp_token == "luckin-test-token"
    assert "查询附近门店，不要下单" in created["content"]
    assert "real answer" in captured.out
    assert "reason=completed" in captured.err


def test_coffee_example_main_without_prompt_starts_interactive(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    namespace = runpy.run_path(str(COFFEE_EXAMPLE))
    main = namespace["main"]
    settings = namespace["resolve_settings"](
        environ={"DEEPSEEK_API_KEY": "test-key", "LUCKIN_MCP_TOKEN": "luckin-test-token"}
    )
    agent = object()
    created = {}

    def run_interactive(configured_agent, model, **kwargs):
        """记录交互式入口收到的 Agent、模型和参数，并直接成功返回。"""
        created.update(agent=configured_agent, model=model, kwargs=kwargs)
        return 0

    monkeypatch.setitem(main.__globals__, "load_dotenv", lambda: None)
    monkeypatch.setitem(main.__globals__, "resolve_settings", lambda **kwargs: settings)
    monkeypatch.setitem(main.__globals__, "build_agent", lambda configured: agent)
    monkeypatch.setitem(main.__globals__, "run_interactive", run_interactive)

    assert main([]) == 0
    assert created["agent"] is agent
    assert created["model"] == settings.model
    assert created["kwargs"] == {}


@pytest.mark.parametrize("missing_name", ["DEEPSEEK_API_KEY", "LUCKIN_MCP_TOKEN"])
def test_coffee_example_missing_key_exits_before_network(
    missing_name: str, tmp_path: Path
) -> None:
    env = os.environ.copy()
    env.pop("DEEPSEEK_API_KEY", None)
    env.pop("LUCKIN_MCP_TOKEN", None)
    env["DEEPSEEK_API_KEY"] = "test-key"
    env["LUCKIN_MCP_TOKEN"] = "luckin-test-token"
    env.pop(missing_name, None)
    env["PYTHON_DOTENV_DISABLED"] = "1"
    result = subprocess.run(
        [sys.executable, str(COFFEE_EXAMPLE)],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
        check=False,
        timeout=10,
    )
    assert result.returncode == 2
    assert missing_name in result.stderr
    assert "Traceback" not in result.stderr


@pytest.mark.parametrize(
    ("example", "key_name", "default_stream"),
    [
        (DEEPSEEK_EXAMPLE, "DEEPSEEK_API_KEY", True),
        (DEEPSEEK_NON_STREAM_EXAMPLE, "DEEPSEEK_API_KEY", False),
    ],
)
@pytest.mark.parametrize(
    ("end_reason", "exit_code"),
    [("completed", 0), ("error", 1)],
)
def test_real_example_main_reports_turn_end_reason(
    example: Path,
    key_name: str,
    default_stream: bool,
    end_reason: str,
    exit_code: int,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    namespace = runpy.run_path(str(example))
    settings = namespace["resolve_settings"](model="test-model", environ={key_name: "test-key"})
    result = TurnResult("session", Message("assistant", "answer"), end_reason, Usage(), 1)

    class FakeAgent:
        """校验请求内容与流式开关，并返回预设结束原因的 Agent 替身。"""

        log = SessionLog("session")

        def send(self, content: str, *, stream: bool = False) -> TurnResult:
            """断言 main 使用正确的提示词和默认流式配置。"""
            assert content == "question"
            assert stream is default_stream
            return result

    main = namespace["main"]
    monkeypatch.setitem(main.__globals__, "load_dotenv", lambda: None)
    monkeypatch.setitem(
        main.__globals__,
        "resolve_settings",
        lambda **kwargs: replace(settings, prompt=kwargs["prompt"]),
    )
    monkeypatch.setitem(main.__globals__, "build_agent", lambda configured: FakeAgent())

    assert main(["question"]) == exit_code

    captured = capsys.readouterr()
    assert "answer" in captured.out
    assert f"reason={end_reason}" in captured.err
