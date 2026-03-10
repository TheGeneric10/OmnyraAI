#!/usr/bin/env python3
"""OmnyraAI basic web server (v0.26.0)."""

from __future__ import annotations

import importlib
import importlib.util
import json
import math
from dataclasses import dataclass
from datetime import datetime, timezone
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

HAS_NUMPY = importlib.util.find_spec("numpy") is not None

if HAS_NUMPY:
    np = importlib.import_module("numpy")
else:

    class _NumpyFallback:
        @staticmethod
        def add(a: float, b: float) -> float:
            return a + b

        @staticmethod
        def subtract(a: float, b: float) -> float:
            return a - b

        @staticmethod
        def multiply(a: float, b: float) -> float:
            return a * b

        @staticmethod
        def divide(a: float, b: float) -> float:
            return a / b

        @staticmethod
        def power(a: float, b: float) -> float:
            return a**b

        @staticmethod
        def sqrt(a: float) -> float:
            return math.sqrt(a)

        @staticmethod
        def sin(a: float) -> float:
            return math.sin(a)

        @staticmethod
        def cos(a: float) -> float:
            return math.cos(a)

    np = _NumpyFallback()

APP_NAME = "OmnyraAI"
APP_VERSION = "0.26.0"
HOST = "0.0.0.0"
PORT = 8000
MAX_HISTORY = 100


@dataclass
class ChatMessage:
    role: str
    text: str
    timestamp: str


CHAT_HISTORY: list[ChatMessage] = []


def _now_iso() -> str:
    return datetime.now(tz=timezone.utc).isoformat()


def _add_history(role: str, text: str) -> None:
    CHAT_HISTORY.append(ChatMessage(role=role, text=text, timestamp=_now_iso()))
    if len(CHAT_HISTORY) > MAX_HISTORY:
        del CHAT_HISTORY[: len(CHAT_HISTORY) - MAX_HISTORY]


def _parse_math_command(message: str) -> str | None:
    if not message.lower().startswith("calc:"):
        return None

    payload = message.split(":", 1)[1].strip()
    if not payload:
        return "Usage: calc: <operation> <numbers...>. Example: calc: add 2 3"

    parts = payload.split()
    op = parts[0].lower()

    if op in {"sqrt", "sin", "cos"} and len(parts) != 2:
        return f"Operation '{op}' expects exactly one number."
    if op in {"add", "sub", "mul", "div", "pow"} and len(parts) != 3:
        return f"Operation '{op}' expects exactly two numbers."

    try:
        nums = [float(x) for x in parts[1:]]
    except ValueError:
        return "Invalid numeric input. Use numbers only."

    try:
        if op == "add":
            result = np.add(nums[0], nums[1])
        elif op == "sub":
            result = np.subtract(nums[0], nums[1])
        elif op == "mul":
            result = np.multiply(nums[0], nums[1])
        elif op == "div":
            if math.isclose(nums[1], 0.0):
                return "Division by zero is not allowed."
            result = np.divide(nums[0], nums[1])
        elif op == "pow":
            result = np.power(nums[0], nums[1])
        elif op == "sqrt":
            if nums[0] < 0:
                return "Square root of a negative number is not supported in this mode."
            result = np.sqrt(nums[0])
        elif op == "sin":
            result = np.sin(nums[0])
        elif op == "cos":
            result = np.cos(nums[0])
        else:
            return "Unknown operation. Use one of: add, sub, mul, div, pow, sqrt, sin, cos."
    except Exception as exc:
        return f"Math error: {exc}"

    return f"Result: {float(result):.10g}"


def _generate_reply(message: str) -> str:
    math_response = _parse_math_command(message)
    if math_response is not None:
        return math_response

    lowered = message.strip().lower()
    if lowered in {"help", "commands", "?"}:
        return (
            "Commands: help, version, history, calc: <op> <numbers>. "
            "Example: calc: mul 6 7"
        )
    if lowered == "version":
        numpy_state = "enabled" if HAS_NUMPY else "fallback-math"
        return f"{APP_NAME} version {APP_VERSION} ({numpy_state})"
    if lowered == "history":
        if not CHAT_HISTORY:
            return "No chat history yet."
        recent = CHAT_HISTORY[-5:]
        lines = [f"{msg.role}: {msg.text}" for msg in recent]
        return "Recent messages:\n" + "\n".join(lines)

    return (
        "Basic chat online. Type 'help' for commands or use 'calc:' for NumPy math operations. "
        f"You said: {message}"
    )


class OmnyraHandler(BaseHTTPRequestHandler):
    def _json_response(self, payload: dict[str, Any], status: HTTPStatus = HTTPStatus.OK) -> None:
        encoded = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(encoded)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(encoded)

    def do_GET(self) -> None:  # noqa: N802
        if self.path in {"/", "/index.html"}:
            index_path = Path(__file__).with_name("index.html")
            if not index_path.exists():
                self.send_error(HTTPStatus.NOT_FOUND, "index.html not found")
                return
            content = index_path.read_bytes()
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(content)))
            self.end_headers()
            self.wfile.write(content)
            return

        if self.path == "/api/version":
            self._json_response({"name": APP_NAME, "version": APP_VERSION, "numpy": HAS_NUMPY})
            return

        if self.path == "/api/history":
            self._json_response(
                {
                    "messages": [
                        {"role": msg.role, "text": msg.text, "timestamp": msg.timestamp}
                        for msg in CHAT_HISTORY
                    ]
                }
            )
            return

        self.send_error(HTTPStatus.NOT_FOUND, "Not found")

    def do_POST(self) -> None:  # noqa: N802
        if self.path != "/api/chat":
            self.send_error(HTTPStatus.NOT_FOUND, "Not found")
            return

        length_header = self.headers.get("Content-Length")
        if not length_header:
            self._json_response({"error": "Missing Content-Length"}, status=HTTPStatus.BAD_REQUEST)
            return

        try:
            length = int(length_header)
        except ValueError:
            self._json_response(
                {"error": "Invalid Content-Length"}, status=HTTPStatus.BAD_REQUEST
            )
            return

        raw = self.rfile.read(length)
        try:
            payload = json.loads(raw)
        except json.JSONDecodeError:
            self._json_response({"error": "Invalid JSON body"}, status=HTTPStatus.BAD_REQUEST)
            return

        message = payload.get("message")
        if not isinstance(message, str) or not message.strip():
            self._json_response(
                {"error": "'message' must be a non-empty string"},
                status=HTTPStatus.BAD_REQUEST,
            )
            return

        clean_message = message.strip()
        _add_history("user", clean_message)
        reply = _generate_reply(clean_message)
        _add_history("assistant", reply)

        self._json_response(
            {
                "reply": reply,
                "version": APP_VERSION,
                "timestamp": _now_iso(),
            }
        )

    def log_message(self, format: str, *args: Any) -> None:
        return


def run() -> None:
    server = ThreadingHTTPServer((HOST, PORT), OmnyraHandler)
    print(f"{APP_NAME} v{APP_VERSION} running at http://{HOST}:{PORT}")
    server.serve_forever()


if __name__ == "__main__":
    run()
