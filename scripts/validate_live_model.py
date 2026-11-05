"""Credential/model-access check using only the non-generation Models endpoint."""

import json
from pathlib import Path

from dotenv import load_dotenv

from agent_boundary_lab.evaluation.runner import atomic_text, sanitize
from agent_boundary_lab.providers.anthropic_provider import AnthropicProvider


def main():
    root = Path(__file__).resolve().parents[1]
    load_dotenv(root / ".env", override=False)
    output = root / "runs/live-preflight-20261104"
    output.mkdir(parents=True, exist_ok=True)
    provider = AnthropicProvider(model="claude-haiku-4-5-20251001")
    try:
        info = provider.client.models.retrieve(provider.model)
    except Exception as exc:
        error = {
            "status": "model_access_check_failed",
            "http_status": getattr(exc, "status_code", None),
        }
        atomic_text(output / "model_access.json", json.dumps(error, indent=2))
        print(json.dumps(error))
        raise SystemExit(1) from None
    atomic_text(
        output / "model_access.json", json.dumps(sanitize(info.model_dump(mode="json")), indent=2)
    )
    print("Model access confirmed:", info.id, "(Models endpoint only; no generation)")


if __name__ == "__main__":
    main()
