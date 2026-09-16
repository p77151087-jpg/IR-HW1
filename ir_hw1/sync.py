"""Synchronize local raw XML on app startup/rerun; never fetch from the network."""
import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path

from filelock import FileLock

from .corpus import import_bytes, utc_now
from .index import build_index, load_snapshot, save_index
from .preprocessing import PREPROCESSING
from .sentence_splitter import SENTENCE_VERSION
from .storage import StorageError, append_manifest, load_documents, read_manifest, write_json
from .xml_parser import MAX_XML_BYTES, PARSER_VERSION

SUCCESS = {"imported", "updated", "duplicate"}


@dataclass
class SyncResult:
    imported: int = 0
    updated: int = 0
    rebuilt: bool = False
    errors: list[str] = field(default_factory=list)


def _read_json(path: Path) -> dict:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
        return value if isinstance(value, dict) else {}
    except (FileNotFoundError, ValueError):
        return {}


def sync_raw_folder(data_dir: Path) -> SyncResult:
    """Import changed files, retaining good documents and unchanged failure records.

    Deleting XML does not delete saved articles. When several changed files have
    the same PMCID, the last filename in lexical order wins, as in import_folder.
    A shared writer lock covers import, index publication and sync-state write.
    """
    raw_dir = data_dir / "raw"
    raw_dir.mkdir(parents=True, exist_ok=True)
    with FileLock(str(data_dir / ".writer.lock"), timeout=0):
        result = SyncResult()
        documents = load_documents(data_dir)
        state_path = data_dir / "raw_sync_state.json"
        state = _read_json(state_path)
        old_index = _read_json(data_dir / "index.json")
        policy = {"parser": PARSER_VERSION, "sentence_rules": SENTENCE_VERSION,
                  "preprocessing": PREPROCESSING}
        previous_policy = state.get("policy") or {k: old_index.get(k) for k in policy}
        force_reparse = bool(documents) and previous_policy != policy
        previous_files = state.get("files", {})
        if not isinstance(previous_files, dict):
            previous_files = {}
        manifest = read_manifest(data_dir)
        known: dict[str, list[dict]] = {}
        for record in manifest:
            known.setdefault(record.get("raw_path", ""), []).append(record)

        paths = sorted(p for p in raw_dir.iterdir() if p.is_file() and p.suffix.lower() == ".xml")
        files = {}
        reparsed_ids = set()
        for path in paths:
            relative = path.relative_to(data_dir).as_posix()
            entry = previous_files.get(relative, {})
            if not isinstance(entry, dict):
                entry = {}
            try:
                # Bound the actual read, including a file that grows while copying.
                with path.open("rb") as stream:
                    raw = stream.read(MAX_XML_BYTES + 1)
                if len(raw) > MAX_XML_BYTES:
                    raise ValueError("XML 超過 25 MiB 上限")
                sha = hashlib.sha256(raw).hexdigest()
            except (OSError, ValueError) as exc:
                # A temporarily unreadable file is retried on the next rerun.
                if entry.get("read_error") != str(exc):
                    record = {"pmcid": "", "raw_path": relative, "source_url": path.resolve().as_uri(),
                              "acquired_at": utc_now(), "status": "failed", "reason": str(exc),
                              "license": "", "license_url": ""}
                    append_manifest(data_dir, record)
                    entry = {"read_error": str(exc), "records": [record]}
                files[relative] = entry
                result.errors.append(f"{path.name}：{exc}")
                continue

            records = entry.get("records", [])
            valid_records = isinstance(records, list) and bool(records) and all(
                isinstance(r, dict) and r.get("status") in SUCCESS | {"failed"} for r in records)
            unchanged = (not force_reparse and entry.get("sha256") == sha and valid_records
                         and all(r.get("pmcid") in documents for r in records if r["status"] in SUCCESS))

            # Bootstrap an existing, versioned corpus without logging 15 duplicate
            # imports merely because the app gained automatic synchronization.
            if not unchanged and not force_reparse and relative not in previous_files:
                same = [r for r in known.get(relative, []) if r.get("sha256") == sha]
                latest = {r.get("pmcid", ""): r for r in same}
                if latest and all(r.get("status") in SUCCESS and pmcid in documents
                                  and documents[pmcid].sha256 == sha for pmcid, r in latest.items()):
                    records = list(latest.values())
                    unchanged = True

            if not unchanged:
                origin = next((r for r in reversed(known.get(relative, []))
                               if r.get("sha256") == sha and r.get("status") in SUCCESS), {})
                records = import_bytes(raw, data_dir, origin.get("source_url", path.resolve().as_uri()),
                                       relative, origin.get("acquired_at"))
                result.imported += sum(r["status"] == "imported" for r in records)
                result.updated += sum(r["status"] == "updated" for r in records)
                reparsed_ids.update(r["pmcid"] for r in records if r["status"] in SUCCESS)
            files[relative] = {"sha256": sha, "records": records}
            result.errors.extend(f"{path.name}：{r['reason']}" for r in records if r["status"] == "failed")

        if force_reparse and set(documents) - reparsed_ids:
            raise StorageError("解析規則已變更，但部分文章缺少可用原始 XML；請放回 data/raw 後重新整理。")
        documents = load_documents(data_dir)
        if documents:
            try:
                load_snapshot(data_dir)
            except StorageError:
                save_index(data_dir, build_index(documents))
                result.rebuilt = True
        new_state = {"policy": policy, "files": files}
        if new_state != state:
            write_json(state_path, new_state)
        return result
