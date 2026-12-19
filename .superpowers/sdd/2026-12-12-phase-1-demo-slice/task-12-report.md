# Task 12 report: Portable dev runner

Built: root package.json (setup, dev, dev:api, dev:web, test, test:api, test:web; concurrently devDependency, package-lock.json), full .env.example, README Prerequisites/Setup/Run/Test/Running on another computer/Privacy sections, test_env_example_lists_every_setting.

RED: `uv run pytest tests/test_env_example.py` -> 1 failed (assertion listing missing settings). GREEN after .env.example rewrite; full suite 160 passed, `mypy --strict app` clean.

Script choices: dev:api is `uv --directory backend run python -m app` (no cd chaining; Windows safe). test = `npm run test:api && npm run test:web`. dev:web not run (frontend/ arrives in Task 14).

Step 2 verification:
- `npm run dev:api` in background; `curl http://localhost:8000/api/health` -> {"status":"ok","demo_mode":true}
- `curl http://192.0.2.2:8000/api/health` (hostname -I) -> {"status":"ok","demo_mode":true}; uvicorn log showed "Uvicorn running on http://0.0.0.0:8000" and requests from 127.0.0.1 and 192.0.2.2.
- Stopped by PID (uv wrapper 9242 and its python child 9245); confirmed server down.

Concerns: none. Note the test regex also accepts commented-out `# NAME=` lines. Phase 2 vars (PLANNER_MODEL etc.) are not Settings fields yet (extra="ignore").
