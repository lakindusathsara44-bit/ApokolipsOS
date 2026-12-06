"""Apokolips OS device-scoped desktop control plane.

This service only authenticates browser devices and enqueues typed lifecycle jobs.
It never starts QEMU, accepts host paths, or exposes a VNC target.
"""
from __future__ import annotations

import hashlib
import hmac
import os
import secrets
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from typing import Annotated

import psycopg
from fastapi import FastAPI, Header, HTTPException, Request, Response, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

DATABASE_URL = os.environ.get("DATABASE_URL", "")
ALLOWED_ORIGIN = os.environ.get("APOKOLIPS_ALLOWED_ORIGIN", "")
COOKIE_NAME = "__Host-apok_device"
COOKIE_TTL = int(os.environ.get("DEVICE_COOKIE_TTL_SECONDS", str(60 * 60 * 24 * 180)))
CHALLENGE_TTL = 300
RESET_PHRASE = "DELETE MY DESKTOP"
DATA_QUOTA = int(os.environ.get("DESKTOP_DATA_QUOTA_BYTES", str(10 * 1024**3)))
CPU_QUOTA = int(os.environ.get("DESKTOP_CPU_QUOTA", "2"))
MEMORY_QUOTA = int(os.environ.get("DESKTOP_MEMORY_QUOTA_MB", "4096"))
ROOT_IMAGE_VERSION = os.environ.get("APOKOLIPS_ROOT_IMAGE_VERSION", "unconfigured")
DEVICE_KEY_SECRET = os.environ.get("APOKOLIPS_DEVICE_KEY_SECRET", "")

if (not DATABASE_URL or not ALLOWED_ORIGIN.startswith("https://")
        or ROOT_IMAGE_VERSION == "unconfigured" or "REPLACE_WITH" in ROOT_IMAGE_VERSION
        or len(DEVICE_KEY_SECRET) < 64):
    raise RuntimeError("DATABASE_URL, HTTPS origin, immutable root image and 256-bit device key secret are required")
if not (1 <= CPU_QUOTA <= 4 and 1024 <= MEMORY_QUOTA <= 8192 and DATA_QUOTA > 0):
    raise RuntimeError("Desktop resource quotas are outside supported bounds")

pool: ConnectionPool | None = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    global pool
    pool = ConnectionPool(DATABASE_URL, min_size=1, max_size=10, kwargs={"row_factory": dict_row}, open=True)
    with pool.connection() as conn:
        conn.execute("SELECT 1")
    yield
    pool.close()
    pool = None


app = FastAPI(title="Apokolips OS Device Control Plane", version="0.1.0", lifespan=lifespan)


def db() -> ConnectionPool:
    if pool is None:
        raise HTTPException(503, "Control plane unavailable")
    return pool


def digest(value: str) -> bytes:
    return hashlib.sha256(value.encode("utf-8")).digest()


def get_device(conn: psycopg.Connection, token: str | None, *, for_update: bool = False):
    if not token or len(token) < 40 or len(token) > 200:
        return None
    lock_clause = " FOR UPDATE OF d, p" if for_update else ""
    return conn.execute(
        """SELECT d.id AS device_id, p.id AS desktop_id, p.state, p.created_at,
                  p.last_active_at, p.reset_completed_at, p.desktop_version
           FROM browser_devices d JOIN persistent_desktops p ON p.device_id=d.id
           WHERE d.token_digest=%s AND d.revoked_at IS NULL""" + lock_clause,
        (digest(token),),
    ).fetchone()


def require_same_origin(request: Request, marker: str | None):
    origin = request.headers.get("origin")
    if origin != ALLOWED_ORIGIN or marker != "1":
        raise HTTPException(status_code=403, detail="Request origin rejected")


def set_device_cookie(response: Response, token: str):
    response.set_cookie(
        COOKIE_NAME, token, max_age=COOKIE_TTL, path="/", secure=True,
        httponly=True, samesite="strict", domain=None,
    )
    response.headers["Cache-Control"] = "no-store"
    response.headers["Pragma"] = "no-cache"


def safe_desktop(row: dict) -> dict:
    return {
        "state": row["state"],
        "createdAt": row["created_at"].isoformat() if row.get("created_at") else None,
        "lastActiveAt": row["last_active_at"].isoformat() if row.get("last_active_at") else None,
        "resetCompletedAt": row["reset_completed_at"].isoformat() if row.get("reset_completed_at") else None,
    }


class ResetRequest(BaseModel):
    challenge: str = Field(min_length=40, max_length=200)
    confirmation: str = Field(min_length=1, max_length=64)


