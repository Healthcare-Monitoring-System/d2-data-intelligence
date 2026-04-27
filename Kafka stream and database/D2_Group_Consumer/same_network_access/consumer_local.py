from kafka import KafkaConsumer
import json
import os
import sys
import ssl

# Replace with the external IP or DNS your friend can reach.
KAFKA_BROKER = "10.71.174.213:9093"
KAFKA_TOPIC = "pulse-data"
CA_CERT_PATH = "./ca-cert.pem"  # Replace with the local path to the CA cert
SASL_USER = "friend"
SASL_PASS = "friendpass"

print(f"🔗 Connecting to Kafka broker: {KAFKA_BROKER}")
print(f"📍 Topic: {KAFKA_TOPIC}\n")

# Check if certificate exists
if not os.path.exists(CA_CERT_PATH):
    print(f"⚠️  WARNING: Certificate file '{CA_CERT_PATH}' not found!")
    print("Make sure your friend gave you this file and it's in the same directory.\n")

try:
    # Create custom SSL context that doesn't verify the certificate
    ssl_context = ssl.create_default_context()
    ssl_context.check_hostname = False
    ssl_context.verify_mode = ssl.CERT_NONE  # Disable certificate verification
    
    consumer = KafkaConsumer(
        KAFKA_TOPIC,
        bootstrap_servers=[KAFKA_BROKER],
        security_protocol="SASL_SSL",
        sasl_mechanism="PLAIN",
        sasl_plain_username=SASL_USER,
        sasl_plain_password=SASL_PASS,
        ssl_context=ssl_context,
        value_deserializer=lambda v: json.loads(v.decode("utf-8")),
        auto_offset_reset="earliest",
        enable_auto_commit=True,
        group_id="friend-consumer-group",
        request_timeout_ms=15000,
        connections_max_idle_ms=20000,
    )

    print(f"✓ Connected! Listening for messages...\n")
    for msg in consumer:
        print(f"[Offset {msg.offset}] Received: {msg.value}")

except Exception as e:
    print(f"\n❌ Connection Error: {type(e).__name__}")
    print(f"Details: {str(e)}\n")
    print("Troubleshooting steps:")
    print("1. Is your friend's Kafka broker running?")
    print("2. Check network: ping 10.71.174.213")
    print("3. Verify the IP address is correct")
    print("4. Verify ca-cert.pem exists in this directory")
    print("5. Verify SASL credentials are correct")
    sys.exit(1)