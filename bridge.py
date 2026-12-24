"""Local, per-user JSON mailbox. Each DCC consumes requests on its UI thread."""
import json
import os
from pathlib import Path
import time
import uuid
import threading

from execution import ExecutionQueue
from security import AuthManager, load_token


_auth = AuthManager()
_queues: dict[str, ExecutionQueue] = {}
_host_auths: dict[str, AuthManager] = {}
_watchdogs: set[str] = set()


def folder(host):
    if host != "blender":
        raise ValueError("Unknown host; only Blender is supported")
    d = Path(os.getenv("ARCHVIZ_BRIDGE", str(Path.home() / ".archviz-studio-mcp"))) / host
    d.mkdir(parents=True, exist_ok=True, mode=0o700)
    return d

def put(path, data):
    tmp = path.with_suffix(".tmp-" + uuid.uuid4().hex)
    try:
        tmp.write_text(json.dumps(data, allow_nan=False), encoding="utf8")
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)

def request(host, action, payload, timeout=30):
    base = folder(host) / uuid.uuid4().hex
    job, reply = base.with_suffix(".job"), base.with_suffix(".reply")
    sequence = _auth.next_sequence()
    nonce = uuid.uuid4().hex
    deadline = time.monotonic()+timeout
    while True:
        try:
            command = _auth.sign(
                dict(action=action, payload=payload, expires=time.time()+timeout),
                sequence=sequence,
                nonce=nonce,
            )
            break
        except PermissionError:
            if time.monotonic() >= deadline:
                raise
            time.sleep(.05)
    put(job, command)
    try:
        end = time.monotonic()+timeout
        while time.monotonic() < end:
            if reply.exists():
                message = json.loads(reply.read_text(encoding="utf8"))
                response = _auth.verify(
                    message,
                    expected_sequence=sequence,
                    expected_nonce=nonce,
                )
                if "error" in response:
                    raise ValueError(response["error"])
                return response["result"]
            time.sleep(.05)
        raise TimeoutError("No reply. Check the selected host and its connector. Inspect the scene before retrying.")
    finally:
        job.unlink(missing_ok=True)
        reply.unlink(missing_ok=True)


def recover_stale(host: str) -> int:
    d = folder(host)
    recovered = 0
    for active in d.glob("*.active"):
        try:
            message = json.loads(active.read_text(encoding="utf8"))
            expires = message["payload"]["expires"]
            if time.time() < expires:
                continue
            reply = AuthManager(load_token()).sign(
                {"error": "Operation timed out or Blender stopped responding"},
                sequence=message["sequence"],
                nonce=message["nonce"],
            )
            put(active.with_suffix(".reply"), reply)
            active.unlink(missing_ok=True)
            recovered += 1
        except (OSError, json.JSONDecodeError, KeyError, PermissionError):
            continue
    return recovered


def start_watchdog(host: str) -> None:
    if host in _watchdogs:
        return
    _watchdogs.add(host)

    def watchdog() -> None:
        while True:
            recover_stale(host)
            time.sleep(.25)

    thread = threading.Thread(target=watchdog, daemon=True, name=f"archviz-{host}-watchdog")
    thread.start()

def poll(host, dispatch):
    d = folder(host)
    queue = _queues.setdefault(host, ExecutionQueue())
    host_auth = _host_auths.setdefault(host, AuthManager(load_token()))
    for active in d.glob("*.active"):
        if time.time() - active.stat().st_mtime < 5:
            continue
        job = active.with_suffix(".job")
        if job.exists():
            active.unlink(missing_ok=True)
        else:
            active.rename(job)
    for job in sorted(d.glob("*.job"))[:4]:
        claimed = job.with_suffix(".active")
        try:
            job.rename(claimed)
        except FileNotFoundError:
            continue
        try:
            message = json.loads(claimed.read_text(encoding="utf8"))
            try:
                msg = host_auth.verify(message)
            except Exception as exc:
                reply = _auth.sign(
                    {"error": str(exc)},
                    sequence=message.get("sequence", 1),
                    nonce=message.get("nonce", "invalid"),
                )
                put(job.with_suffix(".reply"), reply)
                continue
            if time.time() >= msg["expires"]:
                continue
            queue.submit(msg["action"], msg["payload"], priority=0 if msg["action"] == "render" else 50)
            response = queue.drain(dispatch, max_jobs=1)
            if response and time.time() < msg["expires"]:
                result = response[0]
                put(
                    job.with_suffix(".reply"),
                    host_auth.sign(
                        result,
                        sequence=message["sequence"],
                        nonce=message["nonce"],
                    ),
                )
        finally:
            claimed.unlink(missing_ok=True)

