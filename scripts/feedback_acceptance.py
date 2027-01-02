"""Guest post-submission feedback browser acceptance on real FastAPI + PostgreSQL/MySQL QA + built SPA."""
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import sys
import tempfile
import threading
import time
from uuid import uuid4

import httpx
import uvicorn
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import select

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "backend"), str(ROOT / "backend/tests"), str(ROOT)]
from app.db.database import ExamFeedback, FeedbackPromptState, database
from app.exams.importer import publish
from app.main import create_app
from app.db.migrations import migrate
from test_api import fixture


def main():
    output = ROOT / "artifacts/exam-feedback"
    output.mkdir(parents=True, exist_ok=True)
    url = os.environ.get("TEST_DATABASE_URL", "").strip()
    if not url:
        raise RuntimeError("TEST_DATABASE_URL must be set to a dedicated PostgreSQL or MySQL QA database.")
    engine, factory = database(url)
    migrate(engine)
    from sqlalchemy import delete
    from app.db.database import Base
    with engine.begin() as conn:
        for table in reversed(Base.metadata.sorted_tables):
            conn.execute(delete(table))
    pkg = fixture()
    exam_id = pkg["exam"]["id"]
    publish(factory, pkg)

    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    origin = f"http://127.0.0.1:{port}"
    old_origin = os.environ.get("APP_ORIGIN")
    os.environ["APP_ORIGIN"] = origin

    app = create_app(factory, secure_cookie=False)
    page = (ROOT / "frontend/dist/index.html").read_text(encoding="utf-8")
    app.mount("/assets", StaticFiles(directory=ROOT / "frontend/dist/assets"), name="feedback-qa-assets")

    @app.get("/{path:path}")
    def spa(path: str):
        return HTMLResponse(page)

    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()

    session_name = "feedback-qa-" + uuid4().hex[:10]
    browser = ROOT / "frontend/node_modules/agent-browser/bin/agent-browser.js"
    checks = []

    def call(*args):
        result = subprocess.run(
            ["node", str(browser), "--session", session_name, "--json", *map(str, args)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=60,
            env={**os.environ, "NO_PROXY": "127.0.0.1,localhost"},
        )
        if result.returncode:
            raise AssertionError(result.stderr or result.stdout)
        parsed = json.loads(result.stdout)
        if not parsed.get("success"):
            raise AssertionError(parsed.get("error") or result.stdout)
        return parsed.get("data", {})

    def wait_for(expr: str, timeout: float = 15.0):
        deadline = time.time() + timeout
        while time.time() < deadline:
            value = call("eval", expr).get("result")
            if value:
                return value
            time.sleep(0.25)
        raise AssertionError(f"Timed out waiting for: {expr}")

    def click_button(label: str):
        snapshot = call("snapshot", "-i")["snapshot"]
        match = re.search(rf'- button "{re.escape(label)}".*?\[ref=(e\d+)\]', snapshot)
        if not match:
            raise AssertionError(f"Button not found: {label}\n{snapshot[:600]}")
        call("click", "@" + match.group(1))

    try:
        for _ in range(40):
            try:
                if httpx.get(f"{origin}/api/health/ready", timeout=1).status_code == 200:
                    break
            except Exception:
                time.sleep(0.15)
        else:
            raise RuntimeError("FastAPI QA server did not become ready.")

        # 1. Start and submit first guest attempt via real browser flow
        call("set", "viewport", "1280", "900")
        call("open", f"{origin}/exams/{exam_id}")
        wait_for("document.body.innerText.includes('Bắt đầu làm bài')")
        click_button("Bắt đầu làm bài")
        wait_for("location.pathname.startsWith('/attempts/') && !!document.querySelector('.answer-options input')")
        call("eval", "document.querySelector('.answer-options input').click()")
        time.sleep(0.3)
        click_button("Nộp bài")
        wait_for("!!document.querySelector('dialog[open]')")
        click_button("Nộp bài ngay")
        wait_for("location.pathname.startsWith('/results/') && document.querySelector('.feedback-card.is-initial') !== null")
        initial_check = call(
            "eval",
            """(() => ({
              hasBlockingBackdrop: document.querySelector('.feedback-modal-backdrop') !== null,
              bodyOverflow: document.body.style.overflow,
              hasResultSummary: document.querySelector('.result-summary') !== null,
              hasReviewWorkspace: document.querySelector('.review-workspace') !== null,
              hasReportButton: document.querySelector('.question-report-trigger') !== null,
            }))()""",
        )["result"]
        assert not initial_check["hasBlockingBackdrop"], initial_check
        assert initial_check["bodyOverflow"] != "hidden", initial_check
        assert initial_check["hasResultSummary"] and initial_check["hasReviewWorkspace"], initial_check
        assert initial_check["hasReportButton"], initial_check
        call("screenshot", str(output / "feedback-initial-1280.png"), "--full")
        checks.append({"step": "first_submission_initial_1280", "passed": True, **initial_check})

        # 2. Expand inline at 1440px by clicking 4 stars, fill criteria comment + optional email
        call("set", "viewport", "1440", "1000")
        call("eval", "document.querySelectorAll('.feedback-star')[3].click()")
        wait_for("document.querySelector('.feedback-card.is-expanded') !== null")
        call(
            "eval",
            """(() => {
              const inputs = [...document.querySelectorAll('.feedback-criterion-field input')];
              const setter = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set;
              setter.call(inputs[2], 'Lời giải rõ ràng, dễ theo dõi.');
              inputs[2].dispatchEvent(new Event('input', { bubbles: true }));
              const emailInput = document.querySelector('.feedback-email-field input');
              setter.call(emailInput, 'student@example.com');
              emailInput.dispatchEvent(new Event('input', { bubbles: true }));
              return inputs.length === 4;
            })()""",
        )
        time.sleep(0.2)
        call("screenshot", str(output / "feedback-expanded-1440.png"), "--full")
        checks.append({"step": "expanded_positive_1440", "passed": True})

        # 3. Switch to 2 stars & mobile 390px: verify low-rating class + no horizontal overflow
        call("set", "viewport", "390", "844")
        call("eval", "document.querySelectorAll('.feedback-star')[1].click()")
        wait_for("document.querySelector('.feedback-card.is-low-rating') !== null")
        mobile_check = call(
            "eval",
            """(() => ({
              noOverflow: document.documentElement.scrollWidth <= window.innerWidth + 1,
              criteriaCount: document.querySelectorAll('.feedback-criterion-field input').length,
              caption: document.querySelector('.feedback-card-caption')?.textContent?.trim() || '',
            }))()""",
        )["result"]
        assert mobile_check["noOverflow"], mobile_check
        assert mobile_check["criteriaCount"] == 4, mobile_check
        assert "2/5 sao" in mobile_check["caption"], mobile_check
        time.sleep(0.2)
        call("screenshot", str(output / "feedback-low-rating-390.png"), "--full")
        checks.append({"step": "low_rating_mobile_390", "passed": True, **mobile_check})

        # 4. Submit feedback at 1440px and verify thank-you banner + DB persistence + reload cooldown
        call("set", "viewport", "1440", "1000")
        call("eval", "document.querySelectorAll('.feedback-star')[4].click()")
        wait_for("!document.querySelector('.feedback-card.is-low-rating')")
        call(
            "eval",
            """(() => {
              const btn = [...document.querySelectorAll('.feedback-card-actions button')].find(b => b.textContent.includes('Xác nhận'));
              btn.click();
              return true;
            })()""",
        )
        wait_for("document.querySelector('.feedback-card-submitted') !== null")
        call("screenshot", str(output / "feedback-submitted-1440.png"), "--full")
        checks.append({"step": "submitted_thankyou_1440", "passed": True})

        # Verify DB persistence
        with factory() as session:
            fb = session.scalar(select(ExamFeedback))
            state = session.scalar(select(FeedbackPromptState))
            assert fb is not None and fb.rating == 5, fb
            assert fb.contact_email == "student@example.com", fb.contact_email
            assert state is not None and state.last_action == "submitted", state

        # Reload page -> prompt must stay hidden (cooldown active)
        call("reload")
        wait_for("document.querySelector('.result-summary') !== null")
        time.sleep(0.3)
        hidden_after_reload = call("eval", "document.querySelector('.feedback-card') === null")["result"]
        assert hidden_after_reload, "Feedback card reappeared after reload!"
        checks.append({"step": "hidden_after_reload_cooldown", "passed": True})

        (output / "checks.json").write_text(json.dumps(checks, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(json.dumps({"passed": len(checks), "checks": checks}, ensure_ascii=False))
    finally:
        try:
            call("close")
        except Exception:
            pass
        server.should_exit = True
        thread.join(timeout=5)
        if old_origin is None:
            os.environ.pop("APP_ORIGIN", None)
        else:
            os.environ["APP_ORIGIN"] = old_origin
        engine.dispose()


if __name__ == "__main__":
    main()
