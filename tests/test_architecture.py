"""静态架构护栏：检查分层依赖、core 纯净度和仓库文档一致性。"""

from __future__ import annotations

import ast
import sys
from pathlib import Path


def _imports(path: Path) -> set[str]:
    """提取模块运行期导入的顶层包名，忽略 TYPE_CHECKING 分支。"""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    roots: set[str] = set()

    def visit(node: ast.AST) -> None:
        """递归遍历导入节点，跳过仅供静态类型检查使用的依赖。"""
        if isinstance(node, ast.If) and (
            isinstance(node.test, ast.Name) and node.test.id == "TYPE_CHECKING"
            or isinstance(node.test, ast.Attribute) and node.test.attr == "TYPE_CHECKING"
        ):
            return
        if isinstance(node, ast.Import):
            roots.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            roots.add(node.module.split(".")[0])
        for child in ast.iter_child_nodes(node):
            visit(child)

    visit(tree)
    return roots


def test_core_has_no_third_party_imports() -> None:
    core = Path(__file__).parents[1] / "src" / "core"
    allowed = {
        "__future__",
        "dataclasses",
        "datetime",
        "typing",
        "json",
        "threading",
        "os",
        "pathlib",
        "core",
    }
    for path in core.rglob("*.py"):
        assert _imports(path) <= allowed, f"disallowed import in {path}: {_imports(path) - allowed}"


def test_src_layout_has_no_agent_loop_package() -> None:
    src = Path(__file__).parents[1] / "src"
    assert not (src / "agent_loop").exists()


def test_layers_only_import_allowed_neighbors() -> None:
    src = Path(__file__).parents[1] / "src"
    allowed = {
        "core": {"core"},
        "protocols": {"core", "protocols"},
        "safety": {"core", "safety"},
        "context": {"core", "context"},
        "memory": {"core", "memory"},
        "tools": {"core", "tools", "safety"},
        "skills": {"core", "skills"},
        "prompts": {"core", "prompts"},
        "subagents": {"core", "subagents"},
        "agent": {"agent", "context", "core", "loops", "protocols", "safety", "tools"},
        "loops": {"core", "loops"},
        "plugins": {"core", "plugins", "prompts", "skills", "subagents", "tools"},
    }
    for package, neighbors in allowed.items():
        permitted = neighbors | sys.stdlib_module_names
        if package == "protocols":
            permitted |= {"openai", "anthropic"}
        elif package == "tools":
            permitted |= {"jsonschema"}
        for path in (src / package).rglob("*.py"):
            imports = _imports(path)
            assert imports <= permitted, f"disallowed import in {path}: {imports - permitted}"


def test_provider_sdks_are_confined_to_protocols() -> None:
    src = Path(__file__).parents[1] / "src"
    for path in src.rglob("*.py"):
        if "protocols" in path.parts:
            continue
        imports = _imports(path)
        assert not imports & {"openai", "anthropic"}, f"provider SDK leaked into {path}"
