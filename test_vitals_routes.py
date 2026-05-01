import httpx
import json

print('=== Testing Vitals Routes ===\n')

# Test 1: GET /api/patients/{id}/vitals - Latest vital
print('1. GET /api/patients/P001/vitals (latest vital)')
r = httpx.get('http://localhost:8000/api/patients/P001/vitals')
print(f'Status: {r.status_code}')
if r.status_code == 200:
    data = r.json()
    print(f'Patient: {data["patientId"]}, Device: {data["deviceId"]}')
    print(f'Temp: {data["temperature"]}°C, SpO2: {data["spo2"]}%, HR: {data["pulse_rate"]} bpm')
    print(f'Status: {data["status"]}, Trend: {data["trend"]}\n')
else:
    print(f'Error: {r.json()}\n')

# Test 2: GET /api/patients/{id}/vitals/history - History for 24 hours
print('2. GET /api/patients/P001/vitals/history?hours=24')
r = httpx.get('http://localhost:8000/api/patients/P001/vitals/history?hours=24')
print(f'Status: {r.status_code}')
if r.status_code == 200:
    data = r.json()
    print(f'Vitals count: {len(data)}')
    for i, vital in enumerate(data[:3]):  # Show first 3
        print(f'  {i+1}. Temp: {vital["temperature"]}°C, SpO2: {vital["spo2"]}%, Status: {vital["status"]}')
    print()
else:
    print(f'Error: {r.json()}\n')

# Test 3: GET /api/patients/{id}/vitals/history - History for 1 hour
print('3. GET /api/patients/P003/vitals/history?hours=1')
r = httpx.get('http://localhost:8000/api/patients/P003/vitals/history?hours=1')
print(f'Status: {r.status_code}')
if r.status_code == 200:
    data = r.json()
    print(f'Vitals in last 1 hour: {len(data)}')
    for vital in data:
        print(f'  - Device: {vital["deviceId"]}, Temp: {vital["temperature"]}°C, Status: {vital["status"]}')
    print()
else:
    print(f'Error: {r.json()}\n')

# Test 4: Error case - Patient with no vitals
print('4. GET /api/patients/P999/vitals (non-existent patient)')
r = httpx.get('http://localhost:8000/api/patients/P999/vitals')
print(f'Status: {r.status_code}')
print(f'Error: {r.json()["detail"]}\n')

# Test 5: Full response format check
print('5. Full vital reading response (P002) - verify field names:')
r = httpx.get('http://localhost:8000/api/patients/P002/vitals')
if r.status_code == 200:
    data = r.json()
    print(json.dumps(data, indent=2))
    print('\nField name verification:')
    print(f'  - "pulse_rate" present: {"pulse_rate" in data}')
    print(f'  - "motion_data" present: {"motion_data" in data}')
    print(f'  - "patientId" present: {"patientId" in data}')
    print(f'  - "deviceId" present: {"deviceId" in data}')
