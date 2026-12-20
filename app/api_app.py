import json
import os
import time
from collections import defaultdict, deque
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse, JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field

from app.database.connection import (
    count_inquiries,
    dashboard_stats,
    delete_inquiry,
    initialize_database,
    list_inquiries,
    save_inquiry,
    update_inquiry,
)
from app.services.extraction_service import extract_inquiry
from app.services.llm_service import (
    LLMConfigurationError,
    LLMResponseError,
    extract_with_groq,
    groq_status,
)


STATIC_DIR = Path(__file__).with_name("static")


def load_local_env() -> None:
    env_path = Path(__file__).resolve().parents[1] / ".env"
    if not env_path.exists():
        return
    for raw in env_path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


load_local_env()
initialize_database()

API_TOKEN = os.getenv("LEADFLOW_API_TOKEN", "").strip()
if not API_TOKEN:
    raise RuntimeError("LEADFLOW_API_TOKEN is required")
MAX_MESSAGE_LENGTH = int(os.getenv("LEADFLOW_MAX_MESSAGE_LENGTH", "10000"))
RATE_LIMIT_REQUESTS = int(os.getenv("LEADFLOW_RATE_LIMIT_REQUESTS", "60"))
RATE_LIMIT_WINDOW_SECONDS = int(os.getenv("LEADFLOW_RATE_LIMIT_WINDOW_SECONDS", "60"))

app = FastAPI(title="LeadFlow Intelligence", version="2.0")
security = HTTPBearer(auto_error=False)

request_windows: dict[str, deque[float]] = defaultdict(deque)


@app.middleware("http")
async def rate_limit_middleware(request: Request, call_next):
    if request.url.path.startswith("/api/"):
        key = request.client.host if request.client else "unknown"
        now = time.monotonic()
        window = request_windows[key]
        while window and now - window[0] > RATE_LIMIT_WINDOW_SECONDS:
            window.popleft()
        if len(window) >= RATE_LIMIT_REQUESTS:
            return JSONResponse(
                status_code=429,
                content={"error": "Rate limit exceeded. Try again shortly."},
                headers={"Retry-After": str(RATE_LIMIT_WINDOW_SECONDS)},
            )
        window.append(now)
    return await call_next(request)


def require_auth(credentials: HTTPAuthorizationCredentials | None = Depends(security)) -> None:
    if not credentials or credentials.scheme.lower() != "bearer" or credentials.credentials != API_TOKEN:
        raise HTTPException(status_code=401, detail="Authentication required.")


class LoginRequest(BaseModel):
    token: str


class ExtractRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=MAX_MESSAGE_LENGTH)
    use_llm: bool = False


class UpdateInquiryRequest(BaseModel):
    original_message: str = Field(..., min_length=1, max_length=MAX_MESSAGE_LENGTH)
    extraction: dict


def serialize(value):
    if hasattr(value, "__dataclass_fields__"):
        from dataclasses import asdict

        return serialize(asdict(value))
    if hasattr(value, "value") and value.__class__.__name__ in ("Provenance",):
        return value.value
    if isinstance(value, dict):
        return {key: serialize(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [serialize(item) for item in value]
    if hasattr(value, "to_dict"):
        return serialize(value.to_dict())
    return value


@app.get("/", include_in_schema=False)
def index():
    return FileResponse(STATIC_DIR / "index.html")


@app.post("/api/login")
def login(payload: LoginRequest):
    if payload.token != API_TOKEN:
        raise HTTPException(status_code=401, detail="Invalid access token.")
    return {"authenticated": True}


@app.get("/health")
def health():
    return {
        "status": "ok",
        "database": "connected",
        "inquiries": count_inquiries(),
        "llm": groq_status(),
        "auth": "enabled",
    }


@app.get("/api/dashboard", dependencies=[Depends(require_auth)])
def dashboard():
    recent = list_inquiries(8)
    for inquiry in recent:
        inquiry["extraction"] = json.loads(inquiry["extraction"])
    return {**dashboard_stats(), "recent": recent}


@app.get("/api/settings", dependencies=[Depends(require_auth)])
def settings():
    return groq_status()


@app.get("/api/inquiries", dependencies=[Depends(require_auth)])
def inquiries(limit: int = 50):
    limit = max(1, min(limit, 500))
    rows = list_inquiries(limit)
    for inquiry in rows:
        inquiry["extraction"] = json.loads(inquiry["extraction"])
    return {"count": len(rows), "inquiries": rows}


@app.post("/api/extract", dependencies=[Depends(require_auth)])
def extract(payload: ExtractRequest):
    started = time.perf_counter()
    try:
        if payload.use_llm:
            extraction = extract_with_groq(payload.message)
            mode = "groq"
        else:
            extraction = serialize(extract_inquiry(payload.message))
            mode = "deterministic"
    except (LLMConfigurationError, LLMResponseError) as exc:
        save_inquiry(payload.message, "{}", status="failed", extraction_mode="groq", processing_ms=0)
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except Exception as exc:
        save_inquiry(payload.message, "{}", status="failed", extraction_mode="deterministic", processing_ms=0)
        raise HTTPException(status_code=422, detail=f"Extraction failed: {exc}") from exc

    processing_ms = round((time.perf_counter() - started) * 1000)
    inquiry_id = save_inquiry(
        payload.message,
        json.dumps(extraction, ensure_ascii=False),
        status="success",
        extraction_mode=mode,
        processing_ms=processing_ms,
    )
    return {
        "inquiry_id": inquiry_id,
        "original_message": payload.message,
        "extraction": extraction,
        "extraction_mode": mode,
        "processing_ms": processing_ms,
    }


@app.patch("/api/inquiries/{inquiry_id}", dependencies=[Depends(require_auth)])
def update(inquiry_id: int, payload: UpdateInquiryRequest):
    updated = update_inquiry(
        inquiry_id,
        payload.original_message,
        json.dumps(payload.extraction, ensure_ascii=False),
    )
    if not updated:
        raise HTTPException(status_code=404, detail="Inquiry not found.")
    return {"updated": True, "id": inquiry_id}


@app.delete("/api/inquiries/{inquiry_id}", dependencies=[Depends(require_auth)])
def delete(inquiry_id: int):
    if not delete_inquiry(inquiry_id):
        raise HTTPException(status_code=404, detail="Inquiry not found.")
    return {"deleted": True, "id": inquiry_id}


@app.get("/api/inquiries/export", dependencies=[Depends(require_auth)])
def export_inquiries():
    rows = list_inquiries(500)
    for inquiry in rows:
        inquiry["extraction"] = json.loads(inquiry["extraction"])
    content = json.dumps(rows, ensure_ascii=False, indent=2)
    return Response(
        content=content,
        media_type="application/json",
        headers={"Content-Disposition": 'attachment; filename="leadflow-inquiries.json"'},
    )
