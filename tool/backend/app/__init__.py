"""Load operator configuration before API, worker or CLI modules read environment."""

from pathlib import Path

from dotenv import load_dotenv

load_dotenv(
    Path(__file__).resolve().parents[1] / ".env",
    override=False,
    interpolate=False,
    encoding="utf-8-sig",
)
