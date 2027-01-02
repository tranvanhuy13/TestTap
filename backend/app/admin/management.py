"""Account administration; results are immutable and never graded by this router."""
import os
from datetime import datetime
from typing import Literal
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import case, delete, func, or_, select

from ..core.auth import require_admin, role
from ..db.database import AdminAudit, Attempt, AuthSession, ExamVersion, User, UserControl
from ..exams.service import iso


class StatusBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: Literal["active", "locked"]
    expectedStatus: Literal["active", "locked"]
    reason: str = Field(min_length=10, max_length=500)

    @field_validator("reason", mode="before")
    @classmethod
    def trim_reason(cls, value):
        return value.strip() if isinstance(value, str) else value


def member_query():
    stats = select(
        Attempt.user_id.label("uid"), func.count(case((Attempt.result.is_not(None), 1))).label("completed"),
        func.avg(Attempt.result["score"].as_float()).label("average"),
        func.max(Attempt.result["score"].as_float()).label("best"),
        func.max(Attempt.started_at).label("last_attempt"),
    ).where(Attempt.user_id.is_not(None)).group_by(Attempt.user_id).subquery()
    return select(User, UserControl, stats.c.completed, stats.c.average, stats.c.best, stats.c.last_attempt).outerjoin(
        UserControl, UserControl.user_id == User.id).outerjoin(stats, stats.c.uid == User.id), stats


def member_payload(row):
    user, control, completed, average, best, last_attempt = row
    dates = [v for v in (last_attempt, control.last_login_at if control else None) if v is not None]
    return {"id": user.id, "name": user.name, "email": user.email, "role": role(user),
            "status": control.status if control else "active",
            "joinedAt": iso(control.joined_at) if control and control.joined_at is not None else None,
            "lastActiveAt": iso(max(dates)) if dates else None,
            "completedCount": completed or 0,
            "averageScore": round(float(average), 2) if average is not None else None,
            "bestScore": float(best) if best is not None else None}


def attempt_payload(row):
    attempt, user, version = row
    result = attempt.result
    ended = datetime.fromisoformat(result["submittedAt"].replace("Z", "+00:00")).timestamp() if result else None
    return {"id": attempt.id, "user": {"id": user.id, "name": user.name, "email": user.email},
            "exam": {"id": version.exam_id, "title": version.content["exam"]["title"], "subject": version.subject, "version": version.version},
            "status": "in_progress" if result is None else "expired" if ended >= attempt.ends_at else "submitted",
            "startedAt": iso(attempt.started_at), "submittedAt": result["submittedAt"] if result else None,
            **{key: result[key] if result else None for key in ("elapsedSeconds", "score", "correct", "incorrect", "unanswered")}}


def attempt_query():
    # Inner join deliberately excludes guest attempts from account administration.
    return select(Attempt, User, ExamVersion).join(User, User.id == Attempt.user_id).join(ExamVersion, ExamVersion.id == Attempt.version_id)


