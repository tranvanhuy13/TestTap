#!/usr/bin/env python3
"""Publish and verify TestTap GitHub Pull Request Artifacts across Desktop and Remote VM.

Uses the official GitHub Pull Request Artifacts REST API (the same endpoints used by
github/gh-pr-artifact), so it works identically on Linux remote VMs without requiring
the `gh pr-artifact` CLI extension to be pre-installed.

Token resolution order (never printed or logged):
  1. GH_ARTIFACT_UPLOAD_TOKEN (saved remote secret for api.github.com & uploads.github.com)
  2. GH_TOKEN / GITHUB_TOKEN
  3. `gh auth token` (local desktop GitHub CLI)
"""

from __future__ import annotations

import argparse
import json
import mimetypes
import os
import re
import shutil
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

API_BASE = "https://api.github.com"
UPLOADS_BASE = "https://uploads.github.com"
API_VERSION = "2022-11-28"
DEFAULT_REPO = "tranvanhuy13/TestTap"
SHA_RE = re.compile(r"^[0-9a-f]{40}$")
MARKDOWN_LINK_RE = re.compile(r"(!?\[[^\]]*\]\()([^)\s]+)(\))")
HTML_SRC_RE = re.compile(r'(<img\b[^>]*\bsrc=["\'])([^"\']+)(["\'])', re.IGNORECASE)


class ArtifactPublishError(RuntimeError):
    """Raised when uploading an attachment or publishing/verifying a PR Artifact fails."""


def infer_repo_from_git(cwd: Path | None = None) -> str:
    try:
        out = subprocess.check_output(
            ["git", "remote", "get-url", "origin"],
            cwd=str(cwd) if cwd else None,
            text=True,
            stderr=subprocess.DEVNULL,
        ).strip()
    except (OSError, subprocess.CalledProcessError):
        return DEFAULT_REPO
    match = re.search(r"github\.com[:/]([^/]+/[^/.]+?)(?:\.git)?$", out)
    return match.group(1) if match else DEFAULT_REPO


def resolve_token() -> str:
    for env_name in ("GH_ARTIFACT_UPLOAD_TOKEN", "GH_TOKEN", "GITHUB_TOKEN"):
        value = os.environ.get(env_name, "").strip()
        if value:
            return value
    if shutil.which("gh"):
        try:
            token = subprocess.check_output(
                ["gh", "auth", "token"],
                text=True,
                stderr=subprocess.DEVNULL,
            ).strip()
            if token:
                return token
        except (OSError, subprocess.CalledProcessError):
            pass
    return ""


def detect_content_type(path: Path) -> str:
    guessed, _ = mimetypes.guess_type(str(path))
    if guessed:
        return guessed
    ext = path.suffix.lower()
    fallback = {
        ".png": "image/png",
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".gif": "image/gif",
        ".webp": "image/webp",
        ".svg": "image/svg+xml",
        ".pdf": "application/pdf",
        ".json": "application/json",
        ".txt": "text/plain",
        ".md": "text/markdown",
    }
    return fallback.get(ext, "application/octet-stream")


def _normalized_candidates(attach_path: Path, body_dir: Path | None, cwd: Path) -> set[str]:
    candidates: set[str] = set()
    resolved = attach_path.resolve()
    raw_posix = attach_path.as_posix()
    candidates.add(raw_posix)
    if raw_posix.startswith("./"):
        candidates.add(raw_posix[2:])
    else:
        candidates.add("./" + raw_posix)
    candidates.add(attach_path.name)
    candidates.add("./" + attach_path.name)

    for base in (body_dir, cwd):
        if base is None:
            continue
        try:
            rel = resolved.relative_to(base.resolve()).as_posix()
            candidates.add(rel)
            candidates.add("./" + rel)
        except ValueError:
            pass
    return candidates


