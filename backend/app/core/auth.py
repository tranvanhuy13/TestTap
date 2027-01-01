"""Google OIDC and opaque, revocable TestTap sessions."""
import base64
import hashlib
import json
import logging
import os
import secrets
from urllib.parse import urlencode
from uuid import uuid4

import httpx
import jwt
from fastapi import HTTPException, Request
from fastapi.responses import JSONResponse, RedirectResponse
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError

from ..db.database import AuthSession, OAuthTransaction, User, UserControl

SESSION_COOKIE = "testtap_auth"
FLOW_COOKIE = "testtap_oauth"
SESSION_TTL = 7 * 86400
KEYS = jwt.PyJWKClient("https://www.googleapis.com/oauth2/v3/certs", timeout=10)
LOG = logging.getLogger('uvicorn.error.testtap.auth')


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def current_user(session, request, now):
    token = request.cookies.get(SESSION_COOKIE, "")
    if not token:
        return None
    auth = session.get(AuthSession, digest(token))
    if not auth or auth.expires_at <= now:
        return None
    control = session.get(UserControl, auth.user_id)
    if control and control.status == "locked":
        return None
    return session.get(User, auth.user_id)


def require_user(session, request, now):
    user = current_user(session, request, now)
    if user is None:
        raise HTTPException(401, "Vui lòng đăng nhập để sử dụng chức năng này.")
    return user


def role(user):
    # Only Gmail identities stored after verified Google sign-in can be admins.
    email = user.email.strip().lower()
    admins = {value.strip().lower() for value in
              os.environ.get("ADMIN_GOOGLE_EMAILS", "").split(",") if value.strip()}
    return "admin" if email.endswith("@gmail.com") and email in admins else "user"


def require_admin(session, request, now):
    user = require_user(session, request, now)
    if role(user) != "admin":
        raise HTTPException(403, "Công cụ crawl chỉ dành cho quản trị viên.")
    return user


def profile(user):
    return {"id": user.id, "name": user.name, "email": user.email, "role": role(user)}


def settings():
    values = [os.environ.get(key, "") for key in
              ("GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET", "GOOGLE_REDIRECT_URI")]
    if not all(values):
        raise HTTPException(503, "Đăng nhập Google chưa được cấu hình.")
    return values


def verify_google(code, nonce, verifier):
    client_id, secret, redirect = settings()
    with httpx.Client(timeout=10) as client:
        response = client.post("https://oauth2.googleapis.com/token", data={
            "code": code, "client_id": client_id, "client_secret": secret,
            "redirect_uri": redirect, "grant_type": "authorization_code", "code_verifier": verifier})
        response.raise_for_status()
        encoded = response.json()["id_token"]
    key = KEYS.get_signing_key_from_jwt(encoded)
    claims = jwt.decode(encoded, key.key, algorithms=["RS256"], audience=client_id,
                        issuer=["https://accounts.google.com", "accounts.google.com"],
                        options={"require": ["exp", "iat", "iss", "aud", "sub", "nonce"]})
    if claims.get("azp", client_id) != client_id:
        raise ValueError("Invalid authorized party")
    if not secrets.compare_digest(str(claims["nonce"]), nonce):
        raise ValueError("Invalid nonce")
    if not isinstance(claims["sub"], str) or not 0 < len(claims["sub"]) <= 255:
        raise ValueError("Invalid subject")
    if claims.get("email_verified") is not True or not isinstance(claims.get("email"), str):
        raise ValueError("Unverified email")
    return claims


