# mcp/rag_mcp/llm_client.py
import json
import re

from openai import AzureOpenAI


def parse_json_response(raw):
    """Parsea JSON tolerando ```json ... ``` y texto alrededor del objeto."""
    text = raw.strip()
    fence = re.search(r"```(?:json)?\s*(.*?)```", text, re.DOTALL)
    if fence:
        text = fence.group(1).strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", text, re.DOTALL)
        if match:
            return json.loads(match.group(0))
        raise ValueError(f"Respuesta del LLM no es JSON: {raw[:200]}")


def chat_json(chat, system, user):
    return parse_json_response(chat.complete(system, user))


class ChatClient:
    """Wrapper de Azure OpenAI chat (un único método complete)."""

    def __init__(self, endpoint, api_key, deployment, api_version):
        self.client = AzureOpenAI(api_key=api_key, api_version=api_version, azure_endpoint=endpoint)
        self.deployment = deployment

    def complete(self, system, user):
        resp = self.client.chat.completions.create(
            model=self.deployment,
            messages=[{"role": "system", "content": system},
                      {"role": "user", "content": user}],
            # Los modelos GPT-5 solo aceptan temperature por defecto (1) y usan
            # max_completion_tokens en vez de max_tokens. Omitir temperature y usar
            # max_completion_tokens es compatible también con gpt-4o.
            response_format={"type": "json_object"}, max_completion_tokens=16384,
        )
        return resp.choices[0].message.content