def rewrite_attachment_references(
    body: str,
    url_map: dict[Path, str],
    body_dir: Path | None = None,
    cwd: Path | None = None,
    append_unreferenced: bool = False,
) -> tuple[str, list[Path]]:
    """Replace local markdown/HTML image references with uploaded GitHub asset URLs."""
    workdir = cwd or Path.cwd()
    lookup: dict[str, tuple[Path, str]] = {}
    for path, url in url_map.items():
        for cand in _normalized_candidates(path, body_dir, workdir):
            lookup[cand] = (path, url)

    matched_paths: set[Path] = set()

    def _replace_md(match: re.Match[str]) -> str:
        prefix, target, suffix = match.groups()
        normalized = target.replace("\\", "/")
        hit = lookup.get(normalized) or lookup.get(normalized.removeprefix("./"))
        if hit:
            matched_paths.add(hit[0])
            return f"{prefix}{hit[1]}{suffix}"
        return match.group(0)

    def _replace_html(match: re.Match[str]) -> str:
        prefix, target, suffix = match.groups()
        normalized = target.replace("\\", "/")
        hit = lookup.get(normalized) or lookup.get(normalized.removeprefix("./"))
        if hit:
            matched_paths.add(hit[0])
            return f"{prefix}{hit[1]}{suffix}"
        return match.group(0)

    updated = MARKDOWN_LINK_RE.sub(_replace_md, body)
    updated = HTML_SRC_RE.sub(_replace_html, updated)

    unmatched = [p for p in url_map if p not in matched_paths]
    if unmatched and append_unreferenced:
        lines = [updated.rstrip(), "", "## Attachments", ""]
        for path in unmatched:
            lines.append(f"![{path.name}]({url_map[path]})")
        updated = "\n".join(lines) + "\n"
        unmatched = []

    return updated, unmatched


def _http_json(
    method: str,
    url: str,
    token: str,
    payload: dict[str, Any] | None = None,
    timeout: int = 30,
) -> tuple[int, Any]:
    headers = {
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": API_VERSION,
        "User-Agent": "TestTap-PR-Artifact-Publisher/1.0",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    data = None
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"

    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8")
            return resp.status, (json.loads(raw) if raw.strip() else {})
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:400]
        raise ArtifactPublishError(f"HTTP {exc.code} on {method} {url}: {detail}") from exc
    except urllib.error.URLError as exc:
        raise ArtifactPublishError(f"Network error on {method} {url}: {exc.reason}") from exc


def _gh_api_json(method: str, path: str, payload: dict[str, Any] | None = None) -> Any:
    if not shutil.which("gh"):
        raise ArtifactPublishError("Neither API token nor `gh` CLI is available.")
    cmd = ["gh", "api", "--method", method, path]
    stdin_data = None
    if payload is not None:
        cmd.extend(["--input", "-"])
        stdin_data = json.dumps(payload)
    proc = subprocess.run(cmd, input=stdin_data, text=True, capture_output=True)
    if proc.returncode != 0:
        raise ArtifactPublishError(f"`gh api {method} {path}` failed: {proc.stderr.strip()[:400]}")
    return json.loads(proc.stdout) if proc.stdout.strip() else {}


def _get_pr_info(repo: str, pr_number: int, token: str) -> tuple[int, str]:
    path = f"repos/{repo}/pulls/{pr_number}"
    if token:
        _, data = _http_json("GET", f"{API_BASE}/{path}", token)
    else:
        data = _gh_api_json("GET", path)
    repo_id = int(data["base"]["repo"]["id"])
    head_sha = str(data["head"]["sha"])
    return repo_id, head_sha


