"""Multimodal RunPod gateway with dual-mode tool calling (native OpenAI tools -> ReAct JSON fallback)."""
from __future__ import annotations

import asyncio
import base64
import json
import logging
import re
from typing import Any, Literal, Protocol, TypeVar

import httpx
from pydantic import BaseModel, Field

from src.config import SandboxSettings, get_settings

logger = logging.getLogger(__name__)
T = TypeVar("T", bound=BaseModel)

_FENCE_RE = re.compile(r"^```(?:json)?\s*|\s*```$", re.IGNORECASE)


class GatewayError(RuntimeError):
    """Raised when the RunPod gateway cannot fulfill or safely parse a request."""


class AgentStepDecision(BaseModel):
    thought: str = ""
    action: Literal["call_tool", "final_answer"]
    tool_name: str | None = None
    tool_args: dict[str, Any] = Field(default_factory=dict)
    final_payload: dict[str, Any] | None = None
    usage: dict[str, int] = Field(default_factory=dict)
    mode: str = "native_tools"


class AgentLLMProtocol(Protocol):
    async def generate_structured(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        response_model: type[T],
        images_png: list[bytes] | None = None,
        max_tokens: int = 8192,
        temperature: float = 0.1,
    ) -> tuple[T, dict[str, int]]: ...

    async def next_agent_step(
        self,
        *,
        messages: list[dict[str, Any]],
        tools_schema: list[dict[str, Any]],
        max_tokens: int = 8192,
        temperature: float = 0.1,
    ) -> AgentStepDecision: ...


def strip_json_fences(raw: str) -> str:
    cleaned = _FENCE_RE.sub("", (raw or "").strip()).strip()
    if cleaned.startswith("{") or cleaned.startswith("["):
        return cleaned
    # Recover first JSON object if a model added brief preamble text.
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start != -1 and end > start:
        return cleaned[start : end + 1]
    return cleaned


def encode_png_data_url(png_bytes: bytes) -> str:
    b64 = base64.b64encode(png_bytes).decode("ascii")
    return f"data:image/png;base64,{b64}"


def build_multimodal_user_content(text: str, images_png: list[bytes] | None = None) -> str | list[dict[str, Any]]:
    if not images_png:
        return text
    parts: list[dict[str, Any]] = [{"type": "text", "text": text}]
    for img in images_png:
        parts.append({"type": "image_url", "image_url": {"url": encode_png_data_url(img)}})
    return parts


def _estimate_text_chars(messages: list[dict[str, Any]]) -> int:
    total = 0
    for msg in messages:
        content = msg.get("content")
        if isinstance(content, str):
            total += len(content)
        elif isinstance(content, list):
            for part in content:
                if isinstance(part, dict) and part.get("type") == "text":
                    total += len(str(part.get("text") or ""))
    return total


def _react_fallback_instruction(tools_schema: list[dict[str, Any]]) -> str:
    tool_summaries = [
        {
            "name": t["function"]["name"],
            "description": t["function"].get("description", ""),
            "parameters": t["function"].get("parameters", {}),
        }
        for t in tools_schema
        if isinstance(t, dict) and "function" in t
    ]
    return (
        "You have these tools available:\n"
        + json.dumps(tool_summaries, indent=None)
        + '\n\nRespond ONLY with a single JSON object matching:\n'
        '{"thought":"short reasoning","action":"call_tool","tool_name":"<name>","tool_args":{...}}'
    )


