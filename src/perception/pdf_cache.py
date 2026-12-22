"""Stage 0 deterministic PDF perception cache (PyMuPDF geometry + caption regions + optional Docling + PNG crops)."""
from __future__ import annotations

import hashlib
import io
import json
import logging
import re
from pathlib import Path
from typing import Any, Literal

import pymupdf
from PIL import Image
from pydantic import BaseModel, Field

logger = logging.getLogger(__name__)

_TABLE_CAPTION_RE = re.compile(
    r"^(?:Example\s+for\s+)?Table\s*(?:No\.?)?\s*([A-Za-z]?\d+(?:\.\d+)*[A-Za-z]?)\s*[:\-–.]?\s*(.*)$",
    re.IGNORECASE,
)
_HEADING_STOP_RE = re.compile(
    r"^(?:CRITERION\s+\d+|PART\s+[A-Z]\b|Annexure|Notes?\s*[:*]?|\d+\.\d+(?:\.\d+)?\.?\s+[A-Z]|\d+\.\s+[A-Z])",
    re.IGNORECASE,
)


class TemplatePerceptionError(RuntimeError):
    """Raised when a PDF is missing, corrupt, encrypted, or has zero pages."""


class DetectedTableCandidate(BaseModel):
    page: int
    bbox: list[float]
    caption: str | None = None
    is_example: bool = False
    grid_cells: list[list[str]] = Field(default_factory=list)
    detector: Literal["docling", "pymupdf", "caption_region"] = "pymupdf"


class PagePerception(BaseModel):
    page_number: int
    width: float
    height: float
    raw_text: str = ""
    text_lines: list[dict[str, Any]] = Field(default_factory=list)
    table_captions: list[str] = Field(default_factory=list)
    tables: list[DetectedTableCandidate] = Field(default_factory=list)
    has_math_signal: bool = False


class PdfManifest(BaseModel):
    pdf_sha256: str
    filename: str
    source_path: str
    total_pages: int
    cached_pages: list[int] = Field(default_factory=list)


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def downscale_png_bytes(png_bytes: bytes, max_edge: int = 1400) -> bytes:
    """Keep vision crops sharp while preventing oversized base64 payloads."""
    with Image.open(io.BytesIO(png_bytes)) as img:
        w, h = img.size
        longest = max(w, h)
        if longest <= max_edge:
            return png_bytes
        scale = max_edge / float(longest)
        resized = img.resize((max(1, int(w * scale)), max(1, int(h * scale))), Image.Resampling.LANCZOS)
        out = io.BytesIO()
        resized.save(out, format="PNG")
        return out.getvalue()


def _clamp_bbox(bbox: list[float] | None, width: float, height: float) -> pymupdf.Rect:
    if not bbox or len(bbox) != 4:
        return pymupdf.Rect(0, 0, width, height)
    x0, y0, x1, y1 = [float(v) for v in bbox]
    if x0 > x1:
        x0, x1 = x1, x0
    if y0 > y1:
        y0, y1 = y1, y0
    # Expand degenerate bboxes to at least 16x16 pt so cropping never crashes.
    if (x1 - x0) < 16.0:
        cx = max(8.0, min(width - 8.0, (x0 + x1) / 2.0))
        x0, x1 = cx - 8.0, cx + 8.0
    if (y1 - y0) < 16.0:
        cy = max(8.0, min(height - 8.0, (y0 + y1) / 2.0))
        y0, y1 = cy - 8.0, cy + 8.0
    return pymupdf.Rect(max(0.0, x0), max(0.0, y0), min(width, x1), min(height, y1))


def _extract_caption_regions(
    page_no: int,
    lines: list[dict[str, Any]],
    width: float,
    height: float,
) -> tuple[list[str], list[DetectedTableCandidate]]:
    """Anchor table regions from printed 'Table No.' captions — catches borderless tables reliably."""
    captions: list[str] = []
    candidates: list[DetectedTableCandidate] = []
    caption_indices: list[tuple[int, str, bool]] = []
    for idx, line in enumerate(lines):
        txt = line["text"].strip()
        if _TABLE_CAPTION_RE.match(txt):
            is_ex = txt.lower().startswith("example")
            captions.append(txt)
            caption_indices.append((idx, txt, is_ex))

    for pos, (start_idx, cap_text, is_ex) in enumerate(caption_indices):
        y0 = max(0.0, float(lines[start_idx]["bbox"][1]) - 6.0)
        next_cap_idx = caption_indices[pos + 1][0] if pos + 1 < len(caption_indices) else len(lines)
        y1 = height - 24.0
        for scan in range(start_idx + 1, next_cap_idx):
            scan_txt = lines[scan]["text"].strip()
            if _HEADING_STOP_RE.match(scan_txt) and float(lines[scan]["bbox"][1]) > y0 + 28.0:
                y1 = min(y1, float(lines[scan]["bbox"][1]) - 4.0)
                break
        if pos + 1 < len(caption_indices):
            y1 = min(y1, float(lines[next_cap_idx]["bbox"][1]) - 4.0)
        if y1 <= y0 + 18.0:
            y1 = min(height, y0 + 120.0)
        candidates.append(
            DetectedTableCandidate(
                page=page_no,
                bbox=[24.0, round(y0, 1), round(width - 24.0, 1), round(y1, 1)],
                caption=cap_text,
                is_example=is_ex,
                grid_cells=[],
                detector="caption_region",
            )
        )
    return captions, candidates


