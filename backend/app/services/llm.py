"""Cliente LLM (Claude) con salida estructurada. Opcional: si no hay ANTHROPIC_API_KEY la plataforma
usa los motores basados en reglas y lo declara explícitamente en cada resultado."""
import json
import logging

from app.core.config import get_settings

log = logging.getLogger("llm")

SYSTEM_GUARDRAILS = (
    "Eres un analista de vinculación con el medio de una institución de educación superior chilena. "
    "Responde siempre en español. Reglas estrictas: (1) No inventes empresas, datos de contacto, cifras, "
    "declaraciones ni hechos sobre una organización. (2) Distingue siempre entre información verificada "
    "provista en el contexto y tus inferencias; toda inferencia debe marcarse como tal y quedar pendiente "
    "de validación. (3) Usa solo la información curricular entregada en el contexto y cita su referencia. "
    "(4) Si falta información, dilo explícitamente."
)


class LLMUnavailable(RuntimeError):
    pass


def llm_status() -> dict:
    s = get_settings()
    return {"provider": s.llm_provider, "model": s.llm_model, "configured": s.llm_enabled}


def complete_json(prompt: str, schema: dict, max_tokens: int = 16000) -> dict:
    """Llama a Claude con un JSON Schema de salida. Lanza LLMUnavailable si no está configurado o falla."""
    s = get_settings()
    if not s.llm_enabled:
        raise LLMUnavailable("IA generativa no configurada (ANTHROPIC_API_KEY vacía)")
    import anthropic

    client = anthropic.Anthropic(api_key=s.anthropic_api_key)
    try:
        # Fallback del lado del servidor ante rechazos por política (opt-in recomendado para este modelo)
        resp = client.beta.messages.create(
            model=s.llm_model,
            max_tokens=max_tokens,
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
            system=SYSTEM_GUARDRAILS,
            output_config={"effort": s.llm_effort, "format": {"type": "json_schema", "schema": schema}},
            messages=[{"role": "user", "content": prompt}],
        )
    except anthropic.AuthenticationError as e:
        raise LLMUnavailable("Clave de Anthropic inválida") from e
    except anthropic.RateLimitError as e:
        raise LLMUnavailable("Límite de uso de la API alcanzado; intente más tarde") from e
    except anthropic.APIStatusError as e:
        raise LLMUnavailable(f"Error de la API de Claude ({e.status_code}): {e.message}") from e
    except anthropic.APIConnectionError as e:
        raise LLMUnavailable("No fue posible conectar con la API de Claude") from e

    if resp.stop_reason == "refusal":
        raise LLMUnavailable("El modelo declinó responder esta solicitud")
    if resp.stop_reason == "max_tokens":
        raise LLMUnavailable("La respuesta del modelo quedó truncada")
    text = next((b.text for b in resp.content if b.type == "text"), "")
    try:
        return json.loads(text)
    except json.JSONDecodeError as e:
        raise LLMUnavailable("Respuesta del modelo no es JSON válido") from e
