import os

from sqlalchemy import JSON, Float, ForeignKey, Integer, String, UniqueConstraint, create_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker


class Base(DeclarativeBase):
    pass


class OcrJob(Base):
    __tablename__ = "ocr_jobs"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    created_at: Mapped[float] = mapped_column(Float(53), index=True)
    status: Mapped[str] = mapped_column(String(32), index=True)
    fingerprint: Mapped[str] = mapped_column(String(64), index=True)
    content: Mapped[dict] = mapped_column(JSON)


class User(Base):
    __tablename__ = "users"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    google_sub: Mapped[str] = mapped_column(String(255), unique=True)
    name: Mapped[str] = mapped_column(String(255))
    email: Mapped[str] = mapped_column(String(320))


class AuthSession(Base):
    __tablename__ = "auth_sessions"
    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    expires_at: Mapped[float] = mapped_column(Float(53), index=True)


class OAuthTransaction(Base):
    __tablename__ = "oauth_transactions"
    state_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    browser_hash: Mapped[str] = mapped_column(String(64))
    nonce: Mapped[str] = mapped_column(String(64))
    verifier: Mapped[str] = mapped_column(String(128))
    return_to: Mapped[str] = mapped_column(String(1024))
    expires_at: Mapped[float] = mapped_column(Float(53), index=True)


class ExamVersion(Base):
    __tablename__ = "exam_versions"
    __table_args__ = (UniqueConstraint("exam_id", "version"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    exam_id: Mapped[str] = mapped_column(String(128), index=True)
    version: Mapped[int] = mapped_column(Integer)
    subject: Mapped[str] = mapped_column(String(64))
    content: Mapped[dict] = mapped_column(JSON)


class Attempt(Base):
    __tablename__ = "attempts"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    owner_hash: Mapped[str] = mapped_column(String(64), index=True)
    user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True, index=True)
    version_id: Mapped[str] = mapped_column(ForeignKey("exam_versions.id"))
    started_at: Mapped[float] = mapped_column(Float(53))
    ends_at: Mapped[float] = mapped_column(Float(53), index=True)
    answers: Mapped[dict] = mapped_column(JSON, default=dict)
    result: Mapped[dict | None] = mapped_column(JSON(none_as_null=True), nullable=True)
    rhythm_completed_at: Mapped[float | None] = mapped_column(Float(53), nullable=True)
    rhythm_eligible_since: Mapped[float | None] = mapped_column(Float(53), nullable=True)


class StudyLease(Base):
    __tablename__ = "study_leases"
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), primary_key=True)
    stream: Mapped[str] = mapped_column(String(36))
    attempt_id: Mapped[str] = mapped_column(String(36))
    sequence: Mapped[int] = mapped_column(Integer)
    received_at: Mapped[float] = mapped_column(Float(53))
    released: Mapped[int] = mapped_column(Integer, default=0)


class StudyTime(Base):
    __tablename__ = "study_times"
    attempt_id: Mapped[str] = mapped_column(ForeignKey("attempts.id"), primary_key=True)
    day: Mapped[str] = mapped_column(String(10), primary_key=True)
    seconds: Mapped[float] = mapped_column(Float(53), default=0)


class StudyStream(Base):
    """Retired stream IDs remain recorded so delayed packets cannot reacquire."""
    __tablename__ = "study_streams"
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), primary_key=True)
    stream: Mapped[str] = mapped_column(String(36), primary_key=True)


def database(url=None):
    runtime = url is None
    url = url or os.environ.get("DATABASE_URL")
    if not url:
        raise RuntimeError("Cần cấu hình DATABASE_URL; xem backend/README.md.")
    if runtime and not url.startswith("mysql+pymysql://"):
        raise RuntimeError("Ứng dụng TestTap chỉ sử dụng MySQL (mysql+pymysql://).")
    engine = create_engine(url, pool_pre_ping=True)
    return engine, sessionmaker(engine, expire_on_commit=False)
