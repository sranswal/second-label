"""Single Railway worker with optional guest access to aggregate research."""

import argparse
import asyncio
import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import sqlite3
import time
from collections import deque
from contextlib import closing
from pathlib import Path

import uvicorn
from starlette.datastructures import Headers
from starlette.requests import Request
from starlette.responses import JSONResponse

from . import store
from .pack import digest
from .research import app_for

ACCOUNT = re.compile(r"[A-Za-z0-9_-]{1,40}")
HASH = re.compile(r"[a-f0-9]{64}")
DOMAIN = re.compile(r"[a-z0-9][a-z0-9-]{0,62}\.up\.railway\.app")
MAX_BODY = 8192
COOKIE = "__Host-sl"
GUEST = "@guest"  # Outside the allowed account alphabet
GUEST_ROUTES = {
    "GET": {
        "/api/dashboard",
        "/api/insights",
        "/api/ask/status",
        "/research/metformin",
    },
    "POST": {
        "/count",
        "/api/ask",
        "/api/explain",
        "/api/exposure",
        "/api/advanced",
        "/api/timeline",
        "/api/privacy-lab",
    },
}


def credential(name, days):
    if not ACCOUNT.fullmatch(name) or not 1 <= days <= 30:
        raise ValueError("Use a short account name and 1–30 days")
    password = secrets.token_urlsafe(32)
    return password, {
        name: [
            hashlib.sha256(password.encode()).hexdigest(),
            int(time.time()) + days * 86400,
        ]
    }


def accounts(raw):
    records = json.loads(raw)
    if not isinstance(records, dict) or not 1 <= len(records) <= 32:
        raise ValueError("Invalid account configuration")
    for user, record in records.items():
        if (
            not ACCOUNT.fullmatch(user)
            or not isinstance(record, list)
            or len(record) != 2
        ):
            raise ValueError("Invalid account record")
        hashed, expires = record
        if (
            not isinstance(hashed, str)
            or not HASH.fullmatch(hashed)
            or type(expires) is not int
            or expires > time.time() + 30 * 86400
        ):
            raise ValueError("Invalid account digest or expiry")
    return records


def identify(header, users):
    scheme, _, encoded = header.partition(" ")
    if scheme.lower() != "basic" or len(encoded) > 256:
        return None
    try:
        user, password = (
            base64.b64decode(encoded, validate=True).decode("ascii").split(":", 1)
        )
    except ValueError:
        return None
    expected, expiry = users.get(user, ("0" * 64, 0))
    actual = hashlib.sha256(password.encode()).hexdigest()
    if hmac.compare_digest(actual, expected) and time.time() < expiry:
        return user
    return None


class Window:
    def __init__(self, limit):
        self.limit = limit
        self.hits = deque()

    def admit(self):
        now = time.monotonic()
        while self.hits and now - self.hits[0] >= 60:
            self.hits.popleft()
        if len(self.hits) >= self.limit:
            return False
        self.hits.append(now)
        return True


