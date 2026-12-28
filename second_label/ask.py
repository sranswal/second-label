"""Local question interpretation. Neither interpreter can execute a query."""

import os
import re
from functools import lru_cache

import httpx
from pydantic import BaseModel, ConfigDict, Field

from .advanced import Plan, Rule


class Question(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)
    question: str = Field(min_length=3, max_length=500)
    assist: bool = False


class Clarify(ValueError):
    pass


def normalize(s):
    return " ".join(
        s.lower().replace("≥", ">=").replace("≤", "<=").replace("–", "-").split()
    )


def aliases(catalog):
    names = {}

    def add(term, *entry):
        names.setdefault(normalize(term), set()).add(entry)

    for code, name in catalog["diagnoses"]:
        for term in (name, code, re.sub(r" \((disorder|finding)\)$", "", name)):
            add(term, "diagnosis", code, None)
        for term in {
            "44054006": [
                "type 2 diabetes",
                "type ii diabetes",
                "t2dm",
                "diabetes mellitus",
                "diabetic",
                "diabetics",
            ],
            "59621000": ["high blood pressure", "htn"],
        }.get(code, []):
            add(term, "diagnosis", code, None)
    for drug, _ in catalog["drugs"]:
        add(drug, "drug", drug, None)
    for code, unit, name in catalog["labs"]:
        for term in [code, name] + {
            "4548-4": ["hba1c", "a1c", "hb a1c", "hemoglobin a1c", "haemoglobin a1c"],
            "18262-6": ["ldl", "ldl cholesterol"],
            "2085-9": ["hdl", "hdl cholesterol"],
            "8480-6": ["systolic bp"],
            "8462-4": ["diastolic bp"],
            "2345-7": ["serum glucose", "plasma glucose"],
            "5792-7": ["urine glucose"],
            "2160-0": ["serum creatinine", "plasma creatinine"],
        }.get(code, []):
            add(term, "lab", code, unit)
        # A short title can also be the prefix of multiple specimen-specific tests.
        if name.lower().startswith(("glucose [", "creatinine [")):
            add(name.split()[0], "lab", code, unit)
    return names


@lru_cache(maxsize=2)
def matcher(terms):
    return re.compile(
        r"(?<!\w)(?:"
        + "|".join(re.escape(t) for t in sorted(terms, key=len, reverse=True))
        + r")(?!\w)"
    )


COMPARISONS = {
    "at least": "ge",
    "greater than or equal to": "ge",
    "no less than": "ge",
    ">=": "ge",
    "at most": "le",
    "less than or equal to": "le",
    "no more than": "le",
    "<=": "le",
    "above": "gt",
    "over": "gt",
    "greater than": "gt",
    "higher than": "gt",
    ">": "gt",
    "below": "lt",
    "under": "lt",
    "less than": "lt",
    "lower than": "lt",
    "<": "lt",
    "equal to": "eq",
    "exactly": "eq",
    "=": "eq",
}
COMPARATOR = re.compile(
    r"^\s*(?:(?:level|levels|value|values|test|result|results|of|was|is|measurement|reading|measurements)\s+)*("
    + "|".join(re.escape(c) for c in sorted(COMPARISONS, key=len, reverse=True))
    + r")\s*(-?\d+(?:\.\d+)?)"
)
RANGE = re.compile(
    r"^\s*(?:(?:level|levels|value|values|test|result|results|of|was|is|measurement|reading|measurements)\s+)*"
    r"(?:between\s+|from\s+)?(-?\d+(?:\.\d+)?)\s*([a-z%/\[\]]+)?\s*"
    r"(?:and\b|to\b|-)\s*(-?\d+(?:\.\d+)?)",
    re.IGNORECASE,
)


def lab_filter(tail, unit):
    bounds = RANGE.match(tail)
    if bounds:
        if bounds[2] and bounds[2] != normalize(unit):
            raise Clarify("Check the measurement units on both bounds.")
        low, high = float(bounds[1]), float(bounds[3])
        if low > high:
            raise Clarify("Put the lower measurement first.")
        return {"op": "between", "threshold": low, "upper": high}, bounds.end()
    cmp = COMPARATOR.match(tail)
    if cmp:
        return {"op": COMPARISONS[cmp[1]], "threshold": float(cmp[2])}, cmp.end()
    return {}, 0


