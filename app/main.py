import os

import uvicorn


def main() -> None:
    host = os.getenv("LEADFLOW_HOST", "127.0.0.1")
    try:
        port = int(os.getenv("PORT", os.getenv("LEADFLOW_PORT", "8765")))
    except ValueError as exc:
        raise SystemExit("PORT/LEADFLOW_PORT must be an integer.") from exc
    uvicorn.run("app.api_app:app", host=host, port=port, proxy_headers=True)


if __name__ == "__main__":
    main()