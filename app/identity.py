"""Identity boundary. Only a trusted provider callback may open a browser session."""

from collections.abc import Callable
from hashlib import sha256
from secrets import compare_digest, token_urlsafe
from uuid import UUID

from flask import Blueprint, Response, abort, current_app, g, jsonify, request, session
from sqlalchemy import Connection, text

identity = Blueprint("identity", __name__, url_prefix="/api/v1")
Verifier = Callable[[str], tuple[str, str] | None]


def audit(conn: Connection, uid: UUID, action: str) -> None:
    conn.execute(
        text("""
        INSERT INTO system.audit_logs(actor_id, action, target_type, target_id, request_id)
        VALUES (:uid, :action, 'user', :uid, :request)
    """),
        {"uid": uid, "action": action, "request": g.request_id},
    )


def session_digest() -> bytes:
    token = session.get("sid")
    if not token:
        abort(401)
    return sha256(token.encode()).digest()


def open_session(conn: Connection, uid: UUID) -> str:
    if session.get("sid"):
        revoke(conn)
    session.clear()
    session["sid"] = token_urlsafe(32)
    session["csrf"] = token_urlsafe(32)
    conn.execute(
        text("""
        INSERT INTO identity.sessions(user_id, token_digest, expires_at)
        VALUES (:uid, :digest, now() + interval '8 hours')
    """),
        {"uid": uid, "digest": session_digest()},
    )
    audit(conn, uid, "session.open")
    return session["csrf"]


def revoke(conn: Connection) -> None:
    uid = conn.scalar(
        text("""
        UPDATE identity.sessions SET revoked_at=now()
        WHERE token_digest=:digest AND revoked_at IS NULL RETURNING user_id
    """),
        {"digest": session_digest()},
    )
    if uid:
        audit(conn, uid, "session.revoke")


@identity.post("/auth/logout")
def logout() -> Response:
    session_digest()
    supplied = request.headers.get("X-CSRF-Token", "")
    if not supplied or not compare_digest(supplied.encode(), session.get("csrf", "").encode()):
        abort(403)
    with current_app.extensions["engine"].begin() as conn:
        revoke(conn)
    session.clear()
    return Response(status=204)


@identity.get("/users/me")
def me() -> Response:
    if "Authorization" in request.headers:
        auth = request.authorization
        verify: Verifier | None = current_app.extensions.get("verify_bearer")
        if not (auth and auth.type == "bearer" and auth.token and verify):
            abort(401)
        principal = verify(auth.token)
        if not principal:
            abort(401)
        lookup = text("""
            SELECT id, display_name FROM identity.users
            WHERE active AND issuer=:issuer AND subject=:subject
        """)
        params = {"issuer": principal[0], "subject": principal[1]}
    else:
        lookup = text("""
            SELECT u.id, u.display_name FROM identity.users u
            JOIN identity.sessions s ON s.user_id=u.id
            WHERE u.active AND s.token_digest=:digest AND s.revoked_at IS NULL
            AND s.expires_at > now()
        """)
        params = {"digest": session_digest()}
    with current_app.extensions["engine"].begin() as conn:
        user = conn.execute(lookup, params).one_or_none()
        if user is None:
            abort(401)
        permitted = conn.scalar(
            text("""
            SELECT 1 FROM identity.user_roles ur
            JOIN identity.role_permissions rp ON rp.role_id=ur.role_id
            JOIN identity.permissions p ON p.id=rp.permission_id
            WHERE ur.user_id=:uid AND p.code='users.read_self'
        """),
            {"uid": user.id},
        )
        if not permitted:
            abort(403)
        audit(conn, user.id, "identity.read_self")
        return jsonify(id=str(user.id), display_name=user.display_name)