FILLER = set(
    """how many number count total distinct unique people patient patients individuals who person records
have had has are did do does were was is with without and or either both no not but excluding exclude
of the a an among for from their they to on taking took prescribed prescription prescriptions received
given used using diagnosed diagnosis diagnoses recorded any at least one ever history before after started
starting start first date when day later lab result results test tests tested measurement measurements
measured reading readings level levels follow up show me find get tell there in this dataset cohort only
been having also same product combination formulation ingredient containing plus together drug medication
clinical during time subsequently then following within subsequently got included include all for whom
taken initially each whose users user use treated treatment receive take pill tablet""".split()  # noqa: SIM905
)


def extract_age(text):
    # Require age context. A range after a lab can never become an age filter.
    interval = re.search(
        r"\b(?:aged?|ages|between ages?|patients? between|people between)\s+(?:between\s+)?"
        r"(\d{1,3})\s*(?:-|to|and)\s*(\d{1,3})\b(?: years?(?: old)?)?",
        text,
    )
    if interval:
        return (
            int(interval[1]),
            int(interval[2]),
            text[: interval.start()] + " " + text[interval.end() :],
        )
    patterns = [
        (
            r"\b(\d{1,3})\s*(?:years? (?:old )?)?(or older|and older|or over|or above|and above|and over|or younger|or less|\+)",
            "suffix",
        ),
        (
            r"\b(?:aged?|age of|patients?|people|individuals)\s*(at least|at most|>=|<=|>|<|under|over|older than|younger than|below|above)\s*(\d{1,3})\b",
            "explicit",
        ),
        (
            r"\b(under|over|younger than|older than)\s*(\d{1,3})(?=\s+(?:years?|at|when|who|with|patients?|started))",
            "implicit",
        ),
    ]
    for pattern, context in patterns:
        m = re.search(pattern, text)
        if not m:
            continue
        suffix = context == "suffix"
        if suffix and re.search(r"[@\d.<>=%]\s*$", text[: m.start()]):
            continue
        if (
            context == "implicit"
            and "@" in text[: m.start()]
            and not re.search(r"\b(?:were|was|are|aged?)\s+$", text[: m.start()])
        ):
            continue
        age = int(m[1] if suffix else m[2])
        op = m[2] if suffix else m[1]
        prefix = re.sub(r"\b(?:aged?|ages?)\s*$", "", text[: m.start()])
        rest = prefix + " " + re.sub(r"^\s*years?(?: old)?\b", "", text[m.end() :])
        if op in ("<", "under", "younger than", "below"):
            return None, age - 1, rest
        if op in ("<=", "at most", "or younger", "or less"):
            return None, age, rest
        return age + int(op in (">", "over", "older than", "above")), None, rest
    if re.search(r"\badults?\b", text):
        return 18, None, re.sub(r"\badults?\b", " ", text)
    return None, None, text


def lab_timing(text, concepts):
    relations = list(
        re.finditer(r"\b(before|after|following|then|later|subsequently)\b", text)
    )
    if not relations:
        return None
    if len(relations) > 1:
        raise Clarify("Use a single before or after relationship.")
    rel = relations[0]
    left = re.findall(r"@(\d+)", text[: rel.start()])
    right = re.findall(r"@(\d+)", text[rel.end() :])
    prior = concepts[int(left[-1])][0] if left else None
    target = concepts[int(right[0])][0] if right else None
    if rel[1] in ("then", "later", "subsequently"):
        if prior == "drug" and target == "lab":
            return "after"
        if prior == "lab" and target == "drug":
            return "before"
        if prior == "lab" and not target and rel[1] == "later":
            return "after"
        raise Clarify(
            "Say which measurement came before or after the first prescription."
        )
    if target == "diagnosis" or prior == "diagnosis" or (prior and prior == target):
        raise Clarify(
            "Timing applies to a lab relative to a first prescription. Diagnoses match on any date."
        )
    before = rel[1] == "before"
    if target == "lab":
        before = not before
    return "before" if before else "after"


