import asyncio
from pathlib import Path
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form
from sqlalchemy import select
from sqlalchemy.orm import Session
from ..database import get_db
from ..models import User, Game, Presentation, uid
from ..schemas import GameIn
from ..security import teacher, rate_limit
from ..config import settings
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
def games(user: User = Depends(teacher), db: Session = Depends(get_db)):
    return [
        serialize(g)
        for g in db.scalars(
            select(Game).where(Game.user_id == user.id).order_by(Game.created_at.desc())
        )
    ]


@router.post("", status_code=201)
def create(data: GameIn, user: User = Depends(teacher), db: Session = Depends(get_db)):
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
    db: Session = Depends(get_db),
):
    game = db.get(Game, game_id)
    if not game or game.user_id != user.id:
        raise HTTPException(404, "not_found")
    game.title = data.title.strip()
    game.mode = data.mode
    game.questions = [q.model_dump() for q in data.questions]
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
    db: Session = Depends(get_db),
):
    rate_limit(db, f"generate:{user.id}", 10, 3600)
    user_id = user.id
    db.close()
    if not settings.ai_api_key:
        raise HTTPException(503, "ai_not_configured")
    media_storage.ensure_configured()
    extension = Path(file.filename or "").suffix.lower()
    if extension not in (".pdf", ".pptx", ".docx", ".txt"):
        raise HTTPException(422, "invalid_document")
    data = await file.read(15 * 1024 * 1024 + 1)
    await file.close()
    if len(data) > 15 * 1024 * 1024:
        raise HTTPException(413, "file_too_large")
    content = await asyncio.to_thread(extract, data, extension)
    result = await generate(
        content,
        count,
        {"ru": "Russian", "en": "English", "kz": "Kazakh"}[language],
        mode,
        seconds,
        db=db,
        user_id=user_id,
    )
    presentation_id = uid()
    db.close()
    mime = {
        ".pdf": "application/pdf",
        ".pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
        ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        ".txt": "text/plain",
    }[extension]
    path = await media_storage.save(
        "presentations/" + presentation_id + extension, data, mime
    )
    presentation = Presentation(
        id=presentation_id,
        user_id=user_id,
        name=Path(file.filename).name[:200],
        path=str(path),
        content=content,
    )
    db.add(presentation)
    db.flush()
    game = Game(
        user_id=user_id,
        presentation_id=presentation.id,
        title=result.title,
        mode=mode,
        questions=[q.model_dump() for q in result.questions],
    )
    db.add(game)
    db.commit()
    return serialize(game)
