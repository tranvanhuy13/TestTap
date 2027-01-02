import os

from sqlalchemy import JSON, BigInteger, CheckConstraint, Float, ForeignKey, Index, Integer, LargeBinary, String, UniqueConstraint, create_engine
from sqlalchemy.engine import make_url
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


class UserControl(Base):
    __tablename__ = "user_controls"
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    status: Mapped[str] = mapped_column(String(16), default="active")
    joined_at: Mapped[float | None] = mapped_column(Float(53), nullable=True)
    last_login_at: Mapped[float | None] = mapped_column(Float(53), nullable=True)
    __table_args__ = (CheckConstraint("status IN ('active', 'locked')", name="ck_user_control_status"),)


class AdminAudit(Base):
    __tablename__ = "admin_audit"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    actor_id: Mapped[str] = mapped_column(String(36), index=True)
    actor_name: Mapped[str] = mapped_column(String(255))
    target_id: Mapped[str] = mapped_column(String(36), index=True)
    target_name: Mapped[str] = mapped_column(String(255))
    action: Mapped[str] = mapped_column(String(24))
    reason: Mapped[str] = mapped_column(String(500))
    created_at: Mapped[float] = mapped_column(Float(53), index=True)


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
    __table_args__ = (
        UniqueConstraint("exam_id", "version"),
        Index("ix_exam_versions_subject", "subject"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    exam_id: Mapped[str] = mapped_column(String(128), index=True)
    version: Mapped[int] = mapped_column(Integer)
    subject: Mapped[str] = mapped_column(String(64))
    content: Mapped[dict] = mapped_column(JSON)


class ExamAsset(Base):
    """Immutable binary/SVG figure assets referenced by published exam versions."""
    __tablename__ = "exam_assets"
    sha256: Mapped[str] = mapped_column(String(64), primary_key=True)
    mime_type: Mapped[str] = mapped_column(String(64))
    content: Mapped[bytes] = mapped_column(LargeBinary(length=16_777_215))
    size_bytes: Mapped[int] = mapped_column(Integer)
    width: Mapped[int | None] = mapped_column(Integer, nullable=True)
    height: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[float] = mapped_column(Float(53))


class Attempt(Base):
    __tablename__ = "attempts"
    __table_args__ = (
        Index("ix_attempts_user_deadline", "user_id", "ends_at", "id"),
        Index("ix_attempts_started_version", "started_at", "version_id"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    owner_hash: Mapped[str] = mapped_column(String(64), index=True)
    user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True, index=True)
    version_id: Mapped[str] = mapped_column(ForeignKey("exam_versions.id"))
    started_at: Mapped[float] = mapped_column(Float(53))
    ends_at: Mapped[float] = mapped_column(Float(53), index=True)
    answers: Mapped[dict] = mapped_column(JSON, default=dict)
    configuration: Mapped[dict | None] = mapped_column(JSON(none_as_null=True), nullable=True)
    result: Mapped[dict | None] = mapped_column(JSON(none_as_null=True), nullable=True)
    rhythm_completed_at: Mapped[float | None] = mapped_column(Float(53), nullable=True)
    rhythm_eligible_since: Mapped[float | None] = mapped_column(Float(53), nullable=True)


class StudySession(Base):
    """Untimed per-question instant study sessions isolated from timed attempts/stats."""
    __tablename__ = "study_sessions"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    owner_hash: Mapped[str] = mapped_column(String(64), index=True)
    user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True, index=True)
    version_id: Mapped[str] = mapped_column(ForeignKey("exam_versions.id"))
    created_at: Mapped[float] = mapped_column(Float(53))
    updated_at: Mapped[float] = mapped_column(Float(53))
    configuration: Mapped[dict] = mapped_column(JSON)
    checks: Mapped[dict] = mapped_column(JSON, default=dict)


class WithdrawnExam(Base):
    """Logical exam withdrawal preserves immutable versions and owned attempts."""
    __tablename__ = "withdrawn_exams"
    exam_id: Mapped[str] = mapped_column(String(128), primary_key=True)


class RecentExamView(Base):
    __tablename__ = "recent_exam_views"
    __table_args__ = (Index("ix_recent_views_user_time", "user_id", "last_viewed_at", "exam_id"),)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), primary_key=True)
    # ExamVersion is keyed by version, not logical exam ID. Resolve the latest
    # published version at read time without pinning a recent view to old content.
    exam_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    last_viewed_at: Mapped[float] = mapped_column(Float(53))


class ArchivedExamStarts(Base):
    """Anonymous counts replacing guest attempts removed by retention."""
    __tablename__ = "archived_exam_starts"
    __table_args__ = (
        CheckConstraint("starts > 0", name="ck_archived_starts_positive"),
        Index("ix_archived_starts_day_exam", "day", "exam_id"),
    )
    exam_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    day: Mapped[str] = mapped_column(String(10), primary_key=True)
    starts: Mapped[int] = mapped_column(BigInteger)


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


