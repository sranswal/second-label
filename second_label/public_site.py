"""Build a standalone static release from the reviewed synthetic files only."""

import argparse
import hashlib
import json
import re
import shutil
import tempfile
from collections import Counter
from pathlib import Path

import duckdb

from .lab import run_lab
from .pipeline import build
from .research import QUESTION, Cohort, compile_query

ROOT = Path(__file__).resolve().parents[1]
# Pin the public release independently of the general-purpose local importer.
SOURCE = {
    "conditions": "f2bf7d3ac48c8ef13ba24d3ab27eb6a2936e1ef117d458b6ac75af5dc2122203",
    "medications": "24b77210359a7a68fdb040913c701d3500d7fce6902770d707160409345764c1",
    "observations": "ef55fdfdb58fa4c7320bc335daba41ebde87c5891d544fac6c8d85642f5ab8d7",
    "patients": "74d1c883ff5642b615709c3c5baae3772904840cd98f17317026ca424e8bfac3",
}
FILTERS = {
    "study": QUESTION,
    "diabetes": Cohort(diagnosis="44054006"),
    "metformin": Cohort(drug="metformin"),
    "hypertension": Cohort(diagnosis="59621000"),
    "obesity": Cohort(diagnosis="162864005"),
}
HEADERS = """/*
  Content-Security-Policy: default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; font-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'; object-src 'none'
  X-Content-Type-Options: nosniff
  X-Frame-Options: DENY
  Referrer-Policy: no-referrer
  Permissions-Policy: camera=(), microphone=(), geolocation=(), payment=()
  Cross-Origin-Opener-Policy: same-origin
/index.html
  Cache-Control: no-cache
/
  Cache-Control: no-cache
/cohorts.json
  Cache-Control: no-cache
"""


def partition(population, groups):
    """Every Boolean combination is a union of disjoint cells, including complements."""
    if not population or any(not group <= population for group in groups.values()):
        raise ValueError("Invalid public partition")
    counts = Counter(
        tuple(key for key, group in groups.items() if p in group) for p in population
    )
    if min(counts.values()) < 10:
        raise ValueError("Small intersection. No public data written.")
    return [{"filters": list(key), "count": n} for key, n in sorted(counts.items())]


def aggregate(path):
    with duckdb.connect(str(path), read_only=True) as db:
        population = {
            pid for (pid,) in db.execute("select pid from patients").fetchall()
        }
        groups = {}
        for key, q in FILTERS.items():
            sql, params = compile_query(q)
            groups[key] = {pid for (pid,) in db.execute(sql, params).fetchall()}
        return partition(population, groups)


def release(folder):
    # Copy and check the same bytes that will be imported. Nothing from this
    # temporary directory is served, even when validation fails.
    with tempfile.TemporaryDirectory() as private:
        base = Path(private)
        for name, digest in SOURCE.items():
            target = base / (name + ".csv")
            shutil.copyfile(folder / target.name, target)
            with target.open("rb") as f:
                if hashlib.file_digest(f, "sha256").hexdigest() != digest:
                    raise ValueError(
                        "Public builds require the original four synthetic files."
                    )
        path, _ = build(base, base / "state", shift=True)
        cells = aggregate(path)
        checks = run_lab(path)["checks"]
        if not checks or not all(c["passed"] for c in checks):
            raise ValueError("Privacy Lab failed. No public release.")
        # Only fixed test descriptions, no run logs, elapsed times or inputs.
        return {
            "cells": cells,
            "checks": [
                {k: c[k] for k in ("title", "change", "expected", "passed")}
                for c in checks
            ],
        }


def assemble(dist, output, payload):
    if output.exists():
        raise FileExistsError("Choose a fresh output directory to prevent stale files.")
    assets = list((dist / "assets").iterdir())
    if not assets or any(
        f.is_symlink()
        or not f.is_file()
        or not re.fullmatch(r"[\w-]+\.(js|css|woff2)", f.name)
        for f in assets
    ):
        raise ValueError("Unexpected public assets")
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        site = Path(tmp) / "site"
        (site / "assets").mkdir(parents=True)
        for f in assets:
            shutil.copyfile(f, site / "assets" / f.name)
        shutil.copyfile(dist / "index.html", site / "index.html")
        shutil.copyfile(ROOT / "frontend/public/mark.svg", site / "mark.svg")
        (site / "cohorts.json").write_text(
            json.dumps(payload, separators=(",", ":")), encoding="utf8"
        )
        (site / "_headers").write_text(HEADERS, encoding="utf8")
        site.rename(output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, required=True)
    parser.add_argument("--name", default="public-site")
    args = parser.parse_args()
    if not re.fullmatch(r"public-site(?:-[a-z0-9]+)*", args.name):
        parser.error("Use public-site or public-site-<version>")
    output = ROOT / "publish" / args.name
    dist = ROOT / "frontend/public-site/dist"
    if not (dist / "index.html").is_file() or output.exists():
        parser.error("Run npm run build:public first and choose a fresh --name.")
    payload = release(args.data_dir)
    assemble(dist, output, payload)
    print(f"Static site ready in {output}. Upload only this folder.")


if __name__ == "__main__":
    main()