def _upload_attachment(
    repo_id: int,
    pr_number: int,
    file_path: Path,
    token: str,
) -> str:
    if not token:
        raise ArtifactPublishError(
            "Uploading attachments requires GH_ARTIFACT_UPLOAD_TOKEN (or GH_TOKEN / `gh auth token`)."
        )
    content = file_path.read_bytes()
    if not content:
        raise ArtifactPublishError(f"Attachment file is empty: {file_path}")

    content_type = detect_content_type(file_path)
    query_params: dict[str, str] = {
        "name": file_path.name,
        "content_type": content_type,
        "repository_id": str(repo_id),
    }

    # Matches github/gh-pr-artifact: only GitHub Actions tokens reserve an upload grant.
    if os.environ.get("GITHUB_ACTIONS") == "true":
        reserve_url = f"{API_BASE}/repositories/{repo_id}/pulls/{pr_number}/artifacts/attachment-uploads"
        _, grant = _http_json(
            "POST",
            reserve_url,
            token,
            payload={
                "name": file_path.name,
                "size": len(content),
                "content_type": content_type,
            },
        )
        upload_token = str(grant.get("upload_token") or "")
        if not upload_token:
            raise ArtifactPublishError(f"GitHub did not return an upload_token for {file_path.name}")
        query_params["upload_token"] = upload_token

    query = urllib.parse.urlencode(query_params)
    upload_url = f"{UPLOADS_BASE}/user-attachments/assets?{query}"
    req = urllib.request.Request(
        upload_url,
        data=content,
        method="POST",
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "Content-Type": "application/octet-stream",
            "Content-Length": str(len(content)),
            "User-Agent": "TestTap-PR-Artifact-Publisher/1.0",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            resp_data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:400]
        raise ArtifactPublishError(
            f"HTTP {exc.code} uploading attachment {file_path.name}: {detail}"
        ) from exc
    except urllib.error.URLError as exc:
        raise ArtifactPublishError(
            f"Network error uploading attachment {file_path.name}: {exc.reason}"
        ) from exc

    asset_url = str(resp_data.get("url") or "")
    if not asset_url.startswith("https://"):
        raise ArtifactPublishError(f"Unexpected asset URL response for {file_path.name}")
    return asset_url


def _publish_artifact(
    repo: str,
    pr_number: int,
    name: str,
    artifact_type: str,
    body: str,
    commit_oid: str,
    token: str,
) -> dict[str, Any]:
    encoded_name = urllib.parse.quote(name, safe="")
    path = f"repos/{repo}/pulls/{pr_number}/artifacts/{encoded_name}"
    payload = {
        "type": artifact_type,
        "body": body,
        "commit_oid": commit_oid,
    }
    if token:
        try:
            _, data = _http_json("PUT", f"{API_BASE}/{path}", token, payload=payload)
            return data
        except ArtifactPublishError:
            if shutil.which("gh"):
                return _gh_api_json("PUT", path, payload=payload)
            raise
    return _gh_api_json("PUT", path, payload=payload)


