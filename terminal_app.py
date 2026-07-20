#!/usr/bin/env python3
"""Launch the local, dependency-light CRE Territory Terminal."""

from __future__ import annotations

import argparse
import json
import mimetypes
import secrets
import threading
import time
import webbrowser
from datetime import date
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlsplit

from engine import EngineError
from terminal_service import TerminalService


PROJECT_ROOT = Path(__file__).resolve().parent
STATIC_ROOT = PROJECT_ROOT / "terminal" / "static"
ASSET_ROOT = PROJECT_ROOT / "assets" / "map"


def _one(query: dict[str, list[str]], key: str, default: str = "") -> str:
    values = query.get(key)
    return values[0] if values else default


class TerminalHTTPServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(
        self,
        address: tuple[str, int],
        service: TerminalService,
        static_root: Path,
    ) -> None:
        super().__init__(address, TerminalRequestHandler)
        self.service = service
        self.static_root = static_root.resolve()
        self.started_monotonic = time.monotonic()
        self.csrf_token = secrets.token_urlsafe(32)


class TerminalRequestHandler(BaseHTTPRequestHandler):
    server: TerminalHTTPServer
    protocol_version = "HTTP/1.1"

    def log_message(self, format: str, *args: Any) -> None:
        return

    def _security_headers(self) -> None:
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; script-src 'self'; style-src 'self'; "
            "img-src 'self' data:; connect-src 'self'; object-src 'none'; base-uri 'none'; "
            "frame-ancestors 'none'",
        )

    def _json(self, payload: Any, status: HTTPStatus = HTTPStatus.OK) -> None:
        body = json.dumps(payload, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode(
            "utf-8"
        )
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self._security_headers()
        self.end_headers()
        self.wfile.write(body)

    def _file(self, path: Path, cache: bool = True) -> None:
        if not path.is_file():
            self._json({"error": "not_found"}, HTTPStatus.NOT_FOUND)
            return
        body = path.read_bytes()
        mime = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", f"{mime}; charset=utf-8" if mime.startswith("text/") or mime.endswith("javascript") else mime)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "public, max-age=3600" if cache else "no-store")
        self._security_headers()
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:  # noqa: N802 - stdlib handler contract
        parsed = urlsplit(self.path)
        query = parse_qs(parsed.query, keep_blank_values=False)
        try:
            if parsed.path == "/api/health":
                self._json(
                    {
                        "status": "ok",
                        "universe_rows": int(len(self.server.service.candidates)),
                        "p_close_stage": self.server.service.config["p_close"]["stage_label"],
                        "uptime_seconds": round(
                            time.monotonic() - self.server.started_monotonic, 3
                        ),
                        "offline_ready": True,
                        "csrf_token": self.server.csrf_token,
                    }
                )
                return
            if parsed.path == "/api/call-list":
                call_list = getattr(self.server.service, "call_list", None)
                if call_list is not None:
                    result = call_list(_one(query, "as_of", date.today().isoformat()))
                else:
                    store = getattr(self.server.service, "event_store", None)
                    if store is None:
                        raise EngineError("Terminal event store is not configured")
                    result = store.call_list(_one(query, "as_of", date.today().isoformat()))
                if result is None:
                    raise EngineError("Terminal event store is not configured")
                self._json(result)
                return
            if parsed.path == "/api/candidates":
                filters: dict[str, Any] = {}
                for key in (
                    "deal_type",
                    "category",
                    "confidence",
                    "verification_grade",
                    "municipality",
                    "bant_stage",
                    "search",
                ):
                    value = _one(query, key)
                    if value:
                        filters[key] = value
                if "has_phone" in query:
                    filters["has_phone"] = _one(query, "has_phone").casefold() in {
                        "1",
                        "true",
                        "yes",
                    }
                self._json(
                    self.server.service.query_candidates(
                        page=int(_one(query, "page", "1")),
                        per_page=int(
                            _one(
                                query,
                                "per_page",
                                str(
                                    self.server.service.config["pagination"][
                                        "default_page_size"
                                    ]
                                ),
                            )
                        ),
                        filters=filters,
                        sort_by=_one(query, "sort_by", "p_close"),
                        sort_direction=_one(query, "sort_direction", "desc"),
                    )
                )
                return
            if parsed.path == "/api/dossier":
                osm_id = _one(query, "osm_id")
                if not osm_id:
                    raise ValueError("osm_id is required")
                self._json(self.server.service.get_dossier(osm_id))
                return
            if parsed.path == "/api/map-points":
                bounds = tuple(
                    float(_one(query, key)) for key in ("south", "west", "north", "east")
                )
                raw_limit = _one(query, "limit")
                self._json(
                    self.server.service.map_points(
                        bounds, limit=int(raw_limit) if raw_limit else None
                    )
                )
                return
            if parsed.path in {"/", "/index.html"}:
                self._file(self.server.static_root / "index.html", cache=False)
                return
            if parsed.path.startswith("/static/"):
                filename = parsed.path.removeprefix("/static/")
                if "/" in filename or "\\" in filename or filename.startswith("."):
                    raise ValueError("invalid static asset path")
                self._file(self.server.static_root / filename)
                return
            asset_map = {
                "/assets/leaflet.js": ASSET_ROOT / "leaflet.js",
                "/assets/leaflet.css": ASSET_ROOT / "leaflet.css",
            }
            if parsed.path in asset_map:
                self._file(asset_map[parsed.path])
                return
            self._json({"error": "not_found"}, HTTPStatus.NOT_FOUND)
        except (ValueError, KeyError, EngineError) as exc:
            self._json(
                {"error": "invalid_request", "detail": str(exc)}, HTTPStatus.BAD_REQUEST
            )
        except (BrokenPipeError, ConnectionResetError):
            return
        except Exception:
            self._json(
                {"error": "internal_error", "detail": "request failed; inspect local server log"},
                HTTPStatus.INTERNAL_SERVER_ERROR,
            )

    def do_POST(self) -> None:  # noqa: N802 - stdlib handler contract
        if self.headers.get("X-CSRF-Token", "") != self.server.csrf_token:
            self._json({"error": "csrf_rejected"}, HTTPStatus.FORBIDDEN)
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if length < 2 or length > 131072:
                raise ValueError("JSON request body must be between 2 bytes and 128 KiB")
            if self.headers.get_content_type() != "application/json":
                raise ValueError("Content-Type must be application/json")
            payload = json.loads(self.rfile.read(length).decode("utf-8"))
            if not isinstance(payload, dict):
                raise ValueError("JSON request body must be an object")
            store = getattr(self.server.service, "event_store", None)
            if store is None:
                raise EngineError("Terminal event store is not configured")
            path = urlsplit(self.path).path
            if path == "/api/actions/checkin":
                result = store.record_checkin(
                    osm_id=str(payload.get("osm_id", "")),
                    representative=str(payload.get("representative", "")),
                    outcome=str(payload.get("outcome", "")),
                    latitude=payload.get("latitude"),
                    longitude=payload.get("longitude"),
                    location_source=str(payload.get("location_source", "gps")),
                )
            elif path == "/api/actions/note":
                result = store.add_location_note(
                    representative=str(payload.get("representative", "")),
                    latitude=float(payload.get("latitude")),
                    longitude=float(payload.get("longitude")),
                    tag=str(payload.get("tag", "")),
                    text=str(payload.get("text", "")),
                )
            elif path == "/api/actions/call":
                result = store.record_call(
                    osm_id=str(payload.get("osm_id", "")),
                    representative=str(payload.get("representative", "")),
                    outcome=str(payload.get("outcome", "")),
                    callback_due=str(payload.get("callback_due", "")),
                    bant=payload.get("bant"),
                )
            else:
                self._json({"error": "not_found"}, HTTPStatus.NOT_FOUND)
                return
            self._json(result, HTTPStatus.CREATED)
        except (ValueError, TypeError, KeyError, EngineError) as exc:
            self._json(
                {"error": "invalid_request", "detail": str(exc)}, HTTPStatus.BAD_REQUEST
            )
        except Exception:
            self._json(
                {"error": "internal_error", "detail": "action failed; inspect local server log"},
                HTTPStatus.INTERNAL_SERVER_ERROR,
            )


def create_server(
    service: TerminalService,
    host: str = "127.0.0.1",
    port: int = 8765,
    static_root: str | Path = STATIC_ROOT,
) -> TerminalHTTPServer:
    root = Path(static_root)
    required = [root / "index.html", root / "styles.css", root / "app.js"]
    missing = [str(path) for path in required if not path.is_file()]
    if missing:
        raise EngineError(f"Terminal static assets are missing: {missing}")
    return TerminalHTTPServer((host, port), service, root)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", default="config_terminal.yaml")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()
    if args.host not in {"127.0.0.1", "localhost", "::1"}:
        raise SystemExit("non-loopback binding is disabled until multi-rep auth is configured")
    try:
        service = TerminalService(args.config)
        server = create_server(service, args.host, args.port)
    except (EngineError, OSError) as exc:
        print(f"TERMINAL FAILED: {exc}")
        return 1
    url = f"http://{args.host}:{server.server_address[1]}"
    print(f"TERMINAL READY {url} rows={len(service.candidates)} stage=HEURISTIC", flush=True)
    if not args.no_browser:
        threading.Timer(0.35, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever(poll_interval=0.2)
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
