"""Local, per-user JSON mailbox. Each DCC consumes requests on its UI thread."""
import json
import os
from pathlib import Path
import time
import uuid

def folder(host):
    if host not in ("blender", "max"):
        raise ValueError("Unknown host")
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
    put(job, dict(action=action, payload=payload, expires=time.time()+timeout))
    try:
        end = time.monotonic()+timeout
        while time.monotonic() < end:
            if reply.exists():
                r = json.loads(reply.read_text(encoding="utf8"))
                if "error" in r:
                    raise ValueError(r["error"])
                return r["result"]
            time.sleep(.05)
        raise TimeoutError("No reply. Check the selected host and its connector. Inspect the scene before retrying.")
    finally:
        job.unlink(missing_ok=True)
        reply.unlink(missing_ok=True)

def poll(host, dispatch):
    d = folder(host)
    for job in sorted(d.glob("*.job"))[:4]:
        claimed = job.with_suffix(".active")
        try:
            job.rename(claimed)
        except FileNotFoundError:
            continue
        try:
            msg = json.loads(claimed.read_text(encoding="utf8"))
            if time.time() >= msg["expires"]:
                continue
            try:
                result = {"result": dispatch(msg["action"],msg["payload"])}
            except Exception as exc:
                result = {"error": str(exc)}
            if time.time() < msg["expires"]:
                put(job.with_suffix(".reply"), result)
        finally:
            claimed.unlink(missing_ok=True)

