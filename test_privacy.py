"""Release checks using abstract group memberships, without clinical records."""

import tempfile
import unittest
from pathlib import Path

import duckdb

from second_label.privacy import Releases
from second_label.public_site import partition, release


class PrivacyTests(unittest.TestCase):
    def test_combined_partition(self):
        everyone = set(range(40))
        a = set(range(20))
        b = set(range(10, 30))
        result = partition(everyone, {"a": a, "b": b})
        self.assertEqual([item["count"] for item in result], [10] * 4)
        # Both published totals would exceed ten but a joint cell has only nine.
        with self.assertRaises(ValueError):
            partition(everyone, {"a": a, "b": b - {10}})
        with self.assertRaises(ValueError):
            partition(everyone, {"a": set(range(31))})

    def test_wrong_input(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)
            (path / "conditions.csv").write_text("wrong file")
            with self.assertRaises(ValueError):
                release(path)

    def test_restart_and_parallel_readers(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "research.duckdb"
            with duckdb.connect(str(path)) as db:
                db.execute(
                    "create table patients as select i::varchar pid from range(60) t(i) order by i desc"
                )
                db.execute("create table medications(pid varchar,label varchar)")
                db.execute("create table ingredients(label varchar,ingredient varchar)")
            a, b = Releases(path), Releases(path)
            group = (1 << 25) - 1
            self.assertEqual(a.publish(group), 25)
            self.assertIsNone(b.publish(group - 1))
            self.assertIsNone(b.publish((group - 1) | (1 << 26)))
            self.assertIsNone(b.publish((a.population ^ group) - (1 << 26)))
            with duckdb.connect(str(path)) as db:
                db.execute(
                    "create or replace table patients as select * from patients order by pid"
                )
            reopened = Releases(path)
            self.assertEqual(reopened.index, a.index)
            self.assertIsNone(reopened.publish(group - 1))
            self.assertEqual(reopened.publish(group), 25)
            self.assertEqual(reopened.publish(group >> 10), 15)
            cloud = Releases(path, remote=True)
            other = ((1 << 15) - 1) << 25
            self.assertEqual(cloud.publish(other), 15)
            # Neither comparison alone is close. Subtracting two disjoint
            # releases from this candidate would reveal one additional person.
            self.assertIsNone(cloud.publish(group | other | (1 << 40)))
