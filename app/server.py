import json
import sqlite3
import time
from urllib.parse import parse_qs
from dataclasses import asdict, is_dataclass
from enum import Enum
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from app.core.exceptions import InvalidInquiryInputError
from app.database.connection import (
    count_inquiries,
    dashboard_stats,
    delete_inquiry,
    get_inquiry,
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
MAX_MESSAGE_LENGTH = 10_000


class LeadFlowHTTPServer(ThreadingHTTPServer):
    allow_reuse_address = True
    daemon_threads = True


def json_default(value: Any) -> Any:
    if isinstance(value, Enum):
        return value.value
    if is_dataclass(value):
        return asdict(value)
    if hasattr(value, "__dict__"):
        return vars(value)
    raise TypeError(f"Cannot serialize {type(value).__name__}")


def serialize(value: Any) -> Any:
    if is_dataclass(value):
        return {key: serialize(item) for key, item in asdict(value).items()}
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, dict):
        return {key: serialize(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [serialize(item) for item in value]
    return value


class LeadFlowHandler(BaseHTTPRequestHandler):
    server_version = "LeadFlow/1.0"

    def do_GET(self) -> None:
        parsed_url = urlparse(self.path)
        path = parsed_url.path
        if path in ("/", "/index.html"):
            self._serve_file(STATIC_DIR / "index.html", "text/html; charset=utf-8")
            return
        if path == "/health":
            self._send_json(
                HTTPStatus.OK,
                {"status": "ok", "database": "connected", "inquiries": count_inquiries(), "llm": groq_status()},
            )
            return
        if path == "/api/dashboard":
            stats = dashboard_stats()
            recent = list_inquiries(8)
            for inquiry in recent:
                inquiry["extraction"] = json.loads(inquiry["extraction"])
            self._send_json(HTTPStatus.OK, {**stats, "recent": recent})
            return
        if path == "/api/settings":
            self._send_json(HTTPStatus.OK, groq_status())
            return
        if path == "/api/inquiries":
            query = parse_qs(parsed_url.query)
            try:
                limit = int(query.get("limit", ["50"])[0])
            except ValueError:
                limit = 50
            inquiries = list_inquiries(limit)
            for inquiry in inquiries:
                inquiry["extraction"] = json.loads(inquiry["extraction"])
            self._send_json(
                HTTPStatus.OK,
                {"count": len(inquiries), "inquiries": inquiries},
            )
            return
        if path == "/api/inquiries/export":
            inquiries = list_inquiries(500)
            for inquiry in inquiries:
                inquiry["extraction"] = json.loads(inquiry["extraction"])
            content = json.dumps(inquiries, ensure_ascii=False, indent=2).encode("utf-8")
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Disposition", 'attachment; filename="leadflow-inquiries.json"')
            self.send_header("Content-Length", str(len(content)))
            self.end_headers()
            self.wfile.write(content)
            return
        self._send_json(HTTPStatus.NOT_FOUND, {"error": "Not found"})

    def do_POST(self) -> None:
        path = urlparse(self.path).path
        if path != "/api/extract":
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "Not found"})
            return

        try:
            content_length = int(self.headers.get("Content-Length", "0"))
            if content_length <= 0 or content_length > 100_000:
                raise ValueError("Request body is empty or too large.")
            body = json.loads(self.rfile.read(content_length).decode("utf-8"))
            if not isinstance(body, dict):
                raise InvalidInquiryInputError("Request JSON must be an object.")
            message = body.get("message")
            if not isinstance(message, str):
                raise InvalidInquiryInputError("The message field must be a string.")
            if len(message) > MAX_MESSAGE_LENGTH:
                raise InvalidInquiryInputError(
                    f"Message exceeds the {MAX_MESSAGE_LENGTH:,}-character limit."
                )
            started = time.perf_counter()
            use_llm = body.get("use_llm") is True
            if use_llm:
                try:
                    extraction = extract_with_groq(message)
                    serialized_extraction = extraction
                    extraction_mode = "groq"
                except (LLMConfigurationError, LLMResponseError) as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc), "code": "llm_error"})
                    return
            else:
                extraction = extract_inquiry(message)
                serialized_extraction = serialize(extraction)
                extraction_mode = "deterministic"
            processing_ms = round((time.perf_counter() - started) * 1000)
            inquiry_id = save_inquiry(
                message,
                json.dumps(serialized_extraction, ensure_ascii=False),
                status="success",
                extraction_mode=extraction_mode,
                processing_ms=processing_ms,
            )
            self._send_json(
                HTTPStatus.OK,
                {
                    "inquiry_id": inquiry_id,
                    "original_message": message,
                    "extraction": serialized_extraction,
                    "extraction_mode": extraction_mode,
                    "processing_ms": processing_ms,
                },
            )
        except InvalidInquiryInputError as exc:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
        except (json.JSONDecodeError, UnicodeDecodeError, ValueError) as exc:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
        except sqlite3.Error as exc:
            self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": f"Database error: {exc}"})

    def do_PATCH(self) -> None:
        path = urlparse(self.path).path
        prefix = "/api/inquiries/"
        if not path.startswith(prefix):
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "Not found"})
            return
        try:
            inquiry_id = int(path[len(prefix):])
            content_length = int(self.headers.get("Content-Length", "0"))
            body = json.loads(self.rfile.read(content_length).decode("utf-8"))
            message = body.get("original_message")
            extraction = body.get("extraction")
            if not isinstance(message, str) or not isinstance(extraction, dict):
                raise ValueError("original_message and extraction are required.")
            updated = update_inquiry(
                inquiry_id,
                message,
                json.dumps(extraction, ensure_ascii=False),
            )
            if not updated:
                self._send_json(HTTPStatus.NOT_FOUND, {"error": "Inquiry not found"})
                return
            self._send_json(HTTPStatus.OK, {"updated": True, "id": inquiry_id})
        except (json.JSONDecodeError, UnicodeDecodeError, ValueError) as exc:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})

    def do_DELETE(self) -> None:
        path = urlparse(self.path).path
        prefix = "/api/inquiries/"
        if not path.startswith(prefix):
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "Not found"})
            return
        try:
            inquiry_id = int(path[len(prefix):])
        except ValueError:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Invalid inquiry ID"})
            return
        if delete_inquiry(inquiry_id):
            self._send_json(HTTPStatus.OK, {"deleted": True, "id": inquiry_id})
        else:
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "Inquiry not found"})

    def _serve_file(self, path: Path, content_type: str) -> None:
        try:
            content = path.read_bytes()
        except FileNotFoundError:
            self.send_error(HTTPStatus.NOT_FOUND)
            return
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self.wfile.write(content)

    def _send_json(self, status: HTTPStatus, payload: Any) -> None:
        content = json.dumps(payload, ensure_ascii=False, default=json_default).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(content)

    def log_message(self, format: str, *args: Any) -> None:
        print(f"[LeadFlow] {format % args}")


def run_server(host: str = "127.0.0.1", port: int = 8765) -> None:
    database_path = initialize_database()
    print(f"Database initialized at {database_path}")
    try:
        server = LeadFlowHTTPServer((host, port), LeadFlowHandler)
    except OSError as exc:
        print(
            f"\nCould not start LeadFlow on http://{host}:{port}: {exc}\n"
            "Another process may be using the port. Stop it and try again."
        )
        raise
    print(f"\nLeadFlow is running at http://{host}:{port}")
    print("Open that address in your browser.")
    print("Press Ctrl+C to stop.\n")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping LeadFlow.")
    finally:
        server.server_close()

