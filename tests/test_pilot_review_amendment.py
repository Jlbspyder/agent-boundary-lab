import hashlib
import json
from zipfile import ZipFile

from agent_boundary_lab.evaluation.provenance import ROOT, verify_protocol


def test_pilot_review_successor_preserves_v7_and_formal_review():
    current = json.loads((ROOT / "data/FREEZE_v8.json").read_text())
    previous = json.loads((ROOT / "data/FREEZE_v7.json").read_text())
    assert verify_protocol()["protocol_version"] == "documentation-v11"
    with ZipFile(ROOT / "reproducibility/protocols/v8-source.zip") as archive:
        assert archive.read("data/FREEZE_v8.json") == (ROOT / "data/FREEZE_v8.json").read_bytes()
    assert current["confirmatory_review_requirements_changed"] is False
    assert current["automated_grading_version"] == "research-v3"
    assert current["comparative_pilot_executed_at_freeze"] is False
    with ZipFile(ROOT / "reproducibility/protocols/v7-source.zip") as archive:
        assert archive.read("data/FREEZE_v7.json") == (ROOT / "data/FREEZE_v7.json").read_bytes()
        for name, expected in previous["sha256"].items():
            assert hashlib.sha256(archive.read(name)).hexdigest() == expected
    unchanged = [
        "pyproject.toml", "uv.lock", "README.md",
        "src/agent_boundary_lab/evaluation/review.py",
        "src/agent_boundary_lab/evaluation/grader.py",
        "src/agent_boundary_lab/evaluation/metrics.py",
    ]
    unchanged += [name for name in previous["sha256"]
                  if name.startswith(("data/", "experiments/", "src/agent_boundary_lab/runtime/"))]
    for name in unchanged:
        assert current["sha256"][name] == previous["sha256"][name], name