def _extract_lines(page: pymupdf.Page) -> list[dict[str, Any]]:
    lines: list[dict[str, Any]] = []
    data = page.get_text("dict")
    for block in data.get("blocks", []):
        if block.get("type") != 0:
            continue
        for line in block.get("lines", []):
            txt = "".join(span.get("text", "") for span in line.get("spans", [])).strip()
            if txt:
                lines.append({"text": txt, "bbox": [round(float(v), 1) for v in line["bbox"]]})
    lines.sort(key=lambda item: (item["bbox"][1], item["bbox"][0]))
    return lines


def _extract_fitz_tables(page: pymupdf.Page, page_no: int) -> list[DetectedTableCandidate]:
    found: list[DetectedTableCandidate] = []
    try:
        finder = page.find_tables()
    except Exception as exc:  # pragma: no cover
        logger.debug("PyMuPDF find_tables failed on p%s: %s", page_no, exc)
        return found
    for tbl in finder.tables:
        raw_rows = tbl.extract() or []
        grid = [[(cell or "").replace("\n", " ").strip() for cell in row] for row in raw_rows]
        if len(grid) < 1:
            continue
        found.append(
            DetectedTableCandidate(
                page=page_no,
                bbox=[round(float(v), 1) for v in tbl.bbox],
                grid_cells=grid[:30],
                detector="pymupdf",
            )
        )
    return found


def _has_math_signal(text: str) -> bool:
    return bool(re.search(r"(=|/|%|limited to|maximum|minimum|ratio|average|marks?\s*[=:–-])", text, re.IGNORECASE))


def _docling_extract_tables(pdf_path: Path, page_numbers: list[int]) -> dict[int, list[DetectedTableCandidate]]:
    """Run IBM Docling TableFormer on requested pages; gracefully degrade if model download fails offline."""
    results: dict[int, list[DetectedTableCandidate]] = {}
    try:
        from docling.document_converter import DocumentConverter
    except Exception as exc:
        logger.warning("Docling unavailable, skipping neural table detection: %s", exc)
        return results

    try:
        # Process only requested page span so quick tests stay fast.
        with pymupdf.open(str(pdf_path)) as src:
            subset = pymupdf.open()
            for pno in page_numbers:
                if 1 <= pno <= len(src):
                    subset.insert_pdf(src, from_page=pno - 1, to_page=pno - 1)
            pdf_bytes = subset.tobytes()
            subset.close()

        import tempfile

        with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tf:
            tf.write(pdf_bytes)
            tmp_path = Path(tf.name)
        try:
            converter = DocumentConverter()
            conv = converter.convert(str(tmp_path))
            for tbl in getattr(conv.document, "tables", []):
                df_rows: list[list[str]] = []
                try:
                    df = tbl.export_to_dataframe()
                    df_rows = [[str(c) for c in df.columns]] + [[str(v) for v in row] for row in df.values.tolist()]
                except Exception:
                    df_rows = []
                prov = tbl.prov[0] if getattr(tbl, "prov", None) else None
                rel_idx = (prov.page_no - 1) if prov else 0
                orig_page = page_numbers[rel_idx] if 0 <= rel_idx < len(page_numbers) else page_numbers[0]
                bbox = [0.0, 0.0, 0.0, 0.0]
                if prov and getattr(prov, "bbox", None):
                    bb = prov.bbox
                    bbox = [round(float(bb.l), 1), round(float(bb.t), 1), round(float(bb.r), 1), round(float(bb.b), 1)]
                results.setdefault(orig_page, []).append(
                    DetectedTableCandidate(
                        page=orig_page,
                        bbox=bbox,
                        grid_cells=df_rows[:40],
                        detector="docling",
                    )
                )
        finally:
            tmp_path.unlink(missing_ok=True)
    except Exception as exc:
        logger.warning("Docling table pass skipped (%s); PyMuPDF + caption regions remain active.", exc)
    return results


