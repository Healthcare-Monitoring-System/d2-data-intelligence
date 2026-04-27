from kafka import KafkaConsumer
import json
import os

# ── PATHS ────────────────────────────────────────────
BASE_DIR = os.path.dirname(os.path.abspath(__file__))

SSL_CAFILE   = os.path.join(BASE_DIR, "certs", "ca.pem")
SSL_CERTFILE = os.path.join(BASE_DIR, "certs", "service.cert")
SSL_KEYFILE  = os.path.join(BASE_DIR, "certs", "service.key")

# ── AIVEN KAFKA CONFIG ───────────────────────────────
KAFKA_BROKER = "kafka-3e53ee9e-dinura1ginige-1fd3.k.aivencloud.com:12672"
KAFKA_TOPIC  = "pulse-data"
# ─────────────────────────────────────────────────────

# Verify cert files exist
for label, path in [("CA", SSL_CAFILE), ("Cert", SSL_CERTFILE), ("Key", SSL_KEYFILE)]:
    print(f"{'OK' if os.path.exists(path) else 'MISSING'} {label}: {path}")

print(f"\nConnecting to {KAFKA_BROKER} ...")

consumer = KafkaConsumer(
    KAFKA_TOPIC,
    bootstrap_servers=[KAFKA_BROKER],
    security_protocol="SSL",
    ssl_cafile=SSL_CAFILE,
    ssl_certfile=SSL_CERTFILE,
    ssl_keyfile=SSL_KEYFILE,
    api_version=(3, 7, 0),
    value_deserializer=lambda v: json.loads(v.decode("utf-8")),
    auto_offset_reset="earliest",
    enable_auto_commit=True,
    group_id="pulse-consumer-group",
    request_timeout_ms=30000,
)

print("Connected! Waiting for messages...\n")

for msg in consumer:
    print(f"[partition={msg.partition} offset={msg.offset}] {msg.value}")