def _verify_artifact(
    repo: str,
    pr_number: int,
    artifact_number: int,
    expected_commit_oid: str,
    expected_urls: list[str],
    token: str,
) -> dict[str, Any]:
    path = f"repos/{repo}/pulls/{pr_number}/artifacts/{artifact_number}"
    if token:
        try:
            _, data = _http_json("GET", f"{API_BASE}/{path}", token)
        except ArtifactPublishError:
            data = _gh_api_json("GET", path) if shutil.which("gh") else {}
    else:
        data = _gh_api_json("GET", path)

    artifact = data.get("artifact", data)
    stored_commit = str(artifact.get("commit_oid") or "")
    stored_body = str(artifact.get("body") or "")

    if stored_commit != expected_commit_oid:
        raise ArtifactPublishError(
            f"Verification mismatch: expected commit_oid {expected_commit_oid}, got {stored_commit!r}"
        )
    missing_urls = [u for u in expected_urls if u not in stored_body]
    if missing_urls:
        raise ArtifactPublishError(
            f"Verification failed: uploaded attachment URL(s) missing from stored body: {missing_urls}"
        )
    return artifact


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Publish and verify a GitHub PR Artifact (cross-platform Desktop + Remote VM)."
    )
    parser.add_argument("--pr", type=int, required=True, help="Pull Request number")
    parser.add_argument(
        "-R",
        "--repo",
        default=None,
        help="Target GitHub repository in owner/repo format (default: inferred from git origin)",
    )
    parser.add_argument(
        "--name",
        default="testtap-evidence",
        help="Stable PR artifact name (default: testtap-evidence)",
    )
    body_group = parser.add_mutually_exclusive_group(required=True)
    body_group.add_argument("--body-file", type=Path, help="Path to UTF-8 Markdown report file")
    body_group.add_argument("--body", help="Inline Markdown report string")
    parser.add_argument(
        "--attach",
        action="append",
        default=[],
        type=Path,
        help="Attachment file path (repeatable); local links in Markdown are rewritten to uploaded URLs",
    )
    parser.add_argument(
        "--append-unreferenced",
        action="store_true",
        help="Append uploaded attachments to the end of the report if not referenced in Markdown",
    )
    parser.add_argument(
        "--commit",
        default="",
        help="Full 40-char commit SHA associated with the evidence (default: PR head SHA)",
    )
    parser.add_argument(
        "--type",
        dest="artifact_type",
        choices=("generic", "embedded_html"),
        default="generic",
        help="PR Artifact document type (default: generic)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Validate inputs and attachment link rewriting without making write API calls",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    repo = args.repo or infer_repo_from_git()

    if args.body_file is not None:
        if not args.body_file.is_file():
            raise ArtifactPublishError(f"Body file not found: {args.body_file}")
        raw_body = args.body_file.read_text(encoding="utf-8")
        body_dir: Path | None = args.body_file.parent
    else:
        raw_body = args.body
        body_dir = None

    attachments: list[Path] = []
    for item in args.attach:
        if not item.is_file():
            raise ArtifactPublishError(f"Attachment file not found: {item}")
        attachments.append(item)

    if args.commit and not SHA_RE.match(args.commit):
        raise ArtifactPublishError(
            f"--commit must be a full 40-character lowercase hex SHA, got: {args.commit!r}"
        )

    if args.dry_run:
        fake_map = {
            p: f"https://github.com/user-attachments/assets/dry-run-{idx + 1}"
            for idx, p in enumerate(attachments)
        }
        rewritten, unmatched = rewrite_attachment_references(
            raw_body,
            fake_map,
            body_dir=body_dir,
            append_unreferenced=args.append_unreferenced,
        )
        if unmatched:
            raise ArtifactPublishError(
                "Attached file(s) not referenced in report Markdown (add them or pass --append-unreferenced): "
                + ", ".join(str(p) for p in unmatched)
            )
        print(
            json.dumps(
                {
                    "dry_run": True,
                    "repo": repo,
                    "pr": args.pr,
                    "name": args.name,
                    "commit_oid": args.commit or "<pr-head-sha>",
                    "attachments": [str(p) for p in attachments],
                    "body_bytes": len(rewritten.encode("utf-8")),
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return 0

    token = resolve_token()
    repo_id, head_sha = _get_pr_info(repo, args.pr, token)
    commit_oid = args.commit or head_sha

    # Pre-check that every attachment is referenced before uploading bytes.
    if attachments and not args.append_unreferenced:
        placeholder = {p: f"https://placeholder.invalid/{i}" for i, p in enumerate(attachments)}
        _, unmatched = rewrite_attachment_references(
            raw_body, placeholder, body_dir=body_dir, append_unreferenced=False
        )
        if unmatched:
            raise ArtifactPublishError(
                "Attached file(s) not referenced in report Markdown (add them or pass --append-unreferenced): "
                + ", ".join(str(p) for p in unmatched)
            )

    uploaded: dict[Path, str] = {}
    for file_path in attachments:
        uploaded[file_path] = _upload_attachment(repo_id, args.pr, file_path, token)

    final_body, _ = rewrite_attachment_references(
        raw_body,
        uploaded,
        body_dir=body_dir,
        append_unreferenced=args.append_unreferenced,
    )

    published = _publish_artifact(
        repo=repo,
        pr_number=args.pr,
        name=args.name,
        artifact_type=args.artifact_type,
        body=final_body,
        commit_oid=commit_oid,
        token=token,
    )
    artifact_number = int(published["number"])
    _verify_artifact(
        repo=repo,
        pr_number=args.pr,
        artifact_number=artifact_number,
        expected_commit_oid=commit_oid,
        expected_urls=list(uploaded.values()),
        token=token,
    )

    artifact_url = f"https://github.com/{repo}/pull/{args.pr}/artifacts/{artifact_number}"
    print(
        json.dumps(
            {
                "repo": repo,
                "pr": args.pr,
                "number": artifact_number,
                "name": published.get("name", args.name),
                "commit_oid": commit_oid,
                "url": artifact_url,
                "attachments": [
                    {"file": str(p), "url": u} for p, u in uploaded.items()
                ],
                "verified": True,
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except ArtifactPublishError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        sys.exit(1)
