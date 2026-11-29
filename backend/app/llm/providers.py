"""Multi-Provider Structured LLM Client with Failover, SHA-256 Cache & 2-Turn Self-Repair.

Supports:
1. Google Gemini REST API (`GEMINI_API_KEY`, default model `gemini-2.5-flash`).
2. OpenAI Chat Completions REST API (`OPENAI_API_KEY`, default model `gpt-4.1-mini`).
3. Pluggable `StructuredLLMProvider` interface for deterministic offline/CI testing.

Security & Reliability Invariants (Radar #4 & #7):
- Zero hardcoded secrets; API keys read strictly from environment variables at runtime.
- Content-addressed in-memory LRU/dict cache keyed by SHA-256 of `(schema_name, system, user)`
  so repeated preset inspections resolve in <2ms without burning API quota.
- Up to 2 automatic Self-Repair turns feeding exact Pydantic `ValidationError` messages back
  into the LLM before failing over to the secondary provider.
"""

from __future__ import annotations

import hashlib
import json
import os
from collections import OrderedDict
from pathlib import Path
from typing import Protocol, TypeVar

import httpx
from pydantic import BaseModel, ValidationError

TModel = TypeVar("TModel", bound=BaseModel)


def load_dotenv_if_present() -> None:
    """Auto-load root `.env` into `os.environ` without overriding existing env vars."""
    candidates = [
        Path(__file__).resolve().parents[3] / ".env",
        Path.cwd() / ".env",
        Path.cwd().parent / ".env",
    ]
    for env_path in candidates:
        if env_path.is_file():
            for raw_line in env_path.read_text(encoding="utf-8").splitlines():
                line = raw_line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, _, val = line.partition("=")
                k = key.strip()
                v = val.strip().strip('"').strip("'")
                if k and k not in os.environ:
                    os.environ[k] = v
            break


load_dotenv_if_present()


class LLMProviderError(RuntimeError):
    """Raised when an LLM provider fails network, quota, or structured-schema validation."""


class StructuredLLMProvider(Protocol):
    """Protocol for any provider returning raw JSON text for a target schema."""

    @property
    def provider_name(self) -> str: ...

    def generate_json(
        self,
        system_prompt: str,
        user_prompt: str,
        json_schema: dict[str, object],
        timeout_seconds: float = 15.0,
    ) -> str: ...


def _extract_json_object(raw_text: str) -> str:
    """Strip optional markdown code fences if a model wraps JSON in ```json ... ```."""
    cleaned = raw_text.strip()
    if cleaned.startswith("```"):
        lines = cleaned.splitlines()
        if len(lines) >= 2:
            body_lines = lines[1:-1] if lines[-1].strip().startswith("```") else lines[1:]
            cleaned = "\n".join(body_lines).strip()
    return cleaned