class ExamFeedback(Base):
    __tablename__ = "exam_feedback"
    __table_args__ = (
        CheckConstraint("rating >= 1 AND rating <= 5", name="ck_exam_feedback_rating"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    attempt_id: Mapped[str | None] = mapped_column(
        ForeignKey("attempts.id", ondelete="SET NULL"), nullable=True, unique=True
    )
    exam_version_id: Mapped[str] = mapped_column(String(36), index=True)
    user_id: Mapped[str | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    guest_session_hash: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    rating: Mapped[int] = mapped_column(Integer)
    criteria_ratings: Mapped[dict | None] = mapped_column(JSON(none_as_null=True), nullable=True)
    criteria_comments: Mapped[dict | None] = mapped_column(JSON(none_as_null=True), nullable=True)
    selected_tags: Mapped[list] = mapped_column(JSON, default=list)
    continue_intent: Mapped[str | None] = mapped_column(String(16), nullable=True)
    comment: Mapped[str | None] = mapped_column(String(300), nullable=True)
    contact_email: Mapped[str | None] = mapped_column(String(254), nullable=True)
    prompt_version: Mapped[str] = mapped_column(String(16), default="v2")
    created_at: Mapped[float] = mapped_column(Float(53), index=True)


class FeedbackPromptState(Base):
    __tablename__ = "feedback_prompt_states"
    __table_args__ = (
        CheckConstraint("last_action IN ('submitted', 'dismissed')", name="ck_feedback_prompt_action"),
    )
    subject_key: Mapped[str] = mapped_column(String(80), primary_key=True)
    last_action: Mapped[str] = mapped_column(String(16))
    dismiss_count: Mapped[int] = mapped_column(Integer, default=0)
    attempts_at_last_action: Mapped[int] = mapped_column(Integer, default=0)
    next_eligible_at: Mapped[float] = mapped_column(Float(53), index=True)
    updated_at: Mapped[float] = mapped_column(Float(53))


class QuestionReport(Base):
    __tablename__ = "question_reports"
    __table_args__ = (
        CheckConstraint("status IN ('open', 'resolved', 'dismissed')", name="ck_question_reports_status"),
        UniqueConstraint("attempt_id", "question_id", name="uq_question_reports_attempt_question"),
        Index("ix_question_reports_status_created", "status", "created_at"),
        Index("ix_question_reports_exam_question", "exam_version_id", "question_id"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    attempt_id: Mapped[str | None] = mapped_column(
        ForeignKey("attempts.id", ondelete="SET NULL"), nullable=True, index=True
    )
    exam_version_id: Mapped[str] = mapped_column(String(36), index=True)
    question_id: Mapped[str] = mapped_column(String(128), index=True)
    question_number: Mapped[int] = mapped_column(Integer)
    reason: Mapped[str] = mapped_column(String(32), index=True)
    detail: Mapped[str | None] = mapped_column(String(500), nullable=True)
    user_id: Mapped[str | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    guest_session_hash: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    status: Mapped[str] = mapped_column(String(16), default="open", index=True)
    created_at: Mapped[float] = mapped_column(Float(53), index=True)


SUPPORTED_POSTGRES_DRIVERS = {"postgresql", "postgresql+psycopg", "postgres"}
SUPPORTED_MYSQL_DRIVERS = {"mysql+pymysql"}


def normalize_database_url(url: str) -> str:
    """Validate and normalize Neon/PostgreSQL or MySQL application URLs."""
    cleaned = (url or "").strip()
    if not cleaned:
        raise RuntimeError("Cần cấu hình DATABASE_URL; xem backend/README.md.")
    parsed = make_url(cleaned)
    driver = parsed.drivername
    if driver in SUPPORTED_POSTGRES_DRIVERS:
        if driver != "postgresql+psycopg":
            return parsed.set(drivername="postgresql+psycopg").render_as_string(hide_password=False)
        return cleaned
    if driver in SUPPORTED_MYSQL_DRIVERS:
        return cleaned
    raise RuntimeError("DATABASE_URL phải dùng PostgreSQL (Neon) hoặc MySQL/PyMySQL.")


def is_postgres_url(url: str | None) -> bool:
    if not url or not url.strip():
        return False
    try:
        return make_url(url.strip()).drivername in SUPPORTED_POSTGRES_DRIVERS
    except Exception:
        return False


def is_neon_pooled_url(url: str) -> bool:
    host = (make_url(url).host or "").lower()
    return "-pooler." in host


def database(url=None):
    raw_url = url if url is not None else os.environ.get("DATABASE_URL")
    normalized = normalize_database_url(raw_url or "")
    parsed = make_url(normalized)
    options: dict = {}
    if parsed.drivername == "postgresql+psycopg":
        connect_args: dict = {"connect_timeout": 15}
        if is_neon_pooled_url(normalized):
            # Neon PgBouncer transaction pooling does not support session-level prepared statements.
            connect_args["prepare_threshold"] = None
        options = {
            "connect_args": connect_args,
            "pool_size": 5,
            "max_overflow": 5,
            "pool_recycle": 300,
        }
    engine = create_engine(normalized, pool_pre_ping=True, hide_parameters=True, **options)
    return engine, sessionmaker(engine, expire_on_commit=False)
