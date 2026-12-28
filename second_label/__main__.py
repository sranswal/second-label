import argparse
import json
import os
from pathlib import Path

import duckdb

from .pipeline import build
from .research import QUESTION, app_for, count


def main():
    if os.getenv("RAILWAY_ENVIRONMENT_ID"):
        raise SystemExit(
            "Railway requires the authenticated second_label.cloud entry point."
        )
    parser = argparse.ArgumentParser(prog="second_label")
    parser.add_argument(
        "action",
        choices=["run", "serve", "start"],
        help="Import, serve an existing store, or import and serve",
    )
    parser.add_argument("--data-dir", type=Path)
    parser.add_argument("--state", type=Path, default=Path("data/private"))
    parser.add_argument("--shift-dates", action="store_true")
    parser.add_argument("--port", type=int, default=8787)
    parser.add_argument("--host", choices=["127.0.0.1", "0.0.0.0"], default="127.0.0.1")
    options = parser.parse_args()
    if options.action != "serve":
        run_import(parser, options)
    if options.action != "run":
        import uvicorn

        path = options.state / "research.duckdb"
        if not path.exists():
            parser.error("Import a dataset before starting the service.")
        uvicorn.run(
            app_for(path), host=options.host, port=options.port, access_log=False
        )


def run_import(parser, options):
    if not options.data_dir:
        parser.error("--data-dir is required")
    try:
        path, report = build(options.data_dir, options.state, options.shift_dates)
        (options.state / "import-report.json").write_text(json.dumps(report, indent=2))
        print(json.dumps(count(path, QUESTION)), flush=True)
    except (OSError, ValueError, duckdb.Error):
        parser.exit(
            1,
            "Import or query failed. Check CSV schema, file access and private state.\n",
        )


if __name__ == "__main__":
    main()
