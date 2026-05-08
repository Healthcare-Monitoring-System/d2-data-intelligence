#!/usr/bin/env python3
"""Produce sample vitals messages to Kafka (topic pulse-data)."""
from __future__ import annotations

import argparse
import json
import random
import time

from kafka import KafkaProducer


def make_message(device_id: str) -> dict:
    ts = time.time()
    pulse = random.randint(60, 100)
    spo2 = random.uniform(95.0, 99.0)
    temp = round(random.uniform(36.2, 37.5), 1)
    return {
        "device_id": device_id,
        "timestamp": ts,
        "pulse": pulse,
        "blood_oxygen": round(spo2, 1),
        "temperature": temp,
        "IsFalling": False,
        "IsMoving": True,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--bootstrap", default="localhost:29093")
    parser.add_argument("--topic", default="pulse-data")
    parser.add_argument("--count", type=int, default=100)
    parser.add_argument("--interval", type=float, default=0.05)
    parser.add_argument("--devices", type=int, default=3)
    args = parser.parse_args()

    producer = KafkaProducer(
        bootstrap_servers=[args.bootstrap],
        value_serializer=lambda v: json.dumps(v, default=str).encode("utf-8"),
    )

    try:
        for i in range(args.count):
            device_id = f"test-device-{i % args.devices}"
            msg = make_message(device_id)
            producer.send(args.topic, value=msg)
            if i % 20 == 0:
                producer.flush()
            print(f"sent {i+1}/{args.count} to {args.topic}: {msg}")
            time.sleep(args.interval)
    finally:
        try:
            producer.flush(timeout=5)
        finally:
            producer.close()


if __name__ == "__main__":
    main()
