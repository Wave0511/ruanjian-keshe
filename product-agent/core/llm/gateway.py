from __future__ import annotations

import os
import json
import re
import time
import uuid
from datetime import datetime, timezone
from threading import Lock
from typing import Any, TypeVar, Literal

from pydantic import BaseModel, Field


T = TypeVar("T", bound=BaseModel)


class ModelProviderConfig(BaseModel):
    provider: str = "openai"
    model: str = "gpt-4.1-mini"
    api_key: str = Field(default="", repr=False, exclude=True)
    base_url: str | None = None
    temperature: float = 0.0
    timeout_seconds: float = Field(default=45.0, gt=0, le=300)
    streaming: bool = False
    structured_method: Literal["json_schema", "function_calling", "json_mode"] = "json_schema"
    input_cost_per_million: float = 0.0
    output_cost_per_million: float = 0.0

    @classmethod
    def from_env(cls, default_model: str | None = None) -> "ModelProviderConfig":
        model = os.getenv("LLM_MODEL") or default_model or "gpt-4.1-mini"
        inferred_provider = "google" if model.lower().startswith("gemini") else "openai"
        provider = (os.getenv("LLM_PROVIDER") or inferred_provider).strip().lower()
        api_key = os.getenv("LLM_API_KEY", "")
        if not api_key:
            api_key = os.getenv("GOOGLE_API_KEY", "") if provider == "google" else os.getenv("OPENAI_API_KEY", "")
        return cls(
            provider=provider,
            model=model,
            api_key=api_key,
            base_url=os.getenv("LLM_BASE_URL") or os.getenv("OPENAI_BASE_URL") or None,
            temperature=float(os.getenv("LLM_TEMPERATURE", "0")),
            input_cost_per_million=float(os.getenv("LLM_INPUT_COST_PER_MILLION", "0")),
            output_cost_per_million=float(os.getenv("LLM_OUTPUT_COST_PER_MILLION", "0")),
        )


class ModelCallRecord(BaseModel):
    call_id: str = Field(default_factory=lambda: uuid.uuid4().hex)
    started_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    operation: str
    prompt_version: str
    provider: str
    model: str
    success: bool
    fallback_used: bool = False
    latency_ms: float = 0.0
    input_tokens: int = 0
    output_tokens: int = 0
    estimated_cost: float = 0.0
    error_type: str = ""
    error_message: str = ""
    metadata: dict[str, Any] = Field(default_factory=dict)
    response_text: str = ""
    structured_output: dict[str, Any] | None = None


