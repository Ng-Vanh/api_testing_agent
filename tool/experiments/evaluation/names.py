"""Paths and constants shared by the evaluation scripts."""

from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
DATA = REPO / "tool/data/evaluation"  # Not in Git: raw results and disposable environments.
SPEC = REPO / "QAirline/specs/qairline_openapi.json"
# Fixed, so that results computed on different days describe the same seeded flights.
CLOCK = "2026-12-31T00:00:00+00:00"
