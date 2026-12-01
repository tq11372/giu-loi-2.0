import ssl
from unittest.mock import MagicMock, patch

import httpx
import pytest
from pydantic import BaseModel

from app.db.models import database_engine
from app.llm import providers


def test_pg8000_uses_verified_tls_and_checks_requested_channel_binding() -> None:
    # Dialect and pool exercise the deployment URL without reaching a remote host.
    with patch("pg8000.connect") as connect:
        connection = MagicMock()
        connect.return_value = connection
        connection.auth.mechanism_name = "SCRAM-SHA-256"
        engine = database_engine(
            "postgresql://tester:password@example.invalid/test?sslmode=require&channel_binding=require"
        )
        # Skip dialect handshake on the fake connection. Capture the actual parameters.
        with patch.object(engine.dialect, "initialize"):
            with pytest.raises(ConnectionError, match="channel binding"):
                engine.raw_connection()
            connection.auth.mechanism_name = "SCRAM-SHA-256-PLUS"
            raw = engine.raw_connection()
            raw.close()
        kwargs = connect.call_args.kwargs
        assert "sslmode" not in kwargs and "channel_binding" not in kwargs
        tls = kwargs["ssl_context"]
        assert tls.check_hostname and tls.verify_mode == ssl.CERT_REQUIRED
        engine.dispose()


def test_gemini_flash_lite_and_groq_failover(monkeypatch: pytest.MonkeyPatch) -> None:
    class Answer(BaseModel):
        ok: bool

    monkeypatch.setattr(providers, "load_dotenv_if_present", lambda: None)
    for name in (
        "GEMINI_MODELS",
        "GEMINI_MODEL",
        "GEMINI_API_KEYS",
        "OPENAI_MODELS",
        "OPENAI_MODEL",
        "OPENAI_API_KEYS",
    ):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("GEMINI_API_KEY", "test-gemini-token")
    monkeypatch.setenv("OPENAI_API_KEY", "test-groq-token")
    monkeypatch.setenv("OPENAI_BASE_URL", "https://api.groq.com/openai/v1")
    client = providers.FailoverStructuredLLMClient()
    requests: list[httpx.Request] = []

    def respond(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        if request.url.host == "api.groq.com":
            return httpx.Response(200, json={"choices": [{"message": {"content": '{"ok":true}'}}]})
        return httpx.Response(429, json={})

    real_client = httpx.Client
    monkeypatch.setattr(
        httpx,
        "Client",
        lambda **kwargs: real_client(transport=httpx.MockTransport(respond), **kwargs),
    )
    answer, name = client.generate_structured(Answer, "system", "test")
    assert answer.ok and name == "groq:openai/gpt-oss-120b"
    assert [r.url.path for r in requests] == [
        "/v1beta/models/gemini-3.5-flash-lite:generateContent",
        "/v1beta/models/gemini-3.1-flash-lite:generateContent",
        "/openai/v1/chat/completions",
    ]
    assert "authorization" not in requests[0].headers
    assert "x-goog-api-key" not in requests[-1].headers


def test_provider_reports_model_version_from_gemini_response(monkeypatch: pytest.MonkeyPatch) -> None:
    class Answer(BaseModel):
        ok: bool

    transport = httpx.MockTransport(lambda _: httpx.Response(200, json={
        "modelVersion": "gemini-3.5-flash-lite",
        "candidates": [{"content": {"parts": [{"text": '{"ok":true}'}]}}],
    }))
    real_client = httpx.Client
    monkeypatch.setattr(httpx, "Client", lambda **kwargs: real_client(transport=transport, **kwargs))
    provider = providers.GeminiStructuredProvider(
        api_key="test-key", model="gemini-2.5-flash", key_slot_label="k1",
    )
    client = providers.FailoverStructuredLLMClient([provider])
    assert client.generate_structured(Answer, "system", "test")[1] == "gemini:gemini-3.5-flash-lite#k1"
    assert client.generate_structured(Answer, "system", "test")[1] == "cache:gemini:gemini-3.5-flash-lite#k1"
