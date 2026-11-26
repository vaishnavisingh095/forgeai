"""
ForgeAI – Document loader and chunker.

Loads documents from a folder, extracts text, and splits them into
overlapping chunks suitable for retrieval.

Supported formats:
  - PDF  (via pdfplumber)
  - CSV  (via pandas — stringified)
  - TXT  (plain text)
  - MD   (Markdown, treated as plain text)
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Optional

from rich.console import Console
from rich.progress import Progress, SpinnerColumn, TextColumn

from forgeai.config import get_retrieval_defaults
from forgeai.models import Chunk, DocType, Document

console = Console(stderr=True)

# ── Format-specific extractors ────────────────────────────

def _extract_pdf(path: Path) -> str:
    """Extract text from a PDF file using pdfplumber."""
    try:
        import pdfplumber
    except ImportError:
        console.print("[red]pdfplumber not installed – skipping PDF.[/]")
        return ""
    text_parts: list[str] = []
    try:
        with pdfplumber.open(path) as pdf:
            for page in pdf.pages:
                page_text = page.extract_text()
                if page_text:
                    text_parts.append(page_text)
    except Exception as exc:
        console.print(f"[red]Error reading PDF {path.name}: {exc}[/]")
    return "\n\n".join(text_parts)


def _extract_csv(path: Path) -> str:
    """Convert a CSV file to a readable string representation."""
    try:
        import pandas as pd
    except ImportError:
        console.print("[red]pandas not installed – skipping CSV.[/]")
        return ""
    try:
        df = pd.read_csv(path)
        return df.to_string(index=False)
    except Exception as exc:
        console.print(f"[red]Error reading CSV {path.name}: {exc}[/]")
        return ""


def _extract_text(path: Path) -> str:
    """Read a plain-text or Markdown file."""
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except Exception as exc:
        console.print(f"[red]Error reading {path.name}: {exc}[/]")
        return ""


_EXTRACTORS = {
    DocType.PDF: _extract_pdf,
    DocType.CSV: _extract_csv,
    DocType.TXT: _extract_text,
    DocType.MD: _extract_text,
}

_EXTENSION_MAP: dict[str, DocType] = {
    ".pdf": DocType.PDF,
    ".csv": DocType.CSV,
    ".txt": DocType.TXT,
    ".md": DocType.MD,
}


# ── Chunking ──────────────────────────────────────────────

def _estimate_tokens(text: str) -> int:
    """Rough token count — 1 token ≈ 4 characters."""
    return max(1, len(text) // 4)


def chunk_text(
    text: str,
    *,
    target_tokens: int = 500,
    overlap_tokens: int = 50,
) -> list[Chunk]:
    """Split *text* into overlapping chunks of approximately *target_tokens*.

    Strategy:
      1. Split on double-newlines (paragraph boundaries).
      2. Accumulate paragraphs until the target is reached.
      3. Roll back by *overlap_tokens* worth of characters for the next chunk.

    Parameters
    ----------
    text : str
        The full document text.
    target_tokens : int
        Desired chunk size in approximate tokens.
    overlap_tokens : int
        How many tokens of overlap between successive chunks.

    Returns
    -------
    list[Chunk]
        Ordered list of chunks.
    """
    if not text.strip():
        return []

    target_chars = target_tokens * 4
    overlap_chars = overlap_tokens * 4

    # Split into paragraphs, keeping non-empty ones
    paragraphs = [p.strip() for p in text.split("\n\n") if p.strip()]

    chunks: list[Chunk] = []
    current_parts: list[str] = []
    current_len = 0

    for para in paragraphs:
        para_len = len(para)

        # If a single paragraph exceeds target, force-split it
        if para_len > target_chars and not current_parts:
            # Hard-split long paragraphs at sentence or word boundaries
            start = 0
            while start < para_len:
                end = min(start + target_chars, para_len)
                segment = para[start:end]
                chunks.append(Chunk(
                    index=len(chunks),
                    text=segment,
                    token_estimate=_estimate_tokens(segment),
                ))
                start = end - overlap_chars if end < para_len else end
            continue

        if current_len + para_len > target_chars and current_parts:
            # Flush current chunk
            chunk_text_str = "\n\n".join(current_parts)
            chunks.append(Chunk(
                index=len(chunks),
                text=chunk_text_str,
                token_estimate=_estimate_tokens(chunk_text_str),
            ))

            # Build overlap: take trailing text from last chunk
            overlap_text = chunk_text_str[-overlap_chars:] if overlap_chars > 0 else ""
            current_parts = [overlap_text] if overlap_text else []
            current_len = len(overlap_text)

        current_parts.append(para)
        current_len += para_len

    # Flush remaining
    if current_parts:
        chunk_text_str = "\n\n".join(current_parts)
        chunks.append(Chunk(
            index=len(chunks),
            text=chunk_text_str,
            token_estimate=_estimate_tokens(chunk_text_str),
        ))

    return chunks


# ── Public API ────────────────────────────────────────────

def load_document(path: Path) -> Optional[Document]:
    """Load a single file and return a chunked :class:`Document`.

    Returns ``None`` for unsupported file types.
    """
    ext = path.suffix.lower()
    doc_type = _EXTENSION_MAP.get(ext)
    if doc_type is None:
        return None

    extractor = _EXTRACTORS[doc_type]
    content = extractor(path)
    if not content:
        return None

    defaults = get_retrieval_defaults()
    chunks = chunk_text(
        content,
        target_tokens=defaults.default_chunk_size,
        overlap_tokens=defaults.default_chunk_overlap,
    )

    return Document(
        name=path.name,
        content=content,
        doc_type=doc_type,
        chunks=chunks,
    )


def load_documents(folder: str | Path) -> list[Document]:
    """Load all supported documents from *folder* (non-recursive).

    Parameters
    ----------
    folder : str | Path
        Directory containing the source documents.

    Returns
    -------
    list[Document]
        Successfully loaded and chunked documents.
    """
    folder = Path(folder)
    if not folder.is_dir():
        console.print(f"[red]Document folder not found: {folder}[/]")
        return []

    files = sorted(
        f for f in folder.iterdir()
        if f.is_file() and f.suffix.lower() in _EXTENSION_MAP
    )

    if not files:
        console.print(f"[yellow]No supported documents found in {folder}[/]")
        return []

    documents: list[Document] = []

    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        console=console,
    ) as progress:
        task = progress.add_task("Loading documents…", total=len(files))
        for file_path in files:
            progress.update(task, description=f"Loading {file_path.name}…")
            doc = load_document(file_path)
            if doc is not None:
                documents.append(doc)
            progress.advance(task)

    console.print(
        f"[green]✓ Loaded {len(documents)} document(s) "
        f"({sum(len(d.chunks) for d in documents)} chunks total)[/]"
    )
    return documents


# Backwards-compatible alias
load_folder = load_documents
