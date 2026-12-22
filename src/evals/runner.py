"""End-to-end Evaluation Runner & Human-Friendly HTML Scorecard Generator."""
from __future__ import annotations

import html
import json
from pathlib import Path

from src.contracts.eligibility import FrameworkBundleContract
from src.evals.deterministic_checks import evaluate_case_deterministically
from src.evals.golden_schema import (
    CaseEvalReport,
    DeterministicEvalResult,
    GoldenEvalCase,
    JudgeRubricScores,
    SuiteEvalReport,
)
from src.evals.llm_judge import judge_case_with_llm
from src.gateway.runpod_client import AgentLLMProtocol


def compute_final_case_pass(
    det: DeterministicEvalResult,
    judge: JudgeRubricScores | None,
    min_score: int = 4,
) -> bool:
    """Lecture 18 strict rule: deterministic checks AND all 5 LLM Judge rubrics must pass."""
    if not det.passed:
        return False
    if judge is None:
        return True
    return judge.min_score() >= min_score


def load_golden_cases(golden_path: Path) -> list[GoldenEvalCase]:
    raw = json.loads(golden_path.read_text(encoding="utf-8"))
    return [GoldenEvalCase.model_validate(item) for item in raw]


async def evaluate_bundle_against_golden(
    bundle: FrameworkBundleContract,
    golden_path: Path,
    judge_llm: AgentLLMProtocol | None = None,
    min_rubric_score: int = 4,
) -> SuiteEvalReport:
    cases = load_golden_cases(golden_path)
    reports: list[CaseEvalReport] = []
    helpfulness_vals: list[int] = []

    for case in cases:
        det = evaluate_case_deterministically(case, bundle)
        judge: JudgeRubricScores | None = None
        if judge_llm is not None:
            judge = await judge_case_with_llm(case, bundle, judge_llm)
            helpfulness_vals.append(judge.helpfulness)

        trace = bundle.traces.get(case.section_code)
        reports.append(
            CaseEvalReport(
                case_id=case.case_id,
                category=case.category,
                section_code=case.section_code,
                deterministic=det,
                judge=judge,
                final_pass=compute_final_case_pass(det, judge, min_score=min_rubric_score),
                self_healed=trace.self_healed if trace else False,
                tools_used=trace.tools_used if trace else [],
            )
        )

    total = len(reports)
    passed = sum(1 for r in reports if r.final_pass)
    return SuiteEvalReport(
        framework_code=bundle.context.framework_code,
        total_cases=total,
        passed_cases=passed,
        pass_rate=round(passed / total, 4) if total else 0.0,
        avg_helpfulness=round(sum(helpfulness_vals) / len(helpfulness_vals), 2) if helpfulness_vals else 0.0,
        cases=reports,
    )


def render_human_eval_scorecard_html(
    report: SuiteEvalReport,
    bundle: FrameworkBundleContract,
    out_path: Path,
) -> Path:
    """Render a clean, self-contained HTML scorecard for human review (Lecture 17/18 + Loop Replay)."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    rows_html: list[str] = []
    for c in report.cases:
        badge = (
            '<span style="background:#dcfce7;color:#166534;padding:3px 9px;border-radius:999px;font-weight:600;">PASS</span>'
            if c.final_pass
            else '<span style="background:#fee2e2;color:#991b1b;padding:3px 9px;border-radius:999px;font-weight:600;">FAIL</span>'
        )
        heal = (
            ' <span style="background:#dbeafe;color:#1e40af;padding:2px 7px;border-radius:999px;font-size:11px;">Self-Healed</span>'
            if c.self_healed
            else ""
        )
        j = c.judge
        rubrics = (
            f"Rel:{j.relevance} · Cor:{j.correctness} · Fai:{j.faithfulness} · Help:{j.helpfulness} · NoHalluc:{j.hallucination_free}<br>"
            f"<small style='color:#475569'>{html.escape(j.reasoning)}</small>"
            if j
            else "<em>Deterministic-only mode (no LLM Judge run)</em>"
        )
        errs = "<br>".join(html.escape(e) for e in c.deterministic.failure_reasons) or "All code & trace checks passed"
        tools = ", ".join(html.escape(t) for t in c.tools_used) or "(none)"
        rows_html.append(
            f"<tr>"
            f"<td><strong>{html.escape(c.case_id)}</strong><br><small>{html.escape(c.category)} · Sec {html.escape(c.section_code)}</small></td>"
            f"<td>{badge}{heal}</td>"
            f"<td>{errs}<br><small style='color:#64748b'>Tools: {tools}</small></td>"
            f"<td>{rubrics}</td>"
            f"</tr>"
        )

    doc = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8"><title>AI Eval Scorecard — {html.escape(report.framework_code)}</title>
<style>
  body {{ font-family: system-ui, -apple-system, sans-serif; background: #f8fafc; color: #0f172a; padding: 28px; }}
  .wrap {{ max-width: 1180px; margin: 0 auto; }}
  .summary {{ display: flex; gap: 16px; margin: 16px 0 24px; flex-wrap: wrap; }}
  .card {{ background: #fff; border: 1px solid #e2e8f0; border-radius: 10px; padding: 14px 18px; min-width: 180px; }}
  table {{ width: 100%; border-collapse: collapse; background: #fff; border: 1px solid #e2e8f0; border-radius: 10px; overflow: hidden; }}
  th, td {{ text-align: left; padding: 12px 14px; border-bottom: 1px solid #e2e8f0; vertical-align: top; font-size: 13.5px; }}
  th {{ background: #f1f5f9; font-size: 12px; text-transform: uppercase; letter-spacing: 0.04em; color: #475569; }}
</style>
</head>
<body>
<div class="wrap">
  <h2>Niriksha Agent Lab — AI Evaluation Scorecard ({html.escape(report.framework_code)})</h2>
  <div class="summary">
    <div class="card"><small>Pass Rate</small><div style="font-size:24px;font-weight:700">{report.passed_cases}/{report.total_cases} ({report.pass_rate * 100:.0f}%)</div></div>
    <div class="card"><small>Avg Helpfulness (1–5)</small><div style="font-size:24px;font-weight:700">{report.avg_helpfulness or 'N/A'}</div></div>
    <div class="card"><small>Sections Extracted</small><div style="font-size:24px;font-weight:700">{len(bundle.sections)}</div></div>
    <div class="card"><small>Grounded Pre-Qual Gates</small><div style="font-size:24px;font-weight:700">{len(bundle.eligibility.rules)}</div></div>
  </div>
  <table>
    <thead><tr><th>Case</th><th>Verdict</th><th>Layer 1: Deterministic & Trace</th><th>Layer 2: LLM Judge (1–5)</th></tr></thead>
    <tbody>{''.join(rows_html)}</tbody>
  </table>
</div>
</body>
</html>"""
    out_path.write_text(doc, encoding="utf-8")
    return out_path
