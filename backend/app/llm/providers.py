"""Multi-Provider, Multi-Model & Multi-Key Structured LLM Client with 429 Cooldown Failover.

Supports:
1. Google Gemini REST API (`GEMINI_API_KEYS` comma-separated or `GEMINI_API_KEY`) across an
   ordered Gemini Flash and Flash Lite cascade.
2. OpenAI Chat Completions REST API (`OPENAI_API_KEYS` / `OPENAI_API_KEY`, `OPENAI_MODELS`).
3. Per-(model, key) cooldown circuit breaker (`HTTP 429` -> 5m cooldown, `HTTP 503` -> 45s,
   `HTTP 404` -> 1h) synchronized via Redis when `REDIS_URL` is configured.
4. Safe extraction of JSON output from Gemini 3.x thinking responses (skips `thought: true`
   parts automatically), SHA-256 content-addressed caching, and 2-turn Pydantic Self-Repair.
"""

from __future__ import annotations

import hashlib
import json
import os
import threading
import time
from collections import OrderedDict
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol, Self, TypeVar
from urllib.parse import urlsplit

import httpx
from pydantic import BaseModel, ValidationError

from app.api.state_store import SharedKeyValueStore
from app.schema.promo_ir import CompilationDegradedReason

TModel = TypeVar("TModel", bound=BaseModel)

DEFAULT_GEMINI_MODELS = ("gemini-3.5-flash-lite", "gemini-3.1-flash-lite")


class _StructuredResponse(str):
    """JSON text with the upstream model identifier and optional token telemetry."""

    model: str
    prompt_tokens: int | None
    completion_tokens: int | None
    total_tokens: int | None

    def __new__(
        cls,
        value: str,
        model: object,
        *,
        prompt_tokens: int | None = None,
        completion_tokens: int | None = None,
        total_tokens: int | None = None,
    ) -> Self:
        response = super().__new__(cls, value)
        response.model = model.strip().removeprefix("models/") if isinstance(model, str) else ""
        response.prompt_tokens = prompt_tokens
        response.completion_tokens = completion_tokens
        response.total_tokens = total_tokens
        return response


def _int_or_none(val: object) -> int | None:
    return val if isinstance(val, int) and not isinstance(val, bool) and val >= 0 else None


def resolved_provider_name(configured_name: str, response: str) -> str:
    if not isinstance(response, _StructuredResponse) or not response.model:
        return configured_name
    vendor, _, configured_model = configured_name.partition(":")
    _, separator, key_slot = configured_model.partition("#")
    return f"{vendor}:{response.model}{separator}{key_slot}"


@dataclass
class ProviderRequest:
    tenant_id: str
    allow_call: Callable[[], bool]
    provider_latency_ms: float | None = None
    live_calls_made: int = 0
    repair_retries: int = 0
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    total_tokens: int | None = None
    last_error_kind: CompilationDegradedReason | None = None


