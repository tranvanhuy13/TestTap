"""UI regression with synthetic API fixtures; does not verify Google or MySQL.

Run after frontend build. The fixture HTTP server is loopback-only and never
imports the production app, creates account sessions, or modifies a database.
"""
import json
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import re
import subprocess
import threading
from urllib.parse import parse_qs, urlparse
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "artifacts/account-ui"


def main():
    OUTPUT.mkdir(parents=True, exist_ok=True)
    state = {"error": False, "expired": False, "delay": True, "legacy": False, "missingCounts": False,
             "authDelay": False, "authError": False, "userId": "ui-fixture"}
    counts = {}
    auth_ready = threading.Event()
    auth_started = threading.Event()
    ready = threading.Event()
    rows = [{"id": f"synthetic-{i}", "exam": {"title": f"Bài luyện tổng hợp {i + 1}", "subject": "english", "questionCount": 10},
             "score": i % 11, "elapsedSeconds": 300 + i, "submittedAt": f"2026-12-{18 - i % 8:02}T05:00:00Z"}
            for i in range(24)]

    class Handler(SimpleHTTPRequestHandler):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, directory=str(ROOT / "frontend/dist"), **kwargs)

        def log_message(self, *args):
            pass

        def do_GET(self):
            url = urlparse(self.path)
            if url.path.startswith("/api/"):
                counts[url.path] = counts.get(url.path, 0) + 1
                params = parse_qs(url.query)
                if url.path == "/api/me/statistics" and state["delay"]:
                    ready.wait(timeout=10)
                status = 200
                if url.path == "/api/auth/me":
                    result = {"user": None if state["expired"] else {"id": state["userId"], "name": "Học viên QA", "email": "qa@example.test"}}
                    if state["authError"]:
                        status, result = 503, {"message": "Không thể kiểm tra phiên đăng nhập."}
                    if state["authDelay"]:
                        auth_started.set()
                        auth_ready.wait(timeout=15)
                elif url.path == "/api/auth/google/start":
                    state["returnTo"] = params.get("returnTo", [""])[0]
                    result = {"url": "/__fixture_google_start"}
                elif state["expired"]:
                    status, result = 401, {"message": "Phiên đăng nhập đã hết hạn."}
                elif url.path == "/api/me/study-rhythm":
                    result = {"source":"server", "today":"2026-12-22", "year":int(params.get("year", [2026])[0]),
                              "availableYears":[2026,2025], "days":[], "summary":{"learned":0,"streak":0,"best":0,
                              "weekStart":"2026-12-21","weekDays":[f"2026-12-{day}" for day in range(21,28)]}}
                elif state["error"]:
                    status, result = 503, {"message": "Không thể tải kết quả. Hãy thử lại."}
                else:
                    selected = rows if params.get("subject", [""])[0] != "math" else []
                    search = params.get("search", [""])[0]
                    selected = [row for row in selected if search.lower() in row["exam"]["title"].lower()]
                    if state["legacy"]:
                        selected = rows  # The old API ignores report filters.
                    if url.path == "/api/me/attempts":
                        offset = int(params.get("offset", [0])[0])
                        result = {"items": selected[offset:offset + 20], "total": len(selected), "availableSubjects": ["english", "math"]}
                    else:
                        result = {"submittedCount": len(selected), "averageScore": 6.25 if selected else None,
                                  "totalSeconds": 7200 if selected else 0, "totalQuestions": 240 if selected else 0,
                                  "correctCount": 150 if selected else 0, "incorrectCount": 60 if selected else 0,
                                  "unansweredCount": 30 if selected else 0, "availableSubjects": ["english", "math"],
                                  "bySubject": [{"subject": "english", "submittedCount": 24, "averageScore": 6.25}] if selected else [],
                                  "recentAttempts": [{"id": r["id"], "title": r["exam"]["title"], "score": r["score"],
                                                      "submittedAt": r["submittedAt"]} for r in reversed(selected[:8])]}
                if state["legacy"] and url.path in ("/api/me/attempts", "/api/me/statistics"):
                    for key in ("availableSubjects", "incorrectCount", "unansweredCount"):
                        result.pop(key, None)
                if state["missingCounts"] and url.path == "/api/me/statistics":
                    result.pop("incorrectCount", None)
                    result.pop("unansweredCount", None)
                payload = json.dumps(result).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                try:
                    self.wfile.write(payload)
                except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                    pass  # Aborted /me responses are deliberately exercised below.
                return
            if not url.path.startswith("/assets/"):
                self.path = "/index.html"
            super().do_GET()

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    session = "report-ui-" + uuid4().hex[:8]
    browser = ROOT / "frontend/node_modules/agent-browser/bin/agent-browser.js"
    checks = []

    def call(*args):
        result = subprocess.run(["node", str(browser), "--session", session, "--json", *args],
                                capture_output=True, encoding="utf-8", timeout=60)
        if result.returncode:
            raise AssertionError(result.stderr or result.stdout)
        payload = json.loads(result.stdout)
        if not payload["success"]:
            raise AssertionError(payload.get("error"))
        return payload.get("data", {})

    def snapshot():
        return call("snapshot", "-i")["snapshot"]

    def ref(tree, role, name):
        match = re.search(rf'{role} "{re.escape(name)}".*?\[[^\]]*\bref=(e\d+)\]', tree)
        if not match:
            raise AssertionError(f"Missing control {name}: {tree}")
        return "@" + match[1]

    def wait_text(text):
        call("wait", "--fn", f"document.body.innerText.includes({json.dumps(text)})")

    def picture(name):
        call("screenshot", str(OUTPUT / f"{name}.png"), "--full")

    def resume():
        # Separate resume cycles beyond the deliberate 300 ms focus/visibility debounce.
        call("eval", "new Promise(resolve => setTimeout(resolve, 350))")
        call("eval", """(() => {
          Object.defineProperty(document, 'visibilityState', {configurable:true, value:'hidden'});
          document.dispatchEvent(new Event('visibilitychange'));
          Object.defineProperty(document, 'visibilityState', {configurable:true, value:'visible'});
          document.dispatchEvent(new Event('visibilitychange'));
          window.dispatchEvent(new Event('focus'));
        })()""")

    def hold_auth():
        auth_ready.clear()
        auth_started.clear()
        state["authDelay"] = True
        call("eval", """(() => {
          window.__authFinished = 0;
          if (window.__authFetch) return;
          window.__authFetch = window.fetch;
          window.fetch = async (...args) => {
            if (!String(args[0]).endsWith('/auth/me')) return window.__authFetch(...args);
            try {
              const response = await window.__authFetch(...args);
              await response.clone().json();
              return response;
            } finally { window.__authFinished++; }
          };
        })()""")

    def release_auth():
        state["authDelay"] = False
        auth_ready.set()
        call("wait", "--fn", "window.__authFinished > 0")
        # Wait for fetch, JSON parsing and React's commit without relying on a fixed sleep.
        call("eval", "new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))")

    try:
        base = f"http://127.0.0.1:{server.server_port}"
        call("set", "viewport", "1440", "1000")
        call("open", base + "/progress")
        wait_text("Đang tải kết quả")
        picture("progress-loading")
        state["delay"] = False
        ready.set()
        wait_text("Phân bố câu trả lời")
        checks.append("Loading placeholder before statistics arrives")
        for page, loaded in (("progress", "Phân bố câu trả lời"), ("history", "1–20 / 24 bài")):
            call("open", base + f"/{page}")
            wait_text(loaded)
            call("eval", "window.__accountPage = document.querySelector('main'); window.__draft = document.querySelector('input[name=search]'); if(window.__draft) window.__draft.value = 'chưa gửi';")
            before = dict(counts)
            hold_auth()
            resume()
            assert auth_started.wait(timeout=5), "Tab resume must revalidate the session"
            picture(page + "-background-auth")
            resume()
            assert counts["/api/auth/me"] == before["/api/auth/me"] + 1, "Duplicate focus/visibility requests"
            assert call("eval", "window.__accountPage === document.querySelector('main') && !document.body.innerText.includes('Đang kiểm tra đăng nhập')")["result"]
            if page == "history":
                assert call("eval", "window.__draft === document.querySelector('input[name=search]') && window.__draft.value === 'chưa gửi'")["result"]
            release_auth()
            wait_text(loaded)
            assert call("eval", "window.__accountPage === document.querySelector('main')")["result"]
            for path in ("/api/me/attempts", "/api/me/statistics", "/api/me/study-rhythm"):
                assert counts.get(path, 0) == before.get(path, 0), f"Revalidation refetched {path}"
        checks.append("Tab resume keeps history/progress mounted, draft input and report requests; deduplicates focus/visibility")
        # A transient auth failure must not clear an already verified account.
        state["authError"] = True
        hold_auth()
        resume()
        assert auth_started.wait(timeout=5)
        release_auth()
        wait_text("1–20 / 24 bài")
        assert call("eval", "window.__accountPage === document.querySelector('main')")["result"]
        state["authError"] = False
        checks.append("Background auth 503 preserves the verified account and page")
        # A different account must discard the previous component and refetch its reports.
        state["userId"] = "ui-fixture-other"
        hold_auth()
        resume()
        assert auth_started.wait(timeout=5)
        release_auth()
        call("wait", "--fn", "window.__accountPage !== document.querySelector('main') && !!document.querySelector('.history-table')")
        assert counts["/api/me/attempts"] == before.get("/api/me/attempts", 0) + 1
        checks.append("Account change discards previous account components and reloads reports")
        state["expired"] = True
        hold_auth()
        resume()
        assert auth_started.wait(timeout=5)
        release_auth()
        call("wait", "--fn", "location.pathname === '/login' && location.search.includes('reason=expired')")
        assert not call("eval", "!!document.querySelector('.history-table')")["result"]
        checks.append("Auth me returning user null clears old reports and redirects to expired login")
        state["expired"] = False
        state["authError"] = True
        call("open", base + "/history")
        wait_text("Không thể kiểm tra phiên đăng nhập")
        assert not call("eval", "!!document.querySelector('.history-table')")["result"]
        state["authError"] = False
        call("click", ref(snapshot(), "button", "Thử lại"))
        wait_text("1–20 / 24 bài")
        checks.append("Initial auth failure blocks account reports and manual retry recovers")
        call("open", base + "/progress")
        wait_text("Phân bố câu trả lời")
        tree = snapshot()
        assert "7 ngày gần đây" in tree and "Môn học" in tree
        picture("progress-desktop")
        call("select", ref(tree, "combobox", "Thời gian"), "7d")
        wait_text("Phân bố câu trả lời")
        tree = snapshot()
        call("select", ref(tree, "combobox", "Môn học"), "math")
        wait_text("Chưa có kết quả trong khoảng này")
        picture("progress-empty")
        checks.append("Progress filters and empty state")
        call("open", base + "/history")
        wait_text("1–20 / 24 bài")
        tree = snapshot()
        call("click", ref(tree, "button", "Trang sau"))
        wait_text("21–24 / 24 bài")
        tree = snapshot()
        call("fill", ref(tree, "textbox", "Tìm bài theo tên đề"), "Bài luyện tổng hợp 24")
        call("press", "Enter")
        wait_text("1–1 / 1 bài")
        picture("history-search")
        checks.append("History pagination, search and page reset by Enter")
        for page in ("history", "progress"):
            for subject in ("__proto__", "constructor", "toString", "unknown-subject"):
                call("open", base + f"/{page}?subject={subject}")
                call("wait", "--fn", "!!document.querySelector('select option:checked[value=" + subject + "]')")
                assert call("eval", "document.querySelectorAll('.report-filters select')[1].selectedOptions[0].textContent")["result"] == subject
                wait_text("1–20 / 24 bài" if page == "history" else "Phân bố câu trả lời")
                if subject == "__proto__":
                    picture(page + "-unknown-subject")
        checks.append("History and progress retain literal labels for inherited and unknown subject keys")
        state["legacy"] = True
        for page in ("history", "progress"):
            call("open", base + f"/{page}?period=7d&subject=math&search=missing")
            wait_text("Báo cáo tạm thời chưa khả dụng")
            text = call("eval", "document.body.innerText")["result"]
            assert "NaN" not in text and "Chưa có bài phù hợp" not in text and "Chưa có kết quả trong khoảng này" not in text
            assert not call("eval", "!!document.querySelector('.progress-summary, .history-table')")["result"]
            picture(page + "-incompatible-api")
        state["legacy"] = False
        state["missingCounts"] = True
        call("open", base + "/progress")
        wait_text("Báo cáo tạm thời chưa khả dụng")
        assert "NaN" not in call("eval", "document.body.innerText")["result"]
        state["missingCounts"] = False
        call("click", ref(snapshot(), "button", "Thử lại"))
        wait_text("Phân bố câu trả lời")
        checks.append("Legacy report API shows unavailable state before empty/results, and retry recovers")
        state["error"] = True
        call("open", base + "/progress")
        wait_text("Không thể tải kết quả")
        picture("progress-error")
        tree = snapshot()
        state["error"] = False
        call("click", ref(tree, "button", "Thử lại"))
        wait_text("Phân bố câu trả lời")
        checks.append("Error and retry")
        for width, height in [(1280, 900), (390, 844)]:
            call("set", "viewport", str(width), str(height))
            tree = snapshot()
            assert "Phân bố câu trả lời" in call("eval", "document.body.innerText")["result"]
            assert call("eval", "document.documentElement.scrollWidth <= window.innerWidth")["result"]
            picture(f"progress-{width}")
        call("open", base + "/history")
        wait_text("1–20 / 24 bài")
        tree = snapshot()
        assert "Xem kết quả và lời giải" in tree
        assert call("eval", "document.documentElement.scrollWidth <= window.innerWidth")["result"]
        assert call("eval", "getComputedStyle(document.querySelector('.history-desktop')).display === 'none'")["result"]
        assert call("eval", "document.querySelector('input[name=search]').getBoundingClientRect().width >= 160")["result"]
        picture("history-mobile")
        call("open", base + "/progress")
        wait_text("Phân bố câu trả lời")
        checks.append("Desktop 1440/1280 and mobile 390 without page overflow")
        tree = snapshot()
        hold_auth()
        resume()
        assert auth_started.wait(timeout=5)
        state["expired"] = True
        call("select", ref(tree, "combobox", "Thời gian"), "30d")
        wait_text("Đăng ký / Đăng nhập")
        assert "Tiếp tục với Google" in snapshot()
        wait_text("Phiên đăng nhập đã hết hạn")
        release_auth()
        assert not call("eval", "!!document.querySelector('.progress-summary, .history-table')")["result"]
        picture("session-expired")
        checks.append("401 clears account data and aborts older successful auth response before returning to login")
        tree = snapshot()
        call("click", ref(tree, "button", "Tiếp tục với Google"))
        call("wait", "--fn", "location.pathname === '/__fixture_google_start'")
        assert state["returnTo"] == "/progress"
        checks.append("Expired-session modal preserves progress return destination")
        errors = call("errors")
        assert not errors.get("errors"), errors
        (OUTPUT / "results.json").write_text(json.dumps({"checks": checks, "mode": "synthetic-api-fixtures"}, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps({"checks": checks}, ensure_ascii=False))
    finally:
        auth_ready.set()
        ready.set()
        call("close")
        server.shutdown()
        server.server_close()


if __name__ == "__main__":
    main()
