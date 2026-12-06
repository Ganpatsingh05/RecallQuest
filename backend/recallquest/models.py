from sqlalchemy import Boolean, Float, ForeignKey, Index, Integer, JSON, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base


def user_key(**kwargs):
    return mapped_column(ForeignKey("users.id", ondelete="CASCADE"), **kwargs)


class User(Base):
    __tablename__ = "users"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    name: Mapped[str] = mapped_column(String(60))
    email: Mapped[str] = mapped_column(String(254), unique=True)
    password: Mapped[str] = mapped_column(String(255))
    settings: Mapped[dict] = mapped_column(JSON)
    synthetic: Mapped[bool] = mapped_column(Boolean, default=False)


class Login(Base):
    __tablename__ = "logins"
    digest: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[str] = user_key(index=True)
    expires: Mapped[int] = mapped_column(Integer)


class RateBucket(Base):
    __tablename__ = "rate_buckets"
    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    expires: Mapped[int] = mapped_column(Integer, index=True)
    count: Mapped[int] = mapped_column(Integer)


class Topic(Base):
    __tablename__ = "topics"
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    subject: Mapped[str] = mapped_column(String(20), index=True, server_default="python")
    position: Mapped[int] = mapped_column(Integer)
    name: Mapped[str] = mapped_column(String(100))
    summary: Mapped[str] = mapped_column(Text)
    prerequisites: Mapped[list] = mapped_column(JSON)


class Item(Base):
    __tablename__ = "items"
    id: Mapped[str] = mapped_column(String(65), primary_key=True)
    topic_id: Mapped[str] = mapped_column(ForeignKey("topics.id"), index=True)
    concept: Mapped[str] = mapped_column(String(100))
    definition: Mapped[str] = mapped_column(Text)
    variants: Mapped[list] = mapped_column(JSON)
    sequence: Mapped[list] = mapped_column(JSON)
    importance: Mapped[float] = mapped_column(Float)
    version: Mapped[int] = mapped_column(Integer, default=1)


class State(Base):
    __tablename__ = "learner_item_state"
    user_id: Mapped[str] = user_key(primary_key=True)
    item_id: Mapped[str] = mapped_column(ForeignKey("items.id"), primary_key=True)
    last: Mapped[int] = mapped_column(Integer)
    due: Mapped[int] = mapped_column(Integer)
    half_life: Mapped[float] = mapped_column(Float)
    uncertainty: Mapped[float] = mapped_column(Float)
    mastery: Mapped[int] = mapped_column(Integer)
    seen: Mapped[int] = mapped_column(Integer)
    successes: Mapped[int] = mapped_column(Integer)
    game: Mapped[str] = mapped_column(String(20))
    recovery: Mapped[bool] = mapped_column(Boolean, default=False)
    model_version: Mapped[str] = mapped_column(String(40))


class Recommendation(Base):
    __tablename__ = "recommendations"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    user_id: Mapped[str] = user_key(index=True)
    item_id: Mapped[str] = mapped_column(ForeignKey("items.id"))
    created: Mapped[int] = mapped_column(Integer)
    budget: Mapped[int] = mapped_column(Integer)
    decision: Mapped[dict] = mapped_column(JSON)


class Session(Base):
    __tablename__ = "sessions"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    user_id: Mapped[str] = user_key(index=True)
    item_id: Mapped[str] = mapped_column(ForeignKey("items.id"))
    recommendation_id: Mapped[str] = mapped_column(ForeignKey("recommendations.id", ondelete="CASCADE"))
    game: Mapped[str] = mapped_column(String(20))
    level: Mapped[int] = mapped_column(Integer)
    started: Mapped[int] = mapped_column(Integer)
    prompt: Mapped[dict] = mapped_column(JSON)
    answer_key: Mapped[list] = mapped_column(JSON)
    status: Mapped[str] = mapped_column(String(20), default="ready")
    hinted: Mapped[bool] = mapped_column(Boolean, default=False)


class Review(Base):
    __tablename__ = "review_events"
    __table_args__ = (
        UniqueConstraint("session_id", "stage"),
        Index("ix_review_history", "user_id", "item_id", "at"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    user_id: Mapped[str] = user_key()
    item_id: Mapped[str] = mapped_column(ForeignKey("items.id"))
    session_id: Mapped[str] = mapped_column(ForeignKey("sessions.id", ondelete="CASCADE"))
    stage: Mapped[str] = mapped_column(String(10))
    at: Mapped[int] = mapped_column(Integer)
    elapsed_seconds: Mapped[int] = mapped_column(Integer)
    latency_ms: Mapped[int] = mapped_column(Integer)
    answer: Mapped[list] = mapped_column(JSON)
    correct: Mapped[bool] = mapped_column(Boolean)
    independent: Mapped[bool] = mapped_column(Boolean)
    hints: Mapped[int] = mapped_column(Integer)
    game: Mapped[str] = mapped_column(String(20))
    level: Mapped[int] = mapped_column(Integer)
    policy_version: Mapped[str] = mapped_column(String(40))
    response: Mapped[dict] = mapped_column(JSON)
    details: Mapped[dict | None] = mapped_column(JSON, nullable=True)


class Reward(Base):
    __tablename__ = "rewards"
    event_id: Mapped[str] = mapped_column(ForeignKey("review_events.id", ondelete="CASCADE"), primary_key=True)
    user_id: Mapped[str] = user_key(index=True)
    at: Mapped[int] = mapped_column(Integer)
    xp: Mapped[int] = mapped_column(Integer)


class ExperimentAssignment(Base):
    __tablename__ = "experiment_assignments"
    user_id: Mapped[str] = user_key(primary_key=True)
    participant: Mapped[str] = mapped_column(String(36), unique=True)
    condition: Mapped[str] = mapped_column(String(40))
    consent: Mapped[bool] = mapped_column(Boolean)
    version: Mapped[str] = mapped_column(String(40))
