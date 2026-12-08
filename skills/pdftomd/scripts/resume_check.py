"""Compare recorded hashes with current files before resuming a conversion."""
import argparse
import hashlib
import json
from pathlib import Path


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def compare(record_path):
    record = json.loads(record_path.read_text("utf-8-sig"))
    root = record_path.parent.parent
    problems = []
    if not record["source"].get("file"):
        raise ValueError("Missing source file in record")
    for entry in [record["source"], *record["notes"], *record.get("visuals", [])]:
        if not entry.get("file") and not entry.get("sha256"):
            continue  # Planned item without an output yet
        path = root / entry["file"]
        if not path.is_file():
            problems.append(f"missing: {path}")
        elif not entry.get("sha256"):
            problems.append(f"unchecked: {path}")
        elif sha256(path) != entry["sha256"]:
            problems.append(f"changed: {path}")
    return problems


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("record", type=Path)
    issues = compare(parser.parse_args().record)
    print("\n".join(issues) if issues else "Recorded hashes match.")
    raise SystemExit(bool(issues))
