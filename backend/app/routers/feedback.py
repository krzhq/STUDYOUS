from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Feedback, User
from ..schemas import FeedbackIn
from ..security import current_user, rate_limit

router = APIRouter(prefix="/api/feedback", tags=["feedback"])


@router.post("", status_code=201)
def create_feedback(
    data: FeedbackIn,
    user: Annotated[User, Depends(current_user)],
    db: Annotated[Session, Depends(get_db, scope="function")],
):
    rate_limit(db, f"feedback:{user.id}", 5, 3600)
    feedback = Feedback(
        user_id=user.id,
        user_public_id=user.public_id,
        user_name=user.name,
        body=data.body,
    )
    db.add(feedback)
    db.commit()
    return {"id": feedback.id, "created_at": feedback.created_at.isoformat()}
