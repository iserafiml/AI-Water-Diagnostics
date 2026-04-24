"""
RAG knowledge base: multi-collection ChromaDB store.

Folder layout:
    data_sources/
        General/            ← always queried (product tables, universal references)
        Irrigation Water/
        Spray Tank Mixing/
        Post-Harvest Wash/
        CIP Industrial/
        Livestock/

Each subfolder maps to its own ChromaDB collection.
retrieve() queries General + the active scenario collection and merges results.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

_BASE    = Path(__file__).parent
_DB_DIR  = _BASE / "db"
_SOURCES = _BASE / "data_sources"

_CHUNK_SIZE    = 500
_CHUNK_OVERLAP = 80

# Display name → ChromaDB collection slug (must be valid collection names)
_COLLECTION_SLUGS: dict[str, str] = {
    "General":           "general",
    "Irrigation Water":  "irrigation_water",
    "Spray Tank Mixing": "spray_tank_mixing",
    "Post-Harvest Wash": "post_harvest_wash",
    "CIP / Industrial":  "cip_industrial",
    "Livestock":         "livestock",
}

_chroma_client = None
_embed_fn      = None
_collections: dict[str, object] = {}   # slug → collection object


# ---------------------------------------------------------------------------
# Lazy initialisation
# ---------------------------------------------------------------------------

def _init():
    global _chroma_client, _embed_fn
    if _chroma_client is not None:
        return
    import chromadb
    from chromadb.utils.embedding_functions import SentenceTransformerEmbeddingFunction
    _DB_DIR.mkdir(parents=True, exist_ok=True)
    _chroma_client = chromadb.PersistentClient(path=str(_DB_DIR))
    _embed_fn = SentenceTransformerEmbeddingFunction(model_name="all-MiniLM-L6-v2")


def _get_collection(scenario: str):
    """Get or create the ChromaDB collection for a scenario display name."""
    _init()
    slug = _COLLECTION_SLUGS.get(scenario, scenario.lower().replace(" ", "_"))
    if slug not in _collections:
        _collections[slug] = _chroma_client.get_or_create_collection(
            name=slug, embedding_function=_embed_fn
        )
    return _collections[slug]


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def ingest(scenario: str | None = None, progress_cb=None) -> int:
    """
    Index documents from data_sources/<scenario>/ subfolder(s).
    If scenario is None, index all known folders (General + all scenarios).
    Skips files whose MD5 hash hasn't changed since last index.
    Returns number of files newly processed.
    """
    _init()
    targets = list(_COLLECTION_SLUGS.keys()) if scenario is None else [scenario]
    processed = 0
    for sc in targets:
        folder = _SOURCES / sc
        folder.mkdir(parents=True, exist_ok=True)
        col = _get_collection(sc)
        files = (list(folder.glob("*.pdf"))  +
                 list(folder.glob("*.xlsx")) +
                 list(folder.glob("*.xls"))  +
                 list(folder.glob("*.csv")))
        for i, fp in enumerate(files):
            if progress_cb:
                progress_cb(i, len(files), f"[{sc}] {fp.name}")
            if _process_file(fp, col):
                processed += 1
    return processed


def retrieve(query: str, scenario: str = "Irrigation Water",
             n_results: int = 6) -> list[str]:
    """
    Query the General collection and the active scenario collection.
    Returns merged, deduplicated top-N relevant chunks.
    """
    _init()
    half = max(n_results // 2, 2)
    chunks: list[str] = []
    seen: set[str] = set()

    query_targets = ["General", scenario] if scenario != "General" else ["General"]
    for sc in query_targets:
        col = _get_collection(sc)
        count = col.count()
        if count == 0:
            continue
        n = min(half, count)
        res = col.query(query_texts=[query], n_results=n)
        for doc in (res["documents"][0] if res["documents"] else []):
            if doc not in seen:
                seen.add(doc)
                chunks.append(doc)

    return chunks[:n_results]


def doc_count(scenario: str | None = None) -> int:
    """
    Return number of distinct source files indexed.
    If scenario given, counts only that folder's collection.
    If None, counts across all collections.
    """
    _init()
    if scenario is not None:
        col = _get_collection(scenario)
        if col.count() == 0:
            return 0
        meta = col.get(include=["metadatas"])["metadatas"]
        return len({m.get("source", "") for m in meta})
    # All collections
    sources: set[str] = set()
    for sc in _COLLECTION_SLUGS:
        col = _get_collection(sc)
        if col.count() == 0:
            continue
        for m in col.get(include=["metadatas"])["metadatas"]:
            sources.add(m.get("source", ""))
    return len(sources)


def chunk_count(scenario: str | None = None) -> int:
    """Return total chunks for a scenario, or all collections if None."""
    _init()
    if scenario is not None:
        return _get_collection(scenario).count()
    return sum(_get_collection(sc).count() for sc in _COLLECTION_SLUGS)


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _file_hash(fp: Path) -> str:
    return hashlib.md5(fp.read_bytes()).hexdigest()


def _process_file(fp: Path, collection) -> bool:
    """Extract text, chunk, upsert into collection. Returns True if new/changed."""
    fhash = _file_hash(fp)
    doc_id_prefix = f"{fp.stem}_{fhash[:8]}"

    existing = collection.get(where={"file_hash": fhash})
    if existing["ids"]:
        return False

    old = collection.get(where={"source": fp.name})
    if old["ids"]:
        collection.delete(ids=old["ids"])

    text = _extract_text(fp)
    if not text.strip():
        return False

    chunks = _chunk(text)
    if not chunks:
        return False

    ids   = [f"{doc_id_prefix}_{i}" for i in range(len(chunks))]
    metas = [{"source": fp.name, "file_hash": fhash, "chunk": i}
             for i in range(len(chunks))]
    collection.upsert(documents=chunks, ids=ids, metadatas=metas)
    return True


def _extract_text(fp: Path) -> str:
    suffix = fp.suffix.lower()
    if suffix == ".pdf":
        return _pdf_text(fp)
    if suffix in (".xlsx", ".xls"):
        return _excel_text(fp)
    if suffix == ".csv":
        return fp.read_text(encoding="utf-8", errors="replace")
    return ""


def _pdf_text(fp: Path) -> str:
    try:
        import fitz
        doc = fitz.open(str(fp))
        parts = [page.get_text() for page in doc]
        doc.close()
        return "\n".join(parts)
    except Exception as exc:
        print(f"[knowledge_base] PDF read error {fp.name}: {exc}")
        return ""


def _excel_text(fp: Path) -> str:
    try:
        import pandas as pd
        xf = pd.ExcelFile(fp)
        parts = []
        for sheet in xf.sheet_names:
            df = xf.parse(sheet).fillna("")
            parts.append(f"[Sheet: {sheet}]\n{df.to_string(index=False)}")
        return "\n\n".join(parts)
    except Exception as exc:
        print(f"[knowledge_base] Excel read error {fp.name}: {exc}")
        return ""


def _chunk(text: str) -> list[str]:
    chunks, start = [], 0
    while start < len(text):
        end = start + _CHUNK_SIZE
        chunks.append(text[start:end].strip())
        start += _CHUNK_SIZE - _CHUNK_OVERLAP
    return [c for c in chunks if len(c) > 30]
