"""Audit publication candidates without printing secret values or reading .env content aloud."""

import hashlib
import json
import re
import subprocess
from pathlib import Path
from zipfile import ZipFile

from dotenv import dotenv_values


def main():
    root = Path(__file__).resolve().parents[1]
    result = subprocess.run(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard"],
        cwd=root,
        text=True,
        capture_output=True,
        check=False,
    )
    if result.returncode:
        raise SystemExit(
            "Initialize a local Git repository first; no publication audit was claimed."
        )
    names = sorted(set(result.stdout.splitlines()))
    env = dotenv_values(root / ".env")
    secrets = [
        value.encode()
        for name, value in env.items()
        if value and any(t in name for t in ("KEY", "SECRET", "TOKEN"))
    ]
    template = dotenv_values(root / ".env.example")
    if template.get("ANTHROPIC_API_KEY"):
        raise SystemExit("Template credential is nonempty (value not shown)")
    if ".env" in names:
        raise SystemExit("Private .env is eligible for publication")
    failures = []
    known_synthetic = {b"sk-ant-DO-NOT-EXPORT"}
    pattern = re.compile(rb"sk-ant-[A-Za-z0-9_-]{12,}")

    def inspect(data, name):
        if any(secret in data for secret in secrets) or any(
            m not in known_synthetic for m in pattern.findall(data)
        ):
            failures.append(f"credential-like content in {name} (value suppressed)")

    for name in names:
        path = root / name
        if not path.is_file():
            continue
        inspect(path.read_bytes(), name)
        if path.suffix == ".zip":
            with ZipFile(path) as archive:
                for member in archive.namelist():
                    inspect(archive.read(member), f"{name}:{member}")
        if path.suffix == ".md":
            for target in re.findall(r"\[[^\]]+\]\(([^)]+)\)", path.read_text(encoding="utf-8")):
                if re.match(r"(?:https?://|mailto:|#)", target):
                    continue
                target = target.split("#", 1)[0]
                if target and not (path.parent / target).exists():
                    failures.append(f"broken local link in {name}: {target}")
    if failures:
        raise SystemExit("\n".join(failures))
    hashes = {
        name: hashlib.sha256((root / name).read_bytes()).hexdigest()
        for name in names
        if (root / name).is_file() and name != "PUBLICATION_MANIFEST.json"
    }
    (root / "PUBLICATION_MANIFEST.json").write_text(
        json.dumps(
            {"files": hashes, "credential_scan": "passed", "local_markdown_links": "passed"},
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    print(
        f"Publication audit passed: {len(hashes)} files; no configured key or credential patterns found; local links resolve."
    )


if __name__ == "__main__":
    main()
