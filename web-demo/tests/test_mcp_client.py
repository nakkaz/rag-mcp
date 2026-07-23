from types import SimpleNamespace

from web_demo.mcp_client import to_openai_tool, tool_result_text


def test_to_openai_tool_maps_schema():
    mcp_tool = SimpleNamespace(
        name="consultar",
        description="Responde con RAG",
        inputSchema={"type": "object", "properties": {"pregunta": {"type": "string"}}},
    )
    out = to_openai_tool(mcp_tool)
    assert out == {
        "type": "function",
        "function": {
            "name": "consultar",
            "description": "Responde con RAG",
            "parameters": {"type": "object", "properties": {"pregunta": {"type": "string"}}},
        },
    }


def test_to_openai_tool_handles_missing_description():
    mcp_tool = SimpleNamespace(name="t", description=None, inputSchema={"type": "object"})
    assert to_openai_tool(mcp_tool)["function"]["description"] == ""


def test_tool_result_text_joins_text_blocks():
    result = SimpleNamespace(content=[
        SimpleNamespace(type="text", text="parte 1"),
        SimpleNamespace(type="text", text="parte 2"),
    ])
    assert tool_result_text(result) == "parte 1\nparte 2"


def test_tool_result_text_ignores_non_text_blocks():
    result = SimpleNamespace(content=[
        SimpleNamespace(type="text", text="hola"),
        SimpleNamespace(type="image", text=None),
    ])
    assert tool_result_text(result) == "hola"
