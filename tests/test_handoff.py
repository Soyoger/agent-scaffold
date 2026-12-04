"""子任务交接的深度限制、循环检测、完成信号和输出读取测试。"""

from __future__ import annotations

import pytest

from core.errors import RunNotReadyError
from core.types import Usage
from subagents.handoff import HandoffRegistry, LaunchRequest, Run


def test_run_state_and_cancel() -> None:
    run = Run("r1")
    assert not run.done.is_set()
    with pytest.raises(RunNotReadyError):
        run.read_output()
    run.cancel()
    run.finish("", error="cancelled")
    assert run.done.is_set()
    assert run.cancelled
    with pytest.raises(RuntimeError, match="cancelled"):
        run.read_output()


def test_handoff_rejects_depth_and_parent_cycle() -> None:
    registry = HandoffRegistry()
    registry.register("child", lambda request: Run("r1"))
    with pytest.raises(ValueError):
        registry.launch(LaunchRequest("child", "task", ("a",), 4, Usage()))
    with pytest.raises(ValueError):
        registry.launch(LaunchRequest("a", "task", ("a", "b"), 1, Usage()))
    run = registry.launch(LaunchRequest("child", "task", ("a",), 1, Usage()))
    assert isinstance(run, Run)
