from typing import Literal
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session
from ..database import get_db
from ..models import User, Subject, StudySession, now
from ..schemas import NameIn, StartSession
from ..security import current_user
from ..services.study import active_session, serialize, settle, statistics

router = APIRouter(prefix="/api/study", tags=["study"])


@router.get("/subjects")
def subjects(
    user: User = Depends(current_user), db: Session = Depends(get_db, scope="function")
):
    return [
        {"id": s.id, "name": s.name}
        for s in db.scalars(
            select(Subject).where(Subject.user_id == user.id, Subject.archived == False)
        )
    ]


@router.post("/subjects", status_code=201)
def create_subject(
    data: NameIn,
    user: User = Depends(current_user),
    db: Session = Depends(get_db, scope="function"),
):
    if (
        len(
            db.scalars(
                select(Subject).where(
                    Subject.user_id == user.id, Subject.archived == False
                )
            ).all()
        )
        >= 50
    ):
        raise HTTPException(400, "subject_limit")
    subject = Subject(user_id=user.id, name=data.name)
    db.add(subject)
    db.commit()
    return {"id": subject.id, "name": subject.name}


@router.delete("/subjects/{subject_id}")
def archive(
    subject_id: str,
    user: User = Depends(current_user),
    db: Session = Depends(get_db, scope="function"),
):
    subject = db.get(Subject, subject_id)
    if not subject or subject.user_id != user.id:
        raise HTTPException(404, "not_found")
    active = active_session(db, user.id, True)
    if active and active.subject_id == subject.id:
        raise HTTPException(409, "timer_active")
    subject.archived = True
    db.commit()
    return {"ok": True}


@router.get("/session")
def session(
    user: User = Depends(current_user), db: Session = Depends(get_db, scope="function")
):
    return serialize(active_session(db, user.id, True))


@router.post("/session")
def start(
    data: StartSession,
    user: User = Depends(current_user),
    db: Session = Depends(get_db, scope="function"),
):
    db.scalar(select(User).where(User.id == user.id).with_for_update())
    if active_session(db, user.id, True):
        raise HTTPException(409, "timer_active")
    subject = db.get(Subject, data.subject_id)
    if not subject or subject.user_id != user.id or subject.archived:
        raise HTTPException(404, "not_found")
    if data.mode != "study" and not data.duration:
        raise HTTPException(422, "duration_required")
    session = StudySession(
        user_id=user.id, subject_id=subject.id, mode=data.mode, duration=data.duration
    )
    db.add(session)
    db.commit()
    return serialize(session)


@router.post("/session/{session_id}/{action}")
def action(
    session_id: str,
    action: Literal["pause", "resume", "finish"],
    user: User = Depends(current_user),
    db: Session = Depends(get_db, scope="function"),
):
    session = db.scalar(
        select(StudySession)
        .where(StudySession.id == session_id, StudySession.user_id == user.id)
        .with_for_update()
    )
    if not session:
        raise HTTPException(404, "not_found")
    if session.status != "finished":
        if action == "finish":
            settle(db, session, "finished")
        elif action == "pause" and session.status == "running":
            settle(db, session, "paused")
        elif action == "resume" and session.status == "paused":
            session.status, session.started_at = "running", now()
    db.commit()
    return serialize(session)


@router.get("/stats")
def stats(
    period: Literal["day", "week", "month", "year"] = "week",
    user: User = Depends(current_user),
    db: Session = Depends(get_db, scope="function"),
):
    return statistics(db, user, period)
