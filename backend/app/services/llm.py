"""Provider-agnostic LLM access. Switch providers with LLM_PROVIDER in .env (gemini | claude | groq)."""
import json
import re
import time

import anthropic
import httpx

from app.core.config import settings


class LLMError(Exception):
    pass


# Models that accept output_config.effort and the server-side refusal fallback.
_CLAUDE_EFFORT_MODELS = {"claude-opus-5-5", "claude-opus-5", "claude-fable-5-1", "claude-sonnet-5-5"}


def provider() -> str:
    return settings.LLM_PROVIDER.strip().lower()


def model_name() -> str:
    return {
        "gemini": settings.GEMINI_MODEL,
        "claude": settings.ANTHROPIC_MODEL,
        "groq": settings.GROQ_MODEL,
    }.get(provider(), "")


def is_configured() -> bool:
    return bool(
        {
            "gemini": settings.GEMINI_API_KEY,
            "claude": settings.ANTHROPIC_API_KEY,
            "groq": settings.GROQ_API_KEY,
        }.get(provider())
    )


def complete(system: str, prompt: str, json_mode: bool = False, effort: str = "medium") -> str:
    """Single-turn completion. `effort` is honoured by Claude; others ignore it."""
    if not is_configured():
        raise LLMError(f"No API key configured for LLM_PROVIDER={provider()!r}.")
    p = provider()
    if p == "gemini":
        return _gemini(system, prompt, json_mode, effort)
    if p == "claude":
        return _claude(system, prompt, effort)
    if p == "groq":
        return _groq(system, prompt, json_mode)
    raise LLMError(f"Unknown LLM_PROVIDER: {p}")


def complete_json(system: str, prompt: str, effort: str = "medium") -> dict:
    return parse_json(complete(system, prompt, json_mode=True, effort=effort))


def parse_json(text: str) -> dict:
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip())
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end == -1:
        raise LLMError("Model did not return JSON.")
    try:
        return json.loads(text[start : end + 1])
    except json.JSONDecodeError as e:
        raise LLMError(f"Model returned invalid JSON: {e}") from e


# ---------------------------------------------------------------- providers

_RETRYABLE = {429, 500, 502, 503, 504}


def _post(name: str, url: str, body: dict, headers: dict, attempts: int = 3) -> httpx.Response:
    """POST with exponential backoff on rate limits / temporary overload."""
    for i in range(attempts):
        try:
            r = httpx.post(url, json=body, headers=headers, timeout=90)
        except httpx.HTTPError as e:
            if i == attempts - 1:
                raise LLMError(f"Could not reach {name}: {e}") from e
        else:
            if r.status_code == 200:
                return r
            daily_quota = r.status_code == 429 and "PerDay" in r.text  # retrying can't help
            if r.status_code not in _RETRYABLE or daily_quota or i == attempts - 1:
                raise _http_error(name, r)
        time.sleep(2 * 2**i)
    raise LLMError(f"{name} request failed.")


def _http_error(name: str, r: httpx.Response) -> LLMError:
    if r.status_code == 429:
        if "PerDay" in r.text:
            return LLMError(f"{name} daily free quota for this model is used up. Switch model/provider in backend/.env or try tomorrow.")
        return LLMError(f"{name} rate limit reached. Wait a minute and try again.")
    if r.status_code == 503:
        return LLMError(f"{name} is overloaded right now. Please try again in a moment.")
    if r.status_code in (401, 403):
        return LLMError(f"{name} rejected the API key.")
    try:
        detail = r.json()["error"]["message"]
    except (ValueError, KeyError, TypeError):
        detail = r.text[:300]
    return LLMError(f"{name} error {r.status_code}: {detail}")


# Gemini 3.x thinking levels. Deep thinking roughly 5-10x the latency of a SQL answer for little gain.
_GEMINI_THINKING = {"low": "minimal", "medium": "low", "high": "high"}


def _gemini(system: str, prompt: str, json_mode: bool, effort: str) -> str:
    body = {
        "systemInstruction": {"parts": [{"text": system}]},
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.1},
    }
    if json_mode:
        body["generationConfig"]["responseMimeType"] = "application/json"
    if settings.GEMINI_MODEL.startswith("gemini-3"):
        body["generationConfig"]["thinkingConfig"] = {"thinkingLevel": _GEMINI_THINKING.get(effort, "low")}
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{settings.GEMINI_MODEL}:generateContent"
    data = _post("Gemini", url, body, {"x-goog-api-key": settings.GEMINI_API_KEY}).json()
    try:
        parts = data["candidates"][0]["content"]["parts"]
    except (KeyError, IndexError) as e:
        reason = data.get("promptFeedback", {}).get("blockReason") or "empty response"
        raise LLMError(f"Gemini returned no answer ({reason}).") from e
    return "".join(p.get("text", "") for p in parts if not p.get("thought"))


def _groq(system: str, prompt: str, json_mode: bool) -> str:
    body = {
        "model": settings.GROQ_MODEL,
        "temperature": 0.1,
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}],
    }
    if json_mode:
        body["response_format"] = {"type": "json_object"}
    r = _post(
        "Groq",
        "https://api.groq.com/openai/v1/chat/completions",
        body,
        {"Authorization": f"Bearer {settings.GROQ_API_KEY}"},
    )
    return r.json()["choices"][0]["message"]["content"] or ""


_claude_client: anthropic.Anthropic | None = None


def _claude(system: str, prompt: str, effort: str) -> str:
    global _claude_client
    if _claude_client is None:
        _claude_client = anthropic.Anthropic(api_key=settings.ANTHROPIC_API_KEY)
    model = settings.ANTHROPIC_MODEL
    kwargs = {
        "model": model,
        "max_tokens": 16000,
        "system": system,
        "messages": [{"role": "user", "content": prompt}],
    }
    try:
        if model in _CLAUDE_EFFORT_MODELS:
            # Effort controls thinking depth/cost; fallbacks="default" retries a refused request on a fallback model.
            response = _claude_client.beta.messages.create(
                **kwargs,
                output_config={"effort": effort},
                betas=["server-side-fallback-2026-07-01"],
                fallbacks="default",
            )
        else:
            response = _claude_client.messages.create(**kwargs)
    except anthropic.AuthenticationError as e:
        raise LLMError("Anthropic rejected the API key.") from e
    except anthropic.RateLimitError as e:
        raise LLMError("Anthropic rate limit reached. Wait a moment and try again.") from e
    except anthropic.APIStatusError as e:
        raise LLMError(f"Anthropic error {e.status_code}: {e.message}") from e
    except anthropic.APIConnectionError as e:
        raise LLMError("Could not reach the Anthropic API.") from e

    if response.stop_reason == "refusal":
        raise LLMError("The model declined this request.")
    return "".join(b.text for b in response.content if b.type == "text")
