"""Unified CLI for niriksha_agent_lab: serve UI, ingest PDF, or run Eval Scorecard."""
from __future__ import annotations

import argparse
import asyncio
from pathlib import Path

import uvicorn

from src.api import create_app, parse_page_range
from src.config import get_settings
from src.evals.runner import evaluate_bundle_against_golden, render_human_eval_scorecard_html
from src.storage.triple_store import SandboxTripleStore, deterministic_hash_embedding


def main() -> None:
    parser = argparse.ArgumentParser(description="Niriksha Agent Lab CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    serve_p = sub.add_parser("serve", help="Start Document Gateway Studio Web UI")
    serve_p.add_argument("--host", default=None)
    serve_p.add_argument("--port", type=int, default=None)

    eval_p = sub.add_parser("eval", help="Run Golden Dataset eval against a saved bundle")
    eval_p.add_argument("--framework", required=True)
    eval_p.add_argument("--golden", default="tests/fixtures/golden_dataset_nba.json")

    args = parser.parse_args()
    cfg = get_settings()

    if args.command == "serve":
        app = create_app(settings=cfg)
        uvicorn.run(app, host=args.host or cfg.STUDIO_HOST, port=args.port or cfg.STUDIO_PORT)
    elif args.command == "eval":
        async def _run() -> None:
            store = SandboxTripleStore(base_dir=cfg.SANDBOX_DATA_DIR, embed_fn=deterministic_hash_embedding)
            bundle = await store.load_bundle(args.framework)
            report = await evaluate_bundle_against_golden(bundle, Path(args.golden))
            out = render_human_eval_scorecard_html(
                report, bundle, cfg.SANDBOX_DATA_DIR / "reports" / f"{args.framework}_scorecard.html"
            )
            print(f"Pass Rate: {report.passed_cases}/{report.total_cases} ({report.pass_rate*100:.1f}%) -> {out}")

        asyncio.run(_run())


if __name__ == "__main__":
    main()