def admin_management_router(sessions, clock):
    router = APIRouter(prefix="/api/admin")

    @router.get("/users")
    def members(request: Request, q: str = Query("", max_length=200), status: Literal["", "active", "locked"] = "",
                sort: Literal["recent", "score", "name"] = "recent", offset: int = Query(0, ge=0, le=1000000), limit: int = Query(8, ge=1, le=100)):
        with sessions()() as session:
            require_admin(session, request, clock())
            base, stats = member_query()
            status_expr = func.coalesce(UserControl.status, "active")
            totals = session.execute(select(
                func.count(User.id), func.sum(case((status_expr == "active", 1), else_=0)),
                func.sum(case((func.coalesce(stats.c.completed, 0) == 0, 1), else_=0)),
                func.sum(case((status_expr == "locked", 1), else_=0)),
            ).select_from(User).outerjoin(UserControl, UserControl.user_id == User.id).outerjoin(stats, stats.c.uid == User.id)).one()
            if q.strip():
                base = base.where(or_(*(column.icontains(q.strip(), autoescape=True) for column in (User.name, User.email, User.id))))
            if status:
                base = base.where(status_expr == status)
            total = session.scalar(select(func.count()).select_from(base.subquery()))
            if sort == "name":
                order_terms = (User.name.asc(),)
            elif sort == "score":
                order_terms = (case((stats.c.average.is_(None), 1), else_=0).asc(), stats.c.average.desc())
            else:
                order_terms = (case((stats.c.last_attempt > func.coalesce(UserControl.last_login_at, 0), stats.c.last_attempt), else_=func.coalesce(UserControl.last_login_at, 0)).desc(),)
            rows = session.execute(base.order_by(*order_terms, User.id).offset(offset).limit(limit)).all()
            return {"items": [member_payload(row) for row in rows], "total": total, "offset": offset, "limit": limit,
                    "summary": dict(zip(("total", "active", "withoutAttempts", "locked"), (int(v or 0) for v in totals)))}

    @router.get("/users/{user_id}")
    def member(request: Request, user_id: str):
        with sessions()() as session:
            require_admin(session, request, clock())
            base, _ = member_query()
            row = session.execute(base.where(User.id == user_id)).first()
            if row is None:
                raise HTTPException(404, "Không tìm thấy thành viên.")
            recent = session.execute(attempt_query().where(User.id == user_id).order_by(Attempt.started_at.desc(), Attempt.id).limit(10)).all()
            return {"member": member_payload(row), "recentAttempts": [attempt_payload(a) for a in recent]}

    @router.patch("/users/{user_id}/status")
    def change_status(request: Request, user_id: str, body: StatusBody):
        if request.headers.get("origin") != os.environ.get("APP_ORIGIN", "http://127.0.0.1:5173"):
            raise HTTPException(403, "Nguồn yêu cầu không hợp lệ.")
        with sessions().begin() as session:
            actor = require_admin(session, request, clock())
            # OAuth and concurrent status changes take the same target user lock.
            target = session.scalar(select(User).where(User.id == user_id).with_for_update())
            if target is None:
                raise HTTPException(404, "Không tìm thấy thành viên.")
            if target.id == actor.id or role(target) == "admin":
                raise HTTPException(403, "Không được thay đổi trạng thái tài khoản quản trị.")
            # A locking read sees the latest committed status under MySQL's
            # REPEATABLE READ even if auth checks established an older snapshot.
            control = session.scalar(select(UserControl).where(UserControl.user_id == user_id).with_for_update())
            previous = control.status if control else "active"
            if body.expectedStatus != previous or body.status == previous:
                raise HTTPException(409, "Trạng thái đã thay đổi. Vui lòng tải lại hồ sơ.")
            if control is None:
                control = UserControl(user_id=user_id, status=previous)
                session.add(control)
            control.status = body.status
            if body.status == "locked":
                session.execute(delete(AuthSession).where(AuthSession.user_id == user_id))
            session.add(AdminAudit(id=str(uuid4()), actor_id=actor.id, actor_name=actor.name,
                                   target_id=target.id, target_name=target.name, action="lock_user" if body.status == "locked" else "unlock_user",
                                   reason=body.reason, created_at=clock()))
            session.flush()
            base, _ = member_query()
            return {"member": member_payload(session.execute(base.where(User.id == user_id)).one())}

    @router.get("/attempts")
    def attempts(request: Request, q: str = Query("", max_length=200), userId: str = Query("", max_length=100),
                 status: Literal["", "in_progress", "submitted", "expired"] = "", sort: Literal["recent", "score", "name"] = "recent",
                 offset: int = Query(0, ge=0, le=1000000), limit: int = Query(8, ge=1, le=100)):
        with sessions()() as session:
            require_admin(session, request, clock())
            base = attempt_query()
            recent_time = Attempt.started_at + func.coalesce(Attempt.result["elapsedSeconds"].as_integer(), 0)
            # Grade stores elapsed time capped at the server deadline.
            expired = Attempt.result["elapsedSeconds"].as_integer() >= func.floor(Attempt.ends_at - Attempt.started_at)
            summary = session.execute(select(func.count(Attempt.id), func.count(case((Attempt.result.is_not(None), 1))),
                                             func.avg(Attempt.result["score"].as_float())).where(Attempt.user_id.is_not(None))).one()
            if q.strip():
                base = base.where(or_(*(c.icontains(q.strip(), autoescape=True) for c in (User.id, User.name, User.email, Attempt.id, ExamVersion.content["exam"]["title"].as_string()))))
            if userId:
                base = base.where(User.id == userId)
            if status == "in_progress":
                base = base.where(Attempt.result.is_(None))
            elif status:
                base = base.where(Attempt.result.is_not(None), expired if status == "expired" else ~expired)
            total = session.scalar(select(func.count()).select_from(base.subquery()))
            if sort == "name":
                order_terms = (User.name.asc(),)
            elif sort == "score":
                order_terms = (case((Attempt.result.is_(None), 1), else_=0).asc(), Attempt.result["score"].as_float().desc())
            else:
                order_terms = (recent_time.desc(),)
            rows = session.execute(base.order_by(*order_terms, Attempt.started_at.desc(), Attempt.id).offset(offset).limit(limit)).all()
            return {"items": [attempt_payload(a) for a in rows], "total": total, "offset": offset, "limit": limit,
                    "summary": {"total": summary[0], "completed": summary[1], "averageScore": round(float(summary[2]), 2) if summary[2] is not None else None, "inProgress": summary[0] - summary[1]}}

    @router.get("/attempts/{attempt_id}")
    def attempt(request: Request, attempt_id: str):
        with sessions()() as session:
            require_admin(session, request, clock())
            row = session.execute(attempt_query().where(Attempt.id == attempt_id)).first()
            if row is None:
                raise HTTPException(404, "Không tìm thấy bài làm thành viên.")
            return {"attempt": attempt_payload(row), "result": row[0].result}

    @router.get("/audit")
    def audit(request: Request, offset: int = Query(0, ge=0, le=1000000), limit: int = Query(8, ge=1, le=100)):
        with sessions()() as session:
            require_admin(session, request, clock())
            total = session.scalar(select(func.count()).select_from(AdminAudit))
            entries = session.scalars(select(AdminAudit).order_by(AdminAudit.created_at.desc(), AdminAudit.id).offset(offset).limit(limit)).all()
            return {"items": [{"id": e.id, "actor": {"id": e.actor_id, "name": e.actor_name}, "target": {"id": e.target_id, "name": e.target_name}, "action": e.action, "reason": e.reason, "createdAt": iso(e.created_at)} for e in entries], "total": total, "offset": offset, "limit": limit}

    return router