class GeminiStructuredProvider:
    """Official Google Gemini REST API provider (`v1beta/models/...:generateContent`)."""

    def __init__(
        self,
        api_key: str,
        model: str = "gemini-2.5-flash",
        base_url: str = "https://generativelanguage.googleapis.com/v1beta",
    ) -> None:
        self._api_key = api_key
        self._model = model
        self._base_url = base_url.rstrip("/")

    @property
    def provider_name(self) -> str:
        return f"gemini:{self._model}"

    def generate_json(
        self,
        system_prompt: str,
        user_prompt: str,
        json_schema: dict[str, object],
        timeout_seconds: float = 15.0,
    ) -> str:
        schema_hint = json.dumps(json_schema, ensure_ascii=False)
        full_system = (
            f"{system_prompt}\n\n"
            "CRITICAL: Return ONLY a valid JSON object conforming strictly to this JSON Schema "
            f"(no markdown, no extra keys):\n{schema_hint}"
        )
        url = f"{self._base_url}/models/{self._model}:generateContent"
        payload: dict[str, object] = {
            "systemInstruction": {"parts": [{"text": full_system}]},
            "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
            "generationConfig": {
                "temperature": 0.0,
                "responseMimeType": "application/json",
            },
        }
        try:
            with httpx.Client(timeout=timeout_seconds) as client:
                resp = client.post(
                    url,
                    headers={"x-goog-api-key": self._api_key, "Content-Type": "application/json"},
                    json=payload,
                )
        except httpx.HTTPError as exc:
            raise LLMProviderError(f"Gemini HTTP transport error: {exc}") from exc

        if resp.status_code != 200:
            raise LLMProviderError(
                f"Gemini API returned status {resp.status_code}: {resp.text[:300]}"
            )

        data = resp.json()
        try:
            text: str = data["candidates"][0]["content"]["parts"][0]["text"]
        except (KeyError, IndexError, TypeError) as exc:
            raise LLMProviderError(f"Unexpected Gemini response structure: {data}") from exc
        return _extract_json_object(text)

    def generate_vision_json(
        self,
        system_prompt: str,
        user_prompt: str,
        image_base64: str,
        mime_type: str,
        json_schema: dict[str, object],
        timeout_seconds: float = 25.0,
    ) -> str:
        """Call Gemini Multimodal Vision (`inlineData` + `application/json`) for Banner OCR."""
        schema_hint = json.dumps(json_schema, ensure_ascii=False)
        full_system = (
            f"{system_prompt}\n\n"
            "CRITICAL: Return ONLY a valid JSON object conforming strictly to this JSON Schema "
            f"(no markdown, no extra keys):\n{schema_hint}"
        )
        url = f"{self._base_url}/models/{self._model}:generateContent"
        payload: dict[str, object] = {
            "systemInstruction": {"parts": [{"text": full_system}]},
            "contents": [
                {
                    "role": "user",
                    "parts": [
                        {"inlineData": {"mimeType": mime_type, "data": image_base64}},
                        {"text": user_prompt},
                    ],
                }
            ],
            "generationConfig": {
                "temperature": 0.0,
                "responseMimeType": "application/json",
            },
        }
        try:
            with httpx.Client(timeout=timeout_seconds) as client:
                resp = client.post(
                    url,
                    headers={"x-goog-api-key": self._api_key, "Content-Type": "application/json"},
                    json=payload,
                )
        except httpx.HTTPError as exc:
            raise LLMProviderError(f"Gemini Vision HTTP transport error: {exc}") from exc

        if resp.status_code != 200:
            raise LLMProviderError(
                f"Gemini Vision API returned status {resp.status_code}: {resp.text[:300]}"
            )

        data = resp.json()
        try:
            v_text: str = data["candidates"][0]["content"]["parts"][0]["text"]
        except (KeyError, IndexError, TypeError) as exc:
            raise LLMProviderError(f"Unexpected Gemini Vision response: {data}") from exc
        return _extract_json_object(v_text)


class OpenAIStructuredProvider:
    """Official OpenAI Chat Completions REST API provider (`/v1/chat/completions`)."""

    def __init__(
        self,
        api_key: str,
        model: str = "gpt-4.1-mini",
        base_url: str = "https://api.openai.com/v1",
    ) -> None:
        self._api_key = api_key
        self._model = model
        self._base_url = base_url.rstrip("/")

    @property
    def provider_name(self) -> str:
        return f"openai:{self._model}"

    def generate_json(
        self,
        system_prompt: str,
        user_prompt: str,
        json_schema: dict[str, object],
        timeout_seconds: float = 15.0,
    ) -> str:
        schema_hint = json.dumps(json_schema, ensure_ascii=False)
        full_system = (
            f"{system_prompt}\n\n"
            "CRITICAL: Respond ONLY with a valid JSON object matching this exact JSON Schema:\n"
            f"{schema_hint}"
        )
        url = f"{self._base_url}/chat/completions"
        payload: dict[str, object] = {
            "model": self._model,
            "temperature": 0.0,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": full_system},
                {"role": "user", "content": user_prompt},
            ],
        }
        try:
            with httpx.Client(timeout=timeout_seconds) as client:
                resp = client.post(
                    url,
                    headers={
                        "Authorization": f"Bearer {self._api_key}",
                        "Content-Type": "application/json",
                    },
                    json=payload,
                )
        except httpx.HTTPError as exc:
            raise LLMProviderError(f"OpenAI HTTP transport error: {exc}") from exc

        if resp.status_code != 200:
            raise LLMProviderError(
                f"OpenAI API returned status {resp.status_code}: {resp.text[:300]}"
            )

        data = resp.json()
        try:
            text: str = data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise LLMProviderError(f"Unexpected OpenAI response structure: {data}") from exc
        return _extract_json_object(text)


