"""Reproducible real-corpus scan oracle, body-only evidence and timings."""
import hashlib
import json
import platform
import statistics
import subprocess
import sys
from pathlib import Path
from time import perf_counter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ir_hw1.corpus import reusable_license
from ir_hw1.index import build_index, load_snapshot
from ir_hw1.preprocessing import query_terms, tokenize
from ir_hw1.search import search
from ir_hw1.snippets import make_snippets
from ir_hw1.storage import DEFAULT_DATA, corpus_fingerprint, json_bytes, write_json
from ir_hw1.xml_parser import articles_in_xml, parse_article

QUERIES = ["cancer", "treatment", "cancer treatment", "hiv", "antiretroviral therapy",
           "patients", "infection", "clinical", "immune", "cells", "virus", "health",
           "study", "risk", "covid-19", "3.5", "mitochondria", "dna", "age", "mortality",
           "nonexistentxyz", "cancer nonexistentxyz", "CANCER cancer", "...", ""]


def main():
    start = perf_counter()
    documents, index = load_snapshot()
    initial_load_ms = (perf_counter() - start) * 1000
    assert 10 <= len(documents) <= 20, len(documents)
    raw_sizes = {}
    for doc in documents.values():
        raw = (DEFAULT_DATA / doc.raw_path).read_bytes()
        assert hashlib.sha256(raw).hexdigest() == doc.sha256
        parsed = next(d for d in map(parse_article, articles_in_xml(raw)) if d.pmcid == doc.pmcid)
        assert parsed.blocks == doc.blocks and parsed.statistics == doc.statistics
        assert reusable_license(doc) and doc.acquired_at and doc.source_url.startswith("https://pmc.ncbi.nlm.nih.gov/")
        raw_sizes[doc.raw_path] = len(raw)
    term_sets = {key: {t.term for b in doc.blocks for t in tokenize(b.text)} for key, doc in documents.items()}
    query_results, timings = [], []
    for query in QUERIES:
        terms = set(query_terms(query))
        for mode in ["AND", "OR"]:
            expected = {key for key, values in term_sets.items() if terms and
                        (terms <= values if mode == "AND" else bool(terms & values))}
            response = search(index, query, mode)
            assert set(response.document_ids) == expected, (query, mode)
            query_results.append({"query": query, "mode": mode, "matches": response.document_ids})
            for _ in range(20):
                timings.append(search(index, query, mode).elapsed_ms)
    body_evidence = []
    # A corpus-wide body-only word, absent from EVERY title and abstract.
    all_front = {t.term for doc in documents.values() for b in doc.blocks
                 if b.kind in {"title", "abstract"} or b.section.startswith("摘要") for t in tokenize(b.text)}
    for key, doc in documents.items():
        for block in doc.blocks:
            if block.kind != "body":
                continue
            eligible = [t for t in tokenize(block.text) if t.term.isalpha() and len(t.term) >= 9
                        and t.term not in all_front and len(index["postings"][t.term]) == 1]
            if eligible:
                token = eligible[0]
                assert search(index, token.term).document_ids == [key]
                body_evidence.append({"pmcid": key, "term": token.term, "block": block.id,
                                      "section": block.section, "offset": [token.start, token.end],
                                      "snippet": make_snippets(doc, index, [token.term])[0]})
                break
    assert body_evidence
    start = perf_counter()
    rebuilt = build_index(documents)
    build_seconds = perf_counter() - start
    assert rebuilt["postings"] == index["postings"]
    # Cold Python process startup, parse and integrity checking, not disk-cache eviction.
    fresh_loads = []
    for _ in range(3):
        result = subprocess.run([sys.executable, "-c", "from time import perf_counter; t=perf_counter(); from ir_hw1.index import load_snapshot; d,i=load_snapshot(); print((perf_counter()-t)*1000)"],
                                cwd=ROOT, check=True, capture_output=True, text=True)
        fresh_loads.append(float(result.stdout.strip()))
    result = {"kind": "real_pmc_corpus", "environment": {"python": sys.version, "platform": platform.platform(), "processor": platform.processor()},
              "documents": len(documents), "corpus_sha256": corpus_fingerprint(documents), "raw_bytes": sum(raw_sizes.values()),
              "index_bytes": (DEFAULT_DATA / "index.json").stat().st_size, "terms": len(index["postings"]),
              "total_words": sum(d.statistics["words"] for d in documents.values()),
              "total_sentences": sum(d.statistics["sentences"] for d in documents.values()),
              "build_seconds": build_seconds, "initial_load_ms": initial_load_ms,
              "fresh_process_load_ms": fresh_loads, "fresh_process_note": "Includes imports; filesystem cache not flushed.",
              "warm_query_median_ms": statistics.median(timings), "warm_query_p95_ms": sorted(timings)[int(len(timings) * .95) - 1],
              "warm_query_samples": len(timings), "oracle_checks": len(query_results),
              "body_only": body_evidence, "queries": query_results}
    write_json(ROOT / "reports/verification.json", result)
    write_json(ROOT / "reports/corpus_inventory.json", [{"pmcid": d.pmcid, "title": d.title, "license": d.license,
        "license_url": d.license_url, "source_url": d.source_url, "acquired_at": d.acquired_at,
        "raw_path": d.raw_path, "sha256": d.sha256, "statistics": {k:v for k,v in d.statistics.items() if k != "blocks"}} for d in documents.values()])
    (ROOT / "resources").mkdir(exist_ok=True)
    (ROOT / "resources/demo_pmcids.txt").write_text("\n".join(documents) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in result.items() if k not in {"queries", "body_only"}}, indent=2))
    print("BODY_ONLY:", json.dumps(body_evidence[:2], ensure_ascii=False))


if __name__ == "__main__":
    main()
