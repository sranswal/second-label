"""Build a new research store atomically. Raw tables live only in the staging connection."""

import hmac
import json
import os
import secrets
import tempfile
from pathlib import Path

import duckdb

from . import store
from .rules import ingredients

VOCAB = json.loads(
    Path(__file__).with_name("vocabulary.json").read_text(encoding="utf8")
)

TABLES = {
    "patients": "id birthdate deathdate",
    "conditions": "patient code start stop",
    "medications": "patient code start stop description",
    "observations": "patient code date value type units",
}


def identity(key, raw, shift):
    def digest(domain):
        return hmac.digest(key, (domain + raw).encode(), "sha256")

    offset = 0
    if shift:
        n = int.from_bytes(digest("shift:"), "big")
        offset = (1 + n % 365) * (-1 if n & 1 else 1)
    return digest("person:").hex(), offset


def secret(directory):
    path = directory / "identity.key"
    if not path.exists():
        with path.open("xb") as f:
            f.write(secrets.token_bytes(32))
    key = path.read_bytes()
    if len(key) != 32:
        raise ValueError("Invalid local identity key")
    return key


def calendar(col):
    # Validate the entire timestamp but never convert to the machine's timezone.
    return f"""case when regexp_full_match({col},
        '[0-9]{{4}}-[0-9]{{2}}-[0-9]{{2}}([T ][0-9]{{2}}:[0-9]{{2}}:[0-9]{{2}}([.][0-9]+)?(Z|[+-][0-9]{{2}}:[0-9]{{2}})?)?')
        and try_cast({col} as timestamp) is not null
        then try_cast(left({col},10) as date) end"""


def stage(db, root, name):
    path = root / (name + ".csv")
    if not path.is_file():
        raise ValueError("Missing input file")
    db.execute(
        """create or replace temp table raw as
        select row_number() over () as _ordinal, *
        from read_csv(?, header=true, all_varchar=true, parallel=false,
                      delim=',', quote='"', escape='"', strict_mode=true)""",
        [str(path)],
    )
    columns = [r[0].lower() for r in db.execute("describe raw").fetchall()][1:]
    if not set(TABLES[name].split()).issubset(columns) or any(
        not c.replace("_", "").isalnum() or c.startswith("_") for c in columns
    ):
        raise ValueError("Invalid schema")
    fields = ",".join(f'"{c}"' for c in columns)
    # Compare complete source records before removing identifiers or time of day.
    db.execute(f"""create or replace temp table src as
        select *, row_number() over(partition by {fields} order by _ordinal)>1 as _dup
        from raw""")
    db.execute("drop table raw")


def patients(db, key, shift):
    db.execute(f"""create temp table checked as
        with dates as (select _ordinal,_dup,id, {calendar("birthdate")} born,
          deathdate, {calendar("deathdate")} died,
          countif(not _dup) over(partition by id) versions from src)
        select *, case when _dup then 'duplicate'
          when nullif(trim(id),'') is null then 'missing_id'
          when versions>1 then 'conflicting_key'
          when born is null or (deathdate is not null and died is null) then 'invalid_date'
          when died<born then 'death_before_birth' end reason
        from dates""")
    db.execute("create temp table keys_map(id varchar, pid varchar, delta int)")
    rows = [
        (r, *identity(key, r, shift))
        for (r,) in db.execute("select id from checked where reason is null").fetchall()
    ]
    if rows:
        db.executemany("insert into keys_map values (?,?,?)", rows)
    db.execute("""create temp table people as select id,pid,delta,born,died
        from checked join keys_map using(id) where reason is null""")
    db.execute("""create table store.patients as select pid,born+delta birth_date,
        died+delta death_date from people""")


def events(db, name):
    lab = name == "observations"
    drug = name == "medications"
    start = calendar('"DATE"' if lab else '"START"')
    stop = "null::date" if lab else calendar('"STOP"')
    extra = join = checks = ""
    if lab:
        extra = """, lower(trim(type)) as kind, try_cast(value as double) as num,
          case when code='10834-0' and trim(units)='g/dL' then 'g/L'
               when code in ('1742-6','1920-8','6768-6') and trim(units)='[iU]/L' then 'U/L'
               else trim(units) end as canonical,
          case when code='10834-0' and trim(units)='g/dL' then 10 else 1 end as factor,
          case when code='72166-2' and lower(trim(type))='text' and
               trim(value) in ('Never smoker','Former smoker','Current every day smoker')
               then trim(value) end as category"""
        join = "left join unit_rules u on src.code=u.lab_code"
        checks = """when nullif(trim(value),'') is null then 'missing_result'
            when kind is null or kind not in ('text','numeric') then 'invalid_type'
            when kind='text' and u.lab_code is not null then 'expected_numeric'
            when kind='numeric' and (num is null or not isfinite(num*factor)) then 'invalid_number'
            when kind='numeric' and (nullif(canonical,'') is null or
                (canonical is distinct from u.expected and
                not (src.code='33914-3' and canonical='mL/min'))) then 'unsupported_unit'"""
    if drug:
        # Only approved terms can leave staging. Do not infer ingredients from free text.
        extra = ", lower(trim(regexp_replace(description,'\\s+',' ','g'))) as supplied"
        join = """left join products by_code on src.code=by_code.rx
                  left join (select distinct product from products) by_name
                  on src.supplied=by_name.product"""
        checks = """when by_code.rx is null and by_name.product is null then 'unknown_product'
                    when by_code.rx is not null and by_name.product<>by_code.product
                    then 'conflicting_product'"""
    label = ", coalesce(by_code.product,by_name.product) as label" if drug else ""
    db.execute(f"""create or replace temp table checked as
        with data_in as (select *,{start} as day,{stop} as finish {extra} from src)
        select src.*, p.pid,p.delta,p.born {label}, case
            when _dup then 'duplicate'
            when nullif(trim(patient),'') is null then 'missing_patient'
            when p.pid is null then 'unknown_patient'
            when nullif(trim(src.code),'') is null then 'missing_code'
            when day is null then 'invalid_date'
            {checks} end reason
        from data_in src left join people p on p.id=src.patient {join}""")
    if lab:
        spec = """kind, category, case when kind='numeric' then num*factor end as result,
            case when kind='numeric' then canonical end as unit,
            case when code='33914-3' and canonical='mL/min' then 'absolute'
                 when code='33914-3' then 'indexed' else 'default' end as variant"""
    else:
        spec = "case when finish>=day then finish+delta end as stop_date"
        if drug:
            spec += """, label, date_diff('year',born,day) -
                (strftime(day,'%m%d')<strftime(born,'%m%d'))::integer as age_at_start"""
    db.execute(f"""create table store.{name} as select pid,code,day+delta as event_date,
        {spec} from checked where reason is null""")
    if not drug:
        db.execute(
            """insert into store.terms
            select t.source,t.code,t.title from vocabulary t join checked c using(code)
            where c.reason is null and t.source=?
            group by all having count(distinct c.pid)>=10""",
            [name],
        )
    if drug:
        db.execute("create table store.ingredients(label varchar, ingredient varchar)")
        pairs = [
            (s, i)
            for (s,) in db.execute(
                "select distinct label from store.medications"
            ).fetchall()
            for i in ingredients(s)
        ]
        if pairs:
            db.executemany("insert into store.ingredients values (?,?)", pairs)


