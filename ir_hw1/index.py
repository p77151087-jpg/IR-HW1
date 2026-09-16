"""Our inverted index: term -> doc ID -> tf + original block offsets."""
import json
from datetime import datetime, timezone
from pathlib import Path

from .models import Document
from .preprocessing import PORTER_PREPROCESSING, PREPROCESSING, stem_term, tokenize
from .sentence_splitter import SENTENCE_VERSION
from .storage import DEFAULT_DATA, StorageError, corpus_fingerprint, load_documents, write_json
from .xml_parser import PARSER_VERSION

INDEX_VERSION = 2


def build_index(documents: dict[str, Document]) -> dict:
    postings: dict = {}
    porter_postings: dict = {}
    for doc_id, document in documents.items():
        for block in document.blocks:
            for token in tokenize(block.text):
                for table, term in ((postings, token.term), (porter_postings, stem_term(token.term))):
                    posting = table.setdefault(term, {}).setdefault(doc_id, {"tf": 0, "locations": []})
                    posting["tf"] += 1
                    posting["locations"].append([block.id, token.start, token.end])
    return {"version": INDEX_VERSION, "preprocessing": PREPROCESSING.copy(), "parser": PARSER_VERSION,
            "porter_preprocessing": PORTER_PREPROCESSING.copy(), "porter_postings": porter_postings,
            "sentence_rules": SENTENCE_VERSION, "created_at": datetime.now(timezone.utc).isoformat(),
            "corpus_sha256": corpus_fingerprint(documents), "document_count": len(documents), "postings": postings}


def save_index(data_dir: Path, index: dict) -> None:
    write_json(data_dir / "index.json", index)


def get_postings(index: dict, *, stemming: bool = False) -> dict:
    """Select matching and highlighting data without changing the shared index."""
    if stemming and index.get("porter_preprocessing") != PORTER_PREPROCESSING:
        raise StorageError("Porter 索引設定不一致，請重新建立索引。")
    postings = index.get("porter_postings" if stemming else "postings")
    if not isinstance(postings, dict):
        raise StorageError("缺少搜尋索引或索引損壞，請重新建立索引。")
    return postings


def load_snapshot(data_dir: Path = DEFAULT_DATA) -> tuple[dict[str, Document], dict]:
    documents = load_documents(data_dir)
    if not documents:
        raise StorageError("尚無文章，請先下載或匯入 XML，再建立索引。")
    try:
        index = json.loads((data_dir / "index.json").read_text(encoding="utf-8"))
    except (FileNotFoundError, ValueError) as exc:
        raise StorageError("尚未建立索引或索引損壞，請執行 python -m ir_hw1.cli build。") from exc
    if not isinstance(index, dict):
        raise StorageError("索引格式損壞，請重新建立索引。")
    expected = (INDEX_VERSION, PREPROCESSING, PARSER_VERSION, SENTENCE_VERSION, corpus_fingerprint(documents), len(documents))
    observed = tuple(index.get(k) for k in ("version", "preprocessing", "parser", "sentence_rules", "corpus_sha256", "document_count"))
    if observed != expected or not isinstance(index.get("postings"), dict):
        raise StorageError("文章、前處理或索引版本不一致，請重新匯入並建索引。")
    get_postings(index, stemming=True)
    return documents, index
