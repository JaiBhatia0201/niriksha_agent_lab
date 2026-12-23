"""LangGraph Nested Loop-Engineering Harness (Act -> Observe -> Decide -> Repeat) + SHA-256 disk checkpoints."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Callable, TypedDict

from langgraph.graph import END, StateGraph

from src.agents.critic_harness import verify_section_goal
from src.agents.scout import SectionWindow
from src.agents.section_react_agent import run_inner_react_round
from src.contracts.common import GlobalFrameworkContext, VerificationIssue
from src.contracts.eligibility import EligibilityGateRule
from src.contracts.section import SectionRequirementContract
from src.contracts.traces import OuterLoopFeedback, SectionExecutionTrace
from src.gateway.runpod_client import AgentLLMProtocol
from src.perception.pdf_cache import PerceptionStore
from src.tools.workbench import AgentToolWorkbench

CHECKPOINT_SCHEMA_VERSION = "2.2"


def save_checkpoint(path: Path, *, pdf_sha256: str, schema_version: str, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    envelope = {"pdf_sha256": pdf_sha256, "schema_version": schema_version, "payload": payload}
    path.write_text(json.dumps(envelope, ensure_ascii=False, indent=2), encoding="utf-8")


def load_valid_checkpoint(path: Path, *, pdf_sha256: str, schema_version: str) -> dict[str, Any] | None:
    if not path.is_file():
        return None
    try:
        envelope = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None
    if envelope.get("pdf_sha256") != pdf_sha256 or envelope.get("schema_version") != schema_version:
        return None
    return envelope.get("payload")


class _LoopGraphState(TypedDict):
    round_index: int
    max_outer_rounds: int
    candidate: SectionRequirementContract | None
    gates: list[EligibilityGateRule]
    feedback: OuterLoopFeedback | None
    status: str  # "PENDING" | "VERIFIED" | "NEEDS_HUMAN_REVIEW"


async def run_section_loop_engineered(
    *,
    window: SectionWindow,
    pdf_sha256: str,
    pdf_filename: str,
    global_context: GlobalFrameworkContext,
    store: PerceptionStore,
    llm: AgentLLMProtocol,
    checkpoint_dir: Path | None = None,
    max_outer_rounds: int = 3,
    max_tool_steps: int = 10,
    run_llm_critic: bool = True,
    on_event: Callable[[dict[str, Any]], None] | None = None,
) -> tuple[SectionRequirementContract, list[EligibilityGateRule], SectionExecutionTrace]:
    """Execute the LangGraph Act -> Observe -> Decide -> Repeat loop for a single section."""
    safe_slug = window.section_code.replace(".", "_").replace("/", "_")
    cp_path = (checkpoint_dir / f"sec_{safe_slug}.json") if checkpoint_dir else None
    if cp_path is not None:
        cached = load_valid_checkpoint(cp_path, pdf_sha256=pdf_sha256, schema_version=CHECKPOINT_SCHEMA_VERSION)
        if cached is not None:
            return (
                SectionRequirementContract.model_validate(cached["contract"]),
                [EligibilityGateRule.model_validate(g) for g in cached.get("gates", [])],
                SectionExecutionTrace.model_validate(cached["trace"]),
            )

    trace = SectionExecutionTrace(section_code=window.section_code)
    workbench = AgentToolWorkbench(
        pdf_sha256=pdf_sha256,
        pdf_filename=pdf_filename,
        store=store,
        global_context=global_context,
    )

    def emit(event_type: str, **extra: Any) -> None:
        if on_event is not None:
            on_event({"type": event_type, "section_code": window.section_code, **extra})

    best_candidate: SectionRequirementContract | None = None
    best_gates: list[EligibilityGateRule] = []
    best_feedback: OuterLoopFeedback | None = None
    best_error_count = 10**9

    async def node_act(state: _LoopGraphState) -> dict[str, Any]:
        rnd = state["round_index"]
        emit("act_start", round=rnd, title=window.title)
        cand, gates = await run_inner_react_round(
            window=window,
            workbench=workbench,
            llm=llm,
            trace=trace,
            round_index=rnd,
            prior_feedback=state["feedback"],
            max_tool_steps=max_tool_steps,
        )
        emit("act_done", round=rnd, tools=trace.ensure_round(rnd).tool_calls[-3:] if trace.ensure_round(rnd).tool_calls else [])
        return {"candidate": cand, "gates": gates}

    async def node_observe(state: _LoopGraphState) -> dict[str, Any]:
        nonlocal best_candidate, best_gates, best_feedback, best_error_count
        rnd = state["round_index"]
        fb = await verify_section_goal(
            window=window,
            candidate=state["candidate"],
            gates=state["gates"],
            workbench=workbench,
            llm=llm,
            round_index=rnd,
            trace=trace,
            run_llm_critic=run_llm_critic,
        )
        trace.ensure_round(rnd).feedback = fb
        emit("observe_done", round=rnd, passed=fb.passed, errors=[*fb.deterministic_errors, *fb.critic_errors])
        if state["candidate"] is not None:
            err_count = len(fb.deterministic_errors) + len(fb.critic_errors)
            if best_candidate is None or err_count <= best_error_count:
                best_candidate = state["candidate"]
                best_gates = list(state["gates"])
                best_feedback = fb
                best_error_count = err_count
        if fb.passed:
            return {"feedback": fb, "status": "VERIFIED"}
        if rnd >= state["max_outer_rounds"]:
            return {"feedback": fb, "status": "NEEDS_HUMAN_REVIEW"}
        return {"feedback": fb, "round_index": rnd + 1, "status": "PENDING"}

    def edge_decide(state: _LoopGraphState) -> str:
        if state["status"] == "VERIFIED":
            return "done"
        if state["status"] == "NEEDS_HUMAN_REVIEW":
            return "done"
        return "repeat"

    graph = StateGraph(_LoopGraphState)
    graph.add_node("act", node_act)
    graph.add_node("observe", node_observe)
    graph.set_entry_point("act")
    graph.add_edge("act", "observe")
    graph.add_conditional_edges("observe", edge_decide, {"repeat": "act", "done": END})
    compiled = graph.compile()

    final_state = await compiled.ainvoke({
        "round_index": 1,
        "max_outer_rounds": max_outer_rounds,
        "candidate": None,
        "gates": [],
        "feedback": None,
        "status": "PENDING",
    })

    chosen_candidate = final_state["candidate"] or best_candidate
    chosen_gates = final_state["gates"] if final_state["candidate"] is not None else best_gates
    chosen_fb = final_state["feedback"] if final_state["candidate"] is not None else (best_feedback or final_state["feedback"])

    contract: SectionRequirementContract = chosen_candidate or SectionRequirementContract(
        section_code=window.section_code,
        parent_code=window.parent_code,
        title=window.title,
        marks=window.marks,
        source_pages=list(range(window.start_page, window.end_page + 1)),
        verification_status="NEEDS_HUMAN_REVIEW",
    )
    last_fb: OuterLoopFeedback | None = chosen_fb
    final_status = "VERIFIED" if final_state["status"] == "VERIFIED" else "NEEDS_HUMAN_REVIEW"
    contract.verification_status = final_status  # type: ignore[assignment]
    contract.attempts_used = len(trace.rounds)
    if final_status != "VERIFIED" and last_fb is not None:
        contract.unresolved_issues = [
            VerificationIssue(code="GOAL_CHECK_FAILED", message=err, severity="error")
            for err in [*last_fb.deterministic_errors, *last_fb.critic_errors]
        ]
    trace.final_status = final_status

    # Drop any ungrounded eligibility gates if circuit breaker tripped so ungrounded rules never leak.
    verified_gates = [
        g for g in chosen_gates
        if not any(g.rule_code in err for err in (last_fb.deterministic_errors if last_fb else []))
    ]

    if cp_path is not None:
        save_checkpoint(
            cp_path,
            pdf_sha256=pdf_sha256,
            schema_version=CHECKPOINT_SCHEMA_VERSION,
            payload={
                "contract": contract.model_dump(mode="json"),
                "gates": [g.model_dump(mode="json") for g in verified_gates],
                "trace": trace.model_dump(mode="json"),
            },
        )

    return contract, verified_gates, trace