class RunPodVisionToolGateway:
    """OpenAI-compatible client for RunPod muse-glimmer-1.5-30b (Vision + 262K ctx + 300s timeout)."""

    def __init__(
        self,
        settings: SandboxSettings | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self._transport = transport
        self._semaphore = asyncio.Semaphore(max(1, self.settings.RUNPOD_MAX_CONCURRENT_REQUESTS))
        self._native_tools_supported: bool | None = None

    def _endpoint_url(self) -> str:
        base = self.settings.LLM_BASE_URL.rstrip("/")
        if not base:
            raise GatewayError("LLM_BASE_URL is not configured in .env")
        if not base.endswith("/v1"):
            base = f"{base}/v1"
        return f"{base}/chat/completions"

    def _guard_prompt_budget(self, messages: list[dict[str, Any]], max_tokens: int) -> int:
        chars = _estimate_text_chars(messages)
        if chars > self.settings.RUNPOD_SAFE_PROMPT_CHARS:
            raise GatewayError(
                f"Prompt text ({chars} chars) exceeds RUNPOD_SAFE_PROMPT_CHARS "
                f"({self.settings.RUNPOD_SAFE_PROMPT_CHARS}). Trim section window or older observations."
            )
        return min(max(256, max_tokens), self.settings.RUNPOD_HARD_CAP_MAX_TOKENS)

    async def _post_chat(self, payload: dict[str, Any]) -> httpx.Response:
        headers = {
            "Authorization": f"Bearer {self.settings.LLM_API_KEY}",
            "Content-Type": "application/json",
        }
        async with self._semaphore:
            async with httpx.AsyncClient(
                timeout=float(self.settings.RUNPOD_TIMEOUT_SECONDS),
                transport=self._transport,
            ) as client:
                return await client.post(self._endpoint_url(), headers=headers, json=payload)

    async def generate_structured(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        response_model: type[T],
        images_png: list[bytes] | None = None,
        max_tokens: int = 8192,
        temperature: float = 0.1,
    ) -> tuple[T, dict[str, int]]:
        schema = response_model.model_json_schema()
        messages = [
            {"role": "system", "content": system_prompt},
            {
                "role": "user",
                "content": build_multimodal_user_content(
                    f"{user_prompt}\n\nReturn ONLY valid JSON matching this schema:\n{json.dumps(schema)}",
                    images_png,
                ),
            },
        ]
        safe_max = self._guard_prompt_budget(messages, max_tokens)
        payload: dict[str, Any] = {
            "model": self.settings.LLM_MODEL,
            "messages": messages,
            "max_tokens": safe_max,
            "temperature": temperature,
            "response_format": {"type": "json_object"},
        }
        resp = await self._post_chat(payload)
        if resp.status_code >= 400:
            raise GatewayError(f"RunPod HTTP {resp.status_code}: {resp.text[:400]}")
        data = resp.json()
        raw = ((data.get("choices") or [{}])[0].get("message") or {}).get("content") or ""
        usage = {
            "prompt_tokens": int((data.get("usage") or {}).get("prompt_tokens") or 0),
            "completion_tokens": int((data.get("usage") or {}).get("completion_tokens") or 0),
        }
        cleaned = strip_json_fences(raw)
        try:
            return response_model.model_validate_json(cleaned), usage
        except Exception as first_exc:
            # One targeted JSON repair pass keeps intermittent syntax glitches from failing the section.
            repair_messages = [
                {"role": "system", "content": "Fix the JSON so it strictly matches the schema. Output JSON only."},
                {"role": "user", "content": f"Error: {first_exc}\n\nSchema: {json.dumps(schema)}\n\nBroken JSON:\n{raw}"},
            ]
            repair_resp = await self._post_chat({
                "model": self.settings.LLM_MODEL,
                "messages": repair_messages,
                "max_tokens": safe_max,
                "temperature": 0.0,
                "response_format": {"type": "json_object"},
            })
            if repair_resp.status_code >= 400:
                raise GatewayError(f"JSON repair failed HTTP {repair_resp.status_code}") from first_exc
            rdata = repair_resp.json()
            rraw = ((rdata.get("choices") or [{}])[0].get("message") or {}).get("content") or ""
            rusage = rdata.get("usage") or {}
            usage["prompt_tokens"] += int(rusage.get("prompt_tokens") or 0)
            usage["completion_tokens"] += int(rusage.get("completion_tokens") or 0)
            return response_model.model_validate_json(strip_json_fences(rraw)), usage

    async def next_agent_step(
        self,
        *,
        messages: list[dict[str, Any]],
        tools_schema: list[dict[str, Any]],
        max_tokens: int = 8192,
        temperature: float = 0.1,
    ) -> AgentStepDecision:
        safe_max = self._guard_prompt_budget(messages, max_tokens)

        if self._native_tools_supported is not False:
            payload: dict[str, Any] = {
                "model": self.settings.LLM_MODEL,
                "messages": messages,
                "tools": tools_schema,
                "tool_choice": "auto",
                "max_tokens": safe_max,
                "temperature": temperature,
            }
            resp = await self._post_chat(payload)
            if resp.status_code in (400, 404, 422, 501) and any(
                kw in resp.text.lower() for kw in ("tool", "function", "choice", "unsupported")
            ):
                logger.warning("RunPod endpoint rejected native tools[] (HTTP %s); using JSON ReAct fallback.", resp.status_code)
                self._native_tools_supported = False
            elif resp.status_code >= 400:
                raise GatewayError(f"RunPod HTTP {resp.status_code}: {resp.text[:400]}")
            else:
                self._native_tools_supported = True
                return self._parse_native_response(resp.json())

        # Structured JSON ReAct fallback (works on every vLLM OpenAI endpoint).
        fallback_messages = [
            *messages,
            {"role": "system", "content": _react_fallback_instruction(tools_schema)},
        ]
        fb_payload: dict[str, Any] = {
            "model": self.settings.LLM_MODEL,
            "messages": fallback_messages,
            "max_tokens": safe_max,
            "temperature": temperature,
            "response_format": {"type": "json_object"},
        }
        resp = await self._post_chat(fb_payload)
        if resp.status_code >= 400:
            raise GatewayError(f"RunPod fallback HTTP {resp.status_code}: {resp.text[:400]}")
        return self._parse_react_json_response(resp.json())

    @staticmethod
    def _parse_native_response(data: dict[str, Any]) -> AgentStepDecision:
        msg = ((data.get("choices") or [{}])[0].get("message") or {})
        usage_raw = data.get("usage") or {}
        usage = {
            "prompt_tokens": int(usage_raw.get("prompt_tokens") or 0),
            "completion_tokens": int(usage_raw.get("completion_tokens") or 0),
        }
        tool_calls = msg.get("tool_calls") or []
        if tool_calls:
            tc = tool_calls[0]
            fn = tc.get("function") or {}
            raw_args = fn.get("arguments") or "{}"
            args = json.loads(raw_args) if isinstance(raw_args, str) else dict(raw_args)
            return AgentStepDecision(
                thought=str(msg.get("content") or ""),
                action="call_tool",
                tool_name=str(fn.get("name") or ""),
                tool_args=args,
                usage=usage,
                mode="native_tools",
            )
        content = strip_json_fences(str(msg.get("content") or ""))
        final_obj = None
        if content.startswith("{"):
            try:
                final_obj = json.loads(content)
            except json.JSONDecodeError:
                final_obj = None
        return AgentStepDecision(
            thought=content[:300],
            action="final_answer",
            final_payload=final_obj,
            usage=usage,
            mode="native_tools",
        )

    @staticmethod
    def _parse_react_json_response(data: dict[str, Any]) -> AgentStepDecision:
        msg = ((data.get("choices") or [{}])[0].get("message") or {})
        usage_raw = data.get("usage") or {}
        usage = {
            "prompt_tokens": int(usage_raw.get("prompt_tokens") or 0),
            "completion_tokens": int(usage_raw.get("completion_tokens") or 0),
        }
        raw = strip_json_fences(str(msg.get("content") or "{}"))
        obj = json.loads(raw)
        action = str(obj.get("action") or ("call_tool" if obj.get("tool_name") else "final_answer"))
        if action not in ("call_tool", "final_answer"):
            action = "call_tool" if obj.get("tool_name") else "final_answer"
        return AgentStepDecision(
            thought=str(obj.get("thought") or ""),
            action=action,  # type: ignore[arg-type]
            tool_name=obj.get("tool_name"),
            tool_args=obj.get("tool_args") if isinstance(obj.get("tool_args"), dict) else {},
            final_payload=obj.get("final_payload") if isinstance(obj.get("final_payload"), dict) else None,
            usage=usage,
            mode="react_json_fallback",
        )
