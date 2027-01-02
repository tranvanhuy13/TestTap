"""Run the local API using a Google web client JSON, without persisting secrets."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[1]
ORIGIN = "http://127.0.0.1:5173"
CALLBACK = ORIGIN + "/api/auth/google/callback"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--client-json", type=Path,
                        default=ROOT / "backend/.env.google-client.json")
    parser.add_argument("--check", action="store_true",
                        help="Validate configuration without starting the API or changing the database")
    args = parser.parse_args()
    try:
        client = json.loads(args.client_json.read_text(encoding="utf-8-sig"))["web"]
        if not isinstance(client, dict):
            raise ValueError()
        client_id, secret = client["client_id"], client["client_secret"]
        if not all(isinstance(value, str) and value.strip() for value in (client_id, secret)):
            raise ValueError()
        redirects = client.get("redirect_uris", [])
        if not isinstance(redirects, list) or CALLBACK not in redirects:
            parser.exit(2, f"Add this authorized redirect URI in Google, then download JSON again: {CALLBACK}\n")
    except (OSError, ValueError, KeyError, TypeError):
        parser.exit(2, "Missing or invalid Google Web application client JSON. No credentials were printed.\n")
    database_url = os.environ.get("DATABASE_URL", "")
    if not database_url.startswith(("postgresql://", "postgresql+psycopg://", "postgres://", "mysql+pymysql://")):
        parser.exit(2, "Set DATABASE_URL to your PostgreSQL (Neon) or MySQL application database first.\n")
    env = {**os.environ, "GOOGLE_CLIENT_ID": client_id, "GOOGLE_CLIENT_SECRET": secret,
           "GOOGLE_REDIRECT_URI": CALLBACK, "APP_ORIGIN": ORIGIN, "COOKIE_SECURE": "false"}
    if args.check:
        print("Local OAuth configuration is valid. Google login and database connectivity remain unverified.")
        return 0
    print(f"Local API: http://127.0.0.1:8000; open frontend at {ORIGIN}", flush=True)
    # No automatic migration: schema upgrades require a backup and stopped API/worker.
    return subprocess.call([sys.executable, "-m", "uvicorn", "backend.app.main:app",
                            "--host", "127.0.0.1", "--port", "8000", "--no-access-log"],
                           cwd=ROOT, env=env)


if __name__ == "__main__":
    raise SystemExit(main())
