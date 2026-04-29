import httpx
import json

print('=== Testing Device Routes ===\n')

# Test 1: GET /api/devices - List all devices
print('1. GET /api/devices (list all devices)')
r = httpx.get('http://localhost:8000/api/devices')
print(f'Status: {r.status_code}')
if r.status_code == 200:
    data = r.json()
    print(f'Total devices: {len(data)}')
    for i, device in enumerate(data[:3]):  # Show first 3
        print(f'  {i+1}. {device["id"]} - {device["name"]} ({device["type"]}) - Status: {device["status"]}')
        print(f'     Battery: {device.get("batteryLevel", "N/A")}%, Signal: {device.get("signalStrength", "N/A")}%')
    print()
else:
    print(f'Error: {r.json()}\n')

# Test 2: GET /api/devices - Verify device statuses
print('2. GET /api/devices - Verify device statuses')
r = httpx.get('http://localhost:8000/api/devices')
if r.status_code == 200:
    data = r.json()
    statuses = set(d["status"] for d in data)
    print(f'Device statuses found: {sorted(statuses)}')
    for status in ["connected", "disconnected", "error"]:
        count = len([d for d in data if d["status"] == status])
        print(f'  - {status}: {count} devices')
    print()
else:
    print(f'Error\n')

# Test 3: GET /api/patients/{id}/devices - Get devices for P001
print('3. GET /api/patients/P001/devices (devices for patient P001)')
r = httpx.get('http://localhost:8000/api/patients/P001/devices')
print(f'Status: {r.status_code}')
if r.status_code == 200:
    data = r.json()
    print(f'Devices for P001: {len(data)}')
    for device in data:
        print(f'  - {device["id"]}: {device["name"]} - Status: {device["status"]}')
    print()
else:
    print(f'Error: {r.json()}\n')

# Test 4: GET /api/patients/{id}/devices - Get devices for P003
print('4. GET /api/patients/P003/devices (devices for patient P003)')
r = httpx.get('http://localhost:8000/api/patients/P003/devices')
print(f'Status: {r.status_code}')
if r.status_code == 200:
    data = r.json()
    print(f'Devices for P003: {len(data)}')
    for device in data:
        print(f'  - {device["id"]}: {device["name"]} - Battery: {device.get("batteryLevel")}%')
    print()
else:
    print(f'Error\n')

# Test 5: GET /api/patients/{id}/devices - 404 for patient with no devices
print('5. GET /api/patients/P999/devices (404 test - non-existent patient)')
r = httpx.get('http://localhost:8000/api/patients/P999/devices')
print(f'Status: {r.status_code}')
if r.status_code == 404:
    error = r.json()
    print(f'Error message: {error["detail"]}')
print()

# Test 6: Full device response format
print('6. Full device response format:')
r = httpx.get('http://localhost:8000/api/devices')
if r.status_code == 200:
    data = r.json()
    if data:
        print(json.dumps(data[0], indent=2))
        print('\nRequired fields present:')
        device = data[0]
        required_fields = ["id", "type", "name", "status", "batteryLevel", "signalStrength", "lastSync", "assignedPatient", "firmware"]
        for field in required_fields:
            print(f'  - {field}: {field in device}')
