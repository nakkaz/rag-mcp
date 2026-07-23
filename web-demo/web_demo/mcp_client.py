# web-demo/web_demo/mcp_client.py
from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client


def to_openai_tool(mcp_tool) -> dict:
    """Convierte una tool del MCP al formato de function-calling de OpenAI."""
    return {
        "type": "function",
        "function": {
            "name": mcp_tool.name,
            "description": mcp_tool.description or "",
            "parameters": mcp_tool.inputSchema,
        },
    }


def tool_result_text(result) -> str:
    """Extrae y concatena los bloques de texto de un CallToolResult."""
    parts = [b.text for b in result.content
             if getattr(b, "type", None) == "text" and getattr(b, "text", None)]
    return "\n".join(parts)


class McpClient:
    """Cliente MCP contra docs-rag por HTTP streamable + Bearer.

    Abre una sesión efímera por operación (el servidor es stateless_http).
    """

    def __init__(self, base_url: str, api_key: str):
        self.base_url = base_url
        self.headers = {"Authorization": f"Bearer {api_key}"}

    async def list_tools(self) -> list:
        async with streamablehttp_client(self.base_url, headers=self.headers) as (read, write, _):
            async with ClientSession(read, write) as session:
                await session.initialize()
                resp = await session.list_tools()
                return list(resp.tools)

    async def call_tool(self, name: str, arguments: dict):
        async with streamablehttp_client(self.base_url, headers=self.headers) as (read, write, _):
            async with ClientSession(read, write) as session:
                await session.initialize()
                return await session.call_tool(name, arguments)
