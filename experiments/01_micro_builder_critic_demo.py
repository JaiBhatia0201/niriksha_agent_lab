"""
STAGE 1 HANDS-ON MICRO-DEMO (Zero external packages required!)
Run with:
    python experiments/01_micro_builder_critic_demo.py

What this demonstrates in ~75 lines:
How a "Builder <-> Critic" Agentic Loop self-heals a broken complex merged-header table
(like an NBA/NAAC assessment table), instead of saving flawed data on the first pass.
"""

from dataclasses import dataclass, field
from typing import List


# 1. TYPED STATE (The Shared Clipboard — NOT an endless chat log!)
@dataclass
class TableExtractionState:
    raw_page_text: str
    footnote_text: str
    attempt: int = 0
    max_attempts: int = 3
    extracted_columns: List[str] = field(default_factory=list)
    extracted_formula: str = ""
    critic_errors: List[str] = field(default_factory=list)
    status: str = "PENDING"  # PENDING | VERIFIED | NEEDS_HUMAN_REVIEW


# 2. BUILDER AGENT (Simulated LLM that improves when given specific Critic feedback)
def builder_agent(state: TableExtractionState) -> TableExtractionState:
    state.attempt += 1
    print(f"\n--- [Attempt {state.attempt}] Builder Agent Running ---")

    if state.attempt == 1:
        # Typical 1-shot extraction mistake on a merged header table:
        # Parent header "Direct Assessment (80%)" had 2 sub-columns ("CIE", "SEE"),
        # but a naive 1-shot pass collapsed or misaligned them and missed the footnote formula!
        state.extracted_columns = ["Course Code", "Direct Assessment (80%)", "SEE", "Indirect (20%)", "Total"]
        state.extracted_formula = ""
    else:
        print(f"   Builder reading Critic feedback: {state.critic_errors}")
        # Guided by specific Critic defects, the Builder fixes merged parent->child headers & formula:
        if any("merged parent" in e for e in state.critic_errors):
            state.extracted_columns = [
                "Course Code",
                "Direct Assessment (80%) - CIE",
                "Direct Assessment (80%) - SEE",
                "Indirect (20%) - Exit Survey",
                "Overall Attainment",
            ]
        if any("formula" in e for e in state.critic_errors):
            state.extracted_formula = "0.8 * ((CIE + SEE) / 2) + 0.2 * Indirect"

    print(f"   Proposed Columns : {state.extracted_columns}")
    print(f"   Proposed Formula : {state.extracted_formula or '(none)'}")
    return state


# 3. CRITIC / VERIFIER AGENT (Deterministic checks + semantic/visual rule checks)
def critic_agent(state: TableExtractionState) -> TableExtractionState:
    print(f"--- [Attempt {state.attempt}] Critic Agent Verifying ---")
    errors: List[str] = []

    # Check A: Merged parent header shouldn't sit beside its own orphan child column ("SEE")
    if "Direct Assessment (80%)" in state.extracted_columns and "SEE" in state.extracted_columns:
        errors.append(
            "Defect 1: 'Direct Assessment (80%)' is a merged parent header over 'CIE' and 'SEE'. "
            "Expand both children as 'Parent - Child' columns."
        )

    # Check B: Footnote mentions weights (80% and 20%), so a formula MUST be captured!
    if "80%" in state.footnote_text and not state.extracted_formula:
        errors.append(
            "Defect 2: Footnote specifies an 80% / 20% calculation rule, but extracted_formula is empty."
        )

    state.critic_errors = errors
    if not errors:
        state.status = "VERIFIED"
        print("   Critic Result    : PASS (0 defects!)")
    else:
        print(f"   Critic Result    : FAIL ({len(errors)} defects found -> routing back to Builder)")
    return state


# 4. BOUNDED AGENT LOOP + CIRCUIT BREAKER (What LangGraph orchestrates under the hood)
def run_agent_loop() -> None:
    state = TableExtractionState(
        raw_page_text="[Merged Header: Direct Assessment (80%) -> CIE | SEE] [Indirect (20%) -> Exit Survey]",
        footnote_text="*Note: Overall Attainment = 80% Direct (average of CIE & SEE) + 20% Indirect.",
    )

    while state.attempt < state.max_attempts:
        state = builder_agent(state)
        state = critic_agent(state)
        if state.status == "VERIFIED":
            break

    if state.status != "VERIFIED":
        state.status = "NEEDS_HUMAN_REVIEW"

    print(f"\n=== FINAL OUTCOME: {state.status} in {state.attempt} attempts ===")
    print(f"Final Verified Columns: {state.extracted_columns}")
    print(f"Final Verified Formula: {state.extracted_formula}")


if __name__ == "__main__":
    run_agent_loop()
