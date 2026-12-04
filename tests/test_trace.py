"""追踪内容脱敏、JSONL 导出与 Provider 刷新关闭测试。"""

from __future__ import annotations

from safety.redact import redact
from tracing import Tracing


def test_redact_replaces_secrets(fake_secret: str) -> None:
    assert fake_secret not in redact(f"token={fake_secret}", [fake_secret])


class _BrokenExporter:
    """模拟刷新时失败、关闭时正常的追踪导出器。"""

    def export(self, spans):
        """抛出异常，验证追踪错误不会传播到业务调用。"""
        raise RuntimeError("exporter failed")

    def shutdown(self):
        """提供追踪系统关闭所需的空操作。"""
        pass


def test_tracing_exporter_failure_does_not_escape() -> None:
    tracing = Tracing("test", exporter=_BrokenExporter())
    with tracing.span("agent.turn", {"end_reason": "completed"}, content="secret prompt"):
        pass
    tracing.force_flush()
    tracing.shutdown()


def test_tracing_defaults_to_metadata_only(tmp_path) -> None:
    path = tmp_path / "trace.jsonl"
    tracing = Tracing("test", jsonl_path=path)
    with tracing.span("agent.turn", {"end_reason": "completed"}, content="private prompt"):
        pass
    tracing.force_flush()
    tracing.shutdown()
    assert "private prompt" not in path.read_text(encoding="utf-8")
    assert "end_reason" in path.read_text(encoding="utf-8")
