import httpx
import pytest
from src.config import SandboxSettings
from src.gateway.runpod_client import GatewayError, RunPodVisionToolGateway


@pytest.mark.asyncio
async def test_falls_back_to_json_react_envelope_when_server_rejects_native_tools():
    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = request.read().decode()
        calls.append(body)
        if '"tools"' in body:
            return httpx.Response(400, json={"error": "tool choice not enabled on server"})
        return httpx.Response(200, json={
            "choices": [{
                "message": {
                    "content": '{"thought":"check page 35 fraction","action":"call_tool","tool_name":"view_pdf_region_image","tool_args":{"page_number":35}}'
                }
            }],
            "usage": {"prompt_tokens": 120, "completion_tokens": 35},
        })

    gw = RunPodVisionToolGateway(
        settings=SandboxSettings(LLM_BASE_URL="https://mock.local/v1", LLM_API_KEY="rk_test"),
        transport=httpx.MockTransport(handler),
    )
    step = await gw.next_agent_step(
        messages=[{"role": "user", "content": "Extract Section 5.3"}],
        tools_schema=[{"type": "function", "function": {"name": "view_pdf_region_image", "parameters": {"type": "object"}}}],
    )
    assert step.action == "call_tool"
    assert step.tool_name == "view_pdf_region_image"
    assert step.tool_args == {"page_number": 35}
    assert step.mode == "react_json_fallback"
    assert len(calls) == 2


@pytest.mark.asyncio
async def test_native_tool_call_parsing_and_prompt_char_guard():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={
            "choices": [{
                "message": {
                    "content": "Need Docling grid.",
                    "tool_calls": [{
                        "function": {"name": "detect_tables_docling", "arguments": '{"page_number": 6}'}
                    }],
                }
            }],
            "usage": {"prompt_tokens": 200, "completion_tokens": 20},
        })

    gw = RunPodVisionToolGateway(
        settings=SandboxSettings(LLM_BASE_URL="https://mock.local/v1", LLM_API_KEY="rk_test", RUNPOD_SAFE_PROMPT_CHARS=500),
        transport=httpx.MockTransport(handler),
    )
    step = await gw.next_agent_step(messages=[{"role": "user", "content": "Inspect p6"}], tools_schema=[])
    assert step.mode == "native_tools"
    assert step.tool_name == "detect_tables_docling"
    assert step.tool_args == {"page_number": 6}

    with pytest.raises(GatewayError, match="RUNPOD_SAFE_PROMPT_CHARS"):
        await gw.next_agent_step(messages=[{"role": "user", "content": "x" * 600}], tools_schema=[])
