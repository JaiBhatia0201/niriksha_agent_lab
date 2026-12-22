"""Generates a deterministic 2-page Pre-Qualifier companion PDF fixture for multi-PDF bundle tests."""
from __future__ import annotations

from pathlib import Path
import pymupdf


def build_nba_companion_pq_pdf(out_path: Path) -> Path:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    doc = pymupdf.open()

    p1 = doc.new_page(width=595, height=842)
    p1.insert_text(
        (50, 60),
        "NATIONAL BOARD OF ACCREDITATION\n"
        "PART A: Pre-Qualifier Eligibility Requirements (Tier-I UG Engineering)\n\n"
        "PQ.1 Regulatory Approval Gate\n"
        "The program shall have continuous AICTE regulatory approval for at least 5 years.\n\n"
        "PQ.2 Graduated Batches Gate\n"
        "At least 2 batches shall have graduated from the program seeking accreditation.\n\n"
        "PQ.3 Student-Faculty Ratio Gate\n"
        "The three-year average Student-Faculty Ratio (SFR) across CAY, CAYm1, and CAYm2 must not exceed 25:1.",
        fontsize=11,
    )

    p2 = doc.new_page(width=595, height=842)
    p2.insert_text(
        (50, 60),
        "PQ.4 Doctoral Faculty Share Gate\n"
        "At least 20% of required faculty across CAY and CAYm1 must hold a Ph.D. degree.\n\n"
        "PQ.5 Head of Department Gate\n"
        "The program must have a regular full-time Head of Department holding a Ph.D. degree.",
        fontsize=11,
    )

    doc.save(str(out_path))
    doc.close()
    return out_path
