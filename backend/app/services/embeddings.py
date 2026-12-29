"""Embeddings para búsqueda semántica.

Proveedores:
- ``local``  : vector léxico por *feature hashing* (palabras normalizadas + trigramas). No requiere red
               ni credenciales; captura coincidencia léxica, no sinónimos. Es el modo por defecto del MVP.
- ``voyage`` : Voyage AI (recomendado por Anthropic para embeddings). Requiere VOYAGE_API_KEY.
- ``openai`` : OpenAI embeddings. Requiere OPENAI_API_KEY.

Si el proveedor remoto falla, se informa el error: NO se reemplaza silenciosamente por otro proveedor,
porque mezclar espacios vectoriales invalida las comparaciones.
"""
import hashlib
import logging
import math
import re

import httpx

from app.core.config import get_settings
from app.services.taxonomy import normalize

log = logging.getLogger("embeddings")

STOPWORDS = set("""a al ante bajo cabe con contra de del desde durante e el en entre hacia hasta la las le les lo los
mediante para por segun sin so sobre tras y o u un una unos unas que se su sus es son ser como mas muy este esta
estos estas ese esa esos esas aquel cual cuales donde cuando sus nos ya no si tambien otro otra otros otras the and
of to in for""".split())

# Calibración de similitud coseno → [0,1] por proveedor (umbral bajo, umbral alto)
CALIBRATION = {"local": (0.04, 0.32), "voyage": (0.25, 0.65), "openai": (0.2, 0.6)}


class EmbeddingError(RuntimeError):
    pass


def _stem(w: str) -> str:
    for suf in ("aciones", "imientos", "amientos", "acion", "iones", "mente", "ables", "ibles", "istas", "ismo",
                "idad", "ivos", "ivas", "ador", "ores", "ar", "er", "ir", "es", "os", "as", "s"):
        if len(w) > len(suf) + 3 and w.endswith(suf):
            return w[: -len(suf)]
    return w


def _local_embed(text: str, dim: int) -> list[float]:
    vec = [0.0] * dim
    words = [_stem(w) for w in re.findall(r"[a-z0-9ñ]+", normalize(text)) if w not in STOPWORDS and len(w) > 2]
    feats: list[tuple[str, float]] = [(f"w:{w}", 1.0) for w in words]
    feats += [(f"b:{a}_{b}", 0.7) for a, b in zip(words, words[1:])]
    for w in words:
        padded = f"#{w}#"
        feats += [(f"c:{padded[i:i + 4]}", 0.25) for i in range(len(padded) - 3)]
    for f, weight in feats:
        h = int.from_bytes(hashlib.blake2b(f.encode(), digest_size=8).digest(), "little")
        vec[h % dim] += weight if (h >> 63) & 1 else -weight
    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [v / norm for v in vec]


def embed_texts(texts: list[str], kind: str = "document") -> list[list[float]]:
    s = get_settings()
    texts = [t if t and t.strip() else " " for t in texts]
    provider = s.embeddings_provider
    if provider == "local":
        return [_local_embed(t, s.embeddings_dim) for t in texts]
    out: list[list[float]] = []
    for i in range(0, len(texts), 64):
        batch = texts[i:i + 64]
        try:
            if provider == "voyage":
                if not s.voyage_api_key:
                    raise EmbeddingError("VOYAGE_API_KEY no configurada")
                r = httpx.post("https://api.voyageai.com/v1/embeddings", timeout=60,
                               headers={"Authorization": f"Bearer {s.voyage_api_key}"},
                               json={"input": batch, "model": s.voyage_model, "input_type": kind,
                                     "output_dimension": s.embeddings_dim})
            elif provider == "openai":
                if not s.openai_api_key:
                    raise EmbeddingError("OPENAI_API_KEY no configurada")
                r = httpx.post("https://api.openai.com/v1/embeddings", timeout=60,
                               headers={"Authorization": f"Bearer {s.openai_api_key}"},
                               json={"input": batch, "model": s.openai_embeddings_model,
                                     "dimensions": s.embeddings_dim})
            else:
                raise EmbeddingError(f"Proveedor de embeddings desconocido: {provider}")
            r.raise_for_status()
            out += [d["embedding"] for d in sorted(r.json()["data"], key=lambda d: d["index"])]
        except httpx.HTTPError as e:
            raise EmbeddingError(f"Error del proveedor de embeddings ({provider}): {e}") from e
    return out


def embed_one(text: str, kind: str = "document") -> list[float]:
    return embed_texts([text], kind)[0]


def cosine(a: list[float] | None, b: list[float] | None) -> float:
    if not a or not b:
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a)) or 1.0
    nb = math.sqrt(sum(y * y for y in b)) or 1.0
    return dot / (na * nb)


def calibrate(sim: float) -> float:
    lo, hi = CALIBRATION.get(get_settings().embeddings_provider, (0.2, 0.6))
    return max(0.0, min(1.0, (sim - lo) / (hi - lo)))


def provider_status() -> dict:
    s = get_settings()
    configured = {"local": True, "voyage": bool(s.voyage_api_key), "openai": bool(s.openai_api_key)}
    return {"provider": s.embeddings_provider, "dim": s.embeddings_dim,
            "configured": configured.get(s.embeddings_provider, False),
            "note": "Modo léxico local: coincidencia de términos, sin comprensión de sinónimos."
            if s.embeddings_provider == "local" else "Embeddings semánticos remotos."}
