"""Serialize aggregate releases in one local server process, including dashboard totals."""

from threading import RLock

import duckdb


class Releases:
    def __init__(self, path):
        self.lock = RLock()
        self.history = set()
        self.drugs = []
        with duckdb.connect(str(path), read_only=True) as db:
            self.index = {
                pid: i
                for i, (pid,) in enumerate(
                    db.execute("select pid from patients").fetchall()
                )
            }
            self.population = (1 << len(self.index)) - 1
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
        with self.lock:
            if bits in self.history:
                return n
            # A subset or superset differing by 1–9 members exposes a small cell.
            for previous in self.history:
                if (previous ^ bits).bit_count() < 10 and previous & bits in (
                    previous,
                    bits,
                ):
                    return None
            if len(self.history) >= 4096:
                return None
            self.history.add(bits)
            return n
