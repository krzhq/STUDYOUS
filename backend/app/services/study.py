from datetime import timedelta, datetime, time, timezone
from zoneinfo import ZoneInfo
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from ..models import StudySession, StudySegment, Achievement, Subject, now


def elapsed(session, at=None):
    at = at or now()
    value = session.elapsed_ms
    if session.status == "running" and session.started_at:
        value += max(0, int((at - session.started_at).total_seconds() * 1000))
    return min(value, session.duration * 1000) if session.duration else value


def settle(db, session, status):
    at = now()
    total = elapsed(session, at)
    if session.status == "running" and session.started_at:
        end = session.started_at + timedelta(
            milliseconds=max(0, total - session.elapsed_ms)
        )
        db.add(
            StudySegment(
                session_id=session.id,
                user_id=session.user_id,
                subject_id=session.subject_id,
                start=session.started_at,
                end=end,
            )
        )
    session.elapsed_ms = total
    session.started_at = None
    session.status = status
    return session


def active_session(db, user_id, lock=False):
    query = select(StudySession).where(
        StudySession.user_id == user_id, StudySession.status != "finished"
    )
    if lock:
        query = query.with_for_update()
    session = db.scalar(query)
    if session and session.duration and elapsed(session) >= session.duration * 1000:
        settle(db, session, "finished")
        db.commit()
        return None
    return session


def serialize(session):
    if not session:
        return None
    return {
        "id": session.id,
        "subject_id": session.subject_id,
        "mode": session.mode,
        "status": session.status,
        "duration": session.duration,
        "elapsed_ms": elapsed(session),
        "server_now": now().isoformat(),
    }


def award(db, user_id, key):
    db.execute(
        insert(Achievement)
        .values(user_id=user_id, key=key)
        .on_conflict_do_nothing(index_elements=["user_id", "key"])
    )


def statistics(db, user, period="week"):
    tz = ZoneInfo(user.timezone)
    today = now().astimezone(tz).date()
    if period == "day":
        start_date = today
    elif period == "month":
        start_date = today.replace(day=1)
    elif period == "year":
        start_date = today.replace(month=1, day=1)
    else:
        start_date = today - timedelta(days=6)
    start = datetime.combine(start_date, time.min, tz)
    end = datetime.combine(today + timedelta(days=1), time.min, tz)
    active = active_session(db, user.id, lock=True)
    # Query after automatic completion so the just-settled segment is included once.
    segments = list(
        db.scalars(
            select(StudySegment).where(
                StudySegment.user_id == user.id, StudySegment.end > start
            )
        )
    )
    spans = [(s.subject_id, s.start, s.end) for s in segments]
    if active and active.status == "running":
        spans.append(
            (
                active.subject_id,
                active.started_at,
                active.started_at
                + timedelta(milliseconds=elapsed(active) - active.elapsed_ms),
            )
        )
    days = {
        (start_date + timedelta(days=i)).isoformat(): 0
        for i in range((today - start_date).days + 1)
    }
    totals = {}
    for subject_id, left, right in spans:
        left, right = max(left.astimezone(tz), start), min(right.astimezone(tz), end)
        while left < right:
            boundary = min(
                right, datetime.combine(left.date() + timedelta(days=1), time.min, tz)
            )
            seconds = max(
                0,
                (
                    boundary.astimezone(timezone.utc) - left.astimezone(timezone.utc)
                ).total_seconds(),
            )
            key = left.date().isoformat()
            if key in days:
                days[key] += seconds
            totals[subject_id] = totals.get(subject_id, 0) + seconds
            left = boundary
    all_segments = db.scalars(
        select(StudySegment).where(StudySegment.user_id == user.id)
    ).all()
    lifetime = sum((s.end - s.start).total_seconds() for s in all_segments)
    if lifetime >= 60:
        award(db, user.id, "first_session")
    if lifetime >= 3600:
        award(db, user.id, "one_hour")
    if lifetime >= 36000:
        award(db, user.id, "ten_hours")
    dates = {s.start.astimezone(tz).date() for s in all_segments}
    streak = 0
    cursor = today if today in dates else today - timedelta(days=1)
    while cursor in dates:
        streak += 1
        cursor -= timedelta(days=1)
    if streak >= 3:
        award(db, user.id, "three_days")
    db.commit()
    subjects = {
        s.id: s.name
        for s in db.scalars(select(Subject).where(Subject.user_id == user.id))
    }
    return {
        "total_seconds": round(sum(days.values())),
        "today_seconds": round(days.get(today.isoformat(), 0)),
        "lifetime_seconds": round(lifetime),
        "streak": streak,
        "days": [{"date": k, "seconds": round(v)} for k, v in days.items()],
        "subjects": [
            {"id": k, "name": subjects.get(k, ""), "seconds": round(v)}
            for k, v in totals.items()
        ],
        "achievements": [
            a.key
            for a in db.scalars(
                select(Achievement).where(Achievement.user_id == user.id)
            )
        ],
    }
