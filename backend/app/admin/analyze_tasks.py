"""Disk-backed async analysis tasks and chunked file upload sessions for /admin/crawl.

Keeping every HTTP request small (< 700 KB) and fast (< 1 s) avoids Vercel's
serverless timeout/payload cap and Caddy's 1 MB body / 30 s header limits while
crawling and Tesseract OCR run in a background thread.
"""

from __future__ import annotations

import base64
import json
import os
import re
import shutil
import threading
import time
from pathlib import Path
from typing import Callable
from uuid import uuid4

from worker.exam_builder import analyze_from_uploads, analyze_from_url, match_url_to_profile
from worker.ocr import MAX_BYTES, MAX_FILES, MAX_TOTAL

HEX_ID = re.compile(r"^[0-9a-f]{32}$")
TASK_TTL_SECONDS = 7200
MAX_CHUNK_BYTES = 750 * 1024


def _atomic_write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(f".{uuid4().hex}.tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    try:
        for attempt in range(10):
            try:
                os.replace(tmp, path)
                return
            except PermissionError:
                if attempt == 9:
                    raise
                time.sleep(0.01)
    finally:
        tmp.unlink(missing_ok=True)


class AnalyzeStore:
    def __init__(self, root: Path, *, post_process: Callable[[dict], dict] | None = None):
        self.root = Path(root)
        self.tasks_dir = self.root / "analyze-tasks"
        self.sessions_dir = self.root / "analyze-sessions"
        self.tasks_dir.mkdir(parents=True, exist_ok=True)
        self.sessions_dir.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._post_process = post_process

    def _prune_expired(self) -> None:
        cutoff = time.time() - TASK_TTL_SECONDS
        for path in self.tasks_dir.glob("*.json"):
            try:
                if path.stat().st_mtime < cutoff:
                    path.unlink(missing_ok=True)
            except OSError:
                pass
        for path in self.sessions_dir.iterdir():
            try:
                if path.is_dir() and path.stat().st_mtime < cutoff:
                    shutil.rmtree(path, ignore_errors=True)
            except OSError:
                pass

    def _task_path(self, task_id: str) -> Path:
        if not HEX_ID.match(task_id or ""):
            raise ValueError("Mã tác vụ không hợp lệ.")
        return self.tasks_dir / f"{task_id}.json"

    def _session_path(self, session_id: str) -> Path:
        if not HEX_ID.match(session_id or ""):
            raise ValueError("Mã phiên tải ảnh không hợp lệ.")
        path = self.sessions_dir / session_id
        if not path.is_dir():
            raise LookupError("Không tìm thấy phiên tải ảnh hoặc phiên đã hết hạn.")
        return path

    def _write_task(self, task_id: str, state: dict) -> dict:
        with self._lock:
            _atomic_write_json(self._task_path(task_id), state)
        return state

    def get_task(self, task_id: str) -> dict | None:
        try:
            path = self._task_path(task_id)
        except ValueError:
            return None
        for attempt in range(5):
            if not path.exists():
                return None
            try:
                return json.loads(path.read_text(encoding="utf-8"))
            except PermissionError:
                if attempt == 4:
                    return None
                time.sleep(0.01)
            except (OSError, ValueError):
                return None
        return None

    def _spawn(self, task_id: str, initial_stage: str, runner: Callable[[Callable[[str, int], None]], dict]) -> dict:
        self._prune_expired()
        state = {
            "task_id": task_id,
            "status": "running",
            "stage": initial_stage,
            "progress": 5,
            "created_at": time.time(),
            "updated_at": time.time(),
            "result": None,
            "error": None,
        }
        self._write_task(task_id, state)

        def on_progress(stage: str, percent: int) -> None:
            state["stage"] = stage
            state["progress"] = percent
            state["updated_at"] = time.time()
            self._write_task(task_id, state)

        def worker_fn() -> None:
            try:
                result = runner(on_progress)
                if self._post_process is not None:
                    result = self._post_process(result)
                state.update(
                    status="done",
                    stage="Hoàn tất phân tích đề thi.",
                    progress=100,
                    result=result,
                    error=None,
                    updated_at=time.time(),
                )
            except ValueError as err:
                state.update(status="failed", error=str(err), updated_at=time.time())
            except Exception as err:
                state.update(
                    status="failed",
                    error=f"Không thể phân tích đề ({type(err).__name__}: {err}).",
                    updated_at=time.time(),
                )
            finally:
                self._write_task(task_id, state)

        threading.Thread(target=worker_fn, name=f"testtap-analyze-{task_id[:8]}", daemon=True).start()
        return {
            "task_id": state["task_id"],
            "status": state["status"],
            "stage": state["stage"],
            "progress": state["progress"],
        }

    def start_url_task(self, url: str, *, subject: str = "", exam_code: str = "") -> dict:
        # Validate URL synchronously before returning 202 so unsupported URLs fail immediately with 422.
        match_url_to_profile(url)
        task_id = uuid4().hex
        return self._spawn(
            task_id,
            "Đang kết nối trang chính thống…",
            lambda cb: analyze_from_url(url, subject=subject, exam_code=exam_code, on_progress=cb),
        )

    def start_uploads_task(
        self,
        exam_blobs: list[bytes],
        answer_blobs: list[bytes],
        *,
        title: str = "",
        subject: str = "english",
        exam_code: str = "",
        duration_seconds: int | None = None,
        offline_mode: bool = False,
    ) -> dict:
        if not exam_blobs:
            raise ValueError("Cần tải lên ít nhất 1 ảnh chụp trang đề thi.")
        task_id = uuid4().hex
        return self._spawn(
            task_id,
            "Đang chuẩn bị Layout OCR cục bộ (0 API)…" if offline_mode else "Đang chuẩn bị OCR ảnh đề thi…",
            lambda cb: analyze_from_uploads(
                exam_blobs,
                answer_blobs,
                title=title,
                subject=subject,
                exam_code=exam_code,
                duration_seconds=duration_seconds,
                offline_mode=offline_mode,
                on_progress=cb,
            ),
        )

    def create_session(self) -> dict:
        self._prune_expired()
        session_id = uuid4().hex
        session_dir = self.sessions_dir / session_id
        (session_dir / "exam").mkdir(parents=True, exist_ok=True)
        (session_dir / "answer").mkdir(parents=True, exist_ok=True)
        return {"session_id": session_id}

    def append_chunk(
        self,
        session_id: str,
        *,
        role: str,
        file_index: int,
        chunk_index: int,
        data_b64: str,
    ) -> dict:
        if role not in {"exam", "answer"}:
            raise ValueError("Nhóm file không hợp lệ (chỉ nhận 'exam' hoặc 'answer').")
        if not isinstance(file_index, int) or not (0 <= file_index < MAX_FILES):
            raise ValueError(f"Mỗi nhóm tối đa {MAX_FILES} file.")
        if not isinstance(chunk_index, int) or chunk_index < 0 or chunk_index > 100:
            raise ValueError("Chỉ số mảnh dữ liệu không hợp lệ.")
        try:
            raw = base64.b64decode(data_b64, validate=True)
        except Exception:
            raise ValueError("Dữ liệu base64 không hợp lệ.") from None
        if not raw or len(raw) > MAX_CHUNK_BYTES:
            raise ValueError("Mỗi mảnh tải lên không được rỗng và tối đa 750 KiB.")

        session_dir = self._session_path(session_id)
        role_dir = session_dir / role
        target = role_dir / f"{file_index:03d}.bin"
        mode = "wb" if chunk_index == 0 else "ab"
        with self._lock:
            existing = target.stat().st_size if (mode == "ab" and target.exists()) else 0
            if existing + len(raw) > MAX_BYTES:
                raise ValueError("Mỗi file tối đa 10 MiB.")
            total = sum(p.stat().st_size for p in session_dir.rglob("*.bin")) - (
                target.stat().st_size if (mode == "wb" and target.exists()) else 0
            )
            if total + len(raw) > MAX_TOTAL:
                raise ValueError("Tổng dung lượng các file tối đa 50 MiB.")
            with target.open(mode) as fh:
                fh.write(raw)
        return {"ok": True, "bytes": existing + len(raw)}

    def start_session_task(
        self,
        session_id: str,
        *,
        title: str = "",
        subject: str = "english",
        exam_code: str = "",
        duration_seconds: int | None = None,
        offline_mode: bool = False,
    ) -> dict:
        session_dir = self._session_path(session_id)
        try:
            exam_paths = sorted((session_dir / "exam").glob("*.bin"))
            answer_paths = sorted((session_dir / "answer").glob("*.bin"))
            exam_blobs = [p.read_bytes() for p in exam_paths]
            answer_blobs = [p.read_bytes() for p in answer_paths]
        finally:
            shutil.rmtree(session_dir, ignore_errors=True)
        return self.start_uploads_task(
            exam_blobs,
            answer_blobs,
            title=title,
            subject=subject,
            exam_code=exam_code,
            duration_seconds=duration_seconds,
            offline_mode=offline_mode,
        )
