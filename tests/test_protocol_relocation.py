import hashlib
import json
import shutil
from zipfile import ZIP_DEFLATED, ZipFile

import pytest

from agent_boundary_lab.evaluation.provenance import ROOT, verify_historical


def test_v4_protocol_records_relocated_without_changing_bytes():
    manifest = json.loads((ROOT / "data/FREEZE_v4.json").read_text())
    records = ROOT / "reproducibility/protocols"
    with ZipFile(records / "v4-source.zip") as archive:
        assert archive.read("data/FREEZE_v4.json") == (ROOT / "data/FREEZE_v4.json").read_bytes()
        assert set(archive.namelist()) == set(manifest["sha256"]) | {"data/FREEZE_v4.json"}
        for name, expected in manifest["sha256"].items():
            assert hashlib.sha256(archive.read(name)).hexdigest() == expected
            if name.startswith("docs/"):
                assert (records / name.removeprefix("docs/")).read_bytes() == archive.read(name)


def test_historical_v4_source_tampering_is_rejected(tmp_path):
    shutil.copytree(ROOT / "data", tmp_path / "data")
    records = tmp_path / "reproducibility/protocols"
    shutil.copytree(ROOT / "reproducibility/protocols", records)
    with ZipFile(records / "v4-source.zip") as archive:
        files = {name: archive.read(name) for name in archive.namelist()}
    files["src/agent_boundary_lab/runtime/monitor.py"] = b"tampered"
    with ZipFile(records / "v4-source.zip", "w", ZIP_DEFLATED) as archive:
        for name, data in files.items():
            archive.writestr(name, data)
    with pytest.raises(ValueError, match="historical v4 integrity failure"):
        verify_historical(tmp_path)
