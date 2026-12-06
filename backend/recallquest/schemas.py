import re
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, Field, StringConstraints, field_validator

Answer = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Subject = Literal["python", "dsa"]
SUBJECTS: dict[Subject, str] = {"python": "Python fundamentals", "dsa": "Data Structures and Algorithms (DSA)"}


class Credentials(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(min_length=8, max_length=128)

    @field_validator("email")
    @classmethod
    def validate_email(cls, email):
        email = email.strip().lower()
        if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email):
            raise ValueError("Enter a valid email address.")
        return email


class Register(Credentials):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]


class Settings(BaseModel):
    subject: Subject = "python"
    goal: Literal["Build a daily habit", "Prepare for an exam", "Strengthen fundamentals"] = "Strengthen fundamentals"
    theme: Literal["", "football", "cricket", "space", "cooking", "music", "gaming"] = ""
    budget: int = Field(default=12, ge=2, le=60)
    reduced_motion: bool = False
    show_timer: bool = False
    contrast: bool = False
    onboarded: bool = True


class Start(BaseModel):
    item_id: str = Field(min_length=1, max_length=65)
    budget: int | None = Field(default=None, ge=2, le=60)
    game: Literal["match", "rush", "gap", "sequence", "fix"] | None = None


class Diagnostic(Start):
    mode: Literal["delayed", "baseline"] = "delayed"


class Attempt(BaseModel):
    idempotency_key: UUID
    answer: list[Answer] = Field(min_length=1, max_length=12)
    stage: Literal["first", "retry"] = "first"
