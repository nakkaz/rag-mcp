import json
import function_app


class _FakeReindexer:
    def __init__(self): self.calls = []
    def rebuild(self): self.calls.append(("rebuild",))
    def reindex_blob(self, name): self.calls.append(("blob", name))


def test_run_reindex_full():
    r = _FakeReindexer()
    out = function_app.run_reindex(b"", build=lambda: r)
    assert ("rebuild",) in r.calls and out["scope"] == "full"


def test_run_reindex_un_blob():
    r = _FakeReindexer()
    out = function_app.run_reindex(json.dumps({"blob": "a.md"}).encode(), build=lambda: r)
    assert ("blob", "a.md") in r.calls and out["scope"] == "a.md"
