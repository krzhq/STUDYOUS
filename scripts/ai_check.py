"""Two explicitly opted-in paid checks, using a disposable PostgreSQL database."""

import io
import json
import os
import subprocess
import sys
import uuid
import zipfile
from pathlib import Path
from urllib.parse import urlparse
from xml.sax.saxutils import escape

import psycopg
from dotenv import dotenv_values
from pptx import Presentation as Deck
from psycopg import sql

if "--live" not in sys.argv:
    raise SystemExit("Use --live to authorize two paid, budget-limited AI requests.")
root = Path(__file__).resolve().parents[1]
values = dotenv_values(root / ".env")
if not values.get("AI_API_KEY"):
    raise SystemExit("AI_API_KEY is not configured; no requests made.")
url = urlparse(values["DATABASE_URL"].replace("postgresql+psycopg", "postgresql"))
database = "studyous_ai_check_" + uuid.uuid4().hex[:10]
admin = {
    "host": url.hostname,
    "port": url.port,
    "user": url.username,
    "password": url.password,
    "dbname": "postgres",
    "autocommit": True,
}
os.environ["DATABASE_URL"] = values["DATABASE_URL"].rsplit("/", 1)[0] + "/" + database
os.environ["UPLOAD_DIR"] = str(root / ".runtime/ai-check-uploads")
os.environ["PYTHONPATH"] = str(root / "backend")
sys.path.insert(0, str(root / "backend"))

facts = [
    "A triangle has three sides. In Euclidean geometry its interior angles add up to 180 degrees.",
    "A square has four equal sides and four right angles. Each right angle measures 90 degrees.",
    "The perimeter of a square is four times its side length. A pentagon has five sides.",
]
deck = Deck()
for index, fact in enumerate(facts):
    slide = deck.slides.add_slide(deck.slide_layouts[1])
    slide.shapes.title.text = f"Geometry topic {index + 1}"
    slide.placeholders[1].text = fact
pptx = io.BytesIO()
deck.save(pptx)
docx = io.BytesIO()
with zipfile.ZipFile(docx, "w") as archive:
    archive.writestr(
        "[Content_Types].xml",
        '<?xml version="1.0"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>',
    )
    archive.writestr(
        "_rels/.rels",
        '<?xml version="1.0"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>',
    )
    archive.writestr(
        "word/document.xml",
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>'
        + "".join("<w:p><w:r><w:t>" + escape(f) + "</w:t></w:r></w:p>" for f in facts)
        + "</w:body></w:document>",
    )

report = {"checks": []}
engine = None
with psycopg.connect(**admin) as connection:
    connection.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(database)))
try:
    subprocess.run(
        [
            sys.executable,
            "-m",
            "alembic",
            "-c",
            "backend/alembic.ini",
            "upgrade",
            "head",
        ],
        cwd=root,
        env=os.environ,
        check=True,
        capture_output=True,
    )
    from app.config import settings
    from app.database import SessionLocal, engine
    from app.main import app
    from app.models import AiDocumentBudget
    from fastapi.testclient import TestClient
    from sqlalchemy import select

    with TestClient(app) as client:
        registration = client.post(
            "/api/auth/register",
            json={
                "email": "ai-check-" + uuid.uuid4().hex + "@example.org",
                "password": "Temporary-ai-check-pass-2026",
                "name": "AI verification",
                "role": "teacher",
            },
        )
        registration.raise_for_status()
        auth = registration.json()
        headers = {"Authorization": "Bearer " + auth["access_token"]}
        seen = set()
        for name, data, mode in [
            ("geometry.pptx", pptx.getvalue(), "spike"),
            ("geometry.docx", docx.getvalue(), "standing"),
        ]:

            def upload(name=name, data=data, mode=mode):
                return client.post(
                    "/api/games/generate",
                    headers=headers,
                    data={"count": 5, "language": "ru", "mode": mode, "seconds": 20},
                    files={"file": (name, data, "application/octet-stream")},
                )

            response = upload()
            check = {"file": name, "mode": mode, "http_status": response.status_code}
            if response.status_code != 201:
                check["error"] = response.json().get("detail", "generation_failed")
                report["checks"].append(check)
                break  # Never automatically repeat a failed paid call.
            game = response.json()
            assert len(game["questions"]) == 5
            assert all(
                len(q["options"]) == 4 and q["seconds"] == 20 for q in game["questions"]
            )
            if mode == "standing":
                assert all(
                    len(o.split()) <= 7 for q in game["questions"] for o in q["options"]
                )
            with SessionLocal() as db:
                row = next(
                    r for r in db.scalars(select(AiDocumentBudget)) if r.id not in seen
                )
                row_id, spent = row.id, row.spent_microusd
                seen.add(row_id)
                check.update(
                    usage=row.last_usage,
                    cost_usd=spent / 1_000_000,
                    title=game["title"],
                    questions=game["questions"],
                )
            repeated = upload()
            assert repeated.status_code == 201
            assert repeated.json()["questions"] == game["questions"]
            with SessionLocal() as db:
                assert db.get(AiDocumentBudget, row_id).spent_microusd == spent
            assert spent <= int(settings.ai_file_budget_usd * 1_000_000) <= 30000
            check["cached_repeat_no_extra_cost"] = True
            report["checks"].append(check)
    report["passed"] = len(report["checks"]) == 2 and all(
        c["http_status"] == 201 for c in report["checks"]
    )
    report["total_cost_usd"] = sum(c.get("cost_usd", 0) for c in report["checks"])
    destination = root / ".runtime/ai-budget-check.json"
    destination.write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(
        json.dumps(
            {
                "passed": report["passed"],
                "total_cost_usd": report["total_cost_usd"],
                "files": [
                    {
                        k: c[k]
                        for k in (
                            "file",
                            "http_status",
                            "cost_usd",
                            "error",
                            "cached_repeat_no_extra_cost",
                        )
                        if k in c
                    }
                    for c in report["checks"]
                ],
                "report": str(destination),
            },
            ensure_ascii=True,
        )
    )
    if not report["passed"]:
        raise SystemExit(1)
finally:
    if engine is not None:
        engine.dispose()
    with psycopg.connect(**admin) as connection:
        connection.execute(
            sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(database))
        )
