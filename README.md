# LeadFlow

## Current production-readiness status

LeadFlow is now a FastAPI/Uvicorn application with bearer-token access, request limits, Docker support,
SQLite persistence, normalized customer/lead tables, failed extraction records, JSON export, and an
evaluation fixture. It is suitable for a portfolio MVP/demo and controlled internal use. It is not
claimed to be a secure multi-user enterprise system:

- SQLite is retained intentionally for a simple single-instance deployment; a managed relational
  database should replace it for concurrent public production traffic.
- Authentication is one shared application token, not user accounts/roles.
- Groq integration is prepared but cannot be claimed verified until a real account key is supplied
  and a live request succeeds.
- Extraction metrics below are from a small fixture, not a statistically representative benchmark.

## Architecture

- FastAPI/Uvicorn ASGI application: `app/api_app.py`
- Deterministic and optional Groq extraction
- SQLite inquiry/customer/lead records
- Bearer-token application access
- In-memory per-client request limiting
- Static dashboard in `app/static/index.html`
- Docker/volume deployment

LeadFlow is a local/ container-deployable customer inquiry intelligence application with deterministic
extraction, optional Groq LLM extraction, SQLite persistence, dashboard metrics, inquiry editing,
deletion, and JSON export.

## Provider comparison and choice

For the initial integration, Groq is the selected provider because it exposes an OpenAI-compatible
official API and developer/API console. Google Gemini also offers developer access, but provider
availability, models, account eligibility, and limits vary by region/account. This project should
not claim "unlimited free" usage; Groq account limits and model availability must be checked in the
current Groq console.

Official references:

- Groq OpenAI compatibility: <https://console.groq.com/docs/openai>
- Groq rate limits: <https://console.groq.com/docs/rate-limits>
- Groq API keys: <https://console.groq.com/keys>

An API key is not included. Configure:

```dotenv
GROQ_API_KEY=your_key_here
GROQ_MODEL=llama-3.3-70b-versatile
```

The server exposes configuration state but never exposes the key. Restart after changing `.env`.
Groq connectivity can only be confirmed after you provide a valid key and run an extraction with
"Use configured LLM extraction."


LeadFlow is a local inquiry-processing application. It converts customer messages into structured
fields using deterministic, rule-based Python extraction and stores every successfully processed
inquiry in SQLite.

This project is an assignment-stage application: it does **not** use an LLM or require a database
server. FastAPI, cloud credentials, Docker, and API keys are not required for the current workflow.

## Features

- Browser-based manual inquiry entry
- Complete, incomplete, and messy-message examples
- Deterministic extraction of customer, company, service, budget, urgency, and intent fields
- Explicit, inferred, and unknown field provenance
- Invalid-email issue reporting and multi-phone extraction
- SQLite persistence under `data/leadflow.db`
- Saved inquiry history in the GUI
- JSON extraction and inquiry-history endpoints
- Focused unit tests

## Project structure

```text
leadflow/
├── app/
│   ├── main.py                 # Application entry point
│   ├── server.py               # Built-in HTTP server and API routes
│   ├── static/index.html       # Browser GUI
│   ├── core/                   # Shared exceptions
│   ├── database/               # SQLite initialization and data access
│   ├── models/                 # Extraction dataclasses
│   ├── services/               # Rule-based inquiry extraction
│   └── processing/             # Future processing modules
├── data/
│   ├── leadflow.db             # Created automatically; ignored by Git
│   └── sample_inquiries.json
├── tests/unit/
├── .gitignore
├── requirements.txt
└── README.md
```

The directories in the initial scaffold that are not referenced above may contain placeholders for
future phases.

## Requirements

- Windows 10/11
- Python 3.10 or newer
- A modern browser
- No external Python packages are required to run the current GUI

SQLite is included with standard Python installations. `requirements.txt` is used for development
dependencies; pytest is optional for the unittest suite.

## Quick start

Open PowerShell or the VS Code terminal at the repository root:

```powershell
cd "C:\Users\A-plus store\OneDrive\Desktop\Coding\CS50 AI\leadflow"
```

On Windows, the simplest option is the included launcher:

```text
run_leadflow.bat
```

You can double-click [run_leadflow.bat](/C:/Users/A-plus%20store/OneDrive/Desktop/Coding/CS50%20AI/leadflow/run_leadflow.bat),
or run it from the terminal:

```powershell
.\run_leadflow.bat
```

Start the application:

```powershell
py -3 -m app.main
```

If `py` is unavailable or the project is running on a system without the Windows launcher:

```powershell
python -m app.main
```

When startup succeeds, the terminal prints:

```text
LeadFlow is running at http://127.0.0.1:8765
Database initialized at C:\...\leadflow\data\leadflow.db
```

Open <http://127.0.0.1:8765> in a browser.

> Use module mode (`-m app.main`) rather than `py -3 app\main.py`. Module mode makes project imports
> resolve correctly from the repository root.

Stop the server with `Ctrl+C`.

## Using the GUI

1. Enter or paste a customer inquiry.
2. Optionally choose one of the **Complete**, **Incomplete**, or **Messy** examples.
3. Select **Extract inquiry**.
4. Review the structured field cards and provenance badges.
5. Open **Saved inquiries** to review recent database records.
6. Expand **View raw JSON** for the complete extraction response.

Successful requests are saved automatically. Invalid or empty messages are rejected and are not
saved.

## Database

The default SQLite file is:

```text
data\leadflow.db
```

It is created automatically on server startup. The database is intentionally ignored by Git:

```text
*.db
*.db-shm
*.db-wal
```

Delete `data\leadflow.db` to reset all saved inquiries. The server recreates the schema on the next
startup.

