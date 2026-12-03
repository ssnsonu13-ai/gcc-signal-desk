#!/usr/bin/env python3
"""Mutate a throwaway demo feed for an automatic-update and recovery test."""
import argparse
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

SEED = Path(__file__).resolve().parent / "data" / "demo_records.json"
UPDATE = {
    "id": "demo-update-01",
    "company": "Copper Fern Risk",
    "city": "Bengaluru",
    "sector": "Banking, financial services & insurance",
    "role": "Data engineer",
    "observedOn": "2026-12-03",
    "sourceName": "Fictional controlled update",
    "sourceUrl": "/evidence/demo-update-01",
    "excerpt": "A simulated newly published listing adds a Bengaluru data engineer opening in portfolio risk."
}


def write_atomically(path, content):
    with NamedTemporaryFile(dir=path.parent, prefix=".feed-", delete=False, mode="w", encoding="utf-8") as stream:
        temp = Path(stream.name)
        stream.write(content)
    try:
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--file", required=True, type=Path, help="Path to a disposable copy of the demo JSON")
    parser.add_argument("action", choices=("add", "break", "reset"))
    args = parser.parse_args()
    path = args.file.resolve()
    if path == SEED:
        parser.error("Copy the bundled seed to a disposable path before changing it.")
    if args.action == "break":
        content = "{ this feed is temporarily malformed\n"
    elif args.action == "reset":
        content = SEED.read_text(encoding="utf-8")
    else:
        doc = json.loads(path.read_text(encoding="utf-8"))
        if any(item["id"] == UPDATE["id"] for item in doc["records"]):
            parser.error("The controlled update is already present. Reset first to replay it.")
        doc["records"].append(UPDATE)
        content = json.dumps(doc, ensure_ascii=False, indent=2) + "\n"
    write_atomically(path, content)
    print(f"{args.action}: {path}")


if __name__ == "__main__":
    main()
