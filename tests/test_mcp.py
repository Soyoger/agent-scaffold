"""MCP HTTP 编解码、JSON/SSE 响应、错误传播与工具适配测试。"""

from __future__ import annotations

import json
from io import BytesIO
from unittest.mock import patch
from urllib.error import HTTPError, URLError

import pytest

from core.events import canonical_json
from core.session import SessionLog
from tools.base import ToolContext
from tools.mcp import MCPClient, mcp_tools


class _Response:
    """模拟 urlopen 返回的字节响应与上下文管理协议。"""

    def __init__(self, body: str) -> None:
        """保存待编码的响应正文。"""
        self._body = body

    def __enter__(self) -> _Response:
        """进入上下文时返回响应自身。"""
        return self

    def __exit__(self, *args: object) -> None:
        """模拟无需额外释放操作的响应关闭过程。"""
        return None

    def read(self) -> bytes:
        """将保存的字符串正文编码为 UTF-8 字节。"""
        return self._body.encode("utf-8")


def _client() -> MCPClient:
    """创建指向本地测试端点的 MCP 客户端。"""
    return MCPClient("https://example.test/mcp", "test-token", timeout=3)


def test_list_tools_reads_mcp_descriptors() -> None:
    payload = {
        "jsonrpc": "2.0",
        "id": 1,
        "result": {
            "tools": [
                {
                    "name": "queryShopList",
                    "description": "Find shops",
                    "inputSchema": {
                        "type": "object",
                        "properties": {"longitude": {"type": "number"}},
                        "required": ["longitude"],
                    },
                }
            ]
        },
    }
    with patch("tools.mcp.urlopen", return_value=_Response(json.dumps(payload))) as request:
        tools = _client().list_tools()

    assert tools[0]["name"] == "queryShopList"
    args, kwargs = request.call_args
    assert args[0].full_url == "https://example.test/mcp"
    assert args[0].get_header("Authorization") == "Bearer test-token"
    assert json.loads(args[0].data)["method"] == "tools/list"
    assert kwargs == {"timeout": 3}


def test_list_tools_parses_sse_response() -> None:
    payload = {"jsonrpc": "2.0", "id": 1, "result": {"tools": []}}
    body = f"event: message\ndata: {json.dumps(payload)}\n\n"
    with patch("tools.mcp.urlopen", return_value=_Response(body)):
        assert _client().list_tools() == ()


def test_call_tool_returns_structured_content() -> None:
    payload = {
        "jsonrpc": "2.0",
        "id": 1,
        "result": {
            "structuredContent": {"shops": [{"deptId": 1, "deptName": "Test shop"}]},
            "content": [{"type": "text", "text": "ignored"}],
        },
    }
    with patch("tools.mcp.urlopen", return_value=_Response(json.dumps(payload))) as request:
        result = _client().call_tool("queryShopList", {"longitude": 1.2})

    assert result == payload["result"]
    sent = json.loads(request.call_args.args[0].data)
    assert sent["method"] == "tools/call"
    assert sent["params"] == {"name": "queryShopList", "arguments": {"longitude": 1.2}}


def test_mcp_tools_use_remote_schema_and_serialize_text_json() -> None:
    class FakeMCP:
        """返回商品搜索描述符并校验调用参数的 MCP 传输替身。"""

        def list_tools(self) -> tuple[dict, ...]:
            """提供一个要求 deptId 参数的商品搜索工具描述。"""
            return (
                {
                    "name": "searchProductForMcp",
                    "description": "Search products",
                    "inputSchema": {
                        "type": "object",
                        "properties": {"deptId": {"type": "integer"}},
                        "required": ["deptId"],
                    },
                },
            )

        def call_tool(self, name: str, arguments: dict) -> dict:
            """校验工具名和参数，并返回商品列表文本内容。"""
            assert name == "searchProductForMcp"
            assert arguments == {"deptId": 7}
            return {"content": [{"type": "text", "text": '{"products": ["latte"]}'}]}

    tool = mcp_tools(FakeMCP())[0]
    context = ToolContext("call-1", SessionLog("session"), args={"deptId": 7})

    assert tool.name == "searchProductForMcp"
    assert tool.parameters["required"] == ["deptId"]
    assert json.loads(tool.fn(context)) == {"products": ["latte"]}


def test_mcp_client_reports_http_error_without_token() -> None:
    error = HTTPError("https://example.test/mcp", 401, "Unauthorized", {}, BytesIO(b"denied"))
    with patch("tools.mcp.urlopen", side_effect=error):
        with pytest.raises(RuntimeError, match="HTTP error=401") as exc_info:
            _client().list_tools()

    assert "denied" in str(exc_info.value)
    assert "test-token" not in str(exc_info.value)


def test_mcp_client_rejects_invalid_json() -> None:
    with patch("tools.mcp.urlopen", return_value=_Response("not-json")):
        with pytest.raises(RuntimeError, match="invalid JSON"):
            _client().list_tools()


def test_mcp_client_reports_network_error() -> None:
    with patch("tools.mcp.urlopen", side_effect=URLError("offline")):
        with pytest.raises(RuntimeError, match="request error=.*offline"):
            _client().list_tools()


def test_mcp_tool_result_is_canonical_json() -> None:
    assert json.loads(canonical_json({"ok": True})) == {"ok": True}