DEFAULT_OPENAI_MODELS: tuple[str, ...] = (
    "gpt-4.1-mini",
    "gpt-4o-mini",
    "gpt-4.1",
)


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

    def __init__(
        self,
        message: str,
        *,
        status_code: int | None = None,
        error_kind: CompilationDegradedReason | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        if error_kind is not None:
            self.error_kind: CompilationDegradedReason = error_kind
        elif status_code == 429:
            self.error_kind = "QUOTA_EXHAUSTED"
        else:
            self.error_kind = "PROVIDER_UNAVAILABLE"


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


def _extract_gemini_parts_text(data: dict[str, object]) -> str:
    """Extract non-thought text from Gemini response (compatible with Gemini 3.x thinking parts)."""
    candidates = data.get("candidates")
    if not isinstance(candidates, list) or not candidates:
        raise KeyError("missing candidates")
    first = candidates[0]
    if not isinstance(first, dict):
        raise TypeError("invalid candidate")
    content = first.get("content")
    if not isinstance(content, dict):
        raise KeyError("missing content")
    parts = content.get("parts")
    if not isinstance(parts, list) or not parts:
        raise KeyError("missing parts")

    answer_chunks: list[str] = []
    fallback_chunks: list[str] = []
    for part in parts:
        if not isinstance(part, dict):
            continue
        txt = part.get("text")
        if isinstance(txt, str) and txt.strip():
            fallback_chunks.append(txt)
            if not part.get("thought"):
                answer_chunks.append(txt)

    if answer_chunks:
        return "\n".join(answer_chunks)
    if fallback_chunks:
        return fallback_chunks[-1]
    raise KeyError("no text part found in Gemini response")


def _parse_csv_unique(raw: str | None) -> list[str]:
    if not raw:
        return []
    seen: set[str] = set()
    out: list[str] = []
    for item in raw.split(","):
        tok = item.strip()
        if tok and tok not in seen:
            seen.add(tok)
            out.append(tok)
    return out


def _cooldown_seconds_for_status(status_code: int | None) -> float:
    if status_code == 429:
        return 300.0  # Quota/rate-limit bucket exhausted -> skip for 5 minutes
    if status_code == 404:
        return 3600.0  # Model unavailable/deprecated -> skip for 1 hour
    if status_code in (500, 502, 503, 504):
        return 45.0  # Transient high demand -> skip briefly
    return 0.0


class GeminiStructuredProvider:
    """Official Google Gemini REST API provider (`v1beta/models/...:generateContent`)."""

    def __init__(
        self,
        api_key: str,
        model: str = DEFAULT_GEMINI_MODELS[0],
        base_url: str = "https://generativelanguage.googleapis.com/v1beta",
        key_slot_label: str = "",
    ) -> None:
        self._api_key = api_key
        self._model = model
        self._base_url = base_url.rstrip("/")
        self._key_slot_label = key_slot_label

    @property
    def model_name(self) -> str:
        return self._model

    @property
    def supports_vision(self) -> bool:
        """Return True for multimodal Gemini models (Gemma text-only models skip Vision)."""
        return not self._model.lower().startswith("gemma-")

    @property
    def provider_name(self) -> str:
        suffix = f"#{self._key_slot_label}" if self._key_slot_label else ""
        return f"gemini:{self._model}{suffix}"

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
        is_gemma = self._model.lower().startswith("gemma-")
        if is_gemma:
            # Gemma models do not always accept systemInstruction; inline system prompt cleanly.
            payload: dict[str, object] = {
                "contents": [
                    {"role": "user", "parts": [{"text": f"{full_system}\n\n{user_prompt}"}]}
                ],
                "generationConfig": {"temperature": 0.0},
            }
        else:
            payload = {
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
        except httpx.TimeoutException as exc:
            raise LLMProviderError(
                f"Gemini HTTP timeout error: {exc}", error_kind="PROVIDER_TIMEOUT"
            ) from exc
        except httpx.HTTPError as exc:
            raise LLMProviderError(f"Gemini HTTP transport error: {exc}") from exc

        if resp.status_code != 200:
            raise LLMProviderError(
                f"Gemini API returned status {resp.status_code}: {resp.text[:300]}",
                status_code=resp.status_code,
            )

        data = resp.json()
        try:
            text = _extract_gemini_parts_text(data)
        except (KeyError, IndexError, TypeError) as exc:
            raise LLMProviderError(
                f"Unexpected Gemini response structure: {data}", error_kind="INVALID_JSON"
            ) from exc
        usage = data.get("usageMetadata") if isinstance(data, dict) else None
        usage_d = usage if isinstance(usage, dict) else {}
        return _StructuredResponse(
            _extract_json_object(text),
            data.get("modelVersion"),
            prompt_tokens=_int_or_none(usage_d.get("promptTokenCount")),
            completion_tokens=_int_or_none(usage_d.get("candidatesTokenCount")),
            total_tokens=_int_or_none(usage_d.get("totalTokenCount")),
        )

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
                f"Gemini Vision API returned status {resp.status_code}: {resp.text[:300]}",
                status_code=resp.status_code,
            )

        data = resp.json()
        try:
            v_text = _extract_gemini_parts_text(data)
        except (KeyError, IndexError, TypeError) as exc:
            raise LLMProviderError(f"Unexpected Gemini Vision response: {data}") from exc
        return _StructuredResponse(_extract_json_object(v_text), data.get("modelVersion"))


class OpenAIStructuredProvider:
    """Official OpenAI Chat Completions REST API provider (`/v1/chat/completions`)."""

    def __init__(
        self,
        api_key: str,
        model: str = "gpt-4.1-mini",
        base_url: str = "https://api.openai.com/v1",
        key_slot_label: str = "",
    ) -> None:
        self._api_key = api_key
        self._model = model
        self._base_url = base_url.rstrip("/")
        self._key_slot_label = key_slot_label

    @property
    def provider_name(self) -> str:
        suffix = f"#{self._key_slot_label}" if self._key_slot_label else ""
        vendor = "groq" if urlsplit(self._base_url).hostname == "api.groq.com" else "openai"
        return f"{vendor}:{self._model}{suffix}"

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
        except httpx.TimeoutException as exc:
            raise LLMProviderError(
                f"OpenAI HTTP timeout error: {exc}", error_kind="PROVIDER_TIMEOUT"
            ) from exc
        except httpx.HTTPError as exc:
            raise LLMProviderError(f"OpenAI HTTP transport error: {exc}") from exc

        if resp.status_code != 200:
            raise LLMProviderError(
                f"OpenAI API returned status {resp.status_code}: {resp.text[:300]}",
                status_code=resp.status_code,
            )

        data = resp.json()
        try:
            text: str = data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise LLMProviderError(
                f"Unexpected OpenAI response structure: {data}", error_kind="INVALID_JSON"
            ) from exc
        usage = data.get("usage") if isinstance(data, dict) else None
        usage_d = usage if isinstance(usage, dict) else {}
        return _StructuredResponse(
            _extract_json_object(text),
            data.get("model"),
            prompt_tokens=_int_or_none(usage_d.get("prompt_tokens")),
            completion_tokens=_int_or_none(usage_d.get("completion_tokens")),
            total_tokens=_int_or_none(usage_d.get("total_tokens")),
        )


class FailoverStructuredLLMClient:
    """Orchestrates SHA-256 caching, 2-turn Self-Repair, Multi-Model/Key Failover & 429 Cooldown."""

    def __init__(
        self,
        providers: list[StructuredLLMProvider] | None = None,
        max_self_repair_turns: int = 2,
        cache_capacity: int = 512,
        shared_store: SharedKeyValueStore | None = None,
    ) -> None:
        if providers is not None:
            self.providers = list(providers)
        else:
            self.providers = self._discover_env_providers()
        self.max_self_repair_turns = max_self_repair_turns
        self._cache_capacity = cache_capacity
        self._shared_store = shared_store
        self._cache_lock = threading.Lock()
        self._cache: OrderedDict[str, tuple[str, str]] = OrderedDict()
        self._request: ContextVar[ProviderRequest | None] = ContextVar("provider_request", default=None)
        self._vision_cache: OrderedDict[str, str] = OrderedDict()
        self._cooldown_until: dict[str, float] = {}

    @contextmanager
    def request_scope(self, tenant_id: str, allow_call: Callable[[], bool]) -> Iterator[ProviderRequest]:
        scope = ProviderRequest(tenant_id, allow_call)
        token = self._request.set(scope)
        try:
            yield scope
        finally:
            self._request.reset(token)

    @property
    def current_request(self) -> ProviderRequest | None:
        return self._request.get()

    def reserve_live_call(self) -> None:
        scope = self.current_request
        if scope is not None and not scope.allow_call():
            scope.last_error_kind = "QUOTA_EXHAUSTED"
            raise LLMProviderError(
                "Tenant AI quota exhausted", status_code=429, error_kind="QUOTA_EXHAUSTED"
            )

    def attach_shared_store(self, store: SharedKeyValueStore) -> None:
        """Attach an optional Redis-backed `SharedKeyValueStore` for cross-worker caching & cooldown."""
        self._shared_store = store

    @staticmethod
    def _discover_env_providers() -> list[StructuredLLMProvider]:
        load_dotenv_if_present()
        discovered: list[StructuredLLMProvider] = []

        # Collect multi-key pools (GEMINI_API_KEYS + GEMINI_API_KEY) without ever logging secrets
        gemini_keys = _parse_csv_unique(os.environ.get("GEMINI_API_KEYS"))
        single_g = os.environ.get("GEMINI_API_KEY", "").strip()
        if single_g and single_g not in gemini_keys:
            gemini_keys.insert(0, single_g)

        explicit_g_models = _parse_csv_unique(os.environ.get("GEMINI_MODELS"))
        if explicit_g_models:
            gemini_models = explicit_g_models
        else:
            gemini_models = list(DEFAULT_GEMINI_MODELS)
            single_gm = os.environ.get("GEMINI_MODEL", "").strip()
            if single_gm and single_gm not in gemini_models:
                gemini_models.insert(0, single_gm)

        if gemini_keys:
            for model in gemini_models:
                for idx, key in enumerate(gemini_keys, start=1):
                    slot = f"k{idx}" if len(gemini_keys) > 1 else ""
                    discovered.append(
                        GeminiStructuredProvider(api_key=key, model=model, key_slot_label=slot)
                    )

        openai_keys = _parse_csv_unique(os.environ.get("OPENAI_API_KEYS"))
        single_o = os.environ.get("OPENAI_API_KEY", "").strip()
        if single_o and single_o not in openai_keys:
            openai_keys.insert(0, single_o)

        base_url = os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
        explicit_o_models = _parse_csv_unique(os.environ.get("OPENAI_MODELS"))
        if explicit_o_models:
            openai_models = explicit_o_models
        else:
            openai_models = (["openai/gpt-oss-120b"] if urlsplit(base_url).hostname == "api.groq.com"
                             else list(DEFAULT_OPENAI_MODELS))
            single_om = os.environ.get("OPENAI_MODEL", "").strip()
            if single_om and single_om not in openai_models:
                openai_models.insert(0, single_om)

        if openai_keys:
            for model in openai_models:
                for idx, key in enumerate(openai_keys, start=1):
                    slot = f"k{idx}" if len(openai_keys) > 1 else ""
                    discovered.append(
                        OpenAIStructuredProvider(api_key=key, model=model, base_url=base_url, key_slot_label=slot)
                    )

        return discovered

    @property
    def has_live_provider(self) -> bool:
        return len(self.providers) > 0

    def is_provider_in_cooldown(self, provider_name: str) -> bool:
        """Check whether `(model, key)` is temporarily skipped due to 429/503/404."""
        if (
            self._shared_store is not None
            and self._shared_store.is_redis
            and self._shared_store.get_str(f"giuloi:llm_cd:{provider_name}") is not None
        ):
            return True
        now = time.monotonic()
        with self._cache_lock:
            until = self._cooldown_until.get(provider_name, 0.0)
            if until > now:
                return True
            if provider_name in self._cooldown_until:
                del self._cooldown_until[provider_name]
            return False

    def mark_provider_cooldown(self, provider_name: str, status_code: int | None) -> None:
        """Put a quota-exhausted or unavailable `(model, key)` on temporary cooldown."""
        secs = _cooldown_seconds_for_status(status_code)
        if secs <= 0:
            return
        if self._shared_store is not None and self._shared_store.is_redis:
            self._shared_store.set_str(
                f"giuloi:llm_cd:{provider_name}", str(status_code), ttl_seconds=int(secs)
            )
        with self._cache_lock:
            self._cooldown_until[provider_name] = time.monotonic() + secs

    def ordered_active_providers(
        self, subset: list[StructuredLLMProvider] | None = None
    ) -> list[StructuredLLMProvider]:
        """Return providers ready to try first, placing cooled-down models at the tail only if all are cooled."""
        pool = subset if subset is not None else self.providers
        ready = [p for p in pool if not self.is_provider_in_cooldown(p.provider_name)]
        if ready:
            return ready
        # All providers are in cooldown: retry the one whose cooldown expires earliest
        with self._cache_lock:
            return sorted(
                pool, key=lambda p: self._cooldown_until.get(p.provider_name, 0.0)
            )[:2]

    def generate_structured(
        self,
        response_model: type[TModel],
        system_prompt: str,
        user_prompt: str,
        timeout_seconds: float = 15.0,
    ) -> tuple[TModel, str]:
        """Generate and strictly validate `response_model`, returning `(instance, provider_name)`."""
        if not self.providers:
            if self.current_request is not None:
                self.current_request.last_error_kind = "NO_PROVIDER"
            raise LLMProviderError(
                "No live StructuredLLMProvider configured.", error_kind="NO_PROVIDER"
            )

        schema = response_model.model_json_schema()
        cache_key = hashlib.sha256(
            json.dumps(
                {
                    "model": response_model.__name__,
                    "schema": schema,
                    "tenant": self.current_request.tenant_id if self.current_request else "default",
                    "sys": system_prompt,
                    "usr": user_prompt,
                },
                ensure_ascii=False,
                sort_keys=True,
            ).encode("utf-8")
        ).hexdigest()

        if self._shared_store is not None and self._shared_store.is_redis:
            redis_hit = self._shared_store.get_json(f"giuloi:llm-v2:{cache_key}")
            if redis_hit and isinstance(redis_hit.get("payload"), str) and isinstance(redis_hit.get("provider"), str):
                return response_model.model_validate_json(redis_hit["payload"]), f"cache:{redis_hit['provider']}"

        with self._cache_lock:
            cached_json = self._cache.get(cache_key)
            if cached_json is not None:
                self._cache.move_to_end(cache_key)
                payload, source = cached_json
                return response_model.model_validate_json(payload), f"cache:{source}"

        errors_log: list[str] = []
        observed_kinds: list[CompilationDegradedReason] = []

        for provider in self.ordered_active_providers():
            active_prompt = user_prompt
            for attempt in range(self.max_self_repair_turns + 1):
                self.reserve_live_call()
                started = time.perf_counter()
                if self.current_request is not None:
                    self.current_request.live_calls_made += 1
                    if attempt > 0:
                        self.current_request.repair_retries += 1
                try:
                    raw_json = provider.generate_json(
                        system_prompt=system_prompt,
                        user_prompt=active_prompt,
                        json_schema=schema,
                        timeout_seconds=timeout_seconds,
                    )
                    provider_ms = round((time.perf_counter() - started) * 1000, 2)
                    validated = response_model.model_validate_json(raw_json)
                    source = resolved_provider_name(provider.provider_name, raw_json)
                    if self.current_request is not None:
                        self.current_request.provider_latency_ms = provider_ms
                        if isinstance(raw_json, _StructuredResponse):
                            self.current_request.prompt_tokens = raw_json.prompt_tokens
                            self.current_request.completion_tokens = raw_json.completion_tokens
                            self.current_request.total_tokens = raw_json.total_tokens
                    canonical_json = validated.model_dump_json()
                    if self._shared_store is not None and self._shared_store.is_redis:
                        self._shared_store.set_json(
                            f"giuloi:llm-v2:{cache_key}", {"provider": source, "payload": canonical_json}, ttl_seconds=86_400
                        )
                    with self._cache_lock:
                        self._cache[cache_key] = (canonical_json, source)
                        self._cache.move_to_end(cache_key)
                        if len(self._cache) > self._cache_capacity:
                            self._cache.popitem(last=False)
                    return validated, source
                except ValidationError as val_exc:
                    err_msg = str(val_exc)
                    observed_kinds.append("INVALID_JSON")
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
                except LLMProviderError as prov_exc:
                    self.mark_provider_cooldown(provider.provider_name, prov_exc.status_code)
                    observed_kinds.append(prov_exc.error_kind)
                    errors_log.append(f"[{provider.provider_name}]: {prov_exc}")
                    break
                except Exception as prov_exc:
                    kind: CompilationDegradedReason = (
                        "PROVIDER_TIMEOUT"
                        if isinstance(prov_exc, TimeoutError)
                        else "PROVIDER_UNAVAILABLE"
                    )
                    observed_kinds.append(kind)
                    errors_log.append(f"[{provider.provider_name} transport/API error]: {prov_exc}")
                    break

        final_kind: CompilationDegradedReason = "PROVIDER_UNAVAILABLE"
        if observed_kinds:
            for preferred in (
                "INVALID_JSON",
                "QUOTA_EXHAUSTED",
                "PROVIDER_TIMEOUT",
                "PROVIDER_UNAVAILABLE",
            ):
                if preferred in observed_kinds:
                    final_kind = preferred
                    break
        if self.current_request is not None:
            self.current_request.last_error_kind = final_kind
        raise LLMProviderError(
            "All configured LLM providers failed after self-repair & multi-model failover: "
            + " | ".join(errors_log[:6]),
            status_code=429 if final_kind == "QUOTA_EXHAUSTED" else None,
            error_kind=final_kind,
        )

    def get_cached_vision_json(self, cache_key: str) -> str | None:
        """Thread-safe lookup for cached multimodal Vision JSON results (Redis + memory)."""
        if self._shared_store is not None and self._shared_store.is_redis:
            r_hit = self._shared_store.get_str(f"giuloi:vision:{cache_key}")
            if r_hit is not None:
                return r_hit
        with self._cache_lock:
            hit = self._vision_cache.get(cache_key)
            if hit is not None:
                self._vision_cache.move_to_end(cache_key)
            return hit

    def set_cached_vision_json(self, cache_key: str, raw_json: str) -> None:
        """Thread-safe bounded insert for multimodal Vision JSON results (Redis + memory)."""
        if self._shared_store is not None and self._shared_store.is_redis:
            self._shared_store.set_str(f"giuloi:vision:{cache_key}", raw_json, ttl_seconds=86_400)
        with self._cache_lock:
            self._vision_cache[cache_key] = raw_json
            self._vision_cache.move_to_end(cache_key)
            if len(self._vision_cache) > 128:
                self._vision_cache.popitem(last=False)
