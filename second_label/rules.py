"""Local vocabulary only. Never resolve an unfamiliar brand using an external service."""

import re

BRANDS = {"kyleena", "liletta", "mirena", "nuvaring", "verzenio"}
PREFIX = re.compile(r"^(?:nda\d+ |abuse-deterrent |\d+(?:\.\d+)? (?:ml|hr|actuat) )+")
STRENGTH = re.compile(r"\s+\d+(?:\.\d+)?\s*(?:mg|mcg|unt|g|meq|%|ml)(?:\b|$)")


def ingredients(label):
    label = " ".join(label.lower().split())
    if label == "24hr nicotine transdermal patch":
        return ["nicotine"]
    if not label or "day pack" in label or label.split()[0] in BRANDS:
        return []
    label = re.sub(r"\[[^]]*\]", "", label).replace(
        "pulmozyme (dornase alfa)", "dornase alfa"
    )
    label = PREFIX.sub("", label).replace("hydrocholoride", "hydrochloride")
    # Concentration denominators such as MG/ML are not ingredient separators.
    label = re.sub(r"/(?:ml|actuat|hr|day)\b", "", label)
    names = []
    for part in label.split("/"):
        name = STRENGTH.split(part.strip())[0].strip()
        name = re.sub(
            r" (?:hydrochloride|hcl|monohydrate|macrocrystals|modified|bitartrate|hydrobromide)$",
            "",
            name,
        )
        name = re.sub(
            r"^(?:naproxen|levothyroxine) sodium$", lambda m: m[0].split()[0], name
        )
        if not re.fullmatch(r"[a-z][a-z -]*(?: 12)?", name):
            return []
        names.append(name)
    return sorted(set(names))