class ModelGateway:
    """Provider-neutral structured-output gateway with invocation telemetry."""

    def __init__(self, config: ModelProviderConfig) -> None:
        self.config = config
        self._records: list[ModelCallRecord] = []
        self._lock = Lock()

    def invoke_structured(
        self,
        schema: type[T],
        messages: list[tuple[str, str]],
        *,
        operation: str,
        prompt_version: str,
        metadata: dict[str, Any] | None = None,
    ) -> T | None:
        started = time.perf_counter()
        started_at = datetime.now(timezone.utc).isoformat()
        response_text = ""
        callback = None
        if not self.config.api_key:
            self._record(
                ModelCallRecord(
                    started_at=started_at,
                    operation=operation,
                    prompt_version=prompt_version,
                    provider=self.config.provider,
                    model=self.config.model,
                    success=False,
                    fallback_used=True,
                    error_type="MissingApiKey",
                    error_message=f"No API key configured for provider {self.config.provider}.",
                    metadata=metadata or {},
                )
            )
            return None

        try:
            from langchain_core.callbacks import UsageMetadataCallbackHandler

            callback = UsageMetadataCallbackHandler()
            llm = self._build_chat_model()
            kwargs = {"include_raw": True}
            if self.config.provider != "google":
                kwargs["method"] = self.config.structured_method
            structured = llm.with_structured_output(schema, **kwargs)
            if self.config.structured_method == "json_mode":
                messages = [("system", "Return JSON conforming to this schema: " + json.dumps(schema.model_json_schema(), ensure_ascii=False)), *messages]
            envelope = structured.invoke(messages, config={"callbacks": [callback]})
            raw = envelope.get("raw")
            if raw is not None:
                # Preserve the final answer/tool arguments, never hidden reasoning fields.
                content = raw.content
                if isinstance(content, list):
                    content = [b for b in content if isinstance(b, dict) and b.get("type") == "text"]
                response_text = self._redact(json.dumps({"content": content, "tool_calls": getattr(raw, "tool_calls", [])}, ensure_ascii=False))
                if (getattr(raw, "response_metadata", None) or {}).get("finish_reason") in {"length", "content_filter"}:
                    raise ValueError("模型返回被截断或过滤，不能作为完整审核。")
                if self.config.structured_method == "json_mode":
                    # Do not let a tolerant parser repair a truncated JSON answer.
                    document = content if isinstance(content, str) else "".join(b.get("text", "") for b in content)
                    json.loads(document)
            if envelope.get("parsing_error"):
                raise ValueError(str(envelope["parsing_error"]))
            result = envelope.get("parsed")
            if result is None:
                raise ValueError("模型没有返回可解析的结构化结果。")
            if not isinstance(result, schema):
                result = schema.model_validate(result)
            input_tokens, output_tokens = self._read_usage(callback)
            # Some streaming adapters attach usage to the final message only.
            if not input_tokens and not output_tokens and raw is not None:
                usage = getattr(raw, "usage_metadata", None) or {}
                token_usage = (getattr(raw, "response_metadata", None) or {}).get("token_usage") or {}
                input_tokens = int(usage.get("input_tokens", token_usage.get("prompt_tokens", 0)))
                output_tokens = int(usage.get("output_tokens", token_usage.get("completion_tokens", 0)))
            latency_ms = round((time.perf_counter() - started) * 1000, 2)
            cost = (
                input_tokens * self.config.input_cost_per_million
                + output_tokens * self.config.output_cost_per_million
            ) / 1_000_000
            self._record(
                ModelCallRecord(
                    started_at=started_at,
                    operation=operation,
                    prompt_version=prompt_version,
                    provider=self.config.provider,
                    model=self.config.model,
                    success=True,
                    latency_ms=latency_ms,
                    input_tokens=input_tokens,
                    output_tokens=output_tokens,
                    estimated_cost=round(cost, 8),
                    metadata=metadata or {},
                    response_text=response_text,
                    structured_output=json.loads(self._redact(result.model_dump_json())),
                )
            )
            return result
        except Exception as exc:
            input_tokens, output_tokens = self._read_usage(callback)
            self._record(
                ModelCallRecord(
                    started_at=started_at,
                    operation=operation,
                    prompt_version=prompt_version,
                    provider=self.config.provider,
                    model=self.config.model,
                    success=False,
                    fallback_used=True,
                    latency_ms=round((time.perf_counter() - started) * 1000, 2),
                    error_type=type(exc).__name__,
                    error_message=self._redact(str(exc))[:1000],
                    metadata=metadata or {},
                    response_text=response_text,
                    input_tokens=input_tokens, output_tokens=output_tokens,
                )
            )
            return None

    def _redact(self, text: str) -> str:
        if self.config.api_key:
            text = text.replace(self.config.api_key, "[redacted]")
        return re.sub(r"sk-[A-Za-z0-9_-]{12,}", "[redacted]", text)

    def drain_records(self) -> list[dict[str, Any]]:
        with self._lock:
            records = [record.model_dump() for record in self._records]
            self._records.clear()
        return records

    def _record(self, record: ModelCallRecord) -> None:
        with self._lock:
            self._records.append(record)

    def _build_chat_model(self):
        provider = self.config.provider
        if provider == "google":
            try:
                from langchain_google_genai import ChatGoogleGenerativeAI
            except Exception as exc:
                raise RuntimeError(
                    "Google provider requires the optional langchain-google-genai package."
                ) from exc
            return ChatGoogleGenerativeAI(
                model=self.config.model,
                api_key=self.config.api_key,
                temperature=self.config.temperature,
            )

        if provider not in {"openai", "openai_compatible"}:
            raise ValueError(f"Unsupported LLM provider: {provider}")

        from langchain_openai import ChatOpenAI

        kwargs: dict[str, Any] = {
            "model": self.config.model,
            "api_key": self.config.api_key,
            "temperature": self.config.temperature,
            "timeout": self.config.timeout_seconds,
            "max_retries": 1,
        }
        if self.config.base_url:
            kwargs["base_url"] = self.config.base_url
        if self.config.streaming:
            kwargs.update(streaming=True, stream_usage=True)
        return ChatOpenAI(**kwargs)

    @staticmethod
    def _read_usage(callback: Any) -> tuple[int, int]:
        input_tokens = 0
        output_tokens = 0
        for usage in getattr(callback, "usage_metadata", {}).values():
            if not isinstance(usage, dict):
                continue
            input_tokens += int(usage.get("input_tokens", 0) or 0)
            output_tokens += int(usage.get("output_tokens", 0) or 0)
        return input_tokens, output_tokens
