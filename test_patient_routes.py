import httpx
import json

print('=== Testing Patient Routes ===\n')

# Test 1: GET /api/patients
print('1. GET /api/patients')
r = httpx.get('http://localhost:8000/api/patients')
print(f'Status: {r.status_code}')
data = r.json()
print(f'Patients count: {len(data["patients"])}')
print(f'First patient: {data["patients"][0]["name"]} (ID: {data["patients"][0]["id"]})\n')

# Test 2: GET /api/patients/P001
print('2. GET /api/patients/P001')
r = httpx.get('http://localhost:8000/api/patients/P001')
print(f'Status: {r.status_code}')
data = r.json()
print(f'Name: {data["name"]}')
print(f'Status: {data["status"]}')
print(f'Condition: {data["condition"]}')
print(f'Assigned Doctor: {data["assignedDoctorName"]}\n')

# Test 3: GET /api/patients/summary
print('3. GET /api/patients/summary')
r = httpx.get('http://localhost:8000/api/patients/summary')
print(f'Status: {r.status_code}')
data = r.json()
print(f'Total: {data["total"]}, Critical: {data["critical"]}, Warning: {data["warning"]}, Normal: {data["normal"]}')
