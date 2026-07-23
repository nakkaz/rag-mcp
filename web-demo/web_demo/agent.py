# web-demo/web_demo/agent.py
import json

from web_demo.mcp_client import tool_result_text

_MAX_ITERATIONS = 8


class Agent:
    """Bucle agéntico: LLM decide tool-calls, se ejecutan vía MCP, hasta respuesta final."""

    def __init__(self, llm, mcp, system_prompt, tools):
        self.llm = llm
        self.mcp = mcp
        self.system_prompt = system_prompt
        self.tools = tools

    async def run(self, messages, user_text):
        messages.append({"role": "user", "content": user_text})

        for _ in range(_MAX_ITERATIONS):
            assistant_text = ""
            tool_calls = []
            convo = [{"role": "system", "content": self.system_prompt}] + messages
            async for ev in self.llm.run(convo, self.tools):
                if ev["type"] == "token":
                    assistant_text += ev["text"]
                    yield ev
                elif ev["type"] == "tool_calls":
                    tool_calls = ev["calls"]

            if not tool_calls:
                messages.append({"role": "assistant", "content": assistant_text})
                yield {"type": "done"}
                return

            messages.append({
                "role": "assistant",
                "content": assistant_text or None,
                "tool_calls": [
                    {"id": c["id"], "type": "function",
                     "function": {"name": c["name"], "arguments": c["arguments"]}}
                    for c in tool_calls
                ],
            })
            for c in tool_calls:
                yield {"type": "tool", "name": c["name"], "status": "start"}
                try:
                    args = json.loads(c["arguments"] or "{}")
                    result = await self.mcp.call_tool(c["name"], args)
                    content = tool_result_text(result)
                except Exception as exc:  # noqa: BLE001 - se reporta al modelo
                    content = f"ERROR ejecutando {c['name']}: {exc}"
                yield {"type": "tool", "name": c["name"], "status": "end"}
                messages.append({"role": "tool", "tool_call_id": c["id"], "content": content})

        yield {"type": "token", "text": "\n\n_(límite de pasos alcanzado)_"}
        yield {"type": "done"}
