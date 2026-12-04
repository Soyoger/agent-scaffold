"""高德天气工具测试，使用替身响应覆盖城市匹配和异常诊断。"""

from __future__ import annotations

import importlib
import json
from io import BytesIO
from unittest.mock import MagicMock, patch
from urllib.error import HTTPError, URLError

import pytest

from core.session import SessionLog
from core.types import ToolCall
from tools.base import ToolContext
from tools.builtin.weather import weather_tool
from tools.pipeline import ToolPipeline
from tools.registry import ToolRegistry

weather_module = importlib.import_module("tools.builtin.weather.weather")


@pytest.fixture(autouse=True)
def amap_key(monkeypatch: pytest.MonkeyPatch) -> None:
    """为天气测试注入固定假密钥，避免依赖用户本地环境。"""
    monkeypatch.setenv("AMAP_KEY", "test-amap-key")


def _context(**args: str) -> ToolContext:
    """创建带独立空会话日志的天气工具上下文。"""
    return ToolContext("weather-1", SessionLog("weather-test"), args=args)


def _response(payload: dict) -> MagicMock:
    """将给定载荷包装为支持上下文管理的 HTTP 字节响应替身。"""
    response = MagicMock()
    response.read.return_value = json.dumps(payload).encode("utf-8")
    response.__enter__.return_value = response
    return response


def test_city_lookup_contains_only_city_and_adcode() -> None:
    rows = weather_module._city_rows()
    hangzhou = next(row for row in rows if row["city"] == "杭州市")
    chaoyang = next(row for row in rows if row["city"] == "朝阳区" and row["adcode"] == "110105")

    assert len(rows) == 3240
    assert all(set(row) == {"city", "adcode"} for row in rows)
    assert hangzhou["adcode"] == "330100"
    assert chaoyang["adcode"] == "110105"


def test_weather_without_city_asks_for_clarification() -> None:
    with patch.object(weather_module, "urlopen") as urlopen:
        result = json.loads(weather_module.weather(_context(query="天气怎么样？")))

    assert result["status"] == "needs_clarification"
    assert "具体城市名称" in result["message"]
    urlopen.assert_not_called()


def test_weather_with_unmatched_city_asks_for_clarification() -> None:
    with patch.object(weather_module, "urlopen") as urlopen:
        result = json.loads(weather_module.weather(_context(query="火星天气怎么样？")))

    assert result["status"] == "needs_clarification"
    assert result["query"] == "火星天气怎么样？"
    urlopen.assert_not_called()


def test_weather_requires_amap_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("AMAP_KEY")
    with patch.object(weather_module, "urlopen") as urlopen:
        with pytest.raises(RuntimeError, match="AMAP_KEY"):
            weather_module.weather(_context(query="杭州天气"))

    urlopen.assert_not_called()


def test_weather_rejects_blank_amap_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AMAP_KEY", "   ")
    with patch.object(weather_module, "urlopen") as urlopen:
        with pytest.raises(RuntimeError, match="AMAP_KEY"):
            weather_module.weather(_context(query="杭州天气"))

    urlopen.assert_not_called()


def test_weather_extracts_city_from_query_and_calls_amap() -> None:
    payload = {
        "status": "1",
        "count": "1",
        "info": "OK",
        "infocode": "10000",
        "lives": [{"city": "杭州市", "adcode": "330100", "weather": "晴", "temperature": "22"}],
        "forecasts": [{"city": "杭州市", "casts": [{"date": "2026-12-03", "daytemp": "23"}]}],
    }
    with patch.object(weather_module, "urlopen", return_value=_response(payload)) as urlopen:
        result = json.loads(weather_module.weather(_context(query="帮我看看杭州明天的天气")))

    assert result["status"] == "ok"
    assert result["areaid"] == "330100"
    assert result["countyname"] == "杭州市"
    assert result["weather"]["temperature"] == "22"
    assert result["forecast"]["casts"][0]["daytemp"] == "23"
    urlopen.assert_called_once_with(
        "https://restapi.amap.com/v3/weather/weatherInfo"
        "?city=330100&extensions=all&key=test-amap-key",
        timeout=10,
    )


