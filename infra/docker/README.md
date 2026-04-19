# Docker

**What to do here**

- Add `Dockerfile.api` and `Dockerfile.worker` (or a single multi-target Dockerfile).
- Add `docker-compose.dev.yml` that builds `context: ../..` with Dockerfile paths under this folder.

Until files exist, run the API locally with:

```powershell
cd path\to\medical_d2
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
$env:PYTHONPATH = "src"
uvicorn d2.api.app:app --reload --port 8000
```
