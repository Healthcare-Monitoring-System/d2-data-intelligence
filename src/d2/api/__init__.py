"""
HTTP API for D3 (dashboards) and internal services.

Run locally:
  set PYTHONPATH=src
  uvicorn d2.api.app:app --reload --host 0.0.0.0 --port 8000

Or after editable install:
  pip install -e .
  uvicorn d2.api.app:app --reload
"""