Current schema:

| Column | Type | Purpose |
|---|---|---|
| `id` | INTEGER | Auto-incrementing inquiry ID |
| `original_message` | TEXT | Submitted customer message |
| `extraction_json` | TEXT | Structured extraction response |
| `created_at` | TEXT | UTC ISO-style creation timestamp |

An index is maintained on `created_at` for recent-record queries.

## API

### Health

```text
GET /health
```

Example response:

```json
{
  "status": "ok",
  "database": "connected",
  "inquiries": 12
}
```

### Extract and save an inquiry

```text
POST /api/extract
Content-Type: application/json
```

Example:

```powershell
$body = @{
  message = "My name is Ahmed Hassan. I need an AI chatbot. My budget is `$500 monthly."
} | ConvertTo-Json

Invoke-RestMethod `
  -Uri "http://127.0.0.1:8765/api/extract" `
  -Method Post `
  -ContentType "application/json" `
  -Body $body
```

Successful responses include `inquiry_id`, the original message, and the structured extraction.

### List saved inquiries

```text
GET /api/inquiries?limit=50
```

The limit is accepted in the range 1–500 and defaults to 50.

## Run extraction directly

The extraction core can be used without the server:

```python
from app.services.extraction_service import extract_inquiry

result = extract_inquiry(
    "My name is Ahmed Hassan. I need a CRM. Call 01012345678."
)
print(result)
```

This direct API does not write to SQLite; only server extraction requests are persisted.

## Tests

Run the unit suite:

```powershell
py -3 -m unittest discover -s tests/unit -p "test_*.py" -v
```

Or:

```powershell
python -m unittest discover -s tests/unit -p "test_*.py" -v
```

The tests cover complete, incomplete, ambiguous, messy, invalid-email, multi-phone, and invalid-input
cases.

Run the small labeled deterministic extraction fixture:

```powershell
py -3 tests/evaluate_extraction.py
```

The checked-in fixture is intentionally small and should be reported as a fixture smoke metric, not
as a production benchmark. Do not claim the project's accuracy is 100% based on this sample.

Run pytest API tests:

```powershell
py -3 -m pytest tests/unit/test_api.py tests/unit/test_database.py tests/unit/test_inquiry_extraction.py -q
```

## Troubleshooting

### `No module named app`

Run from the repository root and use module mode:

```powershell
cd "C:\Users\A-plus store\OneDrive\Desktop\Coding\CS50 AI\leadflow"
py -3 -m app.main
```

### `python` opens Microsoft Store or is not recognized

Use `py -3`, or install Python and enable its launcher. Verify the launcher:

```powershell
py -3 --version
```

### Port 8765 is already in use

The server now sets the socket's address-reuse option and reports a startup error instead of silently
appearing to run on the wrong process. If 8765 is occupied, stop the process that owns it from
PowerShell:

```powershell
Get-NetTCPConnection -LocalPort 8765 -State Listen |
  Select-Object -ExpandProperty OwningProcess
```

Then stop that specific PID (example only):

```powershell
Stop-Process -Id <PID>
```

Do not guess or stop unrelated Python processes. Start LeadFlow again afterward.

### Database permission or lock errors

Ensure the project folder is writable and close another LeadFlow process that may hold the database
open. The application creates `data\` automatically.

## Current scope

This assignment-stage release includes deterministic extraction and SQLite persistence. The roadmap
items not yet implemented include customer/lead normalization, authentication, role-based
authorization, FastAPI/OpenAPI integration, LLM-assisted extraction, lead scoring, audit logs,
database migrations, and deployment.

## Deployment

### Important: SQLite and containers

The app is deployable as a small demo, but its built-in Python HTTP server is not the same as a
production WSGI/ASGI deployment. It should not be exposed as a high-traffic or security-sensitive
service without adding authentication, TLS termination, a production web server, and a managed
database.

SQLite also requires persistent storage. A container or platform can recreate its filesystem on
redeploy. Mount `/app/data` to a persistent volume/disk and keep `leadflow.db` there.

### Docker (local or self-hosted)

Build and run the included container:

```powershell
docker build -t leadflow .
docker run --rm -p 8765:8765 -v leadflow-data:/app/data leadflow
```

Open <http://localhost:8765>.

Docker Desktop must be running. The named volume `leadflow-data` persists SQLite records between
container runs.

For a PaaS, set:

| Variable | Value |
|---|---|
| `LEADFLOW_HOST` | `0.0.0.0` |
| `PORT` | Platform-assigned port (usually injected automatically) |

Do not set `PORT` to a fixed value unless the platform requires it.

### Render, Railway, or similar Docker platforms

1. Push the project to GitHub.
2. Create a new web service and select Docker deployment.
3. Select this repository and Dockerfile.
4. Set `LEADFLOW_HOST=0.0.0.0`.
5. Use the platform-assigned `PORT`; do not override it unless documented by the platform.
6. Add persistent disk/storage mounted at `/app/data`.
7. Deploy and open the generated HTTPS URL.

Render/Railway plans, disk support, free-tier limits, and pricing change frequently. Configure
persistent disk/storage according to the provider's current documentation.

### Pre-deployment checklist

- [ ] Persistent volume mounted at `/app/data`
- [ ] Container listens on `0.0.0.0`
- [ ] Platform-provided `PORT` is honored
- [ ] Database backup/export procedure exists
- [ ] Authentication is added before exposing private inquiries
- [ ] HTTPS is provided by the platform or reverse proxy
- [ ] Logs and health checks are configured

This project does not yet have authentication or authorization. Deploying it publicly exposes entered
messages and saved inquiry history.
