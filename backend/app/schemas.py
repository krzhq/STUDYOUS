from typing import Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, EmailStr, Field, field_validator, model_validator


class Register(BaseModel):
    email: EmailStr
    password: str = Field(min_length=10, max_length=128)
    name: str = Field(min_length=1, max_length=60)
    role: Literal["student", "teacher"]
    timezone: str = "Asia/Qyzylorda"

    @field_validator("name")
    @classmethod
    def clean_name(cls, v):
        if not v.strip():
            raise ValueError("Empty name")
        return v.strip()

    @field_validator("timezone")
    @classmethod
    def valid_zone(cls, v):
        try:
            ZoneInfo(v)
        except (ZoneInfoNotFoundError, ValueError):
            raise ValueError("Invalid timezone")
        return v


class Login(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class NameIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)

    @field_validator("name")
    @classmethod
    def clean(cls, v):
        if not v.strip():
            raise ValueError("Empty name")
        return v.strip()


class ProfileIn(NameIn):
    name: str = Field(min_length=1, max_length=60)


class StartSession(BaseModel):
    subject_id: str
    mode: Literal["study", "candle", "ice"] = "study"
    duration: int | None = Field(default=None, ge=60, le=14400)


class Question(BaseModel):
    text: str = Field(min_length=1, max_length=500)
    options: list[str] = Field(min_length=4, max_length=4)
    correct: int = Field(ge=0, le=3)
    seconds: int = Field(default=30, ge=5, le=120)
    explanation: str = Field(default="", max_length=1000)

    @field_validator("text")
    @classmethod
    def nonempty_text(cls, value):
        if not value.strip():
            raise ValueError("Empty question")
        return value.strip()

    @field_validator("options")
    @classmethod
    def valid_options(cls, v):
        v = [s.strip() for s in v]
        if any(not s.strip() or len(s) > 250 for s in v) or len(set(v)) != 4:
            raise ValueError("Four distinct nonempty options required")
        return v


GameMode = Literal["quiz", "spike", "standing"]


class GameIn(BaseModel):
    title: str = Field(min_length=1, max_length=120)
    mode: GameMode = "quiz"
    questions: list[Question] = Field(min_length=1, max_length=50)

    @field_validator("title")
    @classmethod
    def nonempty_title(cls, value):
        if not value.strip():
            raise ValueError("Empty title")
        return value.strip()

    @model_validator(mode="after")
    def short_island_answers(self):
        if self.mode == "standing" and any(
            len(option.split()) > 7 for q in self.questions for option in q.options
        ):
            raise ValueError("Island answers must contain at most seven words")
        return self


class RoomIn(BaseModel):
    game_id: str
    mode: GameMode | None = None


class JoinIn(BaseModel):
    code: str = Field(pattern=r"^\d{6}$")


class AnswerIn(BaseModel):
    question_index: int = Field(ge=0)
    choice: int = Field(ge=0, le=3)


class FeedbackIn(BaseModel):
    model_config = {"extra": "forbid"}
    body: str = Field(min_length=1, max_length=3000)

    @field_validator("body")
    @classmethod
    def nonempty_body(cls, value):
        if not value.strip():
            raise ValueError("Empty feedback")
        return value.strip()


class MovementIn(BaseModel):
    model_config = {"extra": "forbid"}
    type: Literal["move"]
    room_id: str = Field(pattern=r"^[a-f0-9]{32}$")
    question_index: int = Field(ge=0)
    dx: float = Field(ge=-1, le=1, allow_inf_nan=False)
    dy: float = Field(ge=-1, le=1, allow_inf_nan=False)
    jump: bool = False
    assist: bool = False
    seq: int = Field(ge=0, le=2_147_483_647)


class MessageIn(BaseModel):
    body: str = Field(min_length=1, max_length=500)


class FriendIn(BaseModel):
    public_id: str = Field(pattern=r"^[A-Fa-f0-9]{8}$")


class InviteIn(BaseModel):
    user_id: str
