import os
from pathlib import Path
from typing import Optional

import chromadb
from chromadb.utils import embedding_functions
from PyPDF2 import PdfReader
from openpyxl import load_workbook

from backend.config import settings

DATA_DIR = Path(__file__).parent.parent / "data"
DATA_DIR.mkdir(exist_ok=True)

COLLECTION_NAME = "student_docs"

_chroma_client: Optional[chromadb.PersistentClient] = None
_embedding_fn: Optional[embedding_functions.OpenAIEmbeddingFunction] = None


def _get_client():
    global _chroma_client
    if _chroma_client is None:
        _chroma_client = chromadb.PersistentClient(
            path=str(DATA_DIR / "chroma_db"),
        )
    return _chroma_client


def _get_embedding_fn():
    global _embedding_fn
    if _embedding_fn is None:
        _embedding_fn = embedding_functions.OpenAIEmbeddingFunction(
            api_key=settings.OPENAI_API_KEY,
            api_base=settings.OPENAI_BASE_URL,
            model_name="text-embedding-3-small",
        )
    return _embedding_fn


def _get_collection():
    client = _get_client()
    ef = _get_embedding_fn()
    return client.get_or_create_collection(
        name=COLLECTION_NAME,
        embedding_function=ef,
        metadata={"hnsw:space": "cosine"},
    )


def get_uploaded_files() -> list[dict]:
    return [
        {"filename": f, "size": os.path.getsize(DATA_DIR / f)}
        for f in os.listdir(DATA_DIR)
        if f.endswith((".xlsx", ".xls", ".pdf", ".txt", ".csv"))
    ]


def delete_file(filename: str) -> bool:
    filepath = DATA_DIR / filename
    if filepath.exists():
        os.remove(filepath)
        collection = _get_collection()
        results = collection.get(where={"source": filename})
        if results["ids"]:
            collection.delete(ids=results["ids"])
        return True
    return False


def list_documents() -> list[dict]:
    collection = _get_collection()
    count = collection.count()
    if count == 0:
        return []
    results = collection.get()
    files = {}
    for i, meta in enumerate(results.get("metadatas", [])):
        if meta is None:
            continue
        src = meta.get("source", "unknown")
        if src not in files:
            files[src] = {"filename": src, "chunks": 0}
        files[src]["chunks"] += 1
    return list(files.values())


def _read_excel(filepath: Path) -> str:
    wb = load_workbook(filepath, read_only=True, data_only=True)
    texts = []
    for sheet_name in wb.sheetnames:
        ws = wb[sheet_name]
        texts.append(f"## Sheet: {sheet_name}\n")
        rows_text = []
        for row in ws.iter_rows(values_only=True):
            row_str = " | ".join(str(c) if c is not None else "" for c in row)
            if row_str.strip():
                rows_text.append(row_str)
        texts.append("\n".join(rows_text))
    wb.close()
    return "\n\n".join(texts)


def _read_pdf(filepath: Path) -> str:
    reader = PdfReader(str(filepath))
    texts = []
    for i, page in enumerate(reader.pages):
        text = page.extract_text()
        if text and text.strip():
            texts.append(f"## Page {i+1}\n{text}")
    return "\n\n".join(texts)


def _read_txt(filepath: Path) -> str:
    return filepath.read_text(encoding="utf-8")


def _chunk_text(text: str, chunk_size: int = 800, overlap: int = 100) -> list[str]:
    if len(text) <= chunk_size:
        return [text]
    chunks = []
    start = 0
    while start < len(text):
        end = start + chunk_size
        chunks.append(text[start:end])
        start = end - overlap
    return chunks


def ingest_file(filename: str) -> dict:
    filepath = DATA_DIR / filename
    if not filepath.exists():
        return {"success": False, "error": f"文件 {filename} 不存在"}

    suffix = filepath.suffix.lower()
    if suffix in (".xlsx", ".xls"):
        text = _read_excel(filepath)
    elif suffix == ".pdf":
        text = _read_pdf(filepath)
    elif suffix in (".txt", ".csv"):
        text = _read_txt(filepath)
    else:
        return {"success": False, "error": f"不支持的文件格式：{suffix}"}

    if not text.strip():
        return {"success": False, "error": "文件内容为空"}

    chunks = _chunk_text(text)

    collection = _get_collection()

    existing = collection.get(where={"source": filename})
    if existing["ids"]:
        collection.delete(ids=existing["ids"])

    ids = [f"{filename}_{i}" for i in range(len(chunks))]
    metadatas = [{"source": filename, "chunk_index": i} for i in range(len(chunks))]

    collection.add(
        ids=ids,
        documents=chunks,
        metadatas=metadatas,
    )

    return {
        "success": True,
        "filename": filename,
        "chunks": len(chunks),
        "total_chars": len(text),
    }


def search(query: str, top_k: int = 5) -> list[dict]:
    collection = _get_collection()
    if collection.count() == 0:
        return []

    results = collection.query(
        query_texts=[query],
        n_results=top_k,
    )

    items = []
    if results["documents"] and results["documents"][0]:
        for i, doc in enumerate(results["documents"][0]):
            meta = results["metadatas"][0][i] if results["metadatas"] else {}
            dist = results["distances"][0][i] if results["distances"] else 0
            items.append({
                "content": doc,
                "source": meta.get("source", "unknown"),
                "score": round(1.0 - dist, 4) if dist else 1.0,
            })
    return items
