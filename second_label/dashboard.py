"""Aggregates only. Clinical descriptions are controlled vocabulary from the synthetic source."""

import json
from functools import lru_cache
from pathlib import Path

import duckdb
from pydantic import BaseModel, Field


class Exposure(BaseModel):
    ingredient: str = Field(min_length=1, max_length=120)


def safe(n):
    return n if n is not None and n >= 10 else None


def register(app, path, ledger):
    @lru_cache(maxsize=1)
    def dashboard(version):
        with duckdb.connect(str(path), read_only=True) as db:
            report, shifted = db.execute(
                "select metrics,shifted from summary"
            ).fetchone()
            report = json.loads(report)
            # Row-level audit and small cells are private.
            quality = {
                name: {
                    "rows": safe(r["input"]),
                    "accepted": safe(r["outcomes"].get("accepted")),
                    "issues": {
                        k: safe(v)
                        for k, v in r["outcomes"].items()
                        if k != "accepted" and v
                    },
                    "flags": {k: safe(v) for k, v in r["flags"].items() if v},
                }
                for name, r in report.items()
            }
            for row in quality.values():
                if any(n is None for n in row["issues"].values()):
                    row["rows"] = None
                for flag, n in row["flags"].items():
                    if n and row["accepted"] and 0 < row["accepted"] - n < 10:
                        row["flags"][flag] = None
            diagnoses = db.execute("""select code,title from terms
                where source='conditions' order by title""").fetchall()
            labs = db.execute("""select code,unit,title from observations join terms using(code)
                where source='observations' and unit is not null
                group by all having count(distinct pid)>=10 order by title,unit""").fetchall()
            total = (
                sum(r["rows"] for r in quality.values())
                if all(r["rows"] for r in quality.values())
                else None
            )
            return {
                "quality": quality,
                "drugs": ledger.drugs,
                "diagnoses": diagnoses,
                "labs": labs,
                "shifted": shifted,
                "records": total,
            }

    @app.get("/api/dashboard")
    def overview():
        return dashboard(Path(path).stat().st_mtime_ns)

    @app.post("/api/exposure")
    def exposure(body: Exposure):
        with duckdb.connect(str(path), read_only=True) as db:
            # Groups are overlapping sets of people. A combination is a single product.
            db.execute(
                """create temp table exposure as
                select pid, label, exists(select 1 from ingredients b
                    where b.label=m.label and b.ingredient<>i.ingredient) as combo
                from medications m join ingredients i using(label) where ingredient=?""",
                [body.ingredient.lower()],
            )
            rows = db.execute("select distinct pid,combo from exposure").fetchall()
            single = ledger.mask(p for p, c in rows if not c)
            combo = ledger.mask(p for p, c in rows if c)
            both = single & combo
            total = ledger.publish(single | combo)
            if not total:
                return {"status": "suppressed"}
            # Do not release the split if a nonempty exclusive group is too small.
            split = None
            if all(
                v == 0 or v.bit_count() >= 10
                for v in (both, single - both, combo - both)
            ):
                split = {
                    "single": ledger.publish(single),
                    "combo": ledger.publish(combo),
                    "both": ledger.publish(both),
                }
            groups = db.execute(
                """select ingredient,list(distinct pid)
                from exposure join ingredients using(label) where ingredient<>?
                group by ingredient having count(distinct pid)>=10 order by count(distinct pid) desc,ingredient""",
                [body.ingredient.lower()],
            ).fetchall()
            partners = [
                (term, n)
                for term, ids in groups
                if (n := ledger.publish(ledger.mask(ids)))
            ]
            return {
                "status": "ok",
                "patients": total,
                "split": split,
                "partners": partners,
            }

    return overview