def test_weather_prefers_most_specific_city_match() -> None:
    payload = {"status": "1", "lives": [{"city": "朝阳区"}]}
    with patch.object(weather_module, "urlopen", return_value=_response(payload)) as urlopen:
        result = json.loads(weather_module.weather(_context(query="北京朝阳区天气如何")))

    assert result["areaid"] == "110105"
    assert result["countyname"] == "朝阳区"
    assert "city=110105" in urlopen.call_args.args[0]


def test_weather_keeps_legacy_city_argument_working() -> None:
    payload = {"status": "1", "lives": [{"city": "杭州市"}]}
    with patch.object(weather_module, "urlopen", return_value=_response(payload)) as urlopen:
        result = json.loads(weather_module.weather(_context(city="杭州")))

    assert result["areaid"] == "330100"
    urlopen.assert_called_once()


def test_weather_rejects_amap_business_error() -> None:
    payload = {"status": "0", "info": "INVALID_USER_KEY", "infocode": "10001"}
    with patch.object(weather_module, "urlopen", return_value=_response(payload)):
        with pytest.raises(RuntimeError) as exc_info:
            weather_module.weather(_context(query="杭州天气"))

    message = str(exc_info.value)
    assert "error='0'" in message
    assert "error_msg='INVALID_USER_KEY'" in message
    assert "infocode='10001'" in message


def test_weather_accepts_forecast_only_response() -> None:
    forecast = {"city": "杭州市", "casts": [{"date": "2026-12-03", "daytemp": "21"}]}
    payload = {"status": "1", "info": "OK", "forecasts": [forecast]}
    with patch.object(weather_module, "urlopen", return_value=_response(payload)):
        result = json.loads(weather_module.weather(_context(query="杭州天气")))

    assert result["status"] == "ok"
    assert result["weather"] is None
    assert result["forecast"] == forecast


def test_weather_rejects_success_without_lives_or_forecasts() -> None:
    payload = {"status": "1", "info": "OK", "lives": []}
    with patch.object(weather_module, "urlopen", return_value=_response(payload)):
        with pytest.raises(RuntimeError, match="returned no data"):
            weather_module.weather(_context(query="杭州天气"))


def test_weather_rejects_invalid_json() -> None:
    response = MagicMock()
    response.read.return_value = b"not json"
    response.__enter__.return_value = response
    with patch.object(weather_module, "urlopen", return_value=response):
        with pytest.raises(RuntimeError, match="invalid JSON"):
            weather_module.weather(_context(query="杭州天气"))


def test_weather_http_error_includes_status_and_response_body() -> None:
    error = HTTPError(
        "https://restapi.amap.com/v3/weather/weatherInfo",
        500,
        "Internal Server Error",
        {},
        BytesIO(b'{"error":500,"error_msg":"server busy"}'),
    )
    with patch.object(weather_module, "urlopen", side_effect=error):
        with pytest.raises(RuntimeError) as exc_info:
            weather_module.weather(_context(query="杭州天气"))

    message = str(exc_info.value)
    assert "HTTP error=500" in message
    assert "Internal Server Error" in message
    assert '"error_msg":"server busy"' in message
    assert "test-amap-key" not in message


def test_weather_connection_error_is_actionable() -> None:
    with patch.object(weather_module, "urlopen", side_effect=URLError("offline")):
        with pytest.raises(RuntimeError, match="request error='offline'"):
            weather_module.weather(_context(query="杭州天气"))


def test_weather_tool_schema_accepts_query_or_legacy_city() -> None:
    assert weather_tool.parameters["properties"]["query"]["type"] == "string"
    assert {"required": ["query"]} in weather_tool.parameters["anyOf"]
    assert {"required": ["city"]} in weather_tool.parameters["anyOf"]
    assert "AMap" in weather_tool.description


def test_weather_pipeline_executes_query_argument() -> None:
    registry = ToolRegistry()
    registry.register(weather_tool)
    payload = {"status": "1", "lives": [{"city": "杭州市", "temperature": "22"}]}
    with patch.object(weather_module, "urlopen", return_value=_response(payload)):
        record = ToolPipeline(registry).execute(
            ToolCall("weather", '{"query":"杭州天气"}', "weather-1"),
            SessionLog("weather-test"),
        )

    assert record.result.is_error is False
    assert json.loads(record.result.content)["areaid"] == "330100"