@app.get("/healthz")
def healthz():
    with db().connection() as conn:
        conn.execute("SELECT 1")
    return {"status": "ok"}


@app.post("/api/device/bootstrap")
def bootstrap(request: Request, response: Response,
              marker: Annotated[str | None, Header(alias="X-Apokolips-Request")] = None,
              bootstrap_key: Annotated[str | None, Header(alias="X-Apokolips-Bootstrap-Key")] = None):
    require_same_origin(request, marker)
    existing = request.cookies.get(COOKIE_NAME)
    with db().connection() as conn:
        if existing:
            row = conn.execute(
                "SELECT id, token_rotated_at FROM browser_devices WHERE token_digest=%s AND revoked_at IS NULL FOR UPDATE",
                (digest(existing),),
            ).fetchone()
            if row:
                # Keep the high-entropy device token stable across simultaneous tabs.
                # Rotating it here can make a parallel request with the old cookie
                # appear to be a brand-new browser and accidentally create a second desktop.
                conn.execute("UPDATE browser_devices SET last_seen_at=now() WHERE id=%s", (row["id"],))
                set_device_cookie(response, existing)
                return {"status": "known-device"}

        # A profile-scoped random key makes first-visit bootstrap idempotent across tabs.
        # Treat this high-entropy profile key as a bearer recovery credential: anyone
        # who steals it can claim the same desktop. The server secret itself is
        # never sent to the browser.
        if (not bootstrap_key or len(bootstrap_key) < 40 or len(bootstrap_key) > 128
                or not bootstrap_key.isascii()
                or not all(ch.isalnum() or ch in "-_" for ch in bootstrap_key)):
            raise HTTPException(400, "A valid browser-profile bootstrap key is required")
        token = hmac.new(
            DEVICE_KEY_SECRET.encode("utf-8"), bootstrap_key.encode("ascii"), hashlib.sha256
        ).hexdigest()
        with conn.transaction():
            device = conn.execute(
                """INSERT INTO browser_devices(token_digest, bootstrap_key_digest)
                   VALUES (%s, %s)
                   ON CONFLICT (bootstrap_key_digest)
                   DO UPDATE SET last_seen_at=now()
                   RETURNING id""",
                (digest(token), digest(bootstrap_key)),
            ).fetchone()
            desktop = conn.execute(
                """INSERT INTO persistent_desktops
                   (device_id, state, root_image_version, data_quota_bytes, cpu_quota, memory_quota_mb)
                   VALUES (%s, 'provisioning', %s, %s, %s, %s)
                   ON CONFLICT (device_id) DO NOTHING
                   RETURNING id""",
                (device["id"], ROOT_IMAGE_VERSION, DATA_QUOTA, CPU_QUOTA, MEMORY_QUOTA),
            ).fetchone()
            if desktop:
                conn.execute(
                    "INSERT INTO desktop_jobs(desktop_id, operation, status) VALUES (%s, 'provision', 'queued')",
                    (desktop["id"],),
                )
                result = {"status": "created", "desktopState": "provisioning"}
            else:
                result = {"status": "known-device"}
    set_device_cookie(response, token)
    return result


@app.get("/api/desktop")
def get_desktop(request: Request):
    with db().connection() as conn:
        row = get_device(conn, request.cookies.get(COOKIE_NAME))
        if not row:
            raise HTTPException(401, "Browser identity not found; bootstrap required")
        conn.execute("UPDATE browser_devices SET last_seen_at=now() WHERE id=%s", (row["device_id"],))
        return safe_desktop(row)


@app.post("/api/desktop/start")
def start_desktop(request: Request,
                  marker: Annotated[str | None, Header(alias="X-Apokolips-Request")] = None):
    require_same_origin(request, marker)
    with db().connection() as conn:
        with conn.transaction():
            row = get_device(conn, request.cookies.get(COOKIE_NAME), for_update=True)
            if not row:
                raise HTTPException(401, "Browser identity not found")
            state = row["state"]
            if state in ("deleting", "reset"):
                raise HTTPException(409, "This desktop has been reset")
            if state in ("running", "starting", "provisioning"):
                return {"status": state}
            if state != "stopped":
                raise HTTPException(409, "Desktop cannot start in its current state")
            conn.execute("UPDATE persistent_desktops SET state='starting', updated_at=now() WHERE id=%s", (row["desktop_id"],))
            conn.execute(
                """INSERT INTO desktop_jobs(desktop_id, operation, status)
                   SELECT %s, 'start', 'queued'
                   WHERE NOT EXISTS (SELECT 1 FROM desktop_jobs WHERE desktop_id=%s
                     AND operation='start' AND status IN ('queued','running'))""",
                (row["desktop_id"], row["desktop_id"]),
            )
    return {"status": "starting"}


