"""Typed study plans shared by Ask and the visual builder."""

import re
from typing import Annotated, Literal

import duckdb
from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, model_validator

from .research import OPS


class Strict(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        strict=True,
        str_min_length=1,
        str_max_length=140,
        allow_inf_nan=False,
    )


class Rule(Strict):
    kind: Literal["diagnosis", "drug", "lab"]
    value: str
    exclude: bool = False
    unit: str | None = None
    op: Literal["exists", "gt", "ge", "lt", "le", "eq", "between"] = "exists"
    threshold: float | None = None
    upper: float | None = None
    first: bool = False
    timing: Literal["any", "after", "before"] = "any"
    days: int | None = Field(None, ge=1, le=36500)

    @model_validator(mode="after")
    def valid_rule(self):
        if self.kind != "lab" and (
            self.unit or self.op != "exists" or self.timing != "any" or self.first
        ):
            raise ValueError("Lab fields require a measurement")
        if self.kind == "lab" and not self.unit:
            raise ValueError("Specify measurement unit")
        if (self.op == "exists") != (self.threshold is None):
            raise ValueError("Threshold and comparison must be specified together")
        if self.op == "between":
            if self.upper is None or self.upper < self.threshold:
                raise ValueError("Supply an ordered inclusive range")
        elif self.upper is not None:
            raise ValueError("Upper bound requires a range")
        if self.days and self.timing == "any":
            raise ValueError("Specify a side of the start date")
        return self


Age = Annotated[int, Field(ge=0, le=130)]


def logic_tokens(expression, size):
    """Accept only a bounded boolean expression over numbered predicates."""
    tokens = re.findall(r"\d+|[A-Z]+|[^\s]", expression.upper())
    need_operand = True
    depth = 0
    remaining = {str(i + 1) for i in range(size)}
    for token in tokens:
        if need_operand and token == "(" and depth < 8:
            depth += 1
        elif need_operand and token == "NOT":
            continue
        elif need_operand and token in remaining:
            remaining.remove(token)
            need_operand = False
        elif not need_operand and token == ")" and depth:
            depth -= 1
        elif not need_operand and token in ("AND", "OR"):
            need_operand = True
        else:
            raise ValueError("Invalid group or filter reference")
    if need_operand or depth or remaining:
        raise ValueError("Use every filter once and close every group")
    return tokens


class Plan(Strict):
    drug: str | None = None
    partner: str | None = None
    minimum: Age | None = None
    maximum: Age | None = None
    match: Literal["all", "any"] = "all"
    logic: str | None = None
    rules: list[Rule] = Field(default_factory=list, max_length=8)

    @model_validator(mode="after")
    def valid_study(self):
        if self.logic is not None:
            if self.match != "all" or any(r.exclude for r in self.rules):
                raise ValueError("Use NOT inside custom logic")
            logic_tokens(self.logic, len(self.rules))
        if not self.drug:
            if not any(not r.exclude for r in self.rules):
                raise ValueError("Specify an inclusion criterion")
            if (
                self.minimum is not None
                or self.maximum is not None
                or self.partner
                or any(r.timing != "any" for r in self.rules)
            ):
                raise ValueError("Select a first prescription")
        if self.partner and self.partner == self.drug:
            raise ValueError("Select different ingredients")
        if (
            self.minimum is not None
            and self.maximum is not None
            and self.minimum > self.maximum
        ):
            raise ValueError("Age range reversed")
        return self

    def validate_terms(self, catalog):
        drugs = {key for key, _ in catalog["drugs"]}
        diagnoses = {key for key, _ in catalog["diagnoses"]}
        labs = {(code, unit) for code, unit, _ in catalog["labs"]}
        for key in (self.drug, self.partner):
            if key and key not in drugs:
                raise ValueError("Invalid ingredient")
        for r in self.rules:
            if r.kind == "lab":
                if (r.value, r.unit) not in labs:
                    raise ValueError("Unknown measurement")
            elif r.value not in (drugs if r.kind == "drug" else diagnoses):
                raise ValueError("Unknown term")
        return self


