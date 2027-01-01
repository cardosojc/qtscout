import logging
from typing import Annotated, Any

import httpx
from fastapi import APIRouter, Body, HTTPException
from fastapi.responses import PlainTextResponse

from app.config import get_settings
from app.deps import CurrentUser

router = APIRouter(prefix="/ai", tags=["ai"])
logger = logging.getLogger("uvicorn.error")

_URL = "https://openrouter.ai/api/v1/chat/completions"
_DEFAULT_MODEL = "mistralai/mistral-small-3.2-24b-instruct"
# Long minutes come back as long HTML; the model's default cap would truncate.
_MAX_TOKENS = 4096

PROMPTS = {
    "polish": (
        "És um assistente que melhora atas de reuniões de uma organização de escuteiros "
        "portuguesa.\nReescreve o seguinte texto para corrigir a gramática, melhorar a clareza "
        "e torná-lo mais profissional.\nMantém o mesmo idioma (Português de Portugal), preserva "
        "toda a informação e devolve apenas HTML válido,\nusando as mesmas tags do input "
        "(p, strong, em, ul, ol, li, h1, h2, h3, blockquote).\nNão incluas explicações, markdown "
        "ou blocos de código — devolve apenas o HTML."
    ),
    "formal": (
        "És um assistente que melhora atas de reuniões de uma organização de escuteiros "
        "portuguesa.\nReescreve o seguinte texto para o tornar mais conciso e formal, adequado "
        "para atas oficiais.\nMantém o mesmo idioma (Português de Portugal), preserva a informação "
        "essencial e devolve apenas HTML válido,\nusando as mesmas tags do input "
        "(p, strong, em, ul, ol, li, h1, h2, h3, blockquote).\nNão incluas explicações, markdown "
        "ou blocos de código — devolve apenas o HTML."
    ),
}


@router.post("/rewrite", response_class=PlainTextResponse)
async def rewrite(user: CurrentUser, body: Annotated[dict[str, Any], Body()]) -> str:
    content = body.get("content")
    mode = body.get("mode")
    if not content or not isinstance(content, str):
        raise HTTPException(status_code=400, detail="Missing content")
    if mode not in ("polish", "formal"):
        raise HTTPException(status_code=400, detail="Invalid mode")

    settings = get_settings()
    if not settings.openrouter_api_key:
        raise HTTPException(status_code=503, detail="IA indisponível neste ambiente")

    try:
        async with httpx.AsyncClient(timeout=100.0) as client:
            resp = await client.post(
                _URL,
                headers={"Authorization": f"Bearer {settings.openrouter_api_key}"},
                json={
                    "model": settings.openrouter_model or _DEFAULT_MODEL,
                    "messages": [
                        {"role": "user", "content": f"{PROMPTS[mode]}\n\nTexto:\n{content}"}
                    ],
                    "max_tokens": _MAX_TOKENS,
                    # Minutes name people: only providers that don't keep the text.
                    "provider": {"data_collection": "deny"},
                },
            )
        resp.raise_for_status()
        choice = resp.json()["choices"][0]
        text = choice["message"]["content"]
    except (httpx.HTTPError, ValueError, KeyError, IndexError, TypeError) as err:
        logger.warning("AI rewrite failed: %r", err)
        raise HTTPException(status_code=502, detail="O serviço de IA não respondeu") from err
    if not isinstance(text, str) or not text.strip():
        raise HTTPException(status_code=502, detail="Resposta inválida do modelo")
    if choice.get("finish_reason") == "length":
        # Half a text would replace the whole of it in the editor.
        raise HTTPException(status_code=502, detail="Texto demasiado longo para a IA")
    return text
