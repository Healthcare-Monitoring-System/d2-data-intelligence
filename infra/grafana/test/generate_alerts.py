#!/usr/bin/env python3
"""Produce vitals that trigger alerts."""
from __future__ import annotations

import argparse
import json
import time

from kafka import KafkaProducer


def make_critical_message(device_id: str) -> dict:
    ts = time.time()
    return {
        "device_id": device_id,
        "timestamp": ts,
        "pulse": 220,
        "blood_oxygen": 75.0,
        "temperature": 39.5,
        "IsFalling": True,
        "IsMoving": False,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--bootstrap", default="localhost:29093")
    parser.add_argument("--topic", default="pulse-data")
    parser.add_argument("--count", type=int, default=3)
    parser.add_argument("--device", default="alert-device-1")
    args = parser.parse_args()

    producer = KafkaProducer(
        bootstrap_servers=[args.bootstrap],
        value_serializer=lambda v: json.dumps(v, default=str).encode("utf-8"),
    )

    try:
        for i in range(args.count):
            msg = make_critical_message(args.device)
            producer.send(args.topic, value=msg)
            print(f"sent alert {i+1}/{args.count}: {msg}")
            time.sleep(0.2)
    finally:
        try:
            producer.flush(timeout=5)
        finally:
            producer.close()


if __name__ == "__main__":
    main()
