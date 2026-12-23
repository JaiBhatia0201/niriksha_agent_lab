"""Isolated Sandbox Triple Store: Canonical JSON Vault + async SQLite + Local-Disk Qdrant."""
from __future__ import annotations

import hashlib
import logging
import math
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from qdrant_client import QdrantClient
from qdrant_client.models import Distance, PointStruct, VectorParams
from sqlalchemy import Column, DateTime, Float, Integer, String, Text, delete, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from src.contracts.eligibility import FrameworkBundleContract

logger = logging.getLogger(__name__)

TEMPLATE_VECTOR_COLLECTION = "template_field_vectors"
PREQUAL_VECTOR_COLLECTION = "pre_qualifier_template_vectors"
EMBED_DIM = 768

_LAZY_FASTEMBED: Any = None


class _Base(DeclarativeBase):
    pass


class SandboxBundleRow(_Base):
    __tablename__ = "sandbox_framework_bundles"
    framework_code = Column(String(120), primary_key=True)
    total_marks_target = Column(Float, nullable=True)
    sections_count = Column(Integer, nullable=False, default=0)
    gates_count = Column(Integer, nullable=False, default=0)
    vault_json_path = Column(Text, nullable=False)
    updated_at = Column(DateTime(timezone=True), nullable=False)


class SandboxSectionRow(_Base):
    __tablename__ = "sandbox_template_sections"
    id = Column(String(64), primary_key=True)
    framework_code = Column(String(120), index=True, nullable=False)
    section_code = Column(String(64), nullable=False)
    parent_code = Column(String(64), nullable=True)
    title = Column(Text, nullable=False)
    marks = Column(Float, nullable=True)
    verification_status = Column(String(32), nullable=False)
    contract_json = Column(Text, nullable=False)


def deterministic_hash_embedding(texts: list[str], dim: int = EMBED_DIM) -> list[list[float]]:
    """Zero-network deterministic 768-dim fallback used in fast unit tests or offline airgapped runs."""
    vectors: list[list[float]] = []
    for txt in texts:
        vec = [0.0] * dim
        for token in (txt or "").lower().split():
            digest = hashlib.sha256(token.encode("utf-8")).digest()
            idx = int.from_bytes(digest[:2], "big") % dim
            sign = 1.0 if (digest[2] % 2 == 0) else -1.0
            vec[idx] += sign
        norm = math.sqrt(sum(v * v for v in vec)) or 1.0
        vectors.append([v / norm for v in vec])
    return vectors


def default_fastembed_fn(texts: list[str]) -> list[list[float]]:
    global _LAZY_FASTEMBED
    try:
        if _LAZY_FASTEMBED is None:
            from fastembed import TextEmbedding

            _LAZY_FASTEMBED = TextEmbedding(model_name="BAAI/bge-base-en-v1.5")
        return [ [float(x) for x in emb] for emb in _LAZY_FASTEMBED.embed(texts) ]
    except Exception as exc:
        logger.warning("fastembed BAAI/bge-base-en-v1.5 unavailable (%s); using deterministic 768-dim vectors.", exc)
        return deterministic_hash_embedding(texts)


