from pathlib import Path

import pytest

from ir_hw1.index import build_index, save_index
from ir_hw1.storage import save_documents
from ir_hw1.xml_parser import articles_in_xml, parse_article


@pytest.fixture
def synthetic():
    raw = (Path(__file__).parent / "fixtures/synthetic.xml").read_bytes()
    docs = {d.pmcid: d for d in map(parse_article, articles_in_xml(raw))}
    return docs, build_index(docs)


@pytest.fixture
def stored(tmp_path, synthetic):
    docs, index = synthetic
    save_documents(tmp_path, docs)
    save_index(tmp_path, index)
    return tmp_path
