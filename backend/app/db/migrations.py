"""Additive, repeatable upgrade for the pre-auth schema; run with application stopped."""
from sqlalchemy import inspect, text

from .database import Base


def migrate(engine):
    Base.metadata.create_all(engine)
    float_type = "DOUBLE PRECISION" if engine.dialect.name == "postgresql" else "DOUBLE"
    columns = {column["name"] for column in inspect(engine).get_columns("attempts")}
    if "configuration" not in columns:
        with engine.begin() as connection:
            connection.execute(text("ALTER TABLE attempts ADD COLUMN configuration JSON NULL"))
    if "rhythm_completed_at" not in columns:
        with engine.begin() as connection:
            connection.execute(text(f"ALTER TABLE attempts ADD COLUMN rhythm_completed_at {float_type} NULL"))
    if "rhythm_eligible_since" not in columns:
        with engine.begin() as connection:
            connection.execute(text(f"ALTER TABLE attempts ADD COLUMN rhythm_eligible_since {float_type} NULL"))
    if "user_id" not in columns:
        # MySQL DDL commits implicitly. Separate steps can be safely resumed after interruption.
        with engine.begin() as connection:
            connection.execute(text("ALTER TABLE attempts ADD COLUMN user_id VARCHAR(36) NULL REFERENCES users(id)"))
    indexes = {index["name"] for index in inspect(engine).get_indexes("attempts")}
    if "ix_attempts_user_id" not in indexes:
        with engine.begin() as connection:
            connection.execute(text("CREATE INDEX ix_attempts_user_id ON attempts (user_id)"))
    if engine.dialect.name == "mysql":
        foreign_keys = inspect(engine).get_foreign_keys("attempts")
        if not any(key["constrained_columns"] == ["user_id"] for key in foreign_keys):
            with engine.begin() as connection:
                connection.execute(text("ALTER TABLE attempts ADD CONSTRAINT fk_attempts_user FOREIGN KEY (user_id) REFERENCES users(id)"))

    # create_all adds new discovery/asset tables, but does not add indexes to
    # existing tables. Index.create(checkfirst) is repeatable on both DBs.
    for index in Base.metadata.tables["attempts"].indexes:
        if index.name in {"ix_attempts_user_deadline", "ix_attempts_started_version"}:
            index.create(engine, checkfirst=True)
    for index in Base.metadata.tables["exam_versions"].indexes:
        if index.name == "ix_exam_versions_subject":
            index.create(engine, checkfirst=True)
    for index in Base.metadata.tables["study_sessions"].indexes:
        index.create(engine, checkfirst=True)

    feedback_columns = {column["name"] for column in inspect(engine).get_columns("exam_feedback")}
    if "criteria_ratings" not in feedback_columns:
        with engine.begin() as connection:
            connection.execute(text("ALTER TABLE exam_feedback ADD COLUMN criteria_ratings JSON NULL"))
    if "criteria_comments" not in feedback_columns:
        with engine.begin() as connection:
            connection.execute(text("ALTER TABLE exam_feedback ADD COLUMN criteria_comments JSON NULL"))
    if "contact_email" not in feedback_columns:
        with engine.begin() as connection:
            connection.execute(text("ALTER TABLE exam_feedback ADD COLUMN contact_email VARCHAR(254) NULL"))

    for index in Base.metadata.tables["question_reports"].indexes:
        index.create(engine, checkfirst=True)
