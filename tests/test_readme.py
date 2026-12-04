"""文档一致性测试：校验 README 代码块并检查 CLI 帮助可执行。"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[1]
pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="Node.js is not installed")


def _run(root: Path) -> subprocess.CompletedProcess[str]:
    """对指定文档目录执行 README 检查脚本，并捕获文本输出。"""
    return subprocess.run(
        ["node", str(ROOT / "check_readme.mjs"), str(root)],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )


def test_readme_check_accepts_repository_docs() -> None:
    result = _run(ROOT)
    assert result.returncode == 0, result.stdout + result.stderr


def test_readme_check_rejects_missing_local_link(tmp_path: Path) -> None:
    (tmp_path / "README.md").write_text("[missing](docs/missing.md)", encoding="utf-8")
    (tmp_path / "README.zh-CN.md").write_text("# 中文", encoding="utf-8")
    result = _run(tmp_path)
    assert result.returncode != 0
    assert "docs/missing.md" in result.stdout + result.stderr


def test_readme_check_rejects_missing_example(tmp_path: Path) -> None:
    (tmp_path / "README.md").write_text(
        "```bash\nuv run examples/missing.py --fake\n```", encoding="utf-8"
    )
    (tmp_path / "README.zh-CN.md").write_text("# 中文", encoding="utf-8")
    result = _run(tmp_path)
    assert result.returncode != 0
    assert "examples/missing.py" in result.stdout + result.stderr