def summarize(db, name):
    db.execute(
        """insert into store.audit select ?, _ordinal, reason from checked
                  where reason is not null""",
        [name],
    )
    totals = dict(
        db.execute("""select coalesce(reason,'accepted'),count(*)
        from checked group by 1""").fetchall()
    )
    count = db.execute(f"select count(*) from store.{name}").fetchone()[0]
    source = db.execute("select count(*) from src").fetchone()[0]
    if sum(totals.values()) != source or totals.get("accepted", 0) != count:
        raise ValueError("Reconciliation failed")
    flags = {
        "patients": {"open_death": "deathdate is null"},
        "conditions": {"open_stop": "stop is null"},
        "medications": {
            "open_stop": "stop is null",
            "label_normalized": "description<>label",
            "code_recovery": "supplied is distinct from label",
            "label_recovery": "code not in (select rx from products)",
            "unresolved_ingredient": "label not in (select label from store.ingredients)",
        },
        "observations": {
            "unit_converted": "factor=10",
            "unit_alias": "factor=1 and units<>canonical",
            "approved_category": "category is not null",
            "text_redacted": "kind='text' and category is null",
            "text_without_units": "kind='text' and units is null",
            "absolute_variant": "code='33914-3' and canonical='mL/min'",
        },
    }[name]
    if name in ("conditions", "medications"):
        flags["stop_cleared"] = "stop is not null and (finish is null or finish<day)"
        db.execute(
            """insert into store.audit select ?, _ordinal, 'stop_cleared' from checked
                      where reason is null and stop is not null and
                      (finish is null or finish<day)""",
            [name],
        )
    columns = {r[0].lower() for r in db.execute("describe src").fetchall()}
    for c in ("encounter", "reasoncode", "reasondescription"):
        if c in columns:
            flags["missing_" + c] = c + " is null"
    sql = ",".join(f"countif({expr})" for expr in flags.values())
    counts = db.execute(f"select {sql} from checked where reason is null").fetchone()
    return {"input": source, "outcomes": totals, "flags": dict(zip(flags, counts))}


def build(folder, directory, shift=False):
    directory = Path(directory)
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    key = secret(directory)
    target = directory / "research.duckdb"
    rules = json.loads(Path(__file__).with_name("units.json").read_text())
    report = {}
    with tempfile.TemporaryDirectory(dir=directory) as work:
        draft = Path(work) / "draft.duckdb"
        with duckdb.connect(
            config={
                "threads": 4,
                **(store.BUDGET if store.constrained else {}),
                "temp_directory": str(Path(work) / "spill"),
                "preserve_insertion_order": True,
            }
        ) as db:
            db.execute("set enable_progress_bar=false")
            db.execute("attach '" + str(draft).replace("'", "''") + "' as store")
            db.execute(
                "create table store.audit(source varchar, ordinal bigint, reason varchar)"
            )
            db.execute(
                "create table store.terms(source varchar, code varchar, title varchar)"
            )
            db.execute(
                "create temp table vocabulary(source varchar, code varchar, title varchar)"
            )
            db.executemany(
                "insert into vocabulary values (?,?,?)",
                [(s, k, v) for s, terms in VOCAB.items() for k, v in terms.items()],
            )
            db.execute("""create temp table products as select code rx, lower(title) product
                          from vocabulary where source='medications'""")
            db.execute(
                "create temp table unit_rules(lab_code varchar, expected varchar)"
            )
            db.executemany("insert into unit_rules values (?,?)", list(rules.items()))
            for name in TABLES:
                stage(db, Path(folder), name)
                if name == "patients":
                    patients(db, key, shift)
                else:
                    events(db, name)
                report[name] = summarize(db, name)
                db.execute("drop table checked")
                db.execute("drop table src")
            db.execute(
                "create table store.summary as select ? as metrics, ? as shifted",
                [json.dumps(report), shift],
            )
            db.execute("detach store")
        os.replace(draft, target)
    return target, report