@app.post("/api/desktop/stop")
def stop_desktop(request: Request,
                 marker: Annotated[str | None, Header(alias="X-Apokolips-Request")] = None):
    require_same_origin(request, marker)
    with db().connection() as conn:
        with conn.transaction():
            row = get_device(conn, request.cookies.get(COOKIE_NAME), for_update=True)
            if not row:
                raise HTTPException(401, "Browser identity not found")
            if row["state"] in ("deleting", "reset"):
                raise HTTPException(409, "Desktop is being reset")
            if row["state"] in ("stopped", "provisioning", "error"):
                return {"status": row["state"]}
            conn.execute("UPDATE persistent_desktops SET state='stopping', updated_at=now() WHERE id=%s", (row["desktop_id"],))
            conn.execute(
                """INSERT INTO desktop_jobs(desktop_id, operation, status)
                   SELECT %s, 'stop', 'queued'
                   WHERE NOT EXISTS (SELECT 1 FROM desktop_jobs WHERE desktop_id=%s
                     AND operation='stop' AND status IN ('queued','running'))""",
                (row["desktop_id"], row["desktop_id"]),
            )
    return {"status": "stopping"}


@app.post("/api/desktop/reset-challenge")
def reset_challenge(request: Request,
                    marker: Annotated[str | None, Header(alias="X-Apokolips-Request")] = None):
    require_same_origin(request, marker)
    challenge = secrets.token_urlsafe(48)
    with db().connection() as conn:
        with conn.transaction():
            row = get_device(conn, request.cookies.get(COOKIE_NAME), for_update=True)
            if not row:
                raise HTTPException(401, "Browser identity not found")
            if row["state"] in ("deleting", "reset"):
                raise HTTPException(409, "Desktop reset already requested")
            conn.execute(
                """INSERT INTO desktop_reset_challenges(desktop_id, challenge_digest, desktop_version, expires_at)
                   VALUES (%s, %s, %s, now() + interval '5 minutes')""",
                (row["desktop_id"], digest(challenge), row["desktop_version"]),
            )
    return JSONResponse({"challenge": challenge, "expiresInSeconds": CHALLENGE_TTL},
                        headers={"Cache-Control": "no-store", "Pragma": "no-cache"})


@app.post("/api/desktop/reset")
def reset_desktop(payload: ResetRequest, request: Request,
                  marker: Annotated[str | None, Header(alias="X-Apokolips-Request")] = None):
    require_same_origin(request, marker)
    if not hmac.compare_digest(payload.confirmation, RESET_PHRASE):
        raise HTTPException(400, "Confirmation phrase does not match")
    with db().connection() as conn:
        with conn.transaction():
            row = get_device(conn, request.cookies.get(COOKIE_NAME), for_update=True)
            if not row:
                raise HTTPException(401, "Browser identity not found")
            challenge = conn.execute(
                """SELECT id FROM desktop_reset_challenges
                   WHERE desktop_id=%s AND challenge_digest=%s AND desktop_version=%s
                     AND consumed_at IS NULL AND expires_at > now()
                   FOR UPDATE""",
                (row["desktop_id"], digest(payload.challenge), row["desktop_version"]),
            ).fetchone()
            if not challenge:
                raise HTTPException(400, "Reset challenge is invalid or expired")
            if row["state"] == "deleting":
                raise HTTPException(409, "Reset already requested")
            conn.execute("UPDATE desktop_reset_challenges SET consumed_at=now() WHERE id=%s", (challenge["id"],))
            conn.execute(
                """UPDATE persistent_desktops SET state='deleting', reset_requested_at=now(),
                   updated_at=now(), active_lease_digest=NULL, lease_expires_at=NULL WHERE id=%s""",
                (row["desktop_id"],),
            )
            conn.execute(
                "INSERT INTO desktop_jobs(desktop_id, operation, status) VALUES (%s, 'reset', 'queued')",
                (row["desktop_id"],),
            )
    return {"status": "reset-requested", "message": "Deletion will be confirmed only after the host agent verifies it."}


@app.exception_handler(Exception)
async def safe_unhandled_error(request: Request, exc: Exception):
    # Do not leak database details, tokens, SQL or host paths to visitors.
    return JSONResponse(status_code=500, content={"detail": "Internal control-plane error"})
