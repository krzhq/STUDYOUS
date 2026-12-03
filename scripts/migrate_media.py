"""Migrate uploads to Storage and rewrite DB URLs. Dry-run unless --apply."""

import argparse
import asyncio
import json
import sys
import zipfile
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / "backend"))

from app.config import settings
from app.database import SessionLocal, run_db
from app.models import Presentation, User
from app.services.media import MediaStorage
from fastapi import HTTPException
from sqlalchemy import select, update
from sqlalchemy.exc import SQLAlchemyError

MIMES = {
    ".jpg": "image/jpeg",
    ".pdf": "application/pdf",
    ".txt": "text/plain",
    ".pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
}


def archive_key(name):
    parts = PurePosixPath(name.replace("\\", "/")).parts
    if ".." in parts or name.startswith(("/", "\\")):
        raise ValueError("Archive contains an unsafe path")
    if len(parts) < 2 or parts[-2] not in ("avatars", "presentations"):
        return None
    key = "/".join(parts[-2:])
    MediaStorage.object_key(key)
    return key if Path(key).suffix.lower() in MIMES else None


def files_index(directory=None, archive=None):
    files = {}
    if archive:
        with zipfile.ZipFile(archive) as zipped:
            for entry in zipped.infolist():
                if entry.is_dir():
                    continue
                key = archive_key(entry.filename)
                if not key:
                    continue
                if entry.file_size > 16 * 1024 * 1024 or key in files:
                    raise ValueError("Archive contains duplicate or oversized media")
                files[key] = entry.filename
    else:
        directory = Path(directory).resolve()
        for file in directory.rglob("*"):
            if not file.is_file():
                continue
            if not file.resolve().is_relative_to(directory):
                raise ValueError("Media symlink points outside the source directory")
            key = archive_key(file.relative_to(directory).as_posix())
            if key:
                if file.stat().st_size > 16 * 1024 * 1024 or key in files:
                    raise ValueError("Directory contains duplicate or oversized media")
                files[key] = file
    if not files:
        raise ValueError("No supported files found in avatars/ or presentations/")
    return files


def plan_changes(db, storage):
    changes = []
    for user_id, old in db.execute(select(User.id, User.avatar)):
        if old.startswith("/media/avatars/"):
            key = storage.object_key(old.removeprefix("/media/"))
            changes.append(
                {
                    "table": "users",
                    "id": user_id,
                    "old": old,
                    "key": key,
                    "new": storage.public_url(key),
                }
            )
    for item_id, old in db.execute(select(Presentation.id, Presentation.path)):
        if not old.startswith(("https://", "http://")):
            key = "presentations/" + PurePosixPath(old.replace("\\", "/")).name
            changes.append(
                {
                    "table": "presentations",
                    "id": item_id,
                    "old": old,
                    "key": key,
                    "new": storage.public_url(key),
                }
            )
    return changes


def apply_paths(db, changes):
    updated = 0
    for change in changes:
        model, column = (
            (User, User.avatar)
            if change["table"] == "users"
            else (Presentation, Presentation.path)
        )
        # Do not overwrite an avatar/path changed by a user during the upload.
        result = db.execute(
            update(model)
            .where(model.id == change["id"], column == change["old"])
            .values({column.key: change["new"]})
        )
        updated += result.rowcount
    db.commit()
    return updated


def load_changes(storage):
    with SessionLocal() as db:
        return plan_changes(db, storage)


def persist_changes(changes):
    with SessionLocal() as db:
        return apply_paths(db, changes)


async def migrate(args):
    if settings.storage_backend != "supabase":
        raise ValueError("Set STORAGE_BACKEND=supabase before migrating")
    storage = MediaStorage()
    files = files_index(args.directory, args.archive)
    changes = await run_db(load_changes, storage)
    missing = {change["key"] for change in changes} - files.keys()
    if missing:
        raise ValueError(
            f"Source archive/directory is missing {len(missing)} referenced files; no changes made"
        )
    print(
        f"Plan: {len(files)} files to upload; {len(changes)} database paths to update."
    )
    if not args.apply:
        print("Dry-run only. Rerun with --apply to upload and commit URL changes.")
        return
    storage.ensure_configured()
    backup = (
        root
        / "private_exports"
        / ("media_paths_" + datetime.now(UTC).strftime("%Y%m%d_%H%M%S") + ".json")
    )
    backup.parent.mkdir(parents=True, exist_ok=True)
    backup.write_text(
        json.dumps(changes, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    for key, source in files.items():
        if args.archive:
            with zipfile.ZipFile(args.archive) as zipped:
                data = zipped.read(source)
        else:
            data = source.read_bytes()
        await storage.save(key, data, MIMES[Path(key).suffix.lower()], upsert=True)
    updated = await run_db(persist_changes, changes)
    print(
        f"Done: {len(files)} objects uploaded; {updated} DB paths updated; concurrent changes skipped: {len(changes) - updated}."
    )
    print(
        "Previous paths backed up under private_exports/; local files were preserved."
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument(
        "--directory",
        type=Path,
        help="Extracted uploads directory containing avatars/ and presentations/",
    )
    source.add_argument(
        "--zip",
        dest="archive",
        type=Path,
        help="Existing uploads.zip; no extraction needed",
    )
    parser.add_argument("--apply", action="store_true")
    try:
        asyncio.run(migrate(parser.parse_args()))
    except (
        ValueError,
        OSError,
        zipfile.BadZipFile,
        HTTPException,
        SQLAlchemyError,
    ) as error:
        # Upstream exception reprs can contain request headers and DB credentials.
        print(
            "Migration stopped ("
            + type(error).__name__
            + "). Check source files, bucket and server environment; no secrets printed.",
            file=sys.stderr,
        )
        sys.exit(1)
