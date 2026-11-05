"""Move a locally supplied template key into ignored .env without printing it."""

from pathlib import Path

from dotenv import dotenv_values, set_key


def main():
    root = Path(__file__).resolve().parents[1]
    example = root / ".env.example"
    target = root / ".env"
    template = dotenv_values(example)
    local = dotenv_values(target) if target.exists() else {}
    key = local.get("ANTHROPIC_API_KEY") or template.get("ANTHROPIC_API_KEY")
    if not key or not key.startswith("sk-ant-"):
        raise SystemExit("No usable-looking Anthropic credential found; no values displayed.")
    set_key(target, "ANTHROPIC_API_KEY", key)
    example.write_text(
        "ANTHROPIC_API_KEY=\nANTHROPIC_MODEL=\nMAX_TOOL_ROUNDS=6\n", encoding="utf-8"
    )
    print("Credential configured in .env; .env.example restored to placeholders.")


if __name__ == "__main__":
    main()
