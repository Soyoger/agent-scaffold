"""高德天气工具：城市匹配、adcode 映射及实况与预报响应归一化。"""

from __future__ import annotations

import json
import os
from functools import lru_cache
from importlib.resources import files
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import urlopen

from core.events import canonical_json
from tools.base import Tool, ToolContext

WEATHER_ENDPOINT = "https://restapi.amap.com/v3/weather/weatherInfo"

CLEAR_MESSAGE = "请提供具体城市名称，例如：杭州天气怎么样？"


@lru_cache(maxsize=1)
def _city_rows() -> tuple[dict[str, Any], ...]:
    """缓存读取城市与 adcode 映射表，避免每次天气请求重复解析 JSON。"""
    content = files("tools.builtin.weather").joinpath("amap_city_adcode.json").read_text(
        encoding="utf-8"
    )
    return tuple(json.loads(content))


def _find_city(query: str) -> dict[str, Any] | None:
    """按市名及简称匹配查询，优先返回名称更长、位置更靠后的城市。"""
    def matches(row: dict[str, Any]) -> bool:
        """匹配完整市名或去掉“市”的简称，优先采用更具体且更靠后的名称。"""
        name = row["city"]
        short_name = name.removesuffix("市") if name.endswith("市") else name
        return name in query or short_name in query

    return max(
        (row for row in _city_rows() if matches(row)),
        key=lambda row: (len(row["city"]), query.rfind(row["city"])),
        default=None,
    )


def weather(ctx: ToolContext) -> str:
    """查询高德天气；城市不明确时返回追问，服务异常时附带诊断信息。"""
    query = str(ctx.args.get("query") or ctx.args.get("city") or "").strip()
    if not query:
        return canonical_json(
            {
                "status": "needs_clarification",
                "message": CLEAR_MESSAGE,
            }
        )

    city = _find_city(query)
    if city is None:
        return canonical_json(
            {
                "status": "needs_clarification",
                "query": query,
                "message": CLEAR_MESSAGE,
            }
        )

    api_key = (os.getenv("AMAP_KEY") or "").strip()
    if not api_key:
        raise RuntimeError("AMAP_KEY is required; set it in the environment or .env")

    params = urlencode({"city": city["adcode"], "extensions": "all", "key": api_key})
    try:
        with urlopen(f"{WEATHER_ENDPOINT}?{params}", timeout=10) as response:
            raw_body = response.read().decode("utf-8", errors="replace")
    except HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(
            f"weather API HTTP error={exc.code} error_msg={exc.reason!r} body={body}"
        ) from exc
    except URLError as exc:
        raise RuntimeError(f"weather API request error={exc.reason!r}") from exc

    try:
        payload = json.loads(raw_body)
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"weather API invalid JSON error={exc} body={raw_body}") from exc
    lives = payload.get("lives") or []
    forecasts = payload.get("forecasts") or []
    if str(payload.get("status")) != "1" or not (lives or forecasts):
        error = payload.get("error", payload.get("status"))
        error_msg = (
            payload.get("error_msg")
            or payload.get("info")
            or payload.get("message")
            or "weather API returned no data"
        )
        if str(payload.get("status")) == "1" and not (lives or forecasts):
            error_msg = "weather API returned no data"
        infocode = payload.get("infocode")
        infocode_detail = f" infocode={infocode!r}" if infocode is not None else ""
        raise RuntimeError(
            f"weather API error={error!r} error_msg={error_msg!r}{infocode_detail} "
            f"payload={canonical_json(payload)}"
        )

    return canonical_json(
        {
            "status": "ok",
            "areaid": city["adcode"],
            "countyname": city["city"],
            "weather": lives[0] if lives else None,
            "forecast": forecasts[0] if forecasts else None,
        }
    )


weather_tool = Tool(
    name="weather",
    description=(
        "Query AMap weather from the user's original question. Extract a city by matching "
        "city from amap_city_adcode.json and use its adcode; ask for a specific city when "
        "none is present. Requires the AMAP_KEY environment variable."
    ),
    parameters={
        "type": "object",
        "properties": {
            "query": {
                "type": "string",
                "description": (
                    "The user's original weather-related query, including the city name."
                ),
            },
            "city": {
                "type": "string",
                "description": (
                    "Legacy argument; prefer query so the tool can validate city extraction."
                ),
            },
        },
        "anyOf": [{"required": ["query"]}, {"required": ["city"]}],
    },
    fn=weather,
    is_concurrency_safe=True,
    supports_cancellation=True,
)
