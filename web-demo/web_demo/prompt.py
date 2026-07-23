from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[2]
_AGENTS_MD = _REPO_ROOT / "AGENTS.md"

_PREAMBLE = (
    "Eres un asistente que opera como cliente MCP del servidor `docs-rag` a través "
    "de una web. Dispones de sus cinco tools. Sigue al pie de la letra el siguiente "
    "playbook del proyecto. Responde siempre en español y en Markdown.\n\n"
    "-----\n\n"
)


def load_system_prompt() -> str:
    playbook = _AGENTS_MD.read_text(encoding="utf-8")
    return _PREAMBLE + playbook
