"""Per-user HMAC authentication and replay protection for the local bridge."""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import secrets
import time
from pathlib import Path


TOKEN_NAME = "bridge.token"
MAX_CLOCK_SKEW_SECONDS = 300


def root_dir() -> Path:
    return Path(os.getenv("ARCHVIZ_BRIDGE", str(Path.home() / ".archviz-studio-mcp")))


def token_path() -> Path:
    return root_dir() / TOKEN_NAME


def load_token() -> bytes:
    path = token_path()
    try:
        token = path.read_bytes()
    except FileNotFoundError as exc:
        raise PermissionError("Bridge token missing; start the selected DCC host first") from exc
    if len(token) < 32:
        raise PermissionError("Bridge token is invalid")
    return token


def rotate_token() -> bytes:
    path = token_path()
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    token = secrets.token_bytes(32)
    tmp = path.with_suffix(".tmp")
    tmp.write_bytes(token)
    os.replace(tmp, path)
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass
    return token


class AuthManager:
    def __init__(self, token: bytes | None = None) -> None:
        self._token = token
        self._seen: set[tuple[str, int]] = set()
        self._last_sequence = 0
        self._last_seen_sequence = 0

    def _key(self) -> bytes:
        return self._token if self._token is not None else load_token()

    def next_sequence(self) -> int:
        self._last_sequence += 1
        return self._last_sequence

    def sign(
        self,
        payload: dict,
        *,
        sequence: int | None = None,
        nonce: str | None = None,
    ) -> dict:
        sequence = sequence if sequence is not None else self._last_sequence + 1
        self._last_sequence = max(self._last_sequence, sequence)
        message = {
            "payload": payload,
            "sequence": sequence,
            "nonce": nonce or secrets.token_hex(16),
            "timestamp": time.time(),
        }
        canonical = json.dumps(message, sort_keys=True, separators=(",", ":"), allow_nan=False)
        message["signature"] = hmac.new(self._key(), canonical.encode(), hashlib.sha256).hexdigest()
        return message

    def verify(
        self,
        message: dict,
        *,
        expected_sequence: int | None = None,
        expected_nonce: str | None = None,
    ) -> dict:
        required = {"payload", "sequence", "nonce", "timestamp", "signature"}
        if not isinstance(message, dict) or set(message) != required:
            raise PermissionError("Invalid authenticated message")
        sequence = message["sequence"]
        nonce = message["nonce"]
        if type(sequence) is not int or sequence < 1:
            raise PermissionError("Invalid command sequence")
        if sequence <= self._last_seen_sequence:
            raise PermissionError("Command sequence is not increasing")
        if expected_sequence is not None and sequence != expected_sequence:
            raise PermissionError("Command sequence mismatch")
        if expected_nonce is not None and nonce != expected_nonce:
            raise PermissionError("Command nonce mismatch")
        if abs(time.time() - message["timestamp"]) > MAX_CLOCK_SKEW_SECONDS:
            raise PermissionError("Authenticated message expired")
        replay_key = (nonce, sequence)
        if replay_key in self._seen:
            raise PermissionError("Replay detected")
        unsigned = {k: message[k] for k in ("payload", "sequence", "nonce", "timestamp")}
        canonical = json.dumps(unsigned, sort_keys=True, separators=(",", ":"), allow_nan=False)
        expected = hmac.new(self._key(), canonical.encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(expected, message["signature"]):
            raise PermissionError("HMAC validation failed")
        self._seen.add(replay_key)
        self._last_seen_sequence = sequence
        return message["payload"]
