"""Tests derive their input from the four local CSVs. No patient fixture is distributed."""

import csv
import os
import tempfile
import unittest
from pathlib import Path

import duckdb
from fastapi.testclient import TestClient

from second_label.pipeline import build
from second_label.research import QUESTION, app_for, compile_query, count
from second_label.rules import ingredients
from test_questions import check_questions

ROOT = Path(os.getenv("SECOND_LABEL_DATA", "data/coherent-clinical-data-csv"))


def sample(name, code=None):
    with (ROOT / (name + ".csv")).open(encoding="utf-8-sig", newline="") as f:
        return next(row for row in csv.DictReader(f) if not code or row["CODE"] == code)


def fixture(folder):
    patient = sample("patients")
    drug = sample("medications", "860975")
    diagnosis = sample("conditions", "44054006")
    lab = sample("observations", "4548-4")
    rows = {k: [] for k in ("patients", "medications", "conditions", "observations")}
    for i in range(14):
        key = f"derived-{i}"
        rows["patients"].append(
            dict(patient, Id=key, BIRTHDATE="2000-03-01", DEATHDATE="")
        )
        rows["conditions"].append(
            dict(
                diagnosis,
                PATIENT=key,
                START="2022-01-01",
                STOP="",
                DESCRIPTION="private marker",
            )
        )
        med = dict(
            drug,
            PATIENT=key,
            START="2018-03-01T23:30:00-05:00",
            STOP="",
            DESCRIPTION="" if i % 2 else "private marker",
        )
        rows["medications"].append(med)
        if i == 10:  # First prescription at 17. Do not promote the adult refill.
            rows["medications"].append(dict(med, START="2018-02-28T00:00:00Z"))
        obs = dict(lab, PATIENT=key, DATE="2018-03-02T00:00:00Z", VALUE="6.0")
        if i == 11:
            obs["DATE"] = "2018-03-01T23:59:00Z"
        if i == 12:
            obs["VALUE"] = "5.7"
        if i == 13:
            obs["UNITS"] = "mg/dL"
        if i == 0:
            obs["VALUE"] = "5.9"
        rows["observations"].append(obs)
    rows["observations"].extend(
        [
            obs.copy(),
            dict(obs, DATE="2018-02-30"),
            dict(obs, PATIENT="orphan"),
            dict(obs, VALUE="NaN", UNITS="%"),
        ]
    )
    for name, values in rows.items():
        with (folder / (name + ".csv")).open("w", newline="", encoding="utf8") as f:
            writer = csv.DictWriter(f, fieldnames=values[0])
            writer.writeheader()
            writer.writerows(reversed(values))


def matches(path):
    sql, params = compile_query(QUESTION)
    with duckdb.connect(str(path), read_only=True) as db:
        return set(db.execute(sql, params).fetchall())


