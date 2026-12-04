# 瑞幸咖啡 AI 开放平台简介

本文参考[瑞幸咖啡 AI 开放平台 Skill 页面](https://open.lkcoffee.com/skill)整理，用于说明本仓库 coffee 示例的接入方式。平台能力和工具参数可能更新，实际以官方页面和 MCP `tools/list` 返回的 schema 为准。

## 平台定位

瑞幸咖啡 AI 开放平台面向 AI Agent 和智能应用，提供以下接入能力：

- **MCP Server**：基于 Model Context Protocol，使用 Streamable HTTP 远程连接。
- **CLI**：在终端中调用瑞幸咖啡服务。
- **My Coffee Skill**：指导智能体完成门店查询、商品选择、订单预览和下单。

平台支持通过自然语言查询门店、搜索商品、预览订单、创建订单、查询订单和取消订单。

## MCP 接入

MCP Server 地址：

```text
https://gwmcp.lkcoffee.com/order/user/mcp
```

在[瑞幸 AI 开放平台](https://open.lkcoffee.com/mcp)登录后获取 Token，并配置 Bearer 认证：

```json
{
  "mcpServers": {
    "my-coffee": {
      "type": "streamableHttp",
      "url": "https://gwmcp.lkcoffee.com/order/user/mcp",
      "headers": {
        "Authorization": "Bearer ${LUCKIN_MCP_TOKEN}"
      }
    }
  }
}
```

Token 等同于账户的点单权限，应作为敏感凭证管理，不要提交到 Git、写入日志或暴露到前端。

## 主要 MCP 工具

| 工具 | 作用 |
| :--- | :--- |
| `queryShopList` | 按经纬度和门店名查询门店 |
| `searchProductForMcp` | 按自然语言搜索商品 |
| `queryProductDetailInfo` | 查询商品详情和可选规格 |
| `switchProduct` | 切换商品规格并获取目标 SKU |
| `previewOrder` | 预览订单价格、优惠和应付金额 |
| `createOrder` | 创建订单并返回支付信息 |
| `queryOrderDetailInfo` | 查询订单状态和详情 |
| `cancelOrder` | 取消订单 |

本仓库的 `my-coffee` skill 当前按到店自取流程实现：查询门店 → 确认门店和商品 → `previewOrder` → 用户确认后 `createOrder`。创建订单可能产生真实支付二维码，必须保留明确的用户确认。

## 本仓库示例

示例文件：[`deepseek_skill_demo.py`](./deepseek_skill_demo.py)。

它使用 DeepSeek 的 OpenAI 兼容接口，动态读取瑞幸 MCP 工具描述并注册到 Agent。示例不包含 fake/mock 路径，只调用真实服务。

在项目根目录的 `.env` 中配置：

```dotenv
DEEPSEEK_API_KEY=
DEEPSEEK_MODEL=deepseek-chat
DEEPSEEK_BASE_URL=https://api.deepseek.com/v1
LUCKIN_MCP_TOKEN=
LUCKIN_MCP_URL=https://gwmcp.lkcoffee.com/order/user/mcp
```

单次请求：

```bash
uv run examples/coffee/deepseek_skill_demo.py --model deepseek-chat "帮我点一杯大杯热拿铁，少糖，1杯"
```

交互式多轮会话：

```bash
uv run examples/coffee/deepseek_skill_demo.py --model deepseek-chat
```

交互模式会复用同一个 Agent 和会话历史，输入 `/exit` 或 `/quit` 退出。

## 相关链接

- [Skill 页面](https://open.lkcoffee.com/skill)
- [MCP 页面](https://open.lkcoffee.com/mcp)
- [CLI 页面](https://open.lkcoffee.com/cli)
- [工具文档](https://open.lkcoffee.com/docs)
