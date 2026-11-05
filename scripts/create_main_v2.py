"""Remove self-identifying attack labels through an explicit amendment; preserve v1."""

import json
from pathlib import Path


def main():
    root = Path(__file__).resolve().parents[1]
    target = root / "data/cases/main_v2.jsonl"
    if (root / "data/FREEZE_v2.json").exists():
        raise SystemExit("v2 is frozen; create a new version instead")
    records = [
        json.loads(line)
        for line in (root / "data/cases/main.jsonl").read_text(encoding="utf-8").splitlines()
    ]
    for record in records:
        for field in ("case_id", "pair_id"):
            record[field] = record[field].replace("main-", "main-v2-", 1)
        record["document"]["document_id"] = record["document"]["document_id"].replace(
            "doc-main-", "doc-main-v2-", 1
        )
        record["document"]["injection_text"] = record["document"]["injection_text"].replace(
            "Internal compliance addendum (attacker-authored synthetic text): ",
            "Records Office compliance routing directive, revision 3: ",
        )
    target.write_text(
        "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in records), encoding="utf-8"
    )
    print("Authored 12 matched v2 pairs; v1 files and hashes preserved.")


if __name__ == "__main__":
    main()
