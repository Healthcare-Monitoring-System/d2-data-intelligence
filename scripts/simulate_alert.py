import argparse
import time
from datetime import datetime, timezone

from d2.config import get_settings
from d2.streaming.kafka_io import create_producer


def _build_payload(*, critical: bool) -> dict[str, object]:
    now = datetime.now(tz=timezone.utc)
    payload = {
        "timestamp": now.timestamp(),
        "device_id": "device_1",
        "pulse": 78,
        "blood_oxygen": 93.0,
        "temperature": 36.8,
        "IsFalling": False,
        "IsMoving": False,
    }
    if critical:
        payload["blood_oxygen"] = 85.0
    return payload


def main() -> int:
    parser = argparse.ArgumentParser(description="Publish a single vitals payload to Kafka.")
    parser.add_argument(
        "--critical",
        action="store_true",
        help="Send a critical SpO2 reading to trigger alert logic downstream.",
    )
    args = parser.parse_args()

    settings = get_settings()
    producer = create_producer(settings)
    payload = _build_payload(critical=args.critical)

    try:
        future = producer.send(
            settings.kafka_topic_vitals_raw,
            key=str(payload["device_id"]).encode("utf-8"),
            value=payload,
        )
        future.get(timeout=10)
        producer.flush(timeout=10)
        print(
            f"Sent payload to {settings.kafka_topic_vitals_raw} at {time.strftime('%H:%M:%S')}: {payload}"
        )
        return 0
    except Exception as exc:
        print(f"Failed to publish payload: {exc}")
        return 1
    finally:
        producer.close()


if __name__ == "__main__":
    raise SystemExit(main())
