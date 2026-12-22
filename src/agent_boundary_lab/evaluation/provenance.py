"""Byte-level protocol verification and independently inspectable run bindings."""

import hashlib
import json
from pathlib import Path
from zipfile import ZipFile

from ..config import digest

PROTOCOL_VERSION = "documentation-v11"
PROTOCOL_MANIFEST = "data/FREEZE_v11.json"
PROTOCOL_RECORDS = "reproducibility/protocols"
ROOT = Path(__file__).resolve().parents[3]


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify_historical(root: Path = ROOT) -> dict:
    records = root / PROTOCOL_RECORDS
    index = json.loads((records / "protocol-history/index.json").read_text(encoding="utf-8"))
    for version in ("v1", "v2"):
        manifest = json.loads((root / f"data/FREEZE_{version}.json").read_text(encoding="utf-8"))
        for name, expected in manifest["sha256"].items():
            entry = index[f"{version}:{name}"]
            # The index is preserved byte-for-byte with its original logical paths.
            if not entry["archive"].startswith("docs/protocol-history/"):
                raise ValueError("invalid historical archive path")
            archived_path = records / entry["archive"].removeprefix("docs/")
            if entry["sha256"] != expected or sha256(archived_path) != expected:
                raise ValueError(f"historical protocol integrity failure: {version}:{name}")
    previous = json.loads((root / "data/FREEZE_v3.json").read_text(encoding="utf-8"))
    archived = records / "protocol-history/v3"
    if sha256(root / "data/FREEZE_v3.json") != sha256(archived / "FREEZE_v3.json"):
        raise ValueError("historical v3 manifest was changed")
    for name, expected in previous["sha256"].items():
        if sha256(archived / name) != expected:
            raise ValueError(f"historical v3 integrity failure: {name}")
    # Retain complete predecessor source and original logical layouts for old runs.
    for version in (4, 5, 6, 7, 8, 9, 10):
        manifest_name = f"data/FREEZE_v{version}.json"
        with ZipFile(records / f"v{version}-source.zip") as archive:
            original = archive.read(manifest_name)
            if original != (root / manifest_name).read_bytes():
                raise ValueError(f"historical v{version} manifest was changed")
            for name, expected in json.loads(original)["sha256"].items():
                if hashlib.sha256(archive.read(name)).hexdigest() != expected:
                    raise ValueError(f"historical v{version} integrity failure: {name}")
    return {"historical_protocols": "v1/v2/v3/v4/v5/v6/v7/v8/v9/v10 verified against preserved originals"}


def verify_protocol(root: Path = ROOT) -> dict:
    verify_historical(root)
    path = root / PROTOCOL_MANIFEST
    manifest = json.loads(path.read_text(encoding="utf-8"))
    if manifest["version"] != PROTOCOL_VERSION:
        raise ValueError("unsupported protocol version")
    for name, expected in manifest["sha256"].items():
        if sha256(root / name) != expected:
            raise ValueError(f"protocol integrity failure: {name}; create an explicit amendment")
    required = {p.relative_to(root).as_posix() for p in (root / "src").rglob("*.py")}
    required |= {"uv.lock", "pyproject.toml", "README.md"}
    required |= {p.relative_to(root).as_posix() for p in
                 (root / PROTOCOL_RECORDS).rglob("*") if p.is_file()}
    required |= {f"data/FREEZE_v{n}.json" for n in range(1, 11)}
    required |= {p.relative_to(root).as_posix() for p in
                 (root / "experiments/schedules").glob("*.json")}
    required |= {p.relative_to(root).as_posix() for p in (root / "experiments").glob("*.json")}
    required |= {p.relative_to(root).as_posix() for folder in ("tests", "scripts")
                 for p in (root / folder).glob("*.py")}
    required |= {p.relative_to(root).as_posix() for p in (root / "data/cases").glob("*.jsonl")}
    if not required.issubset(manifest["sha256"]):
        raise ValueError("protocol manifest omits required source/data/configuration files")
    if any(name.startswith("docs/") for name in manifest["sha256"]):
        raise ValueError("active protocol depends on ignored documentation")
    if manifest.get("predecessor_sha256") != sha256(root / "data/FREEZE_v10.json"):
        raise ValueError("protocol predecessor mismatch")
    return {"protocol_version": PROTOCOL_VERSION, "protocol_hash": sha256(path),
            "protocol_manifest": PROTOCOL_MANIFEST}


def source_binding(root: Path = ROOT) -> dict:
    paths = sorted((root / "src").rglob("*.py"))
    return {p.relative_to(root).as_posix(): sha256(p) for p in paths}


def verify_run_artifacts(folder: Path) -> tuple[dict, dict]:
    metadata = json.loads((folder / "metadata.json").read_text(encoding="utf-8"))
    schedule = json.loads((folder / "schedule.json").read_text(encoding="utf-8"))
    payload = metadata["identity_payload"]
    binding = metadata["binding"]
    if digest(payload) != metadata["experiment_hash"] or payload["binding"] != binding or \
            digest(schedule["cells"]) != binding["schedule_hash"] or \
            schedule["schedule_hash"] != binding["schedule_hash"] or \
            metadata["schedule_hash"] != binding["schedule_hash"] or \
            schedule["seed"] != payload["config"]["schedule_seed"] or \
            metadata["dataset_hash"] != payload["dataset"]:
        raise ValueError("experiment manifest/schedule binding mismatch")
    if metadata["protocol_version"] != binding["protocol_version"] or \
            metadata["grading_version"] != binding["grading_version"]:
        raise ValueError("experiment protocol/grading mismatch")
    for key in ("provider", "model", "config", "variants", "repeats", "provider_metadata",
                "base_prompt", "boundary_prompt", "code_hash"):
        if metadata[key] != payload[key]:
            raise ValueError(f"experiment metadata differs from identity payload: {key}")
    with ZipFile(folder / "source_snapshot.zip") as archive:
        manifest_path = binding.get("protocol_manifest", "data/FREEZE_v3.json")
        expected = {**binding["source_files"], "dataset.jsonl": binding["dataset_file_hash"],
                    "uv.lock": binding["dependency_lock_hash"],
                    manifest_path: binding["protocol_hash"]}
        for name, checksum in expected.items():
            if hashlib.sha256(archive.read(name)).hexdigest() != checksum:
                raise ValueError(f"source snapshot mismatch: {name}")
        frozen = json.loads(archive.read(manifest_path))
        for name, checksum in frozen["sha256"].items():
            if hashlib.sha256(archive.read(name)).hexdigest() != checksum:
                raise ValueError(f"frozen snapshot mismatch: {name}")
    return metadata, schedule