class SandboxTripleStore:
    """Isolated 3-tier persistence matching Niriksha's Vault + PostgreSQL + Qdrant architecture."""

    def __init__(
        self,
        base_dir: Path | str = Path("sandbox_data"),
        embed_fn: Callable[[list[str]], list[list[float]]] | None = None,
        database_url: str | None = None,
        qdrant_url: str | None = None,
        template_collection: str = TEMPLATE_VECTOR_COLLECTION,
        prequal_collection: str = PREQUAL_VECTOR_COLLECTION,
    ) -> None:
        self.base_dir = Path(base_dir)
        self.vault_dir = self.base_dir / "vault"
        self.qdrant_dir = self.base_dir / "qdrant_local"
        self.sqlite_path = self.base_dir / "sandbox.db"
        self.vault_dir.mkdir(parents=True, exist_ok=True)
        self.qdrant_dir.mkdir(parents=True, exist_ok=True)

        self.embed_fn = embed_fn or default_fastembed_fn
        self.database_url = (database_url or "").strip() or f"sqlite+aiosqlite:///{self.sqlite_path}"
        self.qdrant_url = (qdrant_url or "").strip() or None
        self.template_collection = template_collection
        self.prequal_collection = prequal_collection

        self._engine = create_async_engine(self.database_url, future=True)
        self._session_factory = async_sessionmaker(self._engine, expire_on_commit=False, class_=AsyncSession)
        self._qdrant: QdrantClient | None = None

    def _get_qdrant(self) -> QdrantClient:
        if self._qdrant is None:
            self._qdrant = (
                QdrantClient(url=self.qdrant_url) if self.qdrant_url else QdrantClient(path=str(self.qdrant_dir))
            )
            existing = {c.name for c in self._qdrant.get_collections().collections}
            for col in (self.template_collection, self.prequal_collection):
                if col not in existing:
                    self._qdrant.create_collection(
                        collection_name=col,
                        vectors_config=VectorParams(size=EMBED_DIM, distance=Distance.COSINE),
                    )
        return self._qdrant

    def close(self) -> None:
        if self._qdrant is not None:
            self._qdrant.close()
            self._qdrant = None

    async def _init_db(self) -> None:
        async with self._engine.begin() as conn:
            await conn.run_sync(_Base.metadata.create_all)

    async def save_bundle(self, bundle: FrameworkBundleContract) -> dict[str, Any]:
        await self._init_db()
        fw_code = bundle.context.framework_code

        # Store #1: Canonical JSON Vault
        vault_path = self.vault_dir / f"{fw_code}.canonical.json"
        vault_path.write_text(bundle.model_dump_json(indent=2), encoding="utf-8")

        # Store #2: Async SQLite Relational Tables
        now = datetime.now(timezone.utc)
        async with self._session_factory() as session:
            await session.execute(delete(SandboxSectionRow).where(SandboxSectionRow.framework_code == fw_code))
            existing = (
                await session.execute(select(SandboxBundleRow).where(SandboxBundleRow.framework_code == fw_code))
            ).scalar_one_or_none()
            if existing is None:
                session.add(
                    SandboxBundleRow(
                        framework_code=fw_code,
                        total_marks_target=bundle.context.total_marks_target,
                        sections_count=len(bundle.sections),
                        gates_count=len(bundle.eligibility.rules),
                        vault_json_path=str(vault_path),
                        updated_at=now,
                    )
                )
            else:
                existing.total_marks_target = bundle.context.total_marks_target
                existing.sections_count = len(bundle.sections)
                existing.gates_count = len(bundle.eligibility.rules)
                existing.vault_json_path = str(vault_path)
                existing.updated_at = now

            seen_codes: set[str] = set()
            unique_sections = []
            for sec in bundle.sections:
                if sec.section_code in seen_codes:
                    continue
                seen_codes.add(sec.section_code)
                unique_sections.append(sec)

            for sec in unique_sections:
                row_id = str(uuid.uuid5(uuid.NAMESPACE_DNS, f"{fw_code}:{sec.section_code}"))
                session.add(
                    SandboxSectionRow(
                        id=row_id,
                        framework_code=fw_code,
                        section_code=sec.section_code,
                        parent_code=sec.parent_code,
                        title=sec.title,
                        marks=sec.marks,
                        verification_status=sec.verification_status,
                        contract_json=sec.model_dump_json(),
                    )
                )
            await session.commit()

        # Store #3: Qdrant Semantic Collections (Docker Qdrant or Local-Disk Qdrant)
        qdrant = self._get_qdrant()
        t_points: list[PointStruct] = []
        if unique_sections:
            sec_texts = [
                f"Section {s.section_code}: {s.title}\nIntent: {s.semantic_evidence.intent_summary}\n"
                f"Artifacts: {', '.join(s.semantic_evidence.expected_evidence_artifacts)}\n"
                f"Checklist: {'; '.join(s.semantic_evidence.mandatory_dimensions)}"
                for s in unique_sections
            ]
            sec_vecs = self.embed_fn(sec_texts)
            for s, vec in zip(unique_sections, sec_vecs):
                pid = str(uuid.uuid5(uuid.NAMESPACE_DNS, f"{fw_code}:sec:{s.section_code}"))
                t_points.append(
                    PointStruct(
                        id=pid,
                        vector=vec,
                        payload={
                            "framework_code": fw_code,
                            "section_code": s.section_code,
                            "title": s.title,
                            "marks": s.marks,
                            "expected_artifacts": s.semantic_evidence.expected_evidence_artifacts,
                            "verification_status": s.verification_status,
                        },
                    )
                )
            qdrant.upsert(collection_name=self.template_collection, points=t_points)

        pq_points: list[PointStruct] = []
        if bundle.eligibility.rules:
            rule_texts = [
                f"{r.rule_code}: {r.title} | {r.pass_expression} | {r.provenance.verbatim_quote}"
                for r in bundle.eligibility.rules
            ]
            rule_vecs = self.embed_fn(rule_texts)
            for r, vec in zip(bundle.eligibility.rules, rule_vecs):
                pid = str(uuid.uuid5(uuid.NAMESPACE_DNS, f"{fw_code}:pq:{r.rule_code}"))
                pq_points.append(
                    PointStruct(
                        id=pid,
                        vector=vec,
                        payload={
                            "framework_code": fw_code,
                            "rule_code": r.rule_code,
                            "title": r.title,
                            "pass_expression": r.pass_expression,
                        },
                    )
                )
            qdrant.upsert(collection_name=self.prequal_collection, points=pq_points)

        return {
            "framework_code": fw_code,
            "vault_path": str(vault_path),
            "sqlite_sections": len(bundle.sections),
            "qdrant_template_points": len(t_points),
            "qdrant_prequal_points": len(pq_points),
        }

    async def load_bundle(self, framework_code: str) -> FrameworkBundleContract:
        vault_path = self.vault_dir / f"{framework_code}.canonical.json"
        if not vault_path.is_file():
            raise FileNotFoundError(f"Bundle '{framework_code}' not found in vault: {vault_path}")
        return FrameworkBundleContract.model_validate_json(vault_path.read_text(encoding="utf-8"))

    def list_bundles(self) -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = []
        for p in sorted(self.vault_dir.glob("*.canonical.json")):
            try:
                b = FrameworkBundleContract.model_validate_json(p.read_text(encoding="utf-8"))
                items.append({
                    "framework_code": b.context.framework_code,
                    "source_files": b.source_files,
                    "sections_count": len(b.sections),
                    "gates_count": len(b.eligibility.rules),
                    "total_marks_target": b.context.total_marks_target,
                    "verified_count": sum(1 for s in b.sections if s.verification_status == "VERIFIED"),
                    "review_count": sum(1 for s in b.sections if s.verification_status != "VERIFIED"),
                })
            except Exception:
                continue
        return items

    async def clear_db(self) -> dict[str, int]:
        """Delete all rows from the sandbox relational tables (Postgres agent_lab_db or local SQLite)."""
        await self._init_db()
        async with self._session_factory() as session:
            sec_res = await session.execute(delete(SandboxSectionRow))
            bun_res = await session.execute(delete(SandboxBundleRow))
            await session.commit()
            return {
                "deleted_sections": sec_res.rowcount or 0,
                "deleted_bundles": bun_res.rowcount or 0,
            }
