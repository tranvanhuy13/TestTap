"""Guest discovery UI against real FastAPI and a dedicated PostgreSQL/MySQL QA database.

Never uses production credentials, imports the dev mock server, or creates a
login session. Install the existing frontend lockfile and browser first.
"""
import argparse
import copy
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import sys
import time
from uuid import uuid4

import httpx
from sqlalchemy import delete
from sqlalchemy.engine import make_url

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def _validated_qa_url() -> str:
    url = os.environ.get("TEST_DATABASE_URL", "").strip()
    if not url:
        raise RuntimeError("TEST_DATABASE_URL must be set to a dedicated PostgreSQL or MySQL test/qa database.")
    parsed = make_url(url)
    if parsed.drivername not in {"postgresql", "postgresql+psycopg", "postgres", "mysql+pymysql"} or not re.search(
        r"(^|_)(test|qa)(_|$)", parsed.database or ""
    ):
        raise RuntimeError("TEST_DATABASE_URL must name a dedicated PostgreSQL or MySQL database with test/qa in its name.")
    return url


def _clean_all_rows(engine) -> None:
    from backend.app.db.database import Base
    with engine.begin() as connection:
        for table in reversed(Base.metadata.sorted_tables):
            connection.execute(delete(table))


def serve():
    import uvicorn
    from backend.app.db.database import database
    from backend.app.exams.importer import content_hash, publish
    from backend.app.main import create_app
    from backend.app.db.migrations import migrate
    url = _validated_qa_url()
    engine, factory = database(url)
    migrate(engine)
    _clean_all_rows(engine)
    source = json.loads((ROOT / "contracts/examples/english-import.sample.json").read_text(encoding="utf-8"))
    for index in range(3):
        package = copy.deepcopy(source)
        package["questions"] = package["questions"][:1]
        package["exam"].update(id=f"discovery-qa-{index}", title=f"Đề tự biên soạn QA {index + 1}", scoring_policy="single-choice-equal-10-v1")
        package["source"].update(rights_status="approved", original_sha256="a" * 64)
        package["questions"][0]["explanation"]["status"] = "approved"
        package["review"].update(status="approved", reviewer="Synthetic QA review")
        package["review"]["reviewed_content_sha256"] = content_hash(package)
        publish(factory, package)
    try:
        uvicorn.run(create_app(factory, secure_cookie=False), host="127.0.0.1", port=8193, access_log=False)
    finally:
        engine.dispose()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--api-only", action="store_true")
    args = parser.parse_args()
    if args.api_only:
        serve()
        return
    qa_url = _validated_qa_url()
    for port in (8193, 5193):
        with socket.socket() as sock:
            if sock.connect_ex(("127.0.0.1", port)) == 0:
                parser.error(f"QA port {port} occupied; existing service was left untouched")
    out = ROOT / "artifacts/backend-discovery"
    out.mkdir(parents=True, exist_ok=True)
    browser_js = ROOT / "frontend/node_modules/agent-browser/bin/agent-browser.js"
    browser_session = "discovery-api-" + uuid4().hex[:10]
    files, processes = [], []
    flags = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}

    def browser(*operands):
        result = subprocess.run(["node", str(browser_js), "--session", browser_session, "--json", *operands],
            cwd=ROOT, capture_output=True, text=True, encoding="utf-8", timeout=60, **flags)
        if result.returncode:
            raise RuntimeError("Browser command failed: " + result.stderr[-400:])
        data = json.loads(result.stdout)
        if not data.get("success"):
            raise RuntimeError("Browser action failed")
        return data.get("data", {})

    def evaluate(expression):
        return browser("eval", expression)["result"]

    try:
        env = {**os.environ, "APP_ORIGIN": "http://127.0.0.1:5193", "COOKIE_SECURE": "false",
            "GOOGLE_CLIENT_ID": "", "GOOGLE_CLIENT_SECRET": "", "GOOGLE_REDIRECT_URI": "",
            "TEST_DATABASE_URL": qa_url}
        log = open(out / "api.log", "w", encoding="utf-8"); files.append(log)
        processes.append(subprocess.Popen([sys.executable, str(Path(__file__)), "--api-only"],
            cwd=ROOT, env=env, stdout=log, stderr=log, **flags))
        vite_code = "import('vite').then(async ({createServer})=>{const server=await createServer({server:{host:'127.0.0.1',port:5193,strictPort:true,proxy:{'/api':{target:'http://127.0.0.1:8193'}}}});await server.listen()})"
        web_log = open(out / "frontend.log", "w", encoding="utf-8"); files.append(web_log)
        processes.append(subprocess.Popen(["node", "-e", vite_code], cwd=ROOT / "frontend", stdout=web_log, stderr=web_log, **flags))
        with httpx.Client(base_url="http://127.0.0.1:5193", timeout=10, trust_env=False) as client:
            for _ in range(100):
                try:
                    if client.get("/api/health/ready").status_code == 200:
                        break
                except httpx.RequestError:
                    pass
                time.sleep(.2)
            else:
                raise RuntimeError("Isolated QA servers did not become ready")
            assert client.get("/api/exams/popular").json()["items"] == []
            for index, count in enumerate([4, 3, 2]):
                for _ in range(count):
                    assert client.post("/api/attempts", json={"examId": f"discovery-qa-{index}"},
                        headers={"origin": "http://127.0.0.1:5193"}).status_code == 201
            counts = {}
            for period in ("day", "week", "all"):
                response = client.get("/api/exams/popular", params={"period": period})
                assert response.status_code == 200
                payload = response.json()
                assert [row["attemptCount"] for row in payload["items"]] == [4, 3, 2]
                assert all("questions" not in row["exam"] and "answers" not in row["exam"] for row in payload["items"])
                counts[period] = [row["attemptCount"] for row in payload["items"]]
            private_statuses = [client.get(path).status_code for path in ["/api/me/recent-exams", "/api/me/in-progress-attempts"]]
            assert private_statuses == [401, 401]
        browser("open", "http://127.0.0.1:5193")
        browser("wait", "--fn", "document.querySelectorAll('.popular-list li').length === 3")
        assert evaluate("Array.from(document.querySelectorAll('.popular-count strong')).map(n=>n.textContent)") == ["4", "3", "2"]
        browser("set", "viewport", "1440", "1000")
        evaluate("Promise.all(Array.from(document.images).map(i=>{i.loading='eager';return i.decode()})).then(()=>true)")
        browser("screenshot", str(out / "real-api-1440.png"), "--full")
        tree = browser("snapshot", "-i")["snapshot"]
        tab = re.search(r'- tab "Theo tuần".*?\[ref=(e\d+)\]', tree)
        assert tab
        browser("click", "@" + tab.group(1))
        browser("wait", "--fn", "document.querySelector('.popular-period')?.textContent.includes('Tuần này')")
        browser("press", "End")
        browser("wait", "--fn", "document.querySelector('.popular-period')?.textContent.includes('Tổng lượt')")
        assert evaluate("document.activeElement.id") == "popular-tab-all"
        browser("set", "viewport", "390", "844")
        assert evaluate("document.documentElement.scrollWidth === innerWidth")
        browser("screenshot", str(out / "real-api-390.png"), "--full")
        # Exercise the operator command against QA only; owned history stays in DB.
        subprocess.run([sys.executable, "-m", "backend.app.cli", "withdraw-exam", "discovery-qa-0"],
            cwd=ROOT, env={**env, "DATABASE_URL": qa_url}, check=True, **flags)
        with httpx.Client(base_url="http://127.0.0.1:5193", timeout=10, trust_env=False) as client:
            assert len(client.get('/api/exams').json()) == 2
            assert client.get('/api/exams/discovery-qa-0').status_code == 404
            assert client.post('/api/attempts', json={'examId': 'discovery-qa-0'}).status_code == 404
            for period in ('day', 'week', 'all'):
                assert [r['attemptCount'] for r in client.get('/api/exams/popular', params={'period': period}).json()['items']] == [3, 2]
        browser("open", "http://127.0.0.1:5193")
        browser("wait", "--fn", "document.querySelectorAll('.popular-list li').length === 2")
        browser("set", "viewport", "1440", "1000")
        browser("screenshot", str(out / "withdrawn-api-1440.png"), "--full")
        dialect = make_url(qa_url).get_backend_name()
        result = {"source": f"real FastAPI and dedicated {dialect} QA", "auth": "guest; no Google session created", "seed": "self-authored sample; 9 actual HTTP starts",
            "periodCounts": counts, "unauthenticatedPrivateStatus": private_statuses,
            "viewports": ["1440x1000", "390x844"], "tabKeyboard": True, "mobileOverflow": False,
            "withdrawal": {"catalogCount": 2, "remainingCounts": [3, 2], "detailStatus": 404, "startStatus": 404}}
        (out / "acceptance.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        print("Real FastAPI discovery acceptance PASS; 3 periods, guest permissions, keyboard and 2 viewports.")
    finally:
        try:
            browser("close")
        except Exception:
            pass
        for process in reversed(processes):
            process.terminate()
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)
        for handle in files:
            handle.close()
        from backend.app.db.database import database
        cleanup_engine, _ = database(qa_url)
        try:
            _clean_all_rows(cleanup_engine)
        finally:
            cleanup_engine.dispose()


if __name__ == "__main__":
    main()
