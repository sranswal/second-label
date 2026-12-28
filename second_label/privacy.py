"""Serialize local aggregate releases across restarts and processes sharing state."""

import hashlib
import sqlite3
from contextlib import closing
from pathlib import Path
from threading import RLock

from .store import reader


class Releases:
    def __init__(self, path, *, remote=False):
        self.remote = remote
        self.lock = RLock()
        self.history = set()
        self.store = Path(path).with_name("releases.sqlite3")
        self.cursor = 0
        self.drugs = []
        with reader(path) as db:
            self.index = {
                pid: i
                for i, (pid,) in enumerate(
                    db.execute("select pid from patients order by pid").fetchall()
                )
            }
            self.population = (1 << len(self.index)) - 1
            # Row order and date shifting can change between imports. A bit must
            # always refer to the same pseudonym in every stored release.
            self.scope = hashlib.sha256("\n".join(self.index).encode()).digest()
            if remote:
                if not self.store.is_file():
                    raise ValueError("Missing disclosure history")
                with closing(sqlite3.connect(self.store)) as state:
                    if not state.execute(
                        "SELECT 1 FROM releases WHERE scope=? LIMIT 1", (self.scope,)
                    ).fetchone():
                        raise ValueError("Incorrect disclosure history")
            with closing(sqlite3.connect(self.store)) as state:
                state.execute("""CREATE TABLE IF NOT EXISTS releases (
                    seq INTEGER PRIMARY KEY, scope BLOB NOT NULL, members BLOB NOT NULL,
                    UNIQUE(scope,members))""")
            self.publish(self.population)
            groups = db.execute("""select ingredient,list(distinct pid) ids from medications
                join ingredients using(label) group by ingredient
                having count(distinct pid)>=10 order by count(distinct pid) desc,ingredient""").fetchall()
            for name, people in groups:
                n = self.publish(self.mask(people))
                if n:
                    self.drugs.append((name, n))

    def mask(self, people):
        bits = 0
        for pid in people:
            bits |= 1 << self.index[pid]
        return bits

    def publish(self, bits):
        n = bits.bit_count()
        if n < 10:
            return None
        with self.lock, closing(sqlite3.connect(self.store, timeout=10)) as db, db:
            if bits in self.history:
                return n
            db.execute("BEGIN IMMEDIATE")
            for seq, raw in db.execute(
                "SELECT seq,members FROM releases WHERE scope=? AND seq>? ORDER BY seq",
                (self.scope, self.cursor),
            ):
                self.history.add(int.from_bytes(raw, "little"))
                self.cursor = seq
            if bits in self.history:
                return n
            # A subset or superset differing by 1–9 members exposes a small cell.
            for previous in self.history:
                difference = (previous ^ bits).bit_count()
                if difference < 10 or 0 < len(self.index) - difference < 10:
                    return None
            if len(self.history) >= (512 if self.remote else 4096):
                return None
            if self.remote:
                # Screen three-release inference, including a nearly disjoint
                # sum or difference and its complement. Only compare new sets.
                previous_sets = list(self.history - {self.population})
                for i, left in enumerate(previous_sets):
                    delta = bits ^ left
                    for right in previous_sets[:i]:
                        residual = (delta ^ right).bit_count()
                        if 0 < residual < 10 or 0 < len(self.index) - residual < 10:
                            return None
            # Read this record back after commit on the next transaction.
            db.execute(
                "INSERT INTO releases(scope,members) VALUES(?,?)",
                (self.scope, bits.to_bytes((len(self.index) + 7) // 8, "little")),
            )
            return n
