import json
from types import SimpleNamespace

from web_demo.agent import Agent


class FakeLLM:
    """Reproduce guiones de eventos: una lista por cada llamada a run()."""
    def __init__(self, scripts):
        self.scripts = list(scripts)
        self.calls = []

    async def run(self, messages, tools):
        self.calls.append([m for m in messages])
        for ev in self.scripts.pop(0):
            yield ev


class FakeMcp:
    def __init__(self):
        self.invoked = []

    async def call_tool(self, name, arguments):
        self.invoked.append((name, arguments))
        return SimpleNamespace(content=[SimpleNamespace(type="text", text=f"resultado de {name}")])


async def _drain(agen):
    return [ev async for ev in agen]


async def test_plain_answer_streams_tokens_and_persists():
    llm = FakeLLM([[{"type": "token", "text": "hola "}, {"type": "token", "text": "mundo"}]])
    messages = []
    agent = Agent(llm, FakeMcp(), system_prompt="SYS", tools=[])
    events = await _drain(agent.run(messages, "¿hola?"))

    assert {"type": "token", "text": "hola "} in events
    assert events[-1] == {"type": "done"}
    assert messages[0] == {"role": "user", "content": "¿hola?"}
    assert messages[-1] == {"role": "assistant", "content": "hola mundo"}
    assert llm.calls[0][0] == {"role": "system", "content": "SYS"}


async def test_tool_call_then_final_answer():
    llm = FakeLLM([
        [{"type": "tool_calls", "calls": [{"id": "c1", "name": "consultar",
                                           "arguments": '{"pregunta":"x"}'}]}],
        [{"type": "token", "text": "respuesta final"}],
    ])
    mcp = FakeMcp()
    messages = []
    agent = Agent(llm, mcp, system_prompt="SYS", tools=[])
    events = await _drain(agent.run(messages, "pregunta"))

    assert mcp.invoked == [("consultar", {"pregunta": "x"})]
    assert {"type": "tool", "name": "consultar", "status": "start"} in events
    assert {"type": "tool", "name": "consultar", "status": "end"} in events
    assert messages[0]["role"] == "user"
    assert messages[1]["role"] == "assistant" and messages[1]["tool_calls"]
    assert messages[2] == {"role": "tool", "tool_call_id": "c1", "content": "resultado de consultar"}
    assert messages[3] == {"role": "assistant", "content": "respuesta final"}


async def test_iteration_limit():
    # Tool call that repeats 12 times to exceed the limit of 8
    tool_call = {"id": "c1", "name": "t", "arguments": "{}"}
    llm = FakeLLM([
        [{"type": "tool_calls", "calls": [tool_call]}]
        for _ in range(12)
    ])
    mcp = FakeMcp()
    messages = []
    agent = Agent(llm, mcp, system_prompt="SYS", tools=[])
    events = await _drain(agent.run(messages, "q"))

    assert {"type": "token", "text": "\n\n_(límite de pasos alcanzado)_"} in events
    assert events[-1] == {"type": "done"}
    assert len(mcp.invoked) == 8


async def test_tool_call_error_handling():
    class ErrorMcp:
        def __init__(self):
            self.invoked = []

        async def call_tool(self, name, arguments):
            self.invoked.append((name, arguments))
            raise ValueError("tool broke")

    llm = FakeLLM([
        [{"type": "tool_calls", "calls": [{"id": "c1", "name": "bad", "arguments": "{}"}]}],
        [{"type": "token", "text": "entendido"}],
    ])
    mcp = ErrorMcp()
    messages = []
    agent = Agent(llm, mcp, system_prompt="SYS", tools=[])
    events = await _drain(agent.run(messages, "q"))

    assert len(mcp.invoked) == 1
    tool_msg = messages[2]
    assert tool_msg["role"] == "tool"
    assert "ERROR ejecutando bad" in tool_msg["content"]
    assert events[-1] == {"type": "done"}
