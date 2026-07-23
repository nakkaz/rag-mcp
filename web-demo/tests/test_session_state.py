from web_demo.session_state import ConversationStore


def test_new_session_starts_empty():
    store = ConversationStore()
    assert store.get("sid-1") == []


def test_messages_persist_per_session():
    store = ConversationStore()
    msgs = store.get("sid-1")
    msgs.append({"role": "user", "content": "hola"})
    assert store.get("sid-1") == [{"role": "user", "content": "hola"}]
    assert store.get("sid-2") == []


def test_reset_clears_session():
    store = ConversationStore()
    store.get("sid-1").append({"role": "user", "content": "hola"})
    store.reset("sid-1")
    assert store.get("sid-1") == []