class Gateway:
    def __init__(self, app, domain, users):
        if not DOMAIN.fullmatch(domain) or not users:
            raise ValueError("Missing hostname or access")
        self.app = app
        self.domain = domain
        self.users = users
        self.failed = Window(40)
        self.all = Window(240)
        self.limits = {name: Window(90) for name in users}
        self.open = os.getenv("SECOND_LABEL_GUEST") == "1"
        self.sessions = {}
        self.starts = Window(40)
        self.limits[GUEST] = Window(120)
        self.lab = Window(5)
        self.slot = asyncio.Semaphore(1)

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            if scope["type"] == "lifespan":
                return await self.app(scope, receive, send)
            return await send({"type": "websocket.close", "code": 1008})
        h = Headers(scope=scope)
        path = scope["path"]
        method = scope["method"]

        async def respond(status, reason, **extra):
            headers = {
                "Cache-Control": "no-store",
                "X-Content-Type-Options": "nosniff",
                **extra,
            }
            await JSONResponse({"status": reason}, status_code=status, headers=headers)(
                scope, receive, send
            )

        if path == "/healthz" and method == "GET":
            return await respond(200, "ok")
        if h.getlist("host") != [self.domain] or h.getlist("x-forwarded-proto") != [
            "https"
        ]:
            return await respond(403, "HTTPS required")
        if scope["query_string"] or method not in ("POST", "GET", "HEAD"):
            return await respond(400, "Invalid request")
        scope = {**scope, "scheme": "https"}
        user = identify(h.get("authorization", ""), self.users)
        static = (
            self.open
            and method in ("GET", "HEAD")
            and (
                path in ("/", "/index.html", "/mark.svg")
                or re.fullmatch(r"/assets/[\w.-]+\.(?:js|css|woff2|svg)", path)
            )
        )
        if self.open:
            now = time.time()
            token = Request(scope).cookies.get(COOKIE, "")
            for key, (_, expiry) in list(self.sessions.items()):
                if expiry <= now:
                    del self.sessions[key]
            if method == "POST" and path in (
                "/session/guest",
                "/session/member",
                "/session/end",
            ):
                if h.getlist("origin") != ["https://" + self.domain]:
                    return await respond(403, "Origin required")
                if h.get("content-length", "0") != "0" or "transfer-encoding" in h:
                    return await respond(400, "Empty request required")
                attrs = "; Secure; HttpOnly; SameSite=Strict; Path=/"
                if path == "/session/end":
                    self.sessions.pop(token, None)
                    return await respond(
                        200, "visitor", **{"Set-Cookie": f"{COOKIE}=; Max-Age=0{attrs}"}
                    )
                if path == "/session/guest":
                    user = GUEST
                if not user:
                    return await respond(
                        401 if self.failed.admit() else 429, "Sign in failed"
                    )
                if not self.starts.admit() or (
                    len(self.sessions) >= 512 and token not in self.sessions
                ):
                    return await respond(429, "Try later")
                self.sessions.pop(token, None)
                key = secrets.token_urlsafe(32)
                expires = now + 7200
                if user != GUEST:
                    expires = min(expires, self.users[user][1])
                self.sessions[key] = (user, expires)
                return await respond(
                    200,
                    "guest" if user == GUEST else "member",
                    **{
                        "Set-Cookie": f"{COOKIE}={key}; Max-Age={int(expires - now)}{attrs}"
                    },
                )
            if not user and "authorization" not in h and token in self.sessions:
                user = self.sessions[token][0]
            if method == "GET" and path == "/session":
                return await respond(
                    200, "guest" if user == GUEST else "member" if user else "visitor"
                )
            if not static and not user:
                return await respond(401, "Session required")
            if (
                not static
                and user == GUEST
                and path not in GUEST_ROUTES.get(method, set())
            ):
                return await respond(403, "Unavailable")
        if not user and not static:
            if not self.failed.admit():
                return await respond(429, "Try later", **{"Retry-After": "60"})
            return await respond(
                401, "Sign in", **{"WWW-Authenticate": 'Basic realm="Second Label"'}
            )
        if method == "POST" and h.get("origin") != "https://" + self.domain:
            return await respond(403, "Origin required")
        if not static and (
            not self.all.admit()
            or not self.limits[user].admit()
            or (path == "/api/privacy-lab" and not self.lab.admit())
        ):
            return await respond(429, "Try later", **{"Retry-After": "60"})
        if method == "POST":
            size = h.get("content-length", "0" if path == "/api/privacy-lab" else "")
            if (
                not re.fullmatch("[0-9]{1,5}", size)
                or int(size) > MAX_BODY
                or "transfer-encoding" in h
            ):
                return await respond(413, "Body limit")
            if (
                path != "/api/privacy-lab"
                and h.get("content-type", "").split(";")[0].lower()
                != "application/json"
            ):
                return await respond(415, "JSON required")
            body = bytearray()
            try:
                async with asyncio.timeout(6):
                    while True:
                        part = await receive()
                        if part["type"] == "http.disconnect":
                            return
                        body.extend(part.get("body", b""))
                        if len(body) > int(size):
                            return await respond(413, "Body limit")
                        if not part.get("more_body"):
                            break
            except TimeoutError:
                return await respond(408, "Request timeout")
            if len(body) != int(size):
                return await respond(400, "Incomplete request")
            delivered = False

            async def replay():
                nonlocal delivered
                if delivered:
                    return await receive()
                delivered = True
                return {"type": "http.request", "body": bytes(body), "more_body": False}
        else:
            replay = receive
        # Serialize database work, including the isolated test imports.
        busy = path.startswith(("/api/", "/research/")) or path == "/count"
        if busy:
            try:
                await asyncio.wait_for(self.slot.acquire(), timeout=8)
            except TimeoutError:
                return await respond(503, "Research engine busy")
        started = False

        async def safe_send(event):
            nonlocal started
            if event["type"] == "http.response.start":
                started = True
                event["headers"].extend(
                    [
                        (b"strict-transport-security", b"max-age=31536000"),
                        (b"x-frame-options", b"DENY"),
                    ]
                )
            await send(event)

        try:
            await self.app(scope, replay, safe_send)
        except Exception:  # noqa: BLE001 - redact errors at the external boundary
            if not started:
                await respond(503, "Request unavailable")
            # Never forward framework tracebacks, query values or credentials.
        finally:
            if busy:
                self.slot.release()


