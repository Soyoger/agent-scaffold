"""MCP Streamable HTTP 客户端与远端工具到本地 Tool 的适配。"""

from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any, Protocol
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from core.events import canonical_json
from tools.base import Tool, ToolContext


class MCPTransport(Protocol):
    """MCP 传输最小接口，便于离线注入实现。"""

    def list_tools(self) -> tuple[dict[str, Any], ...]:
        """返回远端公开的工具描述与参数 schema。"""
        ...

    def call_tool(self, name: str, arguments: Mapping[str, Any]) -> dict[str, Any]:
        """执行指定远端工具并返回原始 MCP result。"""
        ...


@dataclass(frozen=True)
class MCPClient:
    """基于 HTTP POST 的 MCP 客户端；令牌不出现在对象表示中。"""

    endpoint: str
    token: str = field(repr=False)
    timeout: float = 20.0

    def _request(self, method: str, params: Mapping[str, Any]) -> dict[str, Any]:
        """发送鉴权 JSON-RPC 请求，并将传输、协议与结果错误转为可读异常。"""
        payload = json.dumps(
            {"jsonrpc": "2.0", "id": 1, "method": method, "params": dict(params)}
        ).encode("utf-8")
        request = Request(
            self.endpoint,
            data=payload,
            headers={
                "Authorization": f"Bearer {self.token}",
                "Content-Type": "application/json",
                "Accept": "application/json, text/event-stream",
            },
            method="POST",
        )
        try:
            with urlopen(request, timeout=self.timeout) as response:
                body = response.read().decode("utf-8", errors="replace")
        except HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            raise RuntimeError(
                f"MCP HTTP error={exc.code} error_msg={exc.reason!r} body={detail}"
            ) from exc
        except URLError as exc:
            raise RuntimeError(f"MCP request error={exc.reason!r}") from exc

        try:
            message = _decode_message(body)
        except json.JSONDecodeError as exc:
            raise RuntimeError(f"MCP invalid JSON error={exc} body={body}") from exc
        if "error" in message:
            raise RuntimeError(f"MCP error={canonical_json(message['error'])}")
        result = message.get("result")
        if not isinstance(result, dict):
            raise RuntimeError(f"MCP response missing result: {canonical_json(message)}")
        return result

    def list_tools(self) -> tuple[dict[str, Any], ...]:
        """调用 tools/list，并过滤不符合描述符格式的条目。"""
        tools = self._request("tools/list", {}).get("tools")
        if not isinstance(tools, list):
            raise RuntimeError("MCP tools/list response missing tools")
        return tuple(tool for tool in tools if isinstance(tool, dict))

    def call_tool(self, name: str, arguments: Mapping[str, Any]) -> dict[str, Any]:
        """调用 tools/call，并复制参数映射避免传输层修改调用方数据。"""
        return self._request(
            "tools/call", {"name": name, "arguments": dict(arguments)}
        )


def _decode_message(body: str) -> dict[str, Any]:
    """解析普通 JSON 响应或 SSE data 行，并采用最后一条消息。"""
    stripped = body.strip()
    if stripped.startswith("{"):
        message = json.loads(stripped)
    else:
        messages = [
            json.loads(line[5:].strip())
            for line in body.splitlines()
            if line.startswith("data:")
        ]
        if not messages:
            raise json.JSONDecodeError("no JSON message found", body, 0)
        message = messages[-1]
    if not isinstance(message, dict):
        raise ValueError("MCP message must be an object")
    return message


def _serialize_result(result: Mapping[str, Any]) -> str:
    """归一化 MCP 结果：保留错误状态，优先输出结构化内容或文本。"""
    if result.get("isError"):
        return canonical_json({"status": "error", "result": dict(result)})
    structured = result.get("structuredContent")
    if structured is not None:
        return canonical_json(structured)
    content = result.get("content") or []
    texts = [
        item.get("text", "")
        for item in content
        if isinstance(item, Mapping) and item.get("type") == "text"
    ]
    if len(texts) == 1:
        try:
            return canonical_json(json.loads(texts[0]))
        except json.JSONDecodeError:
            return texts[0]
    return canonical_json({"content": texts})


def mcp_tools(client: MCPTransport) -> list[Tool]:
    """将远端描述符转换为 Tool；订单创建与取消默认标记为危险操作。"""
    tools: list[Tool] = []
    for descriptor in client.list_tools():
        name = descriptor.get("name")
        if not isinstance(name, str) or not name:
            raise RuntimeError("MCP tool descriptor missing name")

        def call(ctx: ToolContext, *, _client: MCPTransport = client, _name: str = name) -> str:
            """将工具上下文参数传给对应远端工具，并序列化 MCP 结果。"""
            return _serialize_result(_client.call_tool(_name, ctx.args))

        tools.append(
            Tool(
                name=name,
                description=str(descriptor.get("description") or f"Call MCP tool {name}"),
                parameters=descriptor.get("inputSchema") or {"type": "object"},
                fn=call,
                dangerous=name in {"createOrder", "cancelOrder"},
            )
        )
    return tools


__all__ = ["MCPClient", "MCPTransport", "mcp_tools"]
