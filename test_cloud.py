"""Authentication, resource limits, persistent privacy and the compact database."""

import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import duckdb
from fastapi.testclient import TestClient

from second_label import store
from second_label.cloud import Window, accounts, application, credential, identify
from second_label.pack import digest, pack
from second_label.pipeline import build
from second_label.research import QUESTION
from test_engine import ROOT, fixture
from test_questions import check_questions

HOST = "workspace.up.railway.app"
ORIGIN = "https://" + HOST
HEADERS = {"X-Forwarded-Proto": "https", "Origin": ORIGIN}


class CloudTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(store, "constrained", False))
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.password, self.users = credential("member", 1)
        self.auth = ("member", self.password)
        self.target = self.root / "snapshot"

    def create(self, full=False):
        if full and os.getenv("SECOND_LABEL_SNAPSHOT"):
            root = Path(os.environ["SECOND_LABEL_SNAPSHOT"])
            self.target.mkdir()
            for name in ("research.duckdb", "releases.sqlite3"):
                shutil.copyfile(root / name, self.target / name)
            return digest(self.target / "research.duckdb")
        state = self.root / "source"
        if not full:
            fixture(self.root)
        build(ROOT if full else self.root, state, shift=True)
        checksum = pack(state, self.target)
        self.assertEqual(
            {p.name for p in self.target.iterdir()},
            {"research.duckdb", "releases.sqlite3"},
        )
        return checksum

    def client(self, checksum):
        self.gateway = application(self.target, HOST, self.users, checksum)
        return self.enterContext(
            TestClient(self.gateway, base_url=ORIGIN, headers=HEADERS)
        )

    def test_credentials(self):
        self.assertEqual(accounts(json.dumps(self.users)), self.users)
        self.assertIsNone(identify("Basic invalid!", self.users))
        for raw in ("{}", '{"guest":["plaintext",1]}'):
            with self.assertRaises(ValueError):
                accounts(raw)

    def test_container_startup(self):
        # Empty clinical tables exercise the real cloud path in CI without
        # placing any source records in a Git checkout or Docker layer.
        state = self.root / "source"
        state.mkdir()
        with duckdb.connect(str(state / "research.duckdb")) as db:
            db.execute(
                "create table patients as select i::varchar pid from range(20) t(i)"
            )
            db.execute("create table conditions(pid varchar,code varchar)")
            db.execute(
                "create table medications(pid varchar,code varchar,label varchar,age_at_start integer,event_date date)"
            )
            db.execute(
                "create table observations(pid varchar,code varchar,unit varchar,result double,event_date date)"
            )
            db.execute("create table ingredients(label varchar,ingredient varchar)")
            db.execute("create table terms(source varchar,code varchar,title varchar)")
            db.execute("create table summary as select '{}' metrics, true shifted")
        api = self.client(pack(state, self.target))
        self.assertEqual(api.get("/healthz").status_code, 200)
        self.assertEqual(api.get("/research/metformin").status_code, 401)
        self.assertEqual(
            api.get("/research/metformin", auth=self.auth).json(),
            {"status": "suppressed"},
        )

    @patch.dict(os.environ, {"SECOND_LABEL_GUEST": "1"})
    def test_guest(self):
        api = self.client(self.create())
        self.assertEqual(api.get("/session").json()["status"], "visitor")
        response = api.get("/api/dashboard")
        self.assertEqual(response.status_code, 401)
        self.assertNotIn("www-authenticate", response.headers)
        self.assertEqual(
            api.post(
                "/session/guest", headers={"Origin": "https://other.test"}
            ).status_code,
            403,
        )
        self.assertEqual(api.post("/session/member").status_code, 401)
        login = api.post("/session/guest")
        self.assertEqual(login.json()["status"], "guest")
        for flag in ("Secure", "HttpOnly", "SameSite=Strict", "__Host-sl="):
            self.assertIn(flag, login.headers["set-cookie"])
        self.assertEqual(api.get("/api/dashboard").status_code, 200)
        self.assertEqual(api.get("/state/research.duckdb").status_code, 403)
        self.assertEqual(
            api.get("/research/metformin").json(), {"status": "suppressed"}
        )
        self.assertEqual(
            api.post("/count", json={"drug": "metformin"}).json()["patients"], 14
        )
        old = api.cookies.get("__Host-sl")
        self.assertEqual(api.post("/session/end").json()["status"], "visitor")
        self.assertEqual(
            api.get(
                "/api/dashboard", headers={"cookie": "__Host-sl=" + old}
            ).status_code,
            401,
        )
        self.assertEqual(
            api.post("/session/member", auth=self.auth).json()["status"], "member"
        )
        self.assertEqual(api.get("/session").json()["status"], "member")
        with patch(
            "second_label.cloud.time.time", return_value=self.users["member"][1] + 1
        ):
            self.assertEqual(api.get("/api/dashboard").status_code, 401)

    def test_controls(self):
        checksum = self.create()
        with self.assertRaises(ValueError):
            application(self.target, HOST, self.users, "0" * 64)
        api = self.client(checksum)
        self.assertEqual(
            api.get("/healthz", headers={"host": "healthcheck.railway.app"}).json(),
            {"status": "ok"},
        )
        for url in (
            "/",
            "/api/dashboard",
            "/research/metformin",
            "/mark.svg",
            "/api/privacy-lab",
        ):
            self.assertEqual(api.get(url).status_code, 401)
        self.assertEqual(api.get("/", auth=("member", "wrong")).status_code, 401)
        for headers in (
            {"host": "other.example"},
            {"X-Forwarded-Proto": "http"},
            {"Origin": "https://other.example"},
        ):
            self.assertEqual(
                api.post(
                    "/count",
                    json={"drug": "metformin"},
                    auth=self.auth,
                    headers=headers,
                ).status_code,
                403,
            )
        r = api.get("/api/dashboard", auth=self.auth)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.headers["cache-control"], "no-store")
        self.assertNotIn("private marker", r.text)
        self.assertEqual(
            api.post("/count", json={"drug": "metformin"}, auth=self.auth).json()[
                "patients"
            ],
            14,
        )
        self.assertEqual(
            api.post("/api/explain", json=QUESTION.model_dump(), auth=self.auth).json(),
            {"status": "suppressed"},
        )
        self.assertEqual(
            api.post(
                "/api/ask", json={"question": "a" * 9000}, auth=self.auth
            ).status_code,
            413,
        )
        self.assertEqual(
            api.post("/count", content="unknown", auth=self.auth).status_code, 415
        )
        self.assertEqual(
            api.get("/api/ask/status", auth=self.auth).json(), {"localModel": False}
        )
        self.gateway.limits["member"] = Window(1)
        self.assertEqual(api.get("/api/dashboard", auth=self.auth).status_code, 200)
        self.assertEqual(api.get("/api/dashboard", auth=self.auth).status_code, 429)
        self.users["member"][1] = 0
        self.assertEqual(api.get("/", auth=self.auth).status_code, 401)
        (self.target / "releases.sqlite3").rename(self.target / "lost")
        with self.assertRaises(ValueError):
            application(self.target, HOST, self.users, checksum)

    @unittest.skipUnless(
        os.getenv("FULL_CHECK") or os.getenv("SECOND_LABEL_SNAPSHOT"),
        "Optional full clinical snapshot",
    )
    def test_clinical_snapshot(self):
        api = self.client(self.create(True))
        api.auth = self.auth
        self.gateway.limits["member"] = Window(180)
        path = self.target / "research.duckdb"
        with store.reader(path) as db:
            self.assertEqual(
                [x[0] for x in db.execute("describe patients").fetchall()], ["pid"]
            )
            self.assertEqual(
                db.execute("select current_setting('threads')").fetchone()[0], 1
            )
            self.assertFalse(
                db.execute(
                    "select current_setting('enable_external_access')"
                ).fetchone()[0]
            )
        self.assertEqual(api.get("/research/metformin").json()["patients"], 66)
        self.assertTrue(api.get("/api/insights").json()["studies"])
        self.assertTrue(
            all(c["passed"] for c in api.post("/api/privacy-lab").json()["checks"])
        )
        check_questions(self, api, path)