def register_auth(app, sessions, clock, secure_cookie):
    @app.get("/api/auth/me")
    def me(request: Request):
        with sessions()() as session:
            user = current_user(session, request, clock())
            return {"user": profile(user) if user else None}

    @app.get("/api/auth/google/start")
    def start(returnTo: str = "/", redirect: bool = True):
        client_id, _, redirect_uri = settings()
        # Only known application routes; never accept arbitrary redirect destinations.
        from .navigation import login_return_to
        returnTo = login_return_to(returnTo)
        state, browser, nonce, verifier = [secrets.token_urlsafe(32) for _ in range(4)]
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
        with sessions().begin() as session:
            session.execute(delete(OAuthTransaction).where(OAuthTransaction.expires_at <= clock()))
            session.add(OAuthTransaction(state_hash=digest(state), browser_hash=digest(browser),
                        nonce=nonce, verifier=verifier, return_to=returnTo, expires_at=clock() + 600))
        url = "https://accounts.google.com/o/oauth2/v2/auth?" + urlencode({
            "client_id": client_id, "redirect_uri": redirect_uri, "response_type": "code",
            "scope": "openid email profile", "state": state, "nonce": nonce,
            "code_challenge": challenge, "code_challenge_method": "S256"})
        response = RedirectResponse(url, status_code=302) if redirect else JSONResponse({"url": url})
        response.set_cookie(FLOW_COOKIE, browser, max_age=600, httponly=True,
                            secure=secure_cookie, samesite="lax", path="/api/auth")
        return response

    @app.get("/api/auth/google/callback")
    def callback(request: Request, state: str = "", code: str = "", error: str = ""):
        def failed(reason, provider_code=None, error_type=None):
            details = {"event": "oauth_callback_failed", "reason": reason}
            if error_type:
                details["errorType"] = error_type
            if provider_code in {"invalid_grant", "invalid_client", "unauthorized_client", "access_denied", "temporarily_unavailable"}:
                details["providerCode"] = provider_code
            LOG.warning(json.dumps(details))
            response = RedirectResponse("/?auth=failed", status_code=303)
            response.delete_cookie(FLOW_COOKIE, path="/api/auth")
            return response

        # Consume before network I/O, including cancellation/failure. Replays cannot retry exchange.
        with sessions().begin() as session:
            tx = session.scalar(select(OAuthTransaction).where(
                OAuthTransaction.state_hash == digest(state)).with_for_update())
            if not tx or tx.expires_at <= clock() or not secrets.compare_digest(
                    tx.browser_hash, digest(request.cookies.get(FLOW_COOKIE, ""))):
                return failed("invalid_transaction")
            nonce, verifier, return_to = tx.nonce, tx.verifier, tx.return_to
            session.delete(tx)
        if error or not code:
            return failed("provider_cancelled_or_missing_code", error)
        try:
            claims = verify_google(code, nonce, verifier)
        except httpx.HTTPStatusError as exc:
            try:
                provider_code = exc.response.json().get("error")
            except (ValueError, AttributeError):
                provider_code = None
            return failed("token_exchange_rejected", provider_code if isinstance(provider_code, str) else None)
        except httpx.HTTPError:
            return failed("token_exchange_connection")
        except jwt.PyJWKClientConnectionError:
            return failed("signing_keys_connection")
        except (jwt.PyJWTError, ValueError, KeyError, TypeError) as exc:
            return failed("invalid_identity_response", error_type=type(exc).__name__)
        token = secrets.token_urlsafe(32)
        # Unique subject plus retry handles simultaneous first sign-ins without linking by email.
        for retry in range(2):
            try:
                with sessions().begin() as session:
                    user = session.scalar(select(User).where(User.google_sub == claims["sub"]).with_for_update())
                    created = user is None
                    if user is None:
                        user = User(id=str(uuid4()), google_sub=claims["sub"],
                                    name=str(claims.get("name") or "Người học")[:255], email=claims["email"][:320])
                        session.add(user)
                        session.flush()
                    else:
                        user.email = claims["email"][:320]
                    control = session.get(UserControl, user.id)
                    if control and control.status == "locked":
                        return failed("account_locked")
                    if control is None:
                        control = UserControl(user_id=user.id, status="active", joined_at=clock() if created else None)
                        session.add(control)
                    control.last_login_at = clock()
                    old = request.cookies.get(SESSION_COOKIE)
                    if old:
                        session.execute(delete(AuthSession).where(AuthSession.token_hash == digest(old)))
                    session.add(AuthSession(token_hash=digest(token), user_id=user.id,
                                            expires_at=clock() + SESSION_TTL))
                break
            except IntegrityError:
                if retry:
                    return failed("account_transaction_conflict")
        response = RedirectResponse(return_to, status_code=303)
        response.delete_cookie(FLOW_COOKIE, path="/api/auth")
        response.set_cookie(SESSION_COOKIE, token, max_age=SESSION_TTL, httponly=True,
                            secure=secure_cookie, samesite="lax", path="/")
        return response

    @app.post("/api/auth/logout")
    def logout(request: Request):
        # Require Origin on this browser-only mutation, including when Fetch Metadata is absent.
        if request.headers.get("origin") != os.environ.get("APP_ORIGIN", "http://127.0.0.1:5173"):
            raise HTTPException(403, "Nguồn yêu cầu không hợp lệ.")
        with sessions().begin() as session:
            session.execute(delete(AuthSession).where(
                AuthSession.token_hash == digest(request.cookies.get(SESSION_COOKIE, ""))))
        response = JSONResponse({"signedOut": True})
        response.delete_cookie(SESSION_COOKIE, path="/")
        return response
