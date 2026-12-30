"""SQLite staging store for crawled source metadata and extracted assets (never auto-published)."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from uuid import uuid4

SCHEMA_SQL = """
PRAGMA foreign_keys = ON;
PRAGMA journal_mode = WAL;

CREATE TABLE IF NOT EXISTS crawl_runs (
    id TEXT PRIMARY KEY,
    source_id TEXT NOT NULL,
    source_name TEXT NOT NULL,
    adapter TEXT NOT NULL,
    trust_tier TEXT NOT NULL,
    page_url TEXT NOT NULL,
    final_url TEXT NOT NULL,
    http_status INTEGER NOT NULL,
    bytes INTEGER NOT NULL,
    article_sha256 TEXT NOT NULL,
    title TEXT NOT NULL,
    detected_years TEXT NOT NULL,
    detected_subjects TEXT NOT NULL,
    detected_exam_codes TEXT NOT NULL,
    review_status TEXT NOT NULL DEFAULT 'needs_review',
    auto_publish INTEGER NOT NULL DEFAULT 0 CHECK (auto_publish = 0),
    warnings_json TEXT NOT NULL,
    fetched_at TEXT NOT NULL,
    UNIQUE (source_id, page_url, article_sha256, adapter)
);

CREATE TABLE IF NOT EXISTS crawl_assets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT NOT NULL REFERENCES crawl_runs(id) ON DELETE CASCADE,
    source_id TEXT NOT NULL,
    role TEXT NOT NULL,
    format_hint TEXT NOT NULL,
    section TEXT NOT NULL,
    label TEXT NOT NULL,
    url TEXT NOT NULL,
    item_order INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS crawl_article_links (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT NOT NULL REFERENCES crawl_runs(id) ON DELETE CASCADE,
    source_id TEXT NOT NULL,
    title TEXT NOT NULL,
    url TEXT NOT NULL,
    grade_12_hint INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS crawl_external_refs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT NOT NULL REFERENCES crawl_runs(id) ON DELETE CASCADE,
    source_id TEXT NOT NULL,
    entry_type TEXT NOT NULL CHECK (entry_type IN ('external', 'blocked')),
    kind_or_reason TEXT NOT NULL,
    label TEXT NOT NULL,
    url TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS crawl_reference_answers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT NOT NULL REFERENCES crawl_runs(id) ON DELETE CASCADE,
    source_id TEXT NOT NULL,
    question_number INTEGER NOT NULL,
    answer_choice TEXT NOT NULL,
    verification_status TEXT NOT NULL DEFAULT 'unverified_reference'
);
"""


def connect_store(db_path: Path | str) -> sqlite3.Connection:
    path = Path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path))
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA_SQL)
    return conn


def save_bundle(db_path: Path | str, bundle: dict) -> dict:
    """Persist one ExtractedBundle into SQLite staging tables.

    Idempotent on (source_id, page_url, article_sha256, adapter): re-saving the
    same unchanged snapshot returns duplicate=True without duplicating child rows.
    """
    conn = connect_store(db_path)
    try:
        http = bundle.get("http") or {}
        meta = bundle.get("detected_metadata") or {}
        existing = conn.execute(
            """
            SELECT id FROM crawl_runs
            WHERE source_id = ? AND page_url = ? AND article_sha256 = ? AND adapter = ?
            """,
            (bundle["source_id"], bundle["page_url"], bundle["article_sha256"], bundle["adapter"]),
        ).fetchone()
        if existing is not None:
            return {"run_id": existing["id"], "duplicate": True}

        run_id = str(uuid4())
        with conn:
            conn.execute(
                """
                INSERT INTO crawl_runs (
                    id, source_id, source_name, adapter, trust_tier,
                    page_url, final_url, http_status, bytes, article_sha256,
                    title, detected_years, detected_subjects, detected_exam_codes,
                    review_status, auto_publish, warnings_json, fetched_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'needs_review', 0, ?, ?)
                """,
                (
                    run_id,
                    bundle["source_id"],
                    bundle.get("source_name", bundle["source_id"]),
                    bundle["adapter"],
                    bundle["trust_tier"],
                    bundle["page_url"],
                    bundle.get("final_url", bundle["page_url"]),
                    int(http.get("status_code", 200)),
                    int(http.get("bytes", 0)),
                    bundle["article_sha256"],
                    bundle.get("title", ""),
                    json.dumps(meta.get("years") or [], ensure_ascii=False),
                    json.dumps(meta.get("subjects") or [], ensure_ascii=False),
                    json.dumps(meta.get("exam_codes") or [], ensure_ascii=False),
                    json.dumps(bundle.get("warnings") or [], ensure_ascii=False),
                    bundle.get("fetched_at", ""),
                ),
            )
            for asset in bundle.get("assets") or []:
                conn.execute(
                    """
                    INSERT INTO crawl_assets (run_id, source_id, role, format_hint, section, label, url, item_order)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        run_id,
                        bundle["source_id"],
                        asset["role"],
                        asset.get("format_hint", "unknown"),
                        asset.get("section", ""),
                        asset.get("label", ""),
                        asset["url"],
                        int(asset.get("order", 0)),
                    ),
                )
            for item in bundle.get("article_links") or []:
                conn.execute(
                    """
                    INSERT INTO crawl_article_links (run_id, source_id, title, url, grade_12_hint)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (
                        run_id,
                        bundle["source_id"],
                        item.get("title", ""),
                        item["url"],
                        1 if item.get("grade_12_hint") else 0,
                    ),
                )
            for ref in bundle.get("external_references") or []:
                conn.execute(
                    """
                    INSERT INTO crawl_external_refs (run_id, source_id, entry_type, kind_or_reason, label, url)
                    VALUES (?, ?, 'external', ?, ?, ?)
                    """,
                    (
                        run_id,
                        bundle["source_id"],
                        ref.get("kind", "external_link"),
                        ref.get("label", ""),
                        ref["url"],
                    ),
                )
            for blk in bundle.get("blocked_links") or []:
                conn.execute(
                    """
                    INSERT INTO crawl_external_refs (run_id, source_id, entry_type, kind_or_reason, label, url)
                    VALUES (?, ?, 'blocked', ?, ?, ?)
                    """,
                    (
                        run_id,
                        bundle["source_id"],
                        blk.get("reason", "blocked"),
                        blk.get("label", ""),
                        blk["url"],
                    ),
                )
            for q_num, choice in sorted(
                (bundle.get("reference_answers") or {}).items(),
                key=lambda kv: int(kv[0]),
            ):
                conn.execute(
                    """
                    INSERT INTO crawl_reference_answers (run_id, source_id, question_number, answer_choice)
                    VALUES (?, ?, ?, ?)
                    """,
                    (run_id, bundle["source_id"], int(q_num), choice),
                )
        return {"run_id": run_id, "duplicate": False}
    finally:
        conn.close()