class FailoverStructuredLLMClient:
    """Orchestrates SHA-256 caching, 2-turn Pydantic Self-Repair, and Provider Failover."""

    def __init__(
        self,
        providers: list[StructuredLLMProvider] | None = None,
        max_self_repair_turns: int = 2,
        cache_capacity: int = 512,
    ) -> None:
        if providers is not None:
            self.providers = list(providers)
        else:
            self.providers = self._discover_env_providers()
        self.max_self_repair_turns = max_self_repair_turns
        self._cache_capacity = cache_capacity
        self._cache: OrderedDict[str, str] = OrderedDict()

    @staticmethod
    def _discover_env_providers() -> list[StructuredLLMProvider]:
        load_dotenv_if_present()
        discovered: list[StructuredLLMProvider] = []
        gemini_key = os.environ.get("GEMINI_API_KEY", "").strip()
        openai_key = os.environ.get("OPENAI_API_KEY", "").strip()
        gemini_model = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash").strip()
        openai_model = os.environ.get("OPENAI_MODEL", "gpt-4.1-mini").strip()

        if gemini_key:
            discovered.append(GeminiStructuredProvider(api_key=gemini_key, model=gemini_model))
        if openai_key:
            discovered.append(OpenAIStructuredProvider(api_key=openai_key, model=openai_model))
        return discovered

    @property
    def has_live_provider(self) -> bool:
        return len(self.providers) > 0

    def generate_structured(
        self,
        response_model: type[TModel],
        system_prompt: str,
        user_prompt: str,
        timeout_seconds: float = 15.0,
    ) -> tuple[TModel, str]:
        """Generate and strictly validate `response_model`, returning `(instance, provider_name)`."""
        if not self.providers:
            raise LLMProviderError("No live StructuredLLMProvider configured.")

        schema = response_model.model_json_schema()
        cache_key = hashlib.sha256(
            json.dumps(
                {
                    "model": response_model.__name__,
                    "sys": system_prompt,
                    "usr": user_prompt,
                },
                ensure_ascii=False,
                sort_keys=True,
            ).encode("utf-8")
        ).hexdigest()

        cached_json = self._cache.get(cache_key)
        if cached_json is not None:
            self._cache.move_to_end(cache_key)
            return response_model.model_validate_json(cached_json), "cache"

        errors_log: list[str] = []

        for provider in self.providers:
            active_prompt = user_prompt
            for attempt in range(self.max_self_repair_turns + 1):
                try:
                    raw_json = provider.generate_json(
                        system_prompt=system_prompt,
                        user_prompt=active_prompt,
                        json_schema=schema,
                        timeout_seconds=timeout_seconds,
                    )
                    validated = response_model.model_validate_json(raw_json)
                    # Store normalized validated JSON in bounded LRU cache
                    canonical_json = validated.model_dump_json()
                    self._cache[cache_key] = canonical_json
                    if len(self._cache) > self._cache_capacity:
                        self._cache.popitem(last=False)
                    return validated, provider.provider_name
                except ValidationError as val_exc:
                    err_msg = str(val_exc)
                    errors_log.append(
                        f"[{provider.provider_name} attempt {attempt + 1} ValidationError]: {err_msg}"
                    )
                    if attempt < self.max_self_repair_turns:
                        active_prompt = (
                            f"{user_prompt}\n\n"
                            "--- SELF-REPAIR FEEDBACK ---\n"
                            f"Your previous JSON failed strict Pydantic validation:\n{err_msg}\n"
                            "Fix ONLY the invalid fields/invariants and return corrected JSON."
                        )
                    else:
                        break
                except Exception as prov_exc:
                    errors_log.append(f"[{provider.provider_name} transport/API error]: {prov_exc}")
                    break

        raise LLMProviderError(
            "All configured LLM providers failed after self-repair & failover: "
            + " | ".join(errors_log)
        )