class EngineTests(unittest.TestCase):
    def test_drug_rules(self):
        self.assertEqual(
            ingredients("24 HR Metformin hydrochloride 500 MG Oral Tablet"),
            ["metformin"],
        )
        self.assertEqual(
            ingredients("Acetaminophen/Hydrocodone"), ["acetaminophen", "hydrocodone"]
        )
        self.assertEqual(
            ingredients("1 ML Epinephrine 1 MG/ML Injection"), ["epinephrine"]
        )
        self.assertFalse(ingredients("Camila 28 Day Pack"))

    def test_import_and_api(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            fixture(root)
            path, report = build(root, root / "private")
            self.assertEqual(
                report["observations"]["outcomes"],
                {
                    "accepted": 13,
                    "duplicate": 1,
                    "invalid_date": 1,
                    "unknown_patient": 1,
                    "unsupported_unit": 1,
                    "invalid_number": 1,
                },
            )
            original = matches(path)
            self.assertEqual(len(original), 10)
            self.assertEqual(report["medications"]["flags"]["code_recovery"], 15)
            path, _ = build(root, root / "private", shift=True)
            self.assertTrue(matches(path) == original)
            with TestClient(app_for(path)) as api:
                overview = api.get("/api/dashboard").json()
                self.assertEqual(overview["drugs"], [["metformin", 14]])
                self.assertTrue(overview["shifted"])
                self.assertIsNone(
                    overview["quality"]["observations"]["issues"]["invalid_date"]
                )
                self.assertNotIn("derived-", str(overview))
                self.assertNotIn("private marker", str(overview))
                self.assertEqual(
                    api.post("/api/exposure", json={"ingredient": "metformin"}).json()[
                        "patients"
                    ],
                    14,
                )
                self.assertEqual(
                    api.post("/api/exposure", json={"ingredient": "absent"}).json(),
                    {"status": "suppressed"},
                )
                # Ten matches out of fourteen would disclose the four-person complement.
                self.assertEqual(
                    api.get("/research/metformin").json(), {"status": "suppressed"}
                )
                self.assertEqual(
                    api.post("/api/explain", json=QUESTION.model_dump()).json(),
                    {"status": "suppressed"},
                )
                for threshold in (5.9, 100):
                    payload = dict(QUESTION.model_dump(), threshold=threshold)
                    self.assertEqual(
                        api.post("/count", json=payload).json(),
                        {"status": "suppressed"},
                    )
                for criteria in [
                    {"diagnosis": "44054006"},
                    {"drug": "metformin"},
                    {"lab": "4548-4", "unit": "%", "threshold": 5},
                ]:
                    expected = (
                        {"status": "suppressed"}
                        if "lab" in criteria
                        else {"status": "ok", "patients": 14}
                    )
                    self.assertEqual(api.post("/count", json=criteria).json(), expected)
                res = api.post("/count", json={"patient": "private-input"})
                self.assertEqual(res.status_code, 422)
                self.assertNotIn("private-input", res.text)
            (root / "conditions.csv").write_text("bad_header\ninvalid\n")
            with self.assertRaises(ValueError):
                build(root, root / "private")
            self.assertTrue(matches(path) == original)

    @unittest.skipUnless(os.getenv("FULL_CHECK"), "Optional two-pass full import")
    def test_full_invariance(self):
        with tempfile.TemporaryDirectory() as folder:
            path, report = build(ROOT, folder)
            before = matches(path)
            path, shifted = build(ROOT, folder, shift=True)
            self.assertEqual(report, shifted)
            self.assertTrue(before == matches(path))
            with TestClient(app_for(path)) as api:
                study = api.post("/api/explain", json=QUESTION.model_dump()).json()
                self.assertEqual(study["patients"], len(before))
                self.assertEqual(study["steps"][-1]["patients"], len(before))
                for question, expected in (
                    (
                        "How many adults with diabetes had HbA1c above 5.7% after starting metformin?",
                        len(before),
                    ),
                    ("patients with diabetes and hypertension", 230),
                    ("patients with diabetes or hypertension", 1278),
                    ("patients with diabetes without hypertension", 152),
                ):
                    preview = api.post("/api/ask", json={"question": question}).json()
                    self.assertEqual(set(preview), {"source", "plan"})
                    self.assertEqual(preview["source"], "offline")
                    self.assertEqual(
                        api.post("/api/advanced", json=preview["plan"]).json(),
                        {"status": "ok", "patients": expected},
                    )
                preview = api.post(
                    "/api/ask",
                    json={
                        "question": "adults with diabetes on metformin and HbA1c >=5.7% after start"
                    },
                ).json()
                self.assertEqual(
                    api.post("/api/advanced", json=preview["plan"]).json(),
                    {"status": "suppressed"},
                )
                feed = api.get("/api/insights").json()
                self.assertTrue(feed["studies"])
                for s in feed["studies"]:
                    criteria = {k: s[k] for k in ("drug", "lab", "unit", "days")}
                    result = api.post("/api/timeline", json=criteria).json()
                    self.assertEqual(result["paired"], s["paired"])
                    self.assertTrue(10 <= result["paired"] <= result["total"])
                    self.assertTrue(
                        -365 <= result["beforeDay"] < 0 < result["afterDay"] <= 365
                    )
                    self.assertNotIn("pid", result)
                tiny = {"drug": "metformin", "lab": "4548-4", "unit": "%", "days": 365}
                self.assertEqual(
                    api.post("/api/timeline", json=tiny).json(),
                    {"status": "suppressed"},
                )
                self.assertEqual(
                    api.post("/api/timeline", json=dict(tiny, days=0)).status_code, 422
                )
                self.assertEqual(
                    api.post(
                        "/count", json=dict(QUESTION.model_dump(), op="ge")
                    ).json(),
                    {"status": "suppressed"},
                )
                checks = api.post("/api/privacy-lab").json()["checks"]
                self.assertTrue(checks and all(c["passed"] for c in checks))
                check_questions(self, api, path)
            print("Both imports, identical qualifying set:", count(path, QUESTION))
