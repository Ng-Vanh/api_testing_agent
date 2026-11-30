"""Prepare per-sample evidence for independent review; never approve observed behavior."""

import argparse
import json
from uuid import uuid4

from app.benchmark.qairline import verify_catalog
from app.config import DATA_DIR


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int)
    args = parser.parse_args()
    directory = DATA_DIR / ("m4-reference-" + uuid4().hex[:8])
    summary = verify_catalog(directory, limit=args.limit)
    print(
        json.dumps(
            {"directory": str(directory), **{k: v for k, v in summary.items() if k != "records"}},
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
