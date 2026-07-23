# web-demo/web_demo/llm.py
from openai import AsyncAzureOpenAI


def apply_tool_call_deltas(acc: dict, deltas) -> None:
    """Fusiona los deltas de tool_calls del stream en `acc` (keyed por index)."""
    for d in deltas or []:
        slot = acc.setdefault(d.index, {"id": None, "name": "", "arguments": ""})
        if getattr(d, "id", None):
            slot["id"] = d.id
        fn = getattr(d, "function", None)
        if fn is not None:
            if getattr(fn, "name", None):
                slot["name"] += fn.name
            if getattr(fn, "arguments", None):
                slot["arguments"] += fn.arguments


class AzureChat:
    """Chat de Azure OpenAI en streaming, con tool-calling. Emite eventos normalizados."""

    def __init__(self, endpoint, api_key, deployment, api_version):
        self.client = AsyncAzureOpenAI(
            api_key=api_key, api_version=api_version, azure_endpoint=endpoint)
        self.deployment = deployment

    async def run(self, messages, tools):
        # GPT-5 solo acepta temperature por defecto y usa max_completion_tokens.
        stream = await self.client.chat.completions.create(
            model=self.deployment,
            messages=messages,
            tools=tools or None,
            stream=True,
            max_completion_tokens=16384,
        )
        tool_acc = {}
        async for chunk in stream:
            if not chunk.choices:
                continue
            delta = chunk.choices[0].delta
            if getattr(delta, "content", None):
                yield {"type": "token", "text": delta.content}
            if getattr(delta, "tool_calls", None):
                apply_tool_call_deltas(tool_acc, delta.tool_calls)
        if tool_acc:
            calls = [tool_acc[i] for i in sorted(tool_acc)]
            yield {"type": "tool_calls", "calls": calls}