def application(folder, domain, users, expected):
    path = folder / "research.duckdb"
    history = folder / "releases.sqlite3"
    if (
        not HASH.fullmatch(expected)
        or not history.is_file()
        or not path.is_file()
        or digest(path) != expected
    ):
        raise ValueError("Invalid snapshot or missing release history")
    with closing(sqlite3.connect(history)) as db:
        if db.execute("select digest from snapshot").fetchall() != [
            (expected,)
        ] or db.execute("pragma quick_check").fetchone() != ("ok",):
            raise ValueError("Release history does not match snapshot")
    store.constrained = True
    with store.reader(path) as db:
        if db.execute("select shifted from summary").fetchall() != [(True,)]:
            raise ValueError("Only shifted snapshots are supported")
    return Gateway(app_for(path, remote=domain), domain, users)


def prepare_state():
    folder = Path("/state")
    if os.environ.get("RAILWAY_VOLUME_MOUNT_PATH") != str(folder):
        raise ValueError("Mount a persistent volume at /state")
    os.umask(0o077)
    if os.getuid() == 0:
        # A newly mounted volume can be root-owned. Never run the web worker as root.
        for entry in [folder, folder / "research.duckdb", folder / "releases.sqlite3"]:
            if entry.is_symlink():
                raise ValueError("Invalid mount")
            os.chown(entry, 10001, 10001)
            entry.chmod(0o700 if entry == folder else 0o600)
        os.setgroups([])
        os.setgid(10001)
        os.setuid(10001)
    return folder


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--issue")
    parser.add_argument("--days", default=7, type=int)
    args = parser.parse_args()
    if args.issue:
        password, record = credential(args.issue, args.days)
        print("Private password (shown once):", password)
        print("SECOND_LABEL_ACCESS=" + json.dumps(record, separators=(",", ":")))
        return
    try:
        folder = prepare_state()
        app = application(
            folder,
            os.environ["RAILWAY_PUBLIC_DOMAIN"],
            accounts(os.environ["SECOND_LABEL_ACCESS"]),
            os.environ["SECOND_LABEL_SHA256"],
        )
        port = int(os.environ["PORT"])
    except Exception:  # noqa: BLE001 - avoid exposing secrets in platform logs
        raise SystemExit(
            "Startup refused. Check volume, snapshot, access settings and domain."
        ) from None
    uvicorn.run(
        app,
        host="0.0.0.0",
        port=port,
        access_log=False,
        proxy_headers=False,
        workers=1,
        limit_concurrency=24,
        timeout_keep_alive=4,
        ws="none",
        server_header=False,
        log_level="critical",
    )


if __name__ == "__main__":
    main()
