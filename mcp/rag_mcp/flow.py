# mcp/rag_mcp/flow.py
"""Estado del flujo de autoría de artículos.

crear_articulo exige un flujo_id válido devuelto por iniciar_articulo. Estado en
memoria (deploy de un worker); TTL para no crecer sin límite.
"""
import secrets
import time


class FlowStore:
    def __init__(self, ttl_seconds=3600, now=time.monotonic):
        self.ttl = ttl_seconds
        self._now = now
        self._sessions = {}

    def start(self, steps=()):
        self._prune()
        flujo_id = secrets.token_urlsafe(12)
        self._sessions[flujo_id] = {"created": self._now(), "_steps": tuple(steps)}
        self._sessions[flujo_id].update({step: False for step in steps})
        return flujo_id

    def _get(self, flujo_id):
        s = self._sessions.get(flujo_id)
        if s is None:
            return None
        if self._now() - s["created"] > self.ttl:
            self._sessions.pop(flujo_id, None)
            return None
        return s

    def mark(self, flujo_id, step):
        s = self._get(flujo_id)
        if s is None or step not in s["_steps"]:
            return False
        s[step] = True
        return True

    def pending(self, flujo_id):
        s = self._get(flujo_id)
        if s is None:
            return None
        return [step for step in s["_steps"] if not s[step]]

    def _prune(self):
        cutoff = self._now() - self.ttl
        for k in [k for k, v in self._sessions.items() if v["created"] < cutoff]:
            self._sessions.pop(k, None)
