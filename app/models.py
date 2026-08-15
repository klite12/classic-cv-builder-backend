import uuid
from datetime import datetime, date

from sqlalchemy import Column, String, Boolean, DateTime, Date, Integer, ForeignKey, Text
from sqlalchemy.orm import relationship

from .database import Base


def gen_id():
    return str(uuid.uuid4())


class User(Base):
    __tablename__ = "users"

    id = Column(String, primary_key=True, default=gen_id)
    email = Column(String, unique=True, index=True, nullable=False)
    hashed_password = Column(String, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)

    # Subscription state — this is the single source of truth the frontend
    # should trust, not anything stored client-side.
    plan = Column(String, default="free")  # "free" | "premium"
    premium_until = Column(DateTime, nullable=True)  # for time-boxed access
    stripe_customer_id = Column(String, nullable=True)
    stripe_subscription_id = Column(String, nullable=True)
    google_play_purchase_token = Column(String, nullable=True)

    documents = relationship("Document", back_populates="owner", cascade="all, delete-orphan")
    ai_usage = relationship("AiUsage", back_populates="user", cascade="all, delete-orphan")

    @property
    def is_premium(self) -> bool:
        if self.plan != "premium":
            return False
        if self.premium_until and self.premium_until < datetime.utcnow():
            return False
        return True


class Document(Base):
    """Stores both CVs and cover letters — `kind` distinguishes them.
    `data` holds the full JSON blob the frontend already builds
    (personal info, experience, template id, letter content, etc.)."""

    __tablename__ = "documents"

    id = Column(String, primary_key=True, default=gen_id)
    owner_id = Column(String, ForeignKey("users.id"), nullable=False)
    kind = Column(String, nullable=False)  # "cv" | "letter"
    name = Column(String, default="Untitled")
    data = Column(Text, nullable=False)  # JSON-encoded document body
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    owner = relationship("User", back_populates="documents")


class AiUsage(Base):
    """One row per user per day — lets us cap free-tier AI calls
    without needing a separate rate-limiting service."""

    __tablename__ = "ai_usage"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(String, ForeignKey("users.id"), nullable=False)
    day = Column(Date, default=date.today)
    count = Column(Integer, default=0)

    user = relationship("User", back_populates="ai_usage")