def grouped_plan(text, leaves, anchor, minimum, maximum, catalog):
    """Keep grouping and negation, numbering leaves in their spoken order."""
    if anchor is not None:
        # A required medication may frame the expression, never sit inside an OR.
        mark = f"@{anchor}"
        left, right = text.split(mark)
        if "@" not in left and "(" not in left and not re.match(r"\s*or\b", right):
            text = re.sub(r"^\s*and\b", "", right)
        elif "@" not in right and ")" not in right and not re.search(r"\bor\s*$", left):
            text = re.sub(r"\band\s*$", "", left)
        else:
            raise Clarify(
                "Place the required medication before or after the grouped filters."
            )
    rules = []

    def number(m):
        rules.append(leaves[int(m[1])].model_copy(update={"exclude": False}))
        return str(len(rules))

    text = re.sub(r"@(\d+)", number, text)
    text = re.sub(r"\b(?:but|plus)\b", "and", text)
    text = re.sub(r"\b(?:without|excluding|exclude|no|not)\b", "not", text)
    text = re.sub(
        r"\b(?:with|on|taking|prescribed|had|have|using|received|diagnosed|started)\b",
        "with",
        text,
    )
    tokens = re.findall(r"\d+|[()]|\b(?:and|or|not|with)\b", text)
    expression = []
    for t in tokens:
        previous = expression[-1] if expression else ""
        if t == "with":
            if previous.isdigit() or previous == ")":
                expression.append("AND")
            continue
        if t == "not" and (previous.isdigit() or previous == ")"):
            expression.append("AND")
        expression.append(t.upper())
    try:
        return Plan(
            drug=leaves[anchor].value if anchor is not None else None,
            minimum=minimum,
            maximum=maximum,
            rules=rules,
            logic=" ".join(expression),
        ).validate_terms(catalog)
    except ValueError as exc:
        raise Clarify(
            "Check the parentheses and join each filter with AND or OR."
        ) from exc


