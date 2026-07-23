class ConversationStore:
    """Transcripciones en memoria, keyed por session id. Sin persistencia."""

    def __init__(self):
        self._sessions = {}

    def get(self, sid: str) -> list:
        """Devuelve (creando si hace falta) la lista mutable de mensajes de la sesión."""
        return self._sessions.setdefault(sid, [])

    def reset(self, sid: str) -> None:
        self._sessions[sid] = []
