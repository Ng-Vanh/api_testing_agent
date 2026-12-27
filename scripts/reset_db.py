"""Reset the local QAirline MongoDB and load a small, deterministic seed dataset.

Run before every baseline / agent run so experiments start from the same state:

    python scripts/reset_db.py                      # default mongodb://localhost:27017/qairline
    python scripts/reset_db.py --uri mongodb://...  # or set MONGO_URI

All ObjectIds are fixed so test cases, ground-truth bugs and reports can refer to
seed resources by id. Flight times are relative to "now" (always in the future) so
the backend's flight-status cron job does not change them during a run.

Safety: refuses to touch non-local hosts unless --allow-remote is given.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timedelta, timezone
from urllib.parse import urlparse

from bson import ObjectId
from pymongo import MongoClient

DEFAULT_URI = "mongodb://localhost:27017/qairline"
LOCAL_HOSTS = {"localhost", "127.0.0.1", "mongo", "::1"}

# Collections the backend uses (mongoose pluralised model names + GridFS bucket).
COLLECTIONS = [
    "users", "airports", "aircrafts", "flights", "passengers", "bookings",
    "contents", "files", "uploads.files", "uploads.chunks",
]


def oid(n: int) -> ObjectId:
    """Readable fixed ids: oid(1) -> 000000000000000000000001."""
    return ObjectId(f"{n:024x}")


# bcrypt hashes (cost 10) of the plaintext passwords below, generated with the
# backend's own bcrypt package so POST /api/users/login works against the seed.
SEED_USERS = [
    {"_id": oid(0x101), "name": "Admin", "username": "admin", "role": "admin",
     "password": "$2b$10$RZSpAMfO7NjWEIWxJrcpl.Oom9aslKrvT.rFiYuY7JHAIWF.cV262",
     "plain": "admin123"},
    {"_id": oid(0x102), "name": "Nguyen Van A", "username": "user1", "role": "user",
     "password": "$2b$10$hHYX7WrbvnTbgEijGfrAwulJWRDHf0Q5Ja4XUvkgg2TgIUlyoOjQK",
     "plain": "user123"},
]


def build_seed(now: datetime) -> dict[str, list[dict]]:
    airports = [
        {"_id": oid(0x201), "code": "HAN", "name": "Noi Bai International Airport", "city": "Ha Noi"},
        {"_id": oid(0x202), "code": "SGN", "name": "Tan Son Nhat International Airport", "city": "Ho Chi Minh"},
        {"_id": oid(0x203), "code": "DAD", "name": "Da Nang International Airport", "city": "Da Nang"},
    ]
    aircrafts = [
        {"_id": oid(0x301), "code": "VN-A321", "manufacturer": "Airbus", "model": "A321neo",
         "seats": 200, "type": "Narrow Body", "range": 7400, "cruiseSpeed": 833,
         "engineType": "Turbofan", "inService": True,
         "lastMaintenance": "2026-01-15", "nextMaintenance": "2027-01-15"},
        {"_id": oid(0x302), "code": "VN-B787", "manufacturer": "Boeing", "model": "787-9",
         "seats": 300, "type": "Wide Body", "range": 14000, "cruiseSpeed": 903,
         "engineType": "Turbofan", "inService": True,
         "lastMaintenance": "2026-03-01", "nextMaintenance": "2027-03-01"},
    ]
    dep1 = (now + timedelta(days=7)).replace(microsecond=0)
    dep2 = (now + timedelta(days=10)).replace(microsecond=0)
    flights = [
        {"_id": oid(0x401), "flightCode": "QA101", "departureAirport": oid(0x201),
         "arrivalAirport": oid(0x202), "departureTime": dep1,
         "arrivalTime": dep1 + timedelta(hours=2, minutes=10), "flightDuration": "2h 10m",
         "flightClass": {"economy": {"price": 1500000, "seatsAvailable": 150},
                         "business": {"price": 4500000, "seatsAvailable": 20}},
         "aircraft": oid(0x301), "flightStatus": "Scheduled"},
        {"_id": oid(0x402), "flightCode": "QA202", "departureAirport": oid(0x202),
         "arrivalAirport": oid(0x203), "departureTime": dep2,
         "arrivalTime": dep2 + timedelta(hours=1, minutes=20), "flightDuration": "1h 20m",
         # Only 2 economy seats: lets tests hit the "not enough seats" rule.
         "flightClass": {"economy": {"price": 900000, "seatsAvailable": 2},
                         "business": {"price": 2500000, "seatsAvailable": 0}},
         "aircraft": oid(0x302), "flightStatus": "Scheduled"},
    ]
    passengers = [
        {"_id": oid(0x501), "name": "Tran Thi B", "email": "b.tran@example.com"},
        {"_id": oid(0x502), "name": "Le Van C", "email": "c.le@example.com"},
    ]
    bookings = [
        {"_id": oid(0x601), "userID": oid(0x102), "flightID": oid(0x401), "flightClass": "economy",
         "passengerCount": 1, "passengers": [oid(0x501)], "bookingDate": now.replace(microsecond=0),
         "totalPrice": 1500000},
    ]
    users = [{k: v for k, v in u.items() if k != "plain"} | {"bookings": []} for u in SEED_USERS]
    users[1]["bookings"] = [oid(0x601)]
    # Booking 0x601 already consumed one economy seat on QA101.
    flights[0]["flightClass"]["economy"]["seatsAvailable"] -= 1
    contents = [
        {"_id": oid(0x701), "title": "Welcome to QAirline", "image": "welcome.png",
         "description": "Introduction banner", "isActive": True, "contentType": "Introduction",
         "createdAt": now, "updatedAt": now},
    ]
    return {"users": users, "airports": airports, "aircrafts": aircrafts, "flights": flights,
            "passengers": passengers, "bookings": bookings, "contents": contents}


def check_local(uri: str, allow_remote: bool) -> None:
    host = urlparse(uri).hostname or ""
    if uri.startswith("mongodb+srv://") or (host not in LOCAL_HOSTS and not allow_remote):
        sys.exit(f"Refusing to reset non-local database '{host}'. Use --allow-remote if you really mean it.")


def reset(uri: str, verbose: bool = True) -> dict[str, list[dict]]:
    client = MongoClient(uri, serverSelectionTimeoutMS=5000, tz_aware=True)
    db = client.get_default_database(default="qairline")
    for name in COLLECTIONS:
        db.drop_collection(name)
    seed = build_seed(datetime.now(timezone.utc))
    for name, docs in seed.items():
        if docs:
            db[name].insert_many(docs)
    db["airports"].create_index("code", unique=True)  # mirrors the mongoose schema
    if verbose:
        counts = {name: db[name].count_documents({}) for name in seed}
        print(f"Reset {db.name} @ {urlparse(uri).hostname}: {json.dumps(counts)}")
    client.close()
    return seed


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--uri", default=os.environ.get("MONGO_URI", DEFAULT_URI))
    p.add_argument("--allow-remote", action="store_true")
    args = p.parse_args()
    check_local(args.uri, args.allow_remote)
    reset(args.uri)


if __name__ == "__main__":
    main()
