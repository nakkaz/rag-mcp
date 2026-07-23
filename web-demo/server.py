# web-demo/server.py
import truststore
truststore.inject_into_ssl()

import anyio

from web_demo import config
from web_demo.agent import Agent
from web_demo.app import create_app
from web_demo.llm import AzureChat
from web_demo.mcp_client import McpClient, to_openai_tool
from web_demo.prompt import load_system_prompt

config.ensure_required()

mcp = McpClient(config.MCP_BASE_URL, config.MCP_API_KEY)
llm = AzureChat(config.AOAI_ENDPOINT, config.AOAI_KEY,
                config.AOAI_CHAT_DEPLOYMENT, config.AOAI_API_VERSION)

# Descubre las tools del MCP una vez, al arrancar.
tools = [to_openai_tool(t) for t in anyio.run(mcp.list_tools)]

agent = Agent(llm, mcp, system_prompt=load_system_prompt(), tools=tools)
app = create_app(agent=agent)
