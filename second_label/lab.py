"""Fixed, server-owned test mutations. No caller-supplied records or filesystem paths."""

import csv
import tempfile
from pathlib import Path
from threading import Lock
from time import perf_counter

import duckdb
from fastapi import HTTPException

from .pipeline import build
from .privacy import Releases
from .research import QUESTION, compile_query


def run_lab(path):
    started = perf_counter()
    checks = []

    def check(title, change, expected, passed, observed=None):
        checks.append(
            {
                "title": title,
                "change": change,
                "expected": expected,
                "passed": bool(passed),
                "observed": observed or (expected if passed else "Unexpected result"),
            }
        )

    # Derive the fixture from a real matching synthetic event. Never copy a patient key.
    sql, params = compile_query(QUESTION)
    with duckdb.connect(str(path), read_only=True) as source:
        sample = source.execute(
            f"""with cohort as ({sql})
            select m.code, m.label, o.result from cohort join medications m using(pid)
            join ingredients i using(label) join observations o using(pid)
            where i.ingredient=? and o.code=? and o.unit=? and o.result>?
            and o.event_date>m.event_date order by m.code,o.result limit 1""",
            [*params, QUESTION.drug, QUESTION.lab, QUESTION.unit, QUESTION.threshold],
        ).fetchone()
        conversion = source.execute(
            "select result from observations where code='10834-0' and unit='g/L' limit 1"
        ).fetchone()
        population = source.execute("select count(*) from patients").fetchone()[0]
    if not sample or population < 20:
        raise HTTPException(409, "Insufficient reference data for this test suite")
    drug, label, result = sample
    marker = "private test marker"
    with tempfile.TemporaryDirectory() as temp:
        base = Path(temp)

        def write(name, header, rows):
            with (base / (name + ".csv")).open("w", encoding="utf8", newline="") as f:
                writer = csv.writer(f)
                writer.writerow(header.split())
                writer.writerows(rows)

        keys = [f"fixture-{i}" for i in range(24)]
        write(
            "patients",
            "Id BIRTHDATE DEATHDATE FIRST",
            [(k, "2000-06-01", "", marker) for k in keys],
        )
        write(
            "conditions",
            "patient code start stop description",
            [(k, QUESTION.diagnosis, "2022-01-01", "", marker) for k in keys],
        )
        write(
            "medications",
            "patient code start stop description",
            [
                (k, drug, "2020-01-01", "", "" if i == 0 else label)
                for i, k in enumerate(keys)
            ],
        )
        labs = [
            (k, QUESTION.lab, "2020-01-02", result, QUESTION.unit, "numeric")
            for k in keys
        ]
        labs += [
            labs[0],
            (keys[0], QUESTION.lab, "2020-02-31", result, "%", "numeric"),
            (keys[0], QUESTION.lab, "2020-01-03", result, "mg/dL", "numeric"),
            ("orphan", QUESTION.lab, "2020-01-03", result, "%", "numeric"),
            (keys[0], QUESTION.lab, "2020-01-03", "NaN", "%", "numeric"),
        ]
        if conversion:
            labs.append(
                (
                    keys[0],
                    "10834-0",
                    "2020-01-02",
                    conversion[0] / 10,
                    "g/dL",
                    "numeric",
                )
            )
        write("observations", "patient code date value units type", labs)

        db_path, report = build(base, base / "state")

        def snapshot():
            with duckdb.connect(str(db_path), read_only=True) as db:
                people = set(db.execute(sql, params).fetchall())
                dates = db.execute(
                    """select p.pid,p.birth_date,c.event_date,m.event_date,o.event_date
                    from patients p join conditions c using(pid) join medications m using(pid)
                    join observations o using(pid) where o.code=?""",
                    [QUESTION.lab],
                ).fetchall()
                return people, {row[0]: row[1:] for row in dates}

        before, dates = snapshot()
        db_path, shifted = build(base, base / "state", shift=True)
        after, moved = snapshot()
        with duckdb.connect(str(db_path), read_only=True) as db:
            audit = dict(
                db.execute(
                    "select ordinal,reason from audit where source='observations'"
                ).fetchall()
            )
            terms = db.execute("select title from terms").fetchall()
            converted = db.execute(
                "select result from observations where code='10834-0' and unit='g/L'"
            ).fetchone()
        for i, (title, change, reason) in enumerate(
            [
                ("Duplicate row", "Repeat an observation exactly.", "duplicate"),
                (
                    "Impossible date",
                    "Set the test date to 31 February.",
                    "invalid_date",
                ),
                (
                    "Wrong unit",
                    "Submit HbA1c in mg/dL instead of percent.",
                    "unsupported_unit",
                ),
                (
                    "Unknown patient",
                    "Disconnect an observation from its patient.",
                    "unknown_patient",
                ),
                (
                    "Invalid number",
                    "Replace a numeric lab value with NaN.",
                    "invalid_number",
                ),
            ],
            start=len(keys) + 1,
        ):
            check(
                title,
                change,
                "Audit as " + reason.replace("_", " "),
                audit.get(i) == reason,
                "Audit reason · " + audit.get(i, "no matching entry").replace("_", " "),
            )
        check(
            "Missing product name",
            "Clear the name but retain the medication code.",
            "Recover the ingredient",
            shifted["medications"]["flags"]["code_recovery"] == 1
            and len(after) == len(keys),
            "Code recovery recorded"
            if shifted["medications"]["flags"]["code_recovery"]
            else "No recovery recorded",
        )
        check(
            "Untrusted description",
            "Repeat a private marker in a clinical description.",
            "Use only approved terms",
            any(t == "Diabetes" for (t,) in terms) and marker not in str(terms),
            "Marker blocked" if marker not in str(terms) else "Marker detected",
        )
        if conversion:
            check(
                "Unit conversion",
                "Express a g/L measurement in g/dL.",
                "Restore the original value",
                converted and abs(converted[0] - conversion[0]) < 1e-9,
            )
        consistent = dates.keys() == moved.keys() and all(
            len(set(offsets)) == 1 and offsets[0] != 0
            for offsets in [
                [(b - a).days for a, b in zip(dates[k], moved[k])] for k in dates
            ]
        )
        check(
            "Date shifting",
            "Rebuild with one offset per person across all four files.",
            "Preserve intervals and matches",
            consistent and before == after and report == shifted,
            "Same cohort and intervals"
            if consistent and before == after
            else "Invariance check failed",
        )
        ledger = Releases(db_path)
        bits = sorted(ledger.index.values())

        def mask(n):
            return sum(1 << i for i in bits[:n])

        check(
            "Small cohort",
            "Request groups with zero and nine matches.",
            "Withhold both totals",
            ledger.publish(0) is None and ledger.publish(mask(9)) is None,
        )
        check(
            "Overlapping queries",
            "Request a published group with one member removed.",
            "Withhold the second total",
            ledger.publish(mask(13)) == 13 and ledger.publish(mask(12)) is None,
        )
    return {"checks": checks, "elapsed_ms": round((perf_counter() - started) * 1000)}


def register_lab(app, path):
    lock = Lock()

    @app.post("/api/privacy-lab")
    def lab():
        if not lock.acquire(blocking=False):
            raise HTTPException(409, "Another check is running")
        try:
            return run_lab(path)
        finally:
            lock.release()
