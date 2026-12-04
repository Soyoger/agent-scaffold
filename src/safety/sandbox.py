"""限制工作目录、环境变量和运行时间的子进程执行辅助工具。"""

from __future__ import annotations

import os
import subprocess
from collections.abc import Sequence
from pathlib import Path


class SandboxTimeout(TimeoutError):
    """子进程超过允许运行时间时抛出的专用超时异常。"""

    pass


class SubprocessSandbox:
    """受限子进程执行边界；这不是操作系统级安全沙箱。"""

    def __init__(
        self,
        allowed_roots: Sequence[str | Path],
        timeout: float = 10.0,
        environment: Sequence[str] = ("PATH", "SYSTEMROOT", "TEMP", "TMP"),
    ) -> None:
        """固定允许访问的根目录、超时时间和可继承的环境变量白名单。"""
        self.allowed_roots = tuple(Path(root).resolve() for root in allowed_roots)
        self.timeout = timeout
        self.environment = tuple(environment)

    def resolve(self, path: str | Path) -> Path:
        """解析真实路径并验证其位于允许根目录内。"""
        resolved = Path(path).resolve()
        for root in self.allowed_roots:
            if resolved == root or resolved.is_relative_to(root):
                return resolved
        raise ValueError(f"path is outside sandbox roots: {resolved}")

    def run(
        self,
        command: Sequence[str],
        cwd: str | Path | None = None,
        timeout: float | None = None,
    ) -> str:
        """以精简环境启动无 shell 子进程，超时后终止进程树并返回标准输出。"""
        workdir = self.resolve(cwd) if cwd is not None else None
        env = {key: os.environ[key] for key in self.environment if key in os.environ}
        process = subprocess.Popen(
            list(command),
            cwd=workdir,
            env=env,
            shell=False,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        try:
            stdout, stderr = process.communicate(
                timeout=self.timeout if timeout is None else timeout
            )
        except subprocess.TimeoutExpired as exc:
            if os.name == "nt":
                subprocess.run(
                    ["taskkill", "/PID", str(process.pid), "/T", "/F"],
                    capture_output=True,
                    check=False,
                )
            else:
                process.kill()
            process.communicate()
            raise SandboxTimeout(f"subprocess exceeded timeout: {command[0]}") from exc
        if process.returncode != 0:
            raise RuntimeError(f"subprocess exited {process.returncode}: {stderr.strip()}")
        return stdout
