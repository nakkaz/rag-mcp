from web_demo.prompt import load_system_prompt


def test_prompt_includes_playbook_and_preamble():
    prompt = load_system_prompt()
    # preámbulo que fija el rol del agente web
    assert "cliente MCP" in prompt
    # contenido real de AGENTS.md (flujo socrático)
    assert "socrátic" in prompt.lower()
