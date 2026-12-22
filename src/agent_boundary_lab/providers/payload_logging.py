"""Credential-safe SDK argument records, not HTTP transport captures."""

import os

from ..config import digest


def payload_record(payload):
    paths = []
    secrets = [value for key, value in os.environ.items() if value and
               any(tag in key.upper() for tag in ("API_KEY", "SECRET", "ACCESS_TOKEN"))]

    def clean(value, path="$"):
        if isinstance(value, str):
            for secret in secrets:
                if secret in value:
                    paths.append(path)
                    value = value.replace(secret, "[REDACTED]")
            return value
        if isinstance(value, dict):
            return {clean(key, path + ".<key>"): clean(item, path + "." + key)
                    for key, item in value.items()}
        if isinstance(value, list):
            return [clean(item, f"{path}[{i}]") for i, item in enumerate(value)]
        return value

    redacted = clean(payload)
    return {"type": "sdk_payload", "schema_version": "sdk-payload-v1",
            "payload": redacted, "payload_sha256": digest(redacted),
            "redaction_paths": sorted(set(paths)), "redaction_reason": "known credential values"}
