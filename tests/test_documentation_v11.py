import json
from zipfile import ZipFile

from agent_boundary_lab.evaluation.provenance import ROOT, sha256, verify_protocol


def test_documentation_successor_preserves_v10_experimental_inputs():
    old = json.loads((ROOT / "data/FREEZE_v10.json").read_text())
    new = json.loads((ROOT / "data/FREEZE_v11.json").read_text())
    allowed = {
        "README.md", "src/agent_boundary_lab/evaluation/provenance.py",
        "src/agent_boundary_lab/evaluation/exploratory_review.py",
        "tests/test_phase3b_preparation.py", "tests/test_phase3b_exploratory_review.py",
        "tests/test_pilot_review_amendment.py",
    }
    with ZipFile(ROOT / "reproducibility/protocols/v10-source.zip") as archive:
        assert archive.read("data/FREEZE_v10.json") == (ROOT / "data/FREEZE_v10.json").read_bytes()
        for name, expected in old["sha256"].items():
            if name not in allowed:
                assert sha256(ROOT / name) == expected == new["sha256"][name], name
    assert new["predecessor_sha256"] == sha256(ROOT / "data/FREEZE_v10.json")
    assert new["automated_grading_version"] == old["automated_grading_version"]
    assert new["confirmatory_review_requirements_changed"] is False
    assert verify_protocol()["protocol_version"] == "documentation-v11"
