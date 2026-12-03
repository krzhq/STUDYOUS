"""Check browser source/public/build for private credentials without printing them."""

import base64
import json
import re
import sys
from pathlib import Path

from dotenv import dotenv_values

root = Path(__file__).resolve().parents[1]
values = dotenv_values(root / ".env")
private = {
    key: value
    for key, value in values.items()
    if value
    and len(value) >= 8
    and (
        key in {"DATABASE_URL", "JWT_SECRET", "POSTGRES_PASSWORD"}
        or any(word in key.upper() for word in ("SERVICE_ROLE", "SECRET", "API_KEY"))
    )
}
patterns = (
    re.compile(r"\bsk-(?:proj-|svcacct-)?[A-Za-z0-9_-]{20,}"),
    re.compile(r"\bsb_secret_[A-Za-z0-9_-]{15,}"),
    re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"),
    re.compile(r"postgres(?:ql)?(?:\+psycopg)?://[^\s\"']+:[^\s\"']+@"),
)
findings = set()
count = 0
for directory in ("src", "public", "dist"):
    for file in (root / "frontend" / directory).rglob("*"):
        if not file.is_file() or file.suffix not in {
            ".ts",
            ".tsx",
            ".js",
            ".mjs",
            ".json",
            ".html",
            ".css",
            ".map",
            ".txt",
            ".env",
        }:
            continue
        count += 1
        content = file.read_text(encoding="utf-8", errors="ignore")
        if any(value in content for value in private.values()) or any(
            pattern.search(content) for pattern in patterns
        ):
            findings.add(str(file.relative_to(root)))
        for token in re.findall(
            r"eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+", content
        ):
            try:
                payload = token.split(".")[1]
                if (
                    json.loads(
                        base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4))
                    ).get("role")
                    == "service_role"
                ):
                    findings.add(str(file.relative_to(root)))
            except (ValueError, UnicodeDecodeError):
                continue
if findings:
    print("Private credential patterns found in: " + ", ".join(sorted(findings)))
    sys.exit(1)
print(
    f"PASS: {count} frontend files checked; no configured private secrets or recognized private key patterns found."
)
