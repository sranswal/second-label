"""Resource policy for the single cloud worker. The local importer is independent."""

from contextlib import contextmanager
from threading import Timer

import duckdb

constrained = False
BUDGET = {
    "threads": 1,
    "memory_limit": "144MB",
    "max_temp_directory_size": "128MB",
    "preserve_insertion_order": False,
}


@contextmanager
def reader(path):
    if not constrained:
        with duckdb.connect(str(path), read_only=True) as db:
            yield db
        return
    with duckdb.connect(
        str(path),
        read_only=True,
        config={
            **BUDGET,
            "enable_external_access": False,
            "autoload_known_extensions": False,
            "autoinstall_known_extensions": False,
        },
    ) as db:
        timer = Timer(18, db.interrupt)
        timer.start()
        try:
            yield db
        finally:
            timer.cancel()
            timer.join()
