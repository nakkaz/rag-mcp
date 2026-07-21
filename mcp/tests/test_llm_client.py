# mcp/tests/test_llm_client.py
from rag_mcp.llm_client import parse_json_response, chat_json


def test_parse_tolera_fences_y_texto():
    assert parse_json_response('```json\n{"a": 1}\n```') == {"a": 1}
    assert parse_json_response('respuesta: {"a": 2} fin') == {"a": 2}


def test_chat_json_usa_complete():
    class _Chat:
        def complete(self, system, user): return '{"ok": true}'
    assert chat_json(_Chat(), "sys", "usr") == {"ok": True}
