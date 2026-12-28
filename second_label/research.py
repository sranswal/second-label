"""Only aggregate results cross the research boundary."""

from typing import Literal

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, model_validator

from .privacy import Releases
from .store import reader

OPS = {"gt": ">", "ge": ">=", "lt": "<", "le": "<=", "eq": "="}


class Cohort(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
        str_min_length=1,
        str_max_length=120,
        allow_inf_nan=False,
    )
    diagnosis: str | None = None
    drug: str | None = None
    combined_with: str | None = None
    min_age_at_start: int | None = Field(None, ge=0, le=130)
    lab: str | None = None
    unit: str | None = None
    op: Literal["gt", "ge", "lt", "le", "eq"] = "gt"
    threshold: float | None = None
    after_start: bool = False

    @model_validator(mode="after")
    def check(self):
        if not (self.diagnosis or self.drug or self.lab):
            raise ValueError("Select at least one filter")
        if (
            self.combined_with or self.min_age_at_start is not None or self.after_start
        ) and not self.drug:
            raise ValueError("Medication required")
        if self.lab and (not self.unit or self.threshold is None):
            raise ValueError("Lab requires a unit and threshold")
        if self.combined_with and self.combined_with.lower() == self.drug.lower():
            raise ValueError("Use two different ingredients")
        if not self.lab and (
            self.unit
            or self.threshold is not None
            or self.after_start
            or self.op != "gt"
        ):
            raise ValueError("Lab required")
        return self


QUESTION = Cohort(
    diagnosis="44054006",
    drug="metformin",
    min_age_at_start=18,
    lab="4548-4",
    unit="%",
    threshold=5.7,
    after_start=True,
)


def compile_query(q, existence_only=False):
    args, predicates = [], []
    source = "patients p"
    if q.drug:
        match = "i.ingredient = ?"
        args.append(q.drug.lower())
        if q.combined_with:
            match += (
                " and m.label in (select label from ingredients where ingredient=?)"
            )
            args.append(q.combined_with.lower())
        # Aggregate before applying age. Later refills must never reset the clock.
        source = f"""(select m.pid,min(m.event_date) as first_day,min(m.age_at_start) as age_years
                    from medications m join ingredients i using(label)
                    where {match} group by m.pid) p"""
        if q.min_age_at_start is not None:
            predicates.append("p.age_years >= ?")
            args.append(q.min_age_at_start)
    if q.diagnosis:
        predicates.append(
            "exists(select 1 from conditions c where c.pid=p.pid and c.code=?)"
        )
        args.append(q.diagnosis)
    if q.lab:
        later = "and o.event_date>p.first_day" if q.after_start else ""
        comparison = "is not null" if existence_only else OPS[q.op] + " ?"
        predicates.append(f"""exists(select 1 from observations o where o.pid=p.pid
            and o.code=? and o.unit=? and o.result {comparison} {later})""")
        args.extend([q.lab, q.unit])
        if not existence_only:
            args.append(q.threshold)
    where = " and ".join(predicates) or "true"
    return f"select p.pid from {source} where {where}", args


def count(path, q, ledger=None, explain=False):
    ledger = ledger or Releases(path)
    with reader(path) as db:

        def members(query, existence=False):
            sql, args = compile_query(query, existence)
            return ledger.mask(row[0] for row in db.execute(sql, args).fetchall())

        with ledger.lock:
            # Prioritize the requested result over optional intermediate stages.
            n = ledger.publish(members(q))
            if n is None:
                return {"status": "suppressed"}
            result = {"status": "ok", "patients": n}
            if not explain:
                return result
            steps = []

            def add(label, group):
                steps.append({"label": label, "patients": ledger.publish(group)})

            add("All patients", ledger.population)
            criteria = {}
            if q.diagnosis:
                criteria["diagnosis"] = q.diagnosis
                add("Diagnosis on any date", members(Cohort(**criteria)))
            if q.drug:
                criteria.update(drug=q.drug, combined_with=q.combined_with)
                add("Matching prescription", members(Cohort(**criteria)))
                if q.min_age_at_start is not None:
                    criteria["min_age_at_start"] = q.min_age_at_start
                    add(
                        f"Age ≥ {q.min_age_at_start} at first start",
                        members(Cohort(**criteria)),
                    )
            if q.lab:
                add(
                    "Test on a later day" if q.after_start else "Recorded measurement",
                    members(q, True),
                )
                steps.append(
                    {
                        "label": f"Result {OPS[q.op]} {q.threshold:g} {q.unit}",
                        "patients": n,
                    }
                )
            result["steps"] = steps
            return result


def app_for(path, *, remote=None):
    from pathlib import Path

    from fastapi.staticfiles import StaticFiles
    from starlette.middleware.trustedhost import TrustedHostMiddleware

    from .advanced import register_advanced
    from .analysis import register_analysis
    from .ask import register_ask
    from .dashboard import register
    from .lab import register_lab

    ledger = Releases(path, remote=remote is not None)
    app = FastAPI(title="Second Label", docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(
        TrustedHostMiddleware,
        allowed_hosts=[remote] if remote else ["127.0.0.1", "localhost", "testserver"],
    )

    @app.middleware("http")
    async def local_only(request, call_next):
        # Railway terminates HTTPS before forwarding to the private worker.
        expected = "https://" + remote if remote else str(request.base_url).rstrip("/")
        origin = request.headers.get("origin")
        if (
            request.url.path != "/"
            and request.headers.get("sec-fetch-site") == "cross-site"
        ) or (origin and origin != expected):
            return JSONResponse({"error": "Same origin required"}, status_code=403)
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
        )
        return response

    @app.exception_handler(RequestValidationError)
    async def invalid(request, exc):
        return JSONResponse({"error": "Invalid cohort criteria"}, status_code=422)

    @app.get("/session")
    def session():
        # Guest-enabled deployments intercept this route in the cloud gateway.
        return {"status": "direct"}

    @app.post("/count")
    def query(criteria: Cohort):
        return count(path, criteria, ledger)

    @app.post("/api/explain")
    def explain(criteria: Cohort):
        return count(path, criteria, ledger, explain=True)

    @app.get("/research/metformin")
    def reference():
        return count(path, QUESTION, ledger)

    catalog = register(app, path, ledger)
    register_advanced(app, path, ledger, catalog)
    register_ask(app, catalog, local=not remote)
    register_analysis(app, path, ledger)
    register_lab(app, path)
    dist = Path(__file__).resolve().parents[1] / "frontend" / "dist"
    if (dist / "index.html").is_file():
        app.mount("/", StaticFiles(directory=dist, html=True), name="frontend")
    return app