def compile_plan(plan):
    # Every identifier, operator and SQL fragment comes from a fixed branch.
    args = []
    source = "patients p"
    if plan.drug:
        args.append(plan.drug)
        partner = ""
        if plan.partner:
            partner = (
                "and m.label in (select label from ingredients where ingredient=?)"
            )
            args.append(plan.partner)
        source = f"""(select m.pid,min(m.event_date) first_day,min(m.age_at_start) first_age
            from medications m join ingredients i using(label)
            where i.ingredient=? {partner} group by m.pid) p"""
    tests = []
    if plan.minimum is not None:
        tests.append("p.first_age>=?")
        args.append(plan.minimum)
    if plan.maximum is not None:
        tests.append("p.first_age<=?")
        args.append(plan.maximum)
    # Bind parameters in expression order even when filters are rearranged.
    tokens = logic_tokens(plan.logic, len(plan.rules)) if plan.logic else []
    ordered = (
        [plan.rules[int(t) - 1] for t in tokens if t.isdigit()]
        if tokens
        else plan.rules
    )
    for negative in (False, True):
        parts = []
        for rule in ordered:
            if rule.exclude != negative:
                continue
            args.append(rule.value)
            if rule.kind == "diagnosis":
                match = "select 1 from conditions c where c.pid=p.pid and c.code=?"
            elif rule.kind == "drug":
                match = "select 1 from medications m join ingredients i using(label) where m.pid=p.pid and i.ingredient=?"
            else:
                args.append(rule.unit)
                match = "select 1 from observations o where o.pid=p.pid and o.code=? and o.unit=? and o.result is not null"
                if rule.first:
                    # The import retains dates. Keep all readings tied on day one,
                    # ranking before applying either thresholds or medication timing.
                    match = """select 1 from (
                        select pid,event_date,result from observations
                        where code=? and unit=? and result is not null
                        qualify event_date=min(event_date) over (partition by pid)
                    ) o where o.pid=p.pid"""
                if rule.op == "between":
                    match += " and o.result between ? and ?"
                    args.extend([rule.threshold, rule.upper])
                elif rule.op != "exists":
                    match += f" and o.result {OPS[rule.op]} ?"
                    args.append(rule.threshold)
                if rule.timing != "any":
                    delta = (
                        "o.event_date-p.first_day"
                        if rule.timing == "after"
                        else "p.first_day-o.event_date"
                    )
                    match += f" and ({delta})>=1"
                    if rule.days:
                        match += f" and ({delta})<=?"
                        args.append(rule.days)
            parts.append(("not " if negative else "") + f"exists({match})")
        if parts and tokens:
            predicates = iter(parts)
            operators = {t: t for t in ("AND", "OR", "NOT", "(", ")")}
            tests.append(
                "("
                + " ".join(
                    next(predicates) if t.isdigit() else operators[t] for t in tokens
                )
                + ")"
            )
        elif parts:
            joiner = " and " if negative or plan.match == "all" else " or "
            tests.append("(" + joiner.join(parts) + ")")
    return f"select p.pid from {source} where " + (" and ".join(tests) or "true"), args


def execute(path, ledger, plan):
    sql, params = compile_plan(plan)
    with duckdb.connect(str(path), read_only=True) as db:
        bits = ledger.mask(row[0] for row in db.execute(sql, params).fetchall())
    n = ledger.publish(bits)
    return {"status": "suppressed"} if n is None else {"status": "ok", "patients": n}


def register_advanced(app, path, ledger, catalog):
    @app.post("/api/advanced")
    def run(plan: Plan):
        try:
            plan.validate_terms(catalog())
        except ValueError:
            raise HTTPException(
                422, "Choose terms available in this dataset."
            ) from None
        return execute(path, ledger, plan)
