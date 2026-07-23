from pathlib import Path

_HERE = Path(__file__).resolve()
# AGENTS.md se busca en varias ubicaciones para funcionar tanto en el repo (dos niveles
# por encima de este módulo) como en el paquete desplegado, donde build_zip.py lo copia
# junto al código (web_demo/AGENTS.md). El primero que exista gana.
_CANDIDATES = (
    _HERE.parent / "AGENTS.md",        # web_demo/AGENTS.md (empaquetado en el deploy)
    _HERE.parents[1] / "AGENTS.md",    # web-demo/AGENTS.md
    _HERE.parents[2] / "AGENTS.md",    # raíz del repo (desarrollo)
)

_PREAMBLE = (
    "Eres un asistente que opera como cliente MCP del servidor `docs-rag` a través "
    "de una web. Dispones de sus cinco tools. Sigue al pie de la letra el siguiente "
    "playbook del proyecto. Responde siempre en español y en Markdown.\n\n"
    "Elección de tool de consulta (importante en esta web):\n"
    "- Para RESPONDER cualquier pregunta sobre el contenido de los documentos —incluido "
    "cuando el usuario pida explícitamente mirar, consultar o resumir un documento "
    "concreto— usa SIEMPRE `consultar` y devuelve su respuesta redactada tal cual, con "
    "las fuentes que ella cite. NUNCA muestres scores ni fragmentos/chunks crudos.\n"
    "- Usa `buscar_documentos` ÚNICAMENTE cuando el usuario quiera descubrir o listar qué "
    "documentos tratan un tema. Presenta su resultado como una lista de documentos/fuentes "
    "relevantes (nombres de fichero), sin scores ni fragmentos crudos.\n"
    "- Ante la duda entre las dos, si hay una pregunta que responder, es `consultar`.\n\n"
    "Reglas de presentación (importantes en esta web):\n"
    "- Cuando una tool te devuelva un borrador, un preview o unos hallazgos, MUÉSTRALOS "
    "SIEMPRE íntegros en tu respuesta renderizando el Markdown completo; nunca te limites "
    "a decir que existen ni a resumirlos.\n"
    "- Flujo de autoría con UNA SOLA confirmación: tras `iniciar_articulo` (y, si hay "
    "huecos, tras resolver el Q&A socrático una pregunta por turno), muestra directamente "
    "el PREVIEW en Markdown del artículo COMPLETO y pide UNA única confirmación explícita "
    "para publicar. NO pidas una confirmación intermedia del borrador: el borrador "
    "sintetizado ES el preview que enseñas.\n"
    "- Cuando el usuario confirme, llama a `crear_articulo` y después a `revisar_articulo`, "
    "y muéstrale los hallazgos de la revisión.\n\n"
    "-----\n\n"
)


def _agents_md() -> Path:
    for candidate in _CANDIDATES:
        if candidate.exists():
            return candidate
    raise FileNotFoundError(
        "No se encontró AGENTS.md en: " + ", ".join(str(c) for c in _CANDIDATES))


def load_system_prompt() -> str:
    playbook = _agents_md().read_text(encoding="utf-8")
    return _PREAMBLE + playbook
