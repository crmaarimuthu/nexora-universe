# ✦ NEXORA Universe

A persistent, locally hosted multi-agent **virtual society simulation** with a responsive 3D dashboard.

## What exists in the foundation

- Python 3.11+ simulation engine and SQLite persistence.
- Six fictional citizen personas, plus the ability to add more (up to 24).
- World ticks, movements, event history, energy levels, and simulated conversations.
- Interactive Three.js virtual district with orbit controls, citizen selection, buildings and a central plaza.
- Browser dashboard, citizen messaging, pause/resume/manual-advance and world chronicle.
- Optional locally served Ollama-assisted visitor chat (disabled by default).
- Docker Compose packaging, unit tests and GitHub Actions CI.

**Important:** The citizens are fictional simulations, **not conscious beings**. This first release does not implement fully autonomous planning agents, romance/family systems, a complex economy, self-training AI, secure public logins or hosted 24/7 deployment.

## Start locally

Requires Python 3.11 or newer. The backend uses no third-party Python packages.

1. Clone the repository.
2. Open a terminal in the cloned folder.
3. Run: python app.py
4. Open: http://127.0.0.1:8765

On Windows you can use: py app.py

The dashboard loads Three.js and fonts through public CDNs, so browser internet access is needed for the 3D scene. The simulation stores its history in data/nexora.db. To stop, press Ctrl+C in the server terminal.

## Run tests

Run: python -m unittest discover -s tests -v

Run: python -m compileall -q app.py tests

GitHub Actions tests Python compilation, six unit cases and the HTTP health/state endpoints.

## Container deployment (localhost only)

1. Copy .env.example to .env.
2. Replace NEXORA_ADMIN_TOKEN with a cryptographically random secret.
3. Run: docker compose up --build -d
4. Open: http://127.0.0.1:8765

The container only exposes localhost and uses a persistent Docker volume. Writes require an admin token. The current prototype does not have a sign-in UI; while viewing the dashboard locally, set it using the browser developer console with:

sessionStorage.setItem("nexora-admin-token", "YOUR_SECRET_FROM_DOT_ENV")

The token stays in that browser tab's session storage and is sent as an X-Admin-Token header for mutations.

**Do not publish this prototype to the public internet**. Use an authenticated HTTPS reverse proxy and add proper identity management, rate limiting and observability first. The token is deliberately required for non-loopback bind; secret-less loopback execution is for local prototyping.

Stop containers: docker compose down

Delete volumes ONLY if you intentionally want to erase the simulation history: docker compose down -v

## Optional local Ollama text generation

Without a model, replies use prewritten scripted dialogue. To enable local text generation, install Ollama, start its service and pull a supported model. Then set NEXORA_OLLAMA_MODEL to the installed model name before starting app.py. Default endpoint: http://127.0.0.1:11434/api/generate.

This only changes replies to human visitors. Automated inter-agent conversations are still scripted, not real multi-agent reasoning. Model requests time out and fall back to built-in scripted replies.

## Project structure

| File | Role |
| --- | --- |
| app.py | SQLite world model, simulation loop, APIs and optional local model support |
| static/index.html | Dashboard layout |
| static/style.css | Responsive visuals |
| static/app.js | Three.js scene and browser controls |
| tests/test_universe.py | State, persistence, controls, communication, validation |
| .github/workflows/ci.yml | Automated checks |
| Dockerfile, compose.yml | Container build and local runtime |

## API

GET /api/health — health status

GET /api/state — world snapshot, citizens, events and conversation messages

POST /api/control — JSON action: pause, resume or tick

POST /api/agents — JSON name, role and bio

POST /api/chat — JSON agent_id and message

Write requests require an X-Admin-Token header when NEXORA_ADMIN_TOKEN is configured. The default server host is 127.0.0.1.

## Future roadmap

1. Configurable cognitive agents with safe planning, budgets and permissions.
2. Durable per-agent memory and constrained agent-to-agent LLM conversations.
3. Fictional relationship/family simulation and social graph.
4. Expanded 3D city, buildings, world editing and resource economy.
5. Proper authentication, backup, monitoring and secure managed hosting.

License: to be determined by the repository owner.
