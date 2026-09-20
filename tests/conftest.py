from pathlib import Path
import subprocess

import pytest

from ir_hw1.index import build_index, save_index
import shutil
from ir_hw1.corpus import import_folder
from ir_hw1.storage import load_documents
from ir_hw1.xml_parser import articles_in_xml, parse_article


@pytest.fixture
def synthetic():
    raw = (Path(__file__).parent / "fixtures/synthetic.xml").read_bytes()
    docs = {d.pmcid: d for d in map(parse_article, articles_in_xml(raw))}
    return docs, build_index(docs)


@pytest.fixture
def stored(tmp_path, synthetic):
    raw = tmp_path / "raw"
    raw.mkdir()
    (raw / "synthetic.xml").write_bytes((Path(__file__).parent / "fixtures/synthetic.xml").read_bytes())
    import_folder(raw, tmp_path)
    save_index(tmp_path, build_index(load_documents(tmp_path)))
    return tmp_path


@pytest.fixture(scope="session")
def real_corpus(tmp_path_factory):
    """Fixed real corpus in a test copy; never read/write the user's live snapshots."""
    root = Path(__file__).resolve().parents[1]
    target = tmp_path_factory.mktemp("fixed-real-corpus")
    (target / "raw").mkdir()
    ids = (root / "resources/demo_pmcids.txt").read_text().split()
    for pmcid in ids:
        source = root / "data/raw" / f"{pmcid}.xml"
        destination = target / "raw" / source.name
        if source.exists():
            shutil.copyfile(source, destination)
        else:
            # The personal library may have been purged. Read the committed demo
            # into this test-only directory; never restore the user's raw folder.
            result = subprocess.run(
                ["git", "show", f"ad8bf2b:data/raw/{pmcid}.xml"], cwd=root,
                capture_output=True, check=True,
            )
            destination.write_bytes(result.stdout)
    import_folder(target / "raw", target)
    save_index(target, build_index(load_documents(target)))
    return target
