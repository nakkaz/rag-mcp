# mcp/tests/test_flow.py
from rag_mcp.flow import FlowStore


def test_start_y_pending():
    flow = FlowStore()
    fid = flow.start()
    assert flow.pending(fid) == []          # sin pasos intermedios
    assert flow.pending("inexistente") is None


def test_caducidad():
    t = [0.0]
    flow = FlowStore(ttl_seconds=10, now=lambda: t[0])
    fid = flow.start()
    t[0] = 20
    assert flow.pending(fid) is None