def parse(question, catalog):
    text = normalize(question)
    if "@" in text:
        raise Clarify("Use clinical terms only. Leave out identifiers.")
    names = aliases(catalog)
    concepts = []

    def token(m):
        entries = names[m[0]]
        if len(entries) != 1:
            raise Clarify(
                "That term has several meanings. Pick the exact code and unit in the builder."
            )
        concepts.append(next(iter(entries)))
        return f" @{len(concepts) - 1} "

    if not names:
        raise Clarify("No research terms are available.")
    text = matcher(tuple(names)).sub(token, text)
    if not concepts:
        raise Clarify("Name a diagnosis, ingredient or measurement in this dataset.")
    if len(concepts) > 10:
        raise Clarify("Try a shorter question with up to eight filters.")
    if re.search(
        r"\b(simultaneous|overlap|concurrent|same day|on the same day|since)\b",
        text,
    ):
        raise Clarify(
            "I cannot infer concurrent use or exact dates. Specify a before or after window."
        )
    if re.search(r"^(?:who|which patients)\b", text) and not re.search(
        r"\b(?:many|count|number)\b", text
    ):
        raise Clarify(
            "Only aggregate counts are available. Start with “How many patients…”."
        )
    text = re.sub(r"\bno more than\b", "at most", text)
    text = re.sub(r"\bno less than\b", "at least", text)
    text = re.sub(r"\bprior to\b", "before", text)
    text = re.sub(r"\bnever\b", "not", text)
    text = re.sub(r"\bin the (\d+) days?\b", r"within \1 days", text)
    text = re.sub(r"\bpercent\b", "%", text)
    if re.search(
        r"\b(?:and|or|but|without|no|not|exclude|excluding|at least|at most|with)\s*[?.!]*$",
        text,
    ):
        raise Clarify("Finish the comparison or filter before running the study.")
    first_labs = set()
    for i, (kind, _, _) in enumerate(concepts):
        if kind != "lab":
            continue
        marker = rf"@{i}\b"
        first = rf"\b(?:first(?:[- ]ever)?|earliest|initial)\s+(?:recorded\s+)?(?:(?:measurement|result|reading|test)\s+of\s+)?{marker}"
        if re.search(first, text):
            first_labs.add(i)
            text = re.sub(first, f"@{i}", text)
        elif re.search(marker + r"\s*(?:was |is )?(?:first|earliest)\b", text):
            raise Clarify("Put 'first-ever' before the measurement name.")
        text = re.sub(
            rf"({marker})\s*(?:of\s+)?(-?\d+(?:\.\d+)?)\s*(%|mg/dl)?\s+or (higher|above|more|lower|below|less)\b",
            lambda m: (
                m[1]
                + (" >= " if m[4] in ("higher", "above", "more") else " <= ")
                + m[2]
                + (m[3] or "")
            ),
            text,
        )
    # Mask numeric constraints as they are consumed. Leftover constraints must not disappear.
    minimum, maximum, text = extract_age(text)
    window = re.search(r"\bwithin\s+(\d{1,5})\s+days?\b", text)
    days = int(window[1]) if window else None
    if window:
        text = text[: window.start()] + " " + text[window.end() :]
    text = re.sub(r"\bat least one\b(?!\s+of\b)", " ", text)
    if re.search(r"\bat least one of\b|\bonly\b|\bwithin\b", text):
        raise Clarify("Choose the exact combination or time window in the builder.")
    drugs = []
    labs = []
    rules = []
    marked = list(re.finditer(r"@(\d+)", text))
    leaves = []
    negation = re.compile(r"\b(without|no|not|excluding|exclude)\b")
    if negation.search(text[marked[-1].end() :]):
        raise Clarify("Place 'without' before the term to exclude.")
    previous_negative = False
    for i, m in enumerate(marked):
        left = text[marked[i - 1].end() if i else 0 : m.start()]
        right = text[m.end() : marked[i + 1].start() if i + 1 < len(marked) else None]
        kind, val, unit = concepts[i]
        negatives = negation.findall(left)
        if (
            previous_negative
            and not negatives
            and re.search(r"\band\b", left)
            and "(" not in text
            and " or " not in text
        ):
            raise Clarify(
                "Set each included and excluded term individually in the builder."
            )
        if len(negatives) > 1:
            raise Clarify("Use a single exclusion per filter.")
        negative = bool(negatives)
        previous_negative = negative
        extra = lab_filter(right, unit)[0] if kind == "lab" else {}
        leaf = Rule(
            kind=kind,
            value=val,
            unit=unit,
            exclude=negative,
            first=i in first_labs,
            **extra,
        )
        leaves.append(leaf)
        if kind == "lab":
            labs.append(leaf)
        elif kind == "drug" and not negative:
            if val not in drugs:
                drugs.append(val)
        else:
            rules.append(leaf)

    # Strip only parsed lab conditions, verifying any unit against the selected column.
    def consume(m):
        kind, _, unit = concepts[int(m[1])]
        tail = m[2]
        if kind == "lab":
            _, end = lab_filter(tail, unit)
            if end:
                tail = tail[end:].lstrip()
                if tail.startswith(normalize(unit)):
                    tail = tail[len(unit) :]
        return " @" + m[1] + " " + tail

    rest = re.sub(r"@(\d+)([^@]*)", consume, text)
    rest = rest.replace("follow-up", "follow up")
    words = re.sub(r"@\d+|[,?.!()]", " ", rest).split()
    if any(w not in FILLER for w in words):
        raise Clarify(
            "I could not verify every term or number. Check the units, rephrase, or choose filters manually."
        )
    has_or = "or" in words
    grouped = (
        "(" in rest
        or ")" in rest
        or (has_or and ("and" in words or "not" in words or "without" in words))
    )
    if (
        not grouped
        and has_or
        and (
            words.count("or") != len(concepts) - 1
            or "both" in words
            or "and" in words
            or any(r.exclude for r in rules + labs)
        )
    ):
        raise Clarify("Separate mixed AND/OR or exclusion logic in the visual builder.")
    timing = lab_timing(text, concepts)
    if days == 0 or ((days or timing) and (len(labs) != 1 or not drugs)):
        raise Clarify("Timing needs one measurement and one first prescription.")
    age_filter = minimum is not None or maximum is not None
    if age_filter and not drugs:
        raise Clarify(
            "Age is measured at first prescription. Name a medication or remove the age filter."
        )
    if "together" in words and not ("product" in words or "combination" in words):
        raise Clarify(
            "Specify 'in the same product' or ask about separate prescriptions. Concurrent use is not inferred."
        )
    same = any(w in words for w in ("combination", "same", "formulation"))
    if same and len(drugs) != 2:
        raise Clarify("Name two ingredients for a single combination product.")
    if len(drugs) > 1 and (age_filter or timing or days) and not same:
        raise Clarify(
            "Choose which ingredient sets the start date in the visual builder."
        )
    if not grouped and has_or and (days or timing or age_filter or same):
        raise Clarify(
            "Set a required first prescription and optional alternatives in the builder."
        )
    if labs and (days or timing):
        lab_index = leaves.index(labs[0])
        labs[0] = Rule(
            **{
                **labs[0].model_dump(),
                "timing": timing or "after",
                "days": days,
            }
        )
        leaves[lab_index] = labs[0]
    if grouped:
        if same:
            raise Clarify("Set the combination product in the builder.")
        anchor = (
            next(
                (i for i, r in enumerate(leaves) if r.kind == "drug" and not r.exclude),
                None,
            )
            if age_filter or days or timing
            else None
        )
        return grouped_plan(rest, leaves, anchor, minimum, maximum, catalog)
    anchor = drugs.pop(0) if drugs and not has_or else None
    partner = drugs.pop(0) if same else None
    rules.extend(Rule(kind="drug", value=d) for d in drugs)
    rules.extend(labs)
    return Plan(
        drug=anchor,
        partner=partner,
        minimum=minimum,
        maximum=maximum,
        match="any" if has_or else "all",
        rules=rules,
    ).validate_terms(catalog)


