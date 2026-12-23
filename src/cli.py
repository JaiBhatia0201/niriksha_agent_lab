"""Unified CLI for niriksha_agent_lab: serve UI, ingest PDF, or run Eval Scorecard."""
from __future__ import annotations

import argparse
import asyncio
from pathlib import Path

import uvicorn

from src.api import create_app, parse_page_range
from src.config import get_settings
from src.evals.runner import evaluate_bundle_against_golden, render_human_eval_scorecard_html
from src.storage.triple_store import SandboxTripleStore


def main() -> None:
    parser = argparse.ArgumentParser(description="Niriksha Agent Lab CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    serve_p = sub.add_parser("serve", help="Start Document Gateway Studio Web UI")
    serve_p.add_argument("--host", default=None)
    serve_p.add_argument("--port", type=int, default=None)

    eval_p = sub.add_parser("eval", help="Run Golden Dataset eval against a saved bundle")
    eval_p.add_argument("--framework", required=True)
    eval_p.add_argument("--golden", default="tests/fixtures/golden_dataset_nba.json")

    reindex_p = sub.add_parser("reindex", help="Re-embed a saved vault bundle into Postgres + Qdrant using BAAI/bge-base-en-v1.5 (0 LLM calls)")
    reindex_p.add_argument("--framework", required=True)

    args = parser.parse_args()
    cfg = get_settings()

    def _build_store() -> SandboxTripleStore:
        return SandboxTripleStore(
            base_dir=cfg.SANDBOX_DATA_DIR,
            database_url=cfg.DATABASE_URL,
            qdrant_url=cfg.QDRANT_URL,
            template_collection=cfg.QDRANT_TEMPLATE_COLLECTION,
            prequal_collection=cfg.QDRANT_PREQUAL_COLLECTION,
        )

    if args.command == "serve":
        app = create_app(settings=cfg)
        uvicorn.run(app, host=args.host or cfg.STUDIO_HOST, port=args.port or cfg.STUDIO_PORT)
    elif args.command == "eval":
        async def _run() -> None:
            store = _build_store()
            try:
                bundle = await store.load_bundle(args.framework)
                report = await evaluate_bundle_against_golden(bundle, Path(args.golden))
                out = render_human_eval_scorecard_html(
                    report, bundle, cfg.SANDBOX_DATA_DIR / "reports" / f"{args.framework}_scorecard.html"
                )
                print(f"Pass Rate: {report.passed_cases}/{report.total_cases} ({report.pass_rate*100:.1f}%) -> {out}")
            finally:
                store.close()

        asyncio.run(_run())
    elif args.command == "reindex":
        async def _reindex() -> None:
            store = _build_store()
            try:
                bundle = await store.load_bundle(args.framework)
                receipt = await store.save_bundle(bundle)
                print(f"Re-indexed {args.framework} with BAAI/bge-base-en-v1.5 -> {receipt}")
            finally:
                store.close()

        asyncio.run(_reindex())


if __name__ == "__main__":
    main()
