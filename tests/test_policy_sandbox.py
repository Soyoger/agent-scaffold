"""工具审批策略与受限子进程沙箱的安全边界测试。"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

from safety.policy import Policy
from safety.sandbox import SandboxTimeout, SubprocessSandbox
from tools.base import Tool


def _tool(dangerous: bool = False) -> Tool:
    """创建接受任意对象参数并返回固定内容的回显工具。"""
    return Tool("echo", "echo", {"type": "object"}, lambda ctx: "ok", dangerous=dangerous)


def test_policy_denies_tool_outside_allowlist() -> None:
    assert Policy(allowed_tools=set()).decide(_tool(), object()) == "deny"


def test_policy_asks_for_dangerous_tool_and_binds_approval() -> None:
    seen = []

    def approve(tool, call):
        """记录审批请求中的工具与调用内容，并始终批准。"""
        seen.append((tool.name, call.call_id, call.args))
        return True

    policy = Policy(approver=approve)
    call = type("Call", (), {"call_id": "c1", "args": '{"a":1}'})()
    assert policy.decide(_tool(True), call) == "ask"
    assert policy.approve(_tool(True), call)
    changed = type("Call", (), {"call_id": "c1", "args": '{"a":2}'})()
    assert not policy.consume(_tool(True), changed)
    assert policy.consume(_tool(True), call)
    assert not policy.consume(_tool(True), call)
    assert seen == [("echo", "c1", '{"a":1}')]


def test_sandbox_rejects_path_outside_root(tmp_path: Path) -> None:
    sandbox = SubprocessSandbox([tmp_path])
    with pytest.raises(ValueError):
        sandbox.resolve(tmp_path.parent / "outside.txt")


def test_sandbox_hard_timeout() -> None:
    sandbox = SubprocessSandbox([Path.cwd()], timeout=0.05)
    with pytest.raises(SandboxTimeout):
        sandbox.run((sys.executable, "-c", "import time; time.sleep(1)"))