def model_plan(text, catalog, model):
    # Loopback only. No proxy, redirects, database rows, counts, history or tools.
    vocab = {
        "drugs": [s for s, _ in catalog["drugs"]],
        "diagnoses": catalog["diagnoses"],
        "labs": catalog["labs"],
    }
    prompt = (
        "Translate a synthetic clinical count into a JSON plan. Never produce SQL. "
        "Only use the provided terms. Required drug sets first start. Age applies then. "
        "partner means same product. Rule value is code for diagnosis/lab or generic drug name. "
        "Use exact units. first ranks labs before timing. between is inclusive with threshold and upper. "
        "logic uses 1-based filter numbers once each with AND OR NOT and parentheses, match all and no exclude. "
        "Without logic, match joins positive rules; exclusions always apply. "
        "Return {} for unsupported or ambiguous requests. Schema: "
        + str(Plan.model_json_schema())
        + " Terms: "
        + str(vocab)
    )
    token = os.environ.get("SECOND_LABEL_MODEL_KEY")
    with httpx.Client(trust_env=False, timeout=25) as client:
        r = client.post(
            "http://127.0.0.1:11434/v1/chat/completions",
            headers={"Authorization": f"Bearer {token}"} if token else {},
            json={
                "model": model,
                "temperature": 0,
                "response_format": {"type": "json_object"},
                "messages": [
                    {"role": "system", "content": prompt},
                    {"role": "user", "content": text},
                ],
            },
        )
        r.raise_for_status()
        return Plan.model_validate_json(
            r.json()["choices"][0]["message"]["content"]
        ).validate_terms(catalog)


def register_ask(app, catalog, *, local=True):
    model = os.getenv("SECOND_LABEL_MODEL", "").strip() if local else ""

    @app.get("/api/ask/status")
    def status():
        return {"localModel": bool(model)}

    @app.post("/api/ask")
    def interpret(request: Question):
        vocab = catalog()
        if re.search(
            r"@|\b(?:name|names|email|id|ids|address|phone|ssn|dob|identifier|identifiers)\b",
            request.question,
            re.IGNORECASE,
        ):
            return {
                "source": "clarify",
                "detail": "Use clinical terms only. Leave out identifiers.",
            }
        try:
            plan = parse(request.question, vocab)
            return {"source": "offline", "plan": plan}
        except Clarify as exc:
            detail = str(exc)
        except ValueError:
            detail = "Check your criteria or edit the filters manually."
        if request.assist and model:
            try:
                return {
                    "source": "model",
                    "plan": model_plan(request.question, vocab, model),
                }
            except (ValueError, KeyError, IndexError, TypeError, httpx.HTTPError):
                detail = "The local model could not return a validated plan. Try a simpler question or the builder."
        return {"source": "clarify", "detail": detail}
