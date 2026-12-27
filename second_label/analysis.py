"""Patient-weighted, descriptive comparisons. Only release screened aggregates."""

from functools import lru_cache
from typing import Literal

import duckdb
from pydantic import BaseModel, ConfigDict, Field

from .pipeline import VOCAB

# Study definitions, not observed answers. Use one unit and one code per study.
STUDIES = (
    ("simvastatin", "18262-6", "mg/dL"),
    ("simvastatin", "2093-3", "mg/dL"),
    ("lisinopril", "8480-6", "mm[Hg]"),
    ("amlodipine", "8480-6", "mm[Hg]"),
    ("metformin", "4548-4", "%"),
)


class Timeline(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    drug: str = Field(min_length=1, max_length=120)
    lab: str = Field(min_length=1, max_length=60)
    unit: str = Field(min_length=1, max_length=60)
    days: Literal[90, 180, 365, 730] = 365


PAIRS = """
with starts as (
    select pid, min(event_date) as day_zero
    from medications join ingredients using(label)
    where ingredient=? group by pid
), daily as (
    select pid, event_date-day_zero as relative_day, median(result) as reading
    from starts join observations using(pid)
    where code=? and unit=? and result is not null
      and abs(event_date-day_zero) between 1 and ?
    group by pid, relative_day
), paired as (
    select pid,
        max(relative_day) filter(relative_day<0) as prior_day,
        min(relative_day) filter(relative_day>0) as next_day,
        arg_max(reading,relative_day) filter(relative_day<0) as baseline,
        arg_min(reading,relative_day) filter(relative_day>0) as followup
    from daily group by pid
    having prior_day is not null and next_day is not null
)
select list(pid), list(pid) filter(followup<baseline), median(prior_day), median(next_day),
       median(baseline), median(followup), median(followup-baseline)
from paired
"""


def compare(db, ledger, query):
    total = dict(ledger.drugs).get(query.drug)
    hidden = {"status": "suppressed"}
    if not total:
        return hidden
    ids, lower, before_day, after_day, before, after, change = db.execute(
        PAIRS, [query.drug, query.lab, query.unit, query.days]
    ).fetchone()
    size = ledger.publish(ledger.mask(ids or []))
    if size is None:
        return hidden
    return {
        "status": "ok",
        "total": total,
        "paired": size,
        "before": before,
        "after": after,
        "change": change,
        "beforeDay": before_day,
        "afterDay": after_day,
        "lower": ledger.publish(ledger.mask(lower or [])),
    }


def overlooked(db, ledger):
    # Rank by the number missed, not by a large fraction of a tiny population.
    rows = db.execute("""
        with labels as (
            select label, count(distinct ingredient)>1 as combo
            from ingredients group by label
        ), people as (
            select ingredient, pid, bool_and(combo) as combo_only
            from medications join labels using(label) join ingredients using(label)
            group by ingredient, pid
        )
        select ingredient, list(pid) filter(combo_only),list(pid) filter(not combo_only)
        from people group by ingredient
        having countif(combo_only)>=10 and countif(not combo_only)>=10
        order by countif(combo_only) desc, ingredient
    """).fetchall()
    totals = dict(ledger.drugs)
    for drug, missed, single in rows:
        if drug not in totals:
            continue
        if ledger.publish(ledger.mask(single)) and ledger.publish(ledger.mask(missed)):
            return {"drug": drug, "total": totals[drug], "missed": len(missed)}
    return None


def register_analysis(app, path, ledger):
    @app.post("/api/timeline")
    def timeline(query: Timeline):
        with duckdb.connect(str(path), read_only=True) as db:
            return compare(db, ledger, query)

    @app.get("/api/insights")
    @lru_cache(maxsize=1)
    def insights():
        studies = []
        with duckdb.connect(str(path), read_only=True) as db:
            for drug, code, unit in STUDIES:
                query = Timeline(drug=drug, lab=code, unit=unit)
                row = compare(db, ledger, query)
                if row["status"] == "ok":
                    studies.append(
                        {
                            **query.model_dump(),
                            **row,
                            "title": VOCAB["observations"][code],
                        }
                    )
            studies.sort(key=lambda s: s["paired"], reverse=True)
            shorter = None
            if studies:
                top = studies[0]
                shorter = compare(
                    db,
                    ledger,
                    Timeline(
                        drug=top["drug"], lab=top["lab"], unit=top["unit"], days=180
                    ),
                ).get("paired")
            return {
                "studies": studies,
                "shorter": shorter,
                "overlooked": overlooked(db, ledger),
            }
