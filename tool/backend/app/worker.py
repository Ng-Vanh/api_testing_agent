"""One durable local worker shared by the web API and CLI queue."""

import argparse
from pathlib import Path

from langgraph.checkpoint.sqlite import SqliteSaver

from app.config import DATA_DIR
from app.runs.manager import Manager


def main():
    parser = argparse.ArgumentParser(description="API Testing Tool worker")
    parser.add_argument("--check", action="store_true", help="Check storage and exit")
    parser.add_argument(
        "--once", action="store_true", help="Recover and process at most one queued run"
    )
    parser.add_argument("--data-dir", type=Path, default=DATA_DIR)
    args = parser.parse_args()
    manager = Manager(args.data_dir)
    if args.check:
        with SqliteSaver.from_conn_string(str(args.data_dir / "checkpoints.sqlite")) as saver:
            saver.setup()
        print(f"Worker storage ready: {args.data_dir}")
        return
    try:
        if args.once:
            print("Processed one job" if manager.work_once() else "Queue is empty")
        else:
            manager.work_forever()
    except KeyboardInterrupt:
        print("Worker stopped; unfinished jobs will be inspected at next start")


if __name__ == "__main__":
    main()
