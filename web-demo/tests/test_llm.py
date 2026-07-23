from types import SimpleNamespace

from web_demo.llm import apply_tool_call_deltas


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
