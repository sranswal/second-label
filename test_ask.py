import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from second_label.pipeline import build
from second_label.research import app_for
from test_engine import fixture


class AskTests(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        fixture(root)
        path, _ = build(root, root / "db", shift=True)
        self.enterContext(patch.dict(os.environ, {"SECOND_LABEL_MODEL": "local"}))
        self.api = self.enterContext(TestClient(app_for(path)))
        self.client = self.enterContext(patch("second_label.ask.httpx.Client"))

    def ask(self, question, assist=False):
        return self.api.post(
            "/api/ask", json={"question": question, "assist": assist}
        ).json()

    def test_interpret(self):
        self.assertEqual(
            self.ask("started metformin after HbA1c")["plan"]["rules"][0]["timing"],
            "before",
        )
        result = self.ask(
            "Patients aged 35 to 60 with no HbA1c within 90 days of starting metformin",
            True,
        )
        self.assertEqual(result["source"], "offline")
        p = result["plan"]
        self.assertEqual((p["minimum"], p["maximum"]), (35, 60))
        rule = p["rules"][0]
        self.assertEqual(
            (rule["timing"], rule["days"], rule["exclude"]), ("after", 90, True)
        )
        for q in (
            "adults with HbA1c",
            "HbA1c above 4 mg/dL",
            "select * from patients",
            "metformin with unknown treatment",
            "HbA1c @9",
            "metformin with HbA1c not recorded",
            "diabetes or HbA1c on metformin",
            "metformin users with HbA1c between 7 and 5",
            "metformin users with HbA1c between 5 mg/dL and 7%",
            "HbA1c between 5% and 7 mg/dL",
            "metformin AND (HbA1c OR metformin",
            "metformin AND ()",
        ):
            self.assertEqual(self.ask(q)["source"], "clarify")
        self.client.assert_not_called()

    def test_guards(self):
        self.assertEqual(
            self.api.get(
                "/api/dashboard", headers={"Host": "external.example"}
            ).status_code,
            400,
        )
        self.assertEqual(
            self.api.post(
                "/api/ask",
                headers={"Origin": "https://external.example"},
                json={"question": "diabetes"},
            ).status_code,
            403,
        )
        self.assertEqual(
            self.api.get("/api/dashboard").headers["cache-control"], "no-store"
        )

        def run(p):
            return self.api.post("/api/advanced", json=p)

        lab = {
            "kind": "lab",
            "value": "4548-4",
            "unit": "%",
            "first": True,
            "op": "between",
            "threshold": 5.9,
            "upper": 6.0,
        }
        med = {"kind": "drug", "value": "metformin"}
        for logic in (
            "1 OR 1",
            "1 AND (2",
            "1 OR 3",
            "1 UNION 2",
            "1 AND 2;",
            "1",
            "1 OR ()",
            "1 AND " + "(" * 9 + "2" + ")" * 9,
        ):
            self.assertEqual(
                run({"rules": [lab, med], "logic": logic}).status_code, 422
            )
        for invalid in (
            dict(lab, upper=4),
            dict(lab, upper=None),
            dict(med, first=True),
            dict(lab, op="ge"),
        ):
            self.assertEqual(run({"rules": [invalid]}).status_code, 422)
        for logic in ("2 AND 1", "2 AND NOT 1"):
            self.assertEqual(
                run({"rules": [lab, med], "logic": logic}).json(),
                {"status": "suppressed"},
            )

        self.assertEqual(
            run({"drug": "metformin"}).json(), {"status": "ok", "patients": 14}
        )
        for threshold in (5.7, 5.9):
            p = self.ask(
                f"adults starting metformin with HbA1c > {threshold}% after start"
            )["plan"]
            self.assertEqual(run(p).json(), {"status": "suppressed"})
        for invalid in (
            {"drug": "secret"},
            {"sql": "secret"},
            {"rules": [dict(p["rules"][0], unit="secret")]},
            {"drug": "metformin", "minimum": 22, "maximum": 20},
        ):
            r = run(invalid)
            self.assertEqual(r.status_code, 422)
            self.assertNotIn("secret", r.text)

    def test_local_opt_in(self):
        post = self.client.return_value.__enter__.return_value.post

        def respond(content):
            post.return_value.json.return_value = {
                "choices": [{"message": {"content": content}}]
            }

        respond('{"drug":"metformin"}')
        self.assertEqual(self.ask("show me patient ids", True)["source"], "clarify")
        self.client.assert_not_called()
        self.assertEqual(self.ask("metformin recipients", True)["source"], "model")
        self.assertNotIn("derived-", str(post.call_args))
        self.assertNotIn("private marker", str(post.call_args))
        for value in ('{"drug":"unknown"}', '{"sql":"SELECT 1"}', "invalid"):
            respond(value)
            self.assertEqual(
                self.ask("metformin recipients", True)["source"], "clarify"
            )
