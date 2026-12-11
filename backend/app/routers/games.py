import asyncio
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import settings
from ..database import SessionLocal, get_db, run_db
from ..models import Game, Presentation, User, uid
from ..schemas import GameIn
from ..security import rate_limit, teacher
from ..services.answer_order import randomize_question
from ..services.generation import extract, generate
from ..services.media import media_storage

router = APIRouter(prefix="/api/games", tags=["games"])


def serialize(game):
    return {
        "id": game.id,
        "title": game.title,
        "mode": game.mode,
        "questions": game.questions,
        "created_at": game.created_at.isoformat(),
    }


@router.get("")
def games(
    user: User = Depends(teacher), db: Session = Depends(get_db, scope="function")
):
    return [
        serialize(g)
        for g in db.scalars(
            select(Game).where(Game.user_id == user.id).order_by(Game.created_at.desc())
        )
    ]


@router.post("", status_code=201)
def create(
    data: GameIn,
    user: User = Depends(teacher),
    db: Session = Depends(get_db, scope="function"),
):
    game = Game(
        user_id=user.id,
        title=data.title.strip(),
        mode=data.mode,
        questions=[q.model_dump() for q in data.questions],
    )
    db.add(game)
    db.commit()
    return serialize(game)


@router.put("/{game_id}")
def edit(
    game_id: str,
    data: GameIn,
    user: User = Depends(teacher),
    db: Session = Depends(get_db, scope="function"),
):
    game = db.get(Game, game_id)
    if not game or game.user_id != user.id:
        raise HTTPException(404, "not_found")
    game.title = data.title.strip()
    game.mode = data.mode
    questions = [q.model_dump() for q in data.questions]
    if game.presentation_id and any(q["correct"] != 0 for q in questions):
        questions = [q | {"answer_order_randomized": True} for q in questions]
    game.questions = questions
    db.commit()
    return serialize(game)


def generation_limit(user_id):
    with SessionLocal() as db:
        rate_limit(db, f"generate:{user_id}", 10, 3600)


def save_generated_game(
    user_id, presentation_id, filename, path, content, result, mode
):
    with SessionLocal() as db:
        presentation = Presentation(
            id=presentation_id,
            user_id=user_id,
            name=Path(filename).name[:200],
            path=path,
            content=content,
        )
        db.add(presentation)
        db.flush()
        game = Game(
            user_id=user_id,
            presentation_id=presentation.id,
            title=result.title,
            mode=mode,
            questions=[
                q.model_dump() | {"answer_order_randomized": True}
                for q in result.questions
            ],
        )
        db.add(game)
        db.commit()
        return serialize(game)


@router.post("/generate", status_code=201)
async def generate_game(
    file: UploadFile = File(...),
    count: int = Form(8, ge=3, le=30),
    language: str = Form("ru", pattern="^(ru|en|kz)$"),
    mode: Literal["quiz", "spike", "standing"] = Form("quiz"),
    seconds: int = Form(30, ge=5, le=120),
    user: User = Depends(teacher),
):
    user_id = user.id
    await run_db(generation_limit, user_id)
    if not settings.ai_api_key:
        raise HTTPException(503, "ai_not_configured")
    media_storage.ensure_configured()
    extension = Path(file.filename or "").suffix.lower()
    if extension not in (".pdf", ".pptx", ".docx", ".txt"):
        raise HTTPException(422, "invalid_document")
    data = await file.read(100 * 1024 * 1024 + 1)
    await file.close()
    if len(data) > 100 * 1024 * 1024:
        raise HTTPException(413, "file_too_large")
    content = await asyncio.to_thread(extract, data, extension)
    result = await generate(
        content,
        count,
        {"ru": "Russian", "en": "English", "kz": "Kazakh"}[language],
        mode,
        seconds,
        user_id=user_id,
    )
    presentation_id = uid()
    mime = {
        ".pdf": "application/pdf",
        ".pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
        ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        ".txt": "text/plain",
    }[extension]
    path = await media_storage.save(
        "presentations/" + presentation_id + (".txt" if len(data) > 50 * 1024 * 1024 else extension),
        content.encode("utf-8") if len(data) > 50 * 1024 * 1024 else data,
        "text/plain" if len(data) > 50 * 1024 * 1024 else mime,
    )
    return await run_db(
        save_generated_game,
        user_id,
        presentation_id,
        file.filename or "document",
        path,
        content,
        result,
        mode,
    )