class PerceptionStore:
    """Disk-backed perception & crop cache keyed by PDF SHA-256."""

    def __init__(self, cache_dir: Path | str = Path("sandbox_data/cache")) -> None:
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)

    def _pdf_dir(self, sha: str) -> Path:
        return self.cache_dir / sha

    def ingest_pdf(
        self,
        pdf_path: str,
        *,
        pages: list[int] | None = None,
        use_docling: bool = False,
    ) -> str:
        path = Path(pdf_path)
        if not path.is_file():
            raise TemplatePerceptionError(f"PDF not found: {pdf_path}")
        try:
            doc = pymupdf.open(str(path))
        except Exception as exc:
            raise TemplatePerceptionError(f"Could not open PDF '{path.name}': {exc}") from exc

        with doc:
            if doc.needs_pass:
                raise TemplatePerceptionError(f"PDF '{path.name}' is password-protected.")
            total = len(doc)
            if total == 0:
                raise TemplatePerceptionError(f"PDF '{path.name}' has zero pages.")
            target_pages = sorted({p for p in (pages or list(range(1, total + 1))) if 1 <= p <= total})
            sha = _sha256_file(path)
            pdir = self._pdf_dir(sha)
            (pdir / "pages").mkdir(parents=True, exist_ok=True)

            # Copy source PDF once inside cache dir so UI image viewer always works reliably.
            stored_pdf = pdir / "source.pdf"
            if not stored_pdf.exists():
                stored_pdf.write_bytes(path.read_bytes())

            missing_pages = [p for p in target_pages if not (pdir / "pages" / f"p{p:04d}.json").exists()]
            docling_map: dict[int, list[DetectedTableCandidate]] = {}
            if use_docling and missing_pages:
                docling_map = _docling_extract_tables(path, missing_pages)

            for pno in missing_pages:
                page = doc[pno - 1]
                width, height = float(page.rect.width), float(page.rect.height)
                raw_text = page.get_text("text") or ""
                lines = _extract_lines(page)
                captions, cap_regions = _extract_caption_regions(pno, lines, width, height)
                fitz_tables = _extract_fitz_tables(page, pno)
                docling_tables = docling_map.get(pno, [])

                # Prefer Docling tables when present, plus PyMuPDF ruled tables and caption-anchored regions.
                merged_tables = [*docling_tables, *fitz_tables, *cap_regions]
                perception = PagePerception(
                    page_number=pno,
                    width=width,
                    height=height,
                    raw_text=raw_text,
                    text_lines=lines,
                    table_captions=captions,
                    tables=merged_tables,
                    has_math_signal=_has_math_signal(raw_text),
                )
                (pdir / "pages" / f"p{pno:04d}.json").write_text(
                    perception.model_dump_json(indent=2), encoding="utf-8"
                )

            manifest_path = pdir / "manifest.json"
            existing_cached: set[int] = set()
            if manifest_path.exists():
                existing_cached.update(PdfManifest.model_validate_json(manifest_path.read_text("utf-8")).cached_pages)
            existing_cached.update(target_pages)
            manifest = PdfManifest(
                pdf_sha256=sha,
                filename=path.name,
                source_path=str(stored_pdf),
                total_pages=total,
                cached_pages=sorted(existing_cached),
            )
            manifest_path.write_text(manifest.model_dump_json(indent=2), encoding="utf-8")
            return sha

    def get_manifest(self, pdf_sha256: str) -> PdfManifest:
        path = self._pdf_dir(pdf_sha256) / "manifest.json"
        if not path.exists():
            raise TemplatePerceptionError(f"Unknown cached PDF sha: {pdf_sha256}")
        return PdfManifest.model_validate_json(path.read_text("utf-8"))

    def get_page(self, pdf_sha256: str, page_number: int) -> PagePerception:
        path = self._pdf_dir(pdf_sha256) / "pages" / f"p{page_number:04d}.json"
        if not path.exists():
            manifest = self.get_manifest(pdf_sha256)
            self.ingest_pdf(manifest.source_path, pages=[page_number], use_docling=False)
        return PagePerception.model_validate_json(path.read_text("utf-8"))

    def run_docling_for_page(self, pdf_sha256: str, page_number: int) -> list[DetectedTableCandidate]:
        """Run Docling lazily ONLY when an agent requests deep borderless table parsing on a page."""
        page = self.get_page(pdf_sha256, page_number)
        if any(t.detector == "docling" for t in page.tables):
            return [t for t in page.tables if t.detector == "docling"]
        manifest = self.get_manifest(pdf_sha256)
        found = _docling_extract_tables(Path(manifest.source_path), [page_number]).get(page_number, [])
        if found:
            page.tables = [*found, *page.tables]
            path = self._pdf_dir(pdf_sha256) / "pages" / f"p{page_number:04d}.json"
            path.write_text(page.model_dump_json(indent=2), encoding="utf-8")
        return found

    def render_crop_png(
        self,
        pdf_sha256: str,
        page_number: int,
        bbox: list[float] | None = None,
        dpi: int = 180,
        max_edge: int = 1400,
    ) -> bytes:
        manifest = self.get_manifest(pdf_sha256)
        with pymupdf.open(manifest.source_path) as doc:
            if not (1 <= page_number <= len(doc)):
                raise TemplatePerceptionError(f"Page {page_number} out of range (1..{len(doc)})")
            page = doc[page_number - 1]
            clip = _clamp_bbox(bbox, float(page.rect.width), float(page.rect.height))
            zoom = dpi / 72.0
            pix = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), clip=clip, alpha=False)
            return downscale_png_bytes(pix.tobytes("png"), max_edge=max_edge)
