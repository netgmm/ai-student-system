"""
RAG 知识库检索模块
- 基于 ChromaDB 实现本地向量存储和语义检索
- 支持文档上传：Excel（.xlsx/.xls）成绩表、PDF 试卷/规章制度、TXT/CSV 文本
- 文档自动分块（800 字符块 + 100 字符重叠）并使用 text-embedding-3-small 向量化
- 删除文件时同步清理向量索引
- 检索结果带文档来源和语义相似度分数
"""

import os
from pathlib import Path
from typing import Optional

import chromadb
from chromadb.utils import embedding_functions
from PyPDF2 import PdfReader
from openpyxl import load_workbook

from backend.config import settings

# 上传文件存储目录，位于项目根目录下的 data 文件夹
DATA_DIR = Path(__file__).parent.parent / "data"
DATA_DIR.mkdir(exist_ok=True)

# ChromaDB 中用于存储文档向量的集合名称
COLLECTION_NAME = "student_docs"

# 懒加载单例：ChromaDB 持久化客户端，首次调用 _get_client() 时初始化
_chroma_client: Optional[chromadb.PersistentClient] = None
# 懒加载单例：OpenAI 文本向量化函数，首次调用 _get_embedding_fn() 时初始化
_embedding_fn: Optional[embedding_functions.OpenAIEmbeddingFunction] = None


def _get_client():
    """获取 ChromaDB 持久化客户端（懒加载单例模式）"""
    global _chroma_client
    if _chroma_client is None:
        _chroma_client = chromadb.PersistentClient(
            path=str(DATA_DIR / "chroma_db"),
        )
    return _chroma_client


def _get_embedding_fn():
    """获取 OpenAI 文本向量化函数（懒加载单例模式），使用 text-embedding-3-small 模型"""
    global _embedding_fn
    if _embedding_fn is None:
        _embedding_fn = embedding_functions.OpenAIEmbeddingFunction(
            api_key=settings.OPENAI_API_KEY,
            api_base=settings.OPENAI_BASE_URL,
            model_name="text-embedding-3-small",
        )
    return _embedding_fn


def _get_collection():
    """获取或创建 ChromaDB 集合（懒加载单例模式），使用余弦相似度作为向量距离度量"""
    client = _get_client()
    ef = _get_embedding_fn()
    return client.get_or_create_collection(
        name=COLLECTION_NAME,
        embedding_function=ef,
        metadata={"hnsw:space": "cosine"},
    )


def get_uploaded_files() -> list[dict]:
    """列出 DATA_DIR 中已上传的文件，按扩展名过滤支持的文件类型，返回文件名和大小"""
    return [
        {"filename": f, "size": os.path.getsize(DATA_DIR / f)}
        for f in os.listdir(DATA_DIR)
        if f.endswith((".xlsx", ".xls", ".pdf", ".txt", ".csv"))
    ]


def delete_file(filename: str) -> bool:
    """删除指定文件：先从磁盘移除，再清理 ChromaDB 中对应的向量索引"""
    filepath = DATA_DIR / filename
    if filepath.exists():
        # 从磁盘删除文件
        os.remove(filepath)
        # 从向量数据库中删除该文件对应的所有分块
        collection = _get_collection()
        results = collection.get(where={"source": filename})
        if results["ids"]:
            collection.delete(ids=results["ids"])
        return True
    return False


def list_documents() -> list[dict]:
    """列出已入库的文档及其分块数，按 source 字段聚合统计每个文件的分块数量"""
    collection = _get_collection()
    count = collection.count()
    if count == 0:
        return []
    # 获取所有向量记录，按 source（文件名）聚合分块数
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
    """使用 openpyxl 读取 Excel 文件，遍历每个 Sheet，逐行拼接为文本"""
    wb = load_workbook(filepath, read_only=True, data_only=True)
    texts = []
    for sheet_name in wb.sheetnames:
        ws = wb[sheet_name]
        # 添加 Sheet 标题标记
        texts.append(f"## Sheet: {sheet_name}\n")
        rows_text = []
        # 逐行读取，将每行单元格用 " | " 连接
        for row in ws.iter_rows(values_only=True):
            row_str = " | ".join(str(c) if c is not None else "" for c in row)
            if row_str.strip():
                rows_text.append(row_str)
        texts.append("\n".join(rows_text))
    wb.close()
    return "\n\n".join(texts)


def _read_pdf(filepath: Path) -> str:
    """使用 PyPDF2 逐页提取 PDF 文本，非空页面添加页码标记"""
    reader = PdfReader(str(filepath))
    texts = []
    for i, page in enumerate(reader.pages):
        text = page.extract_text()
        if text and text.strip():
            texts.append(f"## Page {i+1}\n{text}")
    return "\n\n".join(texts)


def _read_txt(filepath: Path) -> str:
    """以 UTF-8 编码读取纯文本文件或 CSV 文件"""
    return filepath.read_text(encoding="utf-8")


def _chunk_text(text: str, chunk_size: int = 800, overlap: int = 100) -> list[str]:
    """
    使用滑动窗口将长文本切分为固定大小的分块
    chunk_size: 每块最大字符数，默认 800
    overlap: 相邻两块之间的重叠字符数，默认 100，保证语义连续性
    """
    if len(text) <= chunk_size:
        return [text]
    chunks = []
    start = 0
    while start < len(text):
        end = start + chunk_size
        chunks.append(text[start:end])
        # 下一块的起始位置回退 overlap 个字符，形成重叠
        start = end - overlap
    return chunks


def ingest_file(filename: str) -> dict:
    """
    文档入库完整流水线：
    1. 根据文件后缀选择对应的读取器解析文本
    2. 使用滑动窗口将文本切分为多个分块
    3. 删除该文件在 ChromaDB 中的旧索引（支持重复上传覆盖）
    4. 将新分块批量添加到 ChromaDB 向量数据库
    """
    filepath = DATA_DIR / filename
    if not filepath.exists():
        return {"success": False, "error": f"文件 {filename} 不存在"}

    # 根据文件后缀选择对应的读取器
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

    # 将完整文本切分为固定大小的分块
    chunks = _chunk_text(text)

    collection = _get_collection()

    # 删除该文件的旧索引，实现覆盖更新
    existing = collection.get(where={"source": filename})
    if existing["ids"]:
        collection.delete(ids=existing["ids"])

    # 为每个分块生成唯一 ID 并携带来源元数据
    ids = [f"{filename}_{i}" for i in range(len(chunks))]
    metadatas = [{"source": filename, "chunk_index": i} for i in range(len(chunks))]

    # 批量写入向量数据库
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
    """
    语义检索：将查询文本向量化后在 ChromaDB 中搜索最相似的分块
    将余弦距离转换为相似度分数（score = 1.0 - distance），分数越接近 1 表示越相关
    """
    collection = _get_collection()
    if collection.count() == 0:
        return []

    # 执行向量相似度查询
    results = collection.query(
        query_texts=[query],
        n_results=top_k,
    )

    # 将查询结果转换为结构化列表，包含内容、来源和相似度分数
    items = []
    if results["documents"] and results["documents"][0]:
        for i, doc in enumerate(results["documents"][0]):
            meta = results["metadatas"][0][i] if results["metadatas"] else {}
            dist = results["distances"][0][i] if results["distances"] else 0
            items.append({
                "content": doc,
                "source": meta.get("source", "unknown"),
                # 余弦距离转相似度：distance ∈ [0, 2]，相似度 = 1 - distance
                "score": round(1.0 - dist, 4) if dist else 1.0,
            })
    return items
