"""Provedores do Model Gateway (MOCK determinístico e GEMINI_FREE fail-closed)."""

import json
import os
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any, Protocol
from urllib import error as urllib_error
from urllib import request as urllib_request

from ai_core.contracts import (
    ExecutionContext,
    GovernanceErrorCode,
    ModelGatewayError,
    ModelInferenceRequest,
)


@dataclass(frozen=True, slots=True)
class RawModelResponse:
    """Resposta bruta retornada por um provedor antes da validação Pydantic v2."""

    raw_text: str
    provider: str
    model_name: str
    tokens_in: int
    tokens_out: int
    latency_ms: float
    confidence: float | None = None


class ModelProvider(Protocol):
    """Interface de provedor LLM encapsulada exclusivamente dentro do ai_engine."""

    def generate_structured(
        self,
        request: ModelInferenceRequest,
        context: ExecutionContext,
    ) -> RawModelResponse:
        """Executa a chamada ao modelo e retorna resposta bruta JSON."""


MockHandler = Callable[[ModelInferenceRequest, ExecutionContext], RawModelResponse]
GeminiTransport = Callable[[str, dict[str, str], dict[str, Any], float], dict[str, Any]]


def _default_mock_handler(
    request: ModelInferenceRequest,
    context: ExecutionContext,
) -> RawModelResponse:
    payload_data = {
        "category": "standard",
        "summary": (
            f"mock:{request.prompt.prompt_id}:"
            f"{request.sanitized_payload.source_type.value}:"
            f"{len(request.sanitized_payload.normalized_records)}"
        ),
        "confidence": 0.95,
        "trace_id": context.trace_id,
    }
    return RawModelResponse(
        raw_text=json.dumps(payload_data, ensure_ascii=False),
        provider="mock",
        model_name="mock-deterministic-v1",
        tokens_in=max(1, min(request.estimated_tokens, 64)),
        tokens_out=32,
        latency_ms=1.0,
        confidence=0.95,
    )


class MockModelProvider:
    """Provedor determinístico 100% offline para desenvolvimento local, testes e CI."""

    def __init__(
        self,
        *,
        handlers: Mapping[str, MockHandler] | None = None,
        default_handler: MockHandler | None = None,
    ) -> None:
        self._handlers: dict[str, MockHandler] = dict(handlers) if handlers else {}
        self._default_handler: MockHandler = (
            default_handler if default_handler is not None else _default_mock_handler
        )

    def generate_structured(
        self,
        request: ModelInferenceRequest,
        context: ExecutionContext,
    ) -> RawModelResponse:
        handler = self._handlers.get(request.prompt.prompt_id, self._default_handler)
        return handler(request, context)


def _urllib_gemini_transport(
    url: str,
    headers: dict[str, str],
    body: dict[str, Any],
    timeout_seconds: float,
) -> dict[str, Any]:
    encoded = json.dumps(body).encode("utf-8")
    req = urllib_request.Request(url, data=encoded, headers=headers, method="POST")
    try:
        with urllib_request.urlopen(req, timeout=timeout_seconds) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib_error.HTTPError as exc:
        transient = exc.code in {429, 500, 502, 503, 504}
        raise ModelGatewayError(
            f"Erro HTTP {exc.code} no provedor GEMINI_FREE.",
            transient=transient,
            details={"http_status": exc.code},
        ) from exc
    except (urllib_error.URLError, TimeoutError) as exc:
        raise ModelGatewayError(
            f"Falha de rede/timeout no provedor GEMINI_FREE: {exc}",
            transient=True,
        ) from exc
    except json.JSONDecodeError as exc:
        raise ModelGatewayError(
            "Resposta HTTP do provedor GEMINI_FREE não é JSON válido.",
            transient=False,
        ) from exc


class GeminiFreeModelProvider:
    """Provedor Google AI Studio Free Tier com comportamento estritamente fail-closed."""

    _BASE_URL = "https://generativelanguage.googleapis.com/v1beta/models"

    def __init__(
        self,
        *,
        api_key: str | None = None,
        model_name: str = "gemini-2.0-flash",
        timeout_seconds: float = 15.0,
        transport: GeminiTransport | None = None,
    ) -> None:
        self._api_key = api_key
        self._model_name = model_name
        self._timeout_seconds = timeout_seconds
        self._transport: GeminiTransport = (
            transport if transport is not None else _urllib_gemini_transport
        )

    def generate_structured(
        self,
        request: ModelInferenceRequest,
        context: ExecutionContext,
    ) -> RawModelResponse:
        resolved_key = (
            self._api_key if self._api_key is not None else os.environ.get("GOOGLE_API_KEY", "")
        ).strip()
        if not resolved_key:
            raise ModelGatewayError(
                "Provedor GEMINI_FREE indisponível: GOOGLE_API_KEY não configurada (fail-closed).",
                code=GovernanceErrorCode.MODEL_PROVIDER_UNAVAILABLE,
                transient=False,
                details={"trace_id": context.trace_id, "model": self._model_name},
            )

        url = f"{self._BASE_URL}/{self._model_name}:generateContent"
        headers = {
            "Content-Type": "application/json",
            "x-goog-api-key": resolved_key,
        }
        prompt_payload = {
            "system_instruction": {"parts": [{"text": request.prompt.system_instruction}]},
            "contents": [
                {
                    "role": "user",
                    "parts": [
                        {
                            "text": (
                                f"{request.prompt.user_template}\n\n"
                                f"PAYLOAD_JSON:\n"
                                f"{json.dumps(request.sanitized_payload.normalized_records)}"
                            )
                        }
                    ],
                }
            ],
            "generationConfig": {
                "temperature": request.temperature,
                "maxOutputTokens": request.max_output_tokens,
                "responseMimeType": "application/json",
            },
        }

        started = time.perf_counter()
        raw_envelope = self._transport(url, headers, prompt_payload, self._timeout_seconds)
        latency_ms = round((time.perf_counter() - started) * 1000.0, 3)

        try:
            candidates = raw_envelope["candidates"]
            parts = candidates[0]["content"]["parts"]
            raw_text = str(parts[0]["text"])
        except (KeyError, IndexError, TypeError) as exc:
            raise ModelGatewayError(
                "Envelope inesperado retornado pelo provedor GEMINI_FREE.",
                transient=False,
                details={"trace_id": context.trace_id},
            ) from exc

        usage_meta = raw_envelope.get("usageMetadata", {})
        tokens_in = int(usage_meta.get("promptTokenCount", request.estimated_tokens))
        tokens_out = int(usage_meta.get("candidatesTokenCount", 0))
        return RawModelResponse(
            raw_text=raw_text,
            provider="gemini_free",
            model_name=self._model_name,
            tokens_in=max(0, tokens_in),
            tokens_out=max(0, tokens_out),
            latency_ms=latency_ms,
        )


__all__ = [
    "GeminiFreeModelProvider",
    "GeminiTransport",
    "MockHandler",
    "MockModelProvider",
    "ModelProvider",
    "RawModelResponse",
]
