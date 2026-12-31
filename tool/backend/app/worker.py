"""Offline generation worker."""

import argparse
import time
from pathlib import Path

from app.config import DATA_DIR
from app.generation.store import Library
from app.obligations.service import ObligationService
from app.runtime.service import Runner


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--data-dir", type=Path, default=DATA_DIR)
    parser.add_argument("--once", action="store_true")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    library = Library(args.data_dir)
    if args.check:
        return
    runner = Runner(library)
    obligations = ObligationService(library, runner)
    if args.once:
        if not library.work_once() and not runner.work_once():
            obligations.work_once()
        return
    while True:
        generation = library.work_once()
        runtime = runner.work_once()
        obligation = obligations.work_once()
        if not generation and not runtime and not obligation:
            time.sleep(1)


if __name__ == "__main__":
    main()
