import os
import math
import logging
from django.conf import settings
from google import genai
from google.genai import types

logger = logging.getLogger(__name__)

# Primary and fallback model configurations
PREFERRED_GEN_MODELS = [
    'gemini-2.5-flash',
    'gemini-3.1-flash-lite-preview',
    'gemini-3.8-flash',
    'gemini-flash-lite-latest',
]

PREFERRED_EMBED_MODELS = [
    'text-embedding-004',
    'gemini-embedding-001',
    'gemini-embedding-2',
]

_active_client = None

def get_genai_client():
    """Initializes and caches the Google GenAI client."""
    global _active_client
    if _active_client is not None:
        return _active_client

    api_key = getattr(settings, 'GEMINI_API_KEY', '') or os.environ.get('GEMINI_API_KEY', '')
    if not api_key:
        # Fallback check F:\Docs\Docs\APIKEY.txt
        for candidate_path in [r"F:\Docs\Docs\APIKEY.txt", r"F:\Layer Tech Industries\.env"]:
            if os.path.exists(candidate_path):
                try:
                    with open(candidate_path, 'r', encoding='utf-8') as f:
                        content = f.read().strip()
                        if 'GEMINI_API_KEY=' in content:
                            for line in content.splitlines():
                                if line.startswith('GEMINI_API_KEY='):
                                    api_key = line.split('=', 1)[1].strip()
                        elif len(content) > 20:
                            api_key = content
                        if api_key:
                            break
                except Exception:
                    pass

    if api_key:
        try:
            _active_client = genai.Client(api_key=api_key)
            return _active_client
        except Exception as e:
            logger.error(f"Failed to create Google GenAI client: {e}")
            return None
    return None


def get_embedding(text: str) -> list[float]:
    """
    Generates a dense vector embedding using Google GenAI SDK.
    Attempts text-embedding-004 first, falling back to gemini-embedding-001.
    Falls back to a deterministic semantic bag-of-words vector if offline.
    """
    client = get_genai_client()
    if client:
        for model_name in PREFERRED_EMBED_MODELS:
            try:
                res = client.models.embed_content(
                    model=model_name,
                    contents=text,
                )
                if res and res.embeddings and len(res.embeddings) > 0:
                    values = res.embeddings[0].values
                    if values:
                        return list(values)
            except Exception as e:
                logger.warning(f"Embedding with {model_name} failed: {e}. Trying fallback...")
                continue

    # Deterministic fallback vectorizer (for offline / sandbox isolation mode)
    return _generate_local_fallback_vector(text)


def _generate_local_fallback_vector(text: str, dim: int = 256) -> list[float]:
    """
    Deterministic normalized frequency vector for offline testing or network sandbox fallback.
    """
    import hashlib
    words = text.lower().replace('\n', ' ').split()
    vec = [0.0] * dim
    for w in words:
        h = int(hashlib.md5(w.encode('utf-8')).hexdigest(), 16) % dim
        vec[h] += 1.0
    norm = math.sqrt(sum(v * v for v in vec))
    if norm > 0:
        vec = [v / norm for v in vec]
    return vec


def cosine_similarity(vec_a: list[float], vec_b: list[float]) -> float:
    """Computes cosine similarity between two vector lists."""
    if not vec_a or not vec_b:
        return 0.0
    min_len = min(len(vec_a), len(vec_b))
    dot = sum(vec_a[i] * vec_b[i] for i in range(min_len))
    norm_a = math.sqrt(sum(vec_a[i] * vec_a[i] for i in range(min_len)))
    norm_b = math.sqrt(sum(vec_b[i] * vec_b[i] for i in range(min_len)))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return dot / (norm_a * norm_b)


def generate_answer(prompt: str, system_instruction: str = None) -> str:
    """
    Generates text using Google GenAI SDK with gemini-2.5-flash / flash-lite fallback.
    """
    client = get_genai_client()
    if client:
        config_kwargs = {}
        if system_instruction:
            config_kwargs['system_instruction'] = system_instruction

        for model_name in PREFERRED_GEN_MODELS:
            try:
                config = types.GenerateContentConfig(**config_kwargs) if config_kwargs else None
                resp = client.models.generate_content(
                    model=model_name,
                    contents=prompt,
                    config=config,
                )
                if resp and resp.text:
                    return resp.text.strip()
            except Exception as e:
                logger.warning(f"Generation with {model_name} failed: {e}. Trying next model...")
                continue

    return "The available manuals do not contain enough information."
