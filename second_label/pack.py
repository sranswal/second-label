"""Prepare an offline, private, query-only snapshot. No network access."""

import argparse
import hashlib
import sqlite3
import tempfile
from contextlib import closing
from pathlib import Path

import duckdb

from .privacy import Releases
from .research import QUESTION, compile_query, count


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def pack(source, output):
    if output.exists():
        raise FileExistsError(
            "Choose a new private folder. Never overwrite an active ledger."
        )
    source = source / "research.duckdb"
    if not source.is_file():
        raise ValueError("Build the local research database first.")
    with duckdb.connect(str(source), read_only=True) as db:
        if db.execute("select shifted from summary").fetchone() != (True,):
            raise ValueError("Use a date-shifted synthetic import.")
    original = Releases(source)
    count(source, QUESTION, original, explain=True)
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        folder = Path(tmp) / "private"
        folder.mkdir(mode=0o700)
        path = folder / "research.duckdb"
        with duckdb.connect(config={"threads": 2}) as db:

            def quote(p):
                return str(p.resolve()).replace("'", "''")

            db.execute(f"attach '{quote(source)}' as src (read_only)")
            db.execute(f"attach '{quote(path)}' as dest")
            # Preserve the sorted bit positions of the disclosure ledger.
            # Calendar dates and the original pseudonyms never enter dest.
            db.execute("""create temp table mapping as
                with starts as (select pid,min(event_date) base from (
                  select pid,event_date from src.medications union all
                  select pid,event_date from src.observations where result is not null
                ) group by pid)
                select pid, lpad(cast(row_number() over(order by pid) as varchar),12,'0') k,base
                from src.patients left join starts using(pid)""")
            db.execute(
                "create table dest.patients as select k pid from mapping order by k"
            )
            db.execute(
                "create table dest.conditions as select distinct k pid,code from src.conditions join mapping using(pid) order by code,k"
            )
            db.execute("""create table dest.medications as select k pid,code,label,age_at_start,
                          event_date-base as event_date from src.medications join mapping using(pid)
                          order by label,k,event_date""")
            db.execute("""create table dest.observations as select k pid,code,unit,result,event_date-base as event_date
                          from src.observations join mapping using(pid) where result is not null
                          order by code,unit,k,event_date""")
            for table in ("summary", "terms", "ingredients"):
                db.execute(f"create table dest.{table} as select * from src.{table}")
            db.execute("detach dest")
        sql, params = compile_query(QUESTION)

        def members(p, ledger):
            with duckdb.connect(str(p), read_only=True) as db:
                return ledger.mask(row[0] for row in db.execute(sql, params).fetchall())

        target = Releases(path)
        if members(source, original) != members(path, target):
            raise ValueError("Snapshot mismatch")
        checksum = digest(path)
        with (
            closing(sqlite3.connect(original.store)) as old,
            closing(sqlite3.connect(target.store)) as new,
            new,
        ):
            new.executemany(
                "insert or ignore into releases(scope,members) values(?,?)",
                (
                    (target.scope, m[0])
                    for m in old.execute(
                        "select members from releases where scope=?", (original.scope,)
                    )
                ),
            )
            new.execute("create table snapshot(digest text not null)")
            new.execute("insert into snapshot values(?)", (checksum,))
        folder.rename(output)
    return checksum


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state", type=Path, required=True)
    parser.add_argument("--output", type=Path, default=Path("data/railway-private"))
    args = parser.parse_args()
    print("Private snapshot SHA-256", pack(args.state, args.output))
