"""Boolean matching kept separate for future classroom matching schemes."""
import re
from dataclasses import dataclass
from time import perf_counter

from .index import get_postings
from .preprocessing import query_terms
from .storage import doc_sort_key


@dataclass
class SearchResponse:
    document_ids: list[str]
    terms: list[str]
    missing_terms: list[str]
    elapsed_ms: float
    warning: str = ""
    stemming: bool = False


def search(index: dict, query: str, mode: str = "AND", *, stemming: bool = False) -> SearchResponse:
    start = perf_counter()
    if mode not in {"AND", "OR"}:
        raise ValueError("搜尋模式必須是 AND 或 OR")
    if len(query) > 2000:
        raise ValueError("查詢最多 2,000 個字元")
    terms = query_terms(query, stemming=stemming)
    warning = ""
    if re.search(r'\b(?:AND|OR|NOT)\b|[\"“”()]', query):
        warning = "不解析布林運算式、引號片語或括號；請以模式選單選 AND／OR。輸入內容仍按一般單詞處理。"
    postings = get_postings(index, stemming=stemming)
    missing = [t for t in terms if t not in postings]
    candidates = [set(postings.get(term, {})) for term in terms]
    result: set[str] = set()
    if candidates:
        if mode == "AND":
            candidates.sort(key=len)
            result = candidates[0].copy()
            for ids in candidates[1:]:
                result.intersection_update(ids)
                if not result:
                    break
        else:
            for ids in candidates:
                result.update(ids)
    return SearchResponse(sorted(result, key=doc_sort_key), terms, missing,
                          (perf_counter() - start) * 1000, warning, stemming)
