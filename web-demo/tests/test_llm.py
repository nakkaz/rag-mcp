from types import SimpleNamespace

import pytest

from web_demo.llm import apply_tool_call_deltas, AzureChat


def _delta(index, id=None, name=None, args=None):
    fn = SimpleNamespace(name=name, arguments=args)
    return SimpleNamespace(index=index, id=id, function=fn)


def test_accumulates_single_tool_call_across_deltas():
    acc = {}
    apply_tool_call_deltas(acc, [_delta(0, id="call_1", name="consul", args='{"pre')])
    apply_tool_call_deltas(acc, [_delta(0, args='gunta":"x"}')])
    apply_tool_call_deltas(acc, [_delta(0, name="tar")])
    assert acc[0]["id"] == "call_1"
    assert acc[0]["name"] == "consultar"
    assert acc[0]["arguments"] == '{"pregunta":"x"}'


def test_accumulates_multiple_tool_calls():
    acc = {}
    apply_tool_call_deltas(acc, [_delta(0, id="a", name="t0", args="{}")])
    apply_tool_call_deltas(acc, [_delta(1, id="b", name="t1", args="{}")])
    assert set(acc.keys()) == {0, 1}
    assert acc[1]["name"] == "t1"


class _FakeStream:
    def __init__(self, chunks):
        self._chunks = chunks
    def __aiter__(self):
        async def gen():
            for c in self._chunks:
                yield c
        return gen()


def _chunk(content=None, tool_calls=None):
    delta = SimpleNamespace(content=content, tool_calls=tool_calls)
    return SimpleNamespace(choices=[SimpleNamespace(delta=delta)])


async def test_run_streams_tokens_then_tool_calls():
    chat = AzureChat.__new__(AzureChat)
    chat.deployment = "d"

    tc = SimpleNamespace(index=0, id="c1",
                         function=SimpleNamespace(name="consultar", arguments='{"q":1}'))
    chunks = [_chunk(content="hola "), _chunk(content="mundo"),
              _chunk(tool_calls=[tc]), _chunk()]

    async def fake_create(**kwargs):
        assert kwargs["stream"] is True
        assert kwargs["max_completion_tokens"] == 16384
        assert "temperature" not in kwargs
        return _FakeStream(chunks)

    chat.client = SimpleNamespace(
        chat=SimpleNamespace(completions=SimpleNamespace(create=fake_create)))

    events = [ev async for ev in chat.run([{"role": "user", "content": "x"}], tools=[])]
    assert {"type": "token", "text": "hola "} in events
    assert {"type": "token", "text": "mundo"} in events
    assert events[-1] == {"type": "tool_calls",
                          "calls": [{"id": "c1", "name": "consultar", "arguments": '{"q":1}'}]}
