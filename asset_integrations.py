"""Provider plug-ins for asset search, download and license metadata."""
from __future__ import annotations

import json
import os
import re
import time
import urllib.parse
import urllib.request
from pathlib import Path


ROOT = Path(__file__).resolve().parent


def _json(url: str, *, token: str = "", headers: dict[str, str] | None = None) -> dict:
    request_headers = dict(headers or {})
    if token:
        request_headers["Authorization"] = token
    request = urllib.request.Request(url, headers=request_headers)
    try:
        with urllib.request.urlopen(request, timeout=45) as response:
            return json.loads(response.read())
    except Exception as exc:
        raise RuntimeError(f"Asset provider request failed: {type(exc).__name__}: {exc}") from exc


def _post_json(url: str, payload: dict, *, token: str = "") -> dict:
    headers = {"Authorization": token, "Content-Type": "application/json"} if token else {"Content-Type": "application/json"}
    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode(),
        headers=headers,
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            return json.loads(response.read())
    except Exception as exc:
        raise RuntimeError(f"Asset provider request failed: {type(exc).__name__}: {exc}") from exc


def _download(url: str, destination: Path, *, token: str = "") -> Path:
    destination.parent.mkdir(parents=True, exist_ok=True)
    headers = {
        "User-Agent": "ArchvizStudioMCP/1.0",
        "Referer": "https://poly.pizza/",
    }
    if token:
        headers["Authorization"] = token
    request = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=120) as response:
            data = response.read(100_000_001)
        if len(data) > 100_000_000:
            raise ValueError("Asset exceeds 100 MB limit")
        destination.write_bytes(data)
    except Exception as exc:
        raise RuntimeError(f"Asset download failed: {type(exc).__name__}: {exc}") from exc
    return destination


def _license(destination: Path, provider: str, asset_id: str, license_name: str) -> None:
    destination.with_suffix(".license.json").write_text(
        json.dumps({
            "provider": provider,
            "asset_id": asset_id,
            "license": license_name,
            "source": destination.as_uri(),
        }, indent=2),
        encoding="utf8",
    )


def search_local(query: str, kind: str, limit: int = 10) -> dict:
    roots = [Path.home() / "ArchvizAssets", ROOT / "References"]
    terms = query.lower().split()
    entries = []
    for root in roots:
        if not root.exists():
            continue
        for path in root.rglob("*"):
            if not path.is_file():
                continue
            if kind == "material" and path.suffix.lower() not in {".png", ".jpg", ".jpeg", ".webp"}:
                continue
            if kind == "model" and path.suffix.lower() not in {".blend", ".fbx", ".obj", ".gltf", ".glb", ".stl", ".usd", ".usda", ".usdc"}:
                continue
            if kind == "hdri" and path.suffix.lower() not in {".hdr", ".exr"}:
                continue
            if terms and not all(term in path.name.lower() for term in terms):
                continue
            entries.append({"id": path.stem, "name": path.name, "path": str(path), "license": "User-provided"})
    return {"provider": "local", "results": entries[:limit]}


def search_sketchfab(query: str, limit: int = 10) -> dict:
    token = os.getenv("SKETCHFAB_API_TOKEN", "")
    params = urllib.parse.urlencode({
        "type": "models",
        "downloadable": "true",
        "q": query,
        "count": min(24, max(1, limit)),
    })
    data = _json("https://api.sketchfab.com/v3/search?" + params, token=f"Token {token}" if token else "")
    results = []
    for item in data.get("results", []):
        results.append({
            "id": item.get("uid"),
            "name": item.get("name"),
            "license": item.get("license", {}).get("label") if isinstance(item.get("license"), dict) else item.get("license"),
            "downloadable": item.get("isDownloadable"),
            "preview": item.get("thumbnails", {}).get("images", [{}])[0].get("url"),
        })
    return {"provider": "sketchfab", "results": results}


def download_sketchfab(asset_id: str, destination: Path) -> dict:
    token = os.getenv("SKETCHFAB_API_TOKEN")
    if not token:
        raise PermissionError("Set SKETCHFAB_API_TOKEN to download Sketchfab assets")
    data = _json(
        f"https://api.sketchfab.com/v3/models/{asset_id}/download",
        token=f"Token {token}",
    )
    url = data.get("gltf", {}).get("url") or data.get("source", {}).get("url")
    if not url:
        raise ValueError("Sketchfab download URL unavailable")
    path = _download(url, destination.with_suffix(".glb"))
    _license(path, "sketchfab", asset_id, "Check model license")
    return {"provider": "sketchfab", "id": asset_id, "path": str(path), "license": "Check model license"}


def search_polypizza(query: str, limit: int = 10) -> dict:
    url = "https://poly.pizza/search/" + urllib.parse.quote(query)
    request = urllib.request.Request(url, headers={"User-Agent": "ArchvizStudioMCP/1.0"})
    try:
        with urllib.request.urlopen(request, timeout=45) as response:
            html = response.read().decode("utf8", "ignore")
    except Exception as exc:
        raise RuntimeError(f"Poly Pizza search failed: {type(exc).__name__}: {exc}") from exc
    ids = re.findall(r'href="/m/([A-Za-z0-9_-]+)"', html)
    results = []
    for asset_id in list(dict.fromkeys(ids))[:limit]:
        results.append({
            "id": asset_id,
            "name": asset_id,
            "license": "Creative Commons Attribution",
            "url": f"https://poly.pizza/m/{asset_id}",
        })
    return {"provider": "polypizza", "results": results}


def download_polypizza(asset_id: str, destination: Path) -> dict:
    url = f"https://poly.pizza/m/{asset_id}"
    request = urllib.request.Request(url, headers={"User-Agent": "ArchvizStudioMCP/1.0"})
    try:
        with urllib.request.urlopen(request, timeout=45) as response:
            html = response.read().decode("utf8", "ignore")
    except Exception as exc:
        raise RuntimeError(f"Poly Pizza model request failed: {type(exc).__name__}: {exc}") from exc
    match = re.search(r'https://static\.poly\.pizza/[^"\s]+\.glb', html)
    if not match:
        raise ValueError("Poly Pizza GLB URL unavailable")
    path = _download(match.group(0), destination.with_suffix(".glb"))
    _license(path, "polypizza", asset_id, "Creative Commons Attribution")
    return {"provider": "polypizza", "id": asset_id, "path": str(path), "license": "Creative Commons Attribution"}


def _multipart(image: Path, fields: dict[str, str]) -> tuple[bytes, str]:
    boundary = "----archviz-" + os.urandom(8).hex()
    chunks = []
    for key, value in fields.items():
        chunks.extend([
            f"--{boundary}\r\n".encode(),
            f'Content-Disposition: form-data; name="{key}"\r\n\r\n'.encode(),
            value.encode(),
            b"\r\n",
        ])
    chunks.extend([
        f"--{boundary}\r\n".encode(),
        f'Content-Disposition: form-data; name="images"; filename="{image.name}"\r\n'.encode(),
        b"Content-Type: image/png\r\n\r\n",
        image.read_bytes(),
        b"\r\n",
        f"--{boundary}--\r\n".encode(),
    ])
    return b"".join(chunks), boundary


def generate_hyper3d(image: Path, tier: str = "Gen-2.5-Low", quality: str = "medium") -> dict:
    key = os.getenv("RODIN_API_KEY")
    if not key:
        raise PermissionError("Set RODIN_API_KEY to use Hyper3D")
    if not image.is_file():
        raise ValueError("Hyper3D source image not found")
    body, boundary = _multipart(image, {"tier": tier, "mesh_mode": "Raw", "quality": quality})
    headers = {"Authorization": f"Bearer {key}", "Content-Type": f"multipart/form-data; boundary={boundary}"}
    request = urllib.request.Request("https://api.hyper3d.com/api/v2/rodin", data=body, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            submitted = json.loads(response.read())
    except Exception as exc:
        raise RuntimeError(f"Hyper3D generation failed: {type(exc).__name__}: {exc}") from exc
    subscription = submitted["jobs"]["subscription_key"]
    task_uuid = submitted["uuid"]
    deadline = time.monotonic() + 20 * 60
    delay = 5
    while time.monotonic() < deadline:
        time.sleep(delay)
        status = _post_json(
            "https://api.hyper3d.com/api/v2/status",
            {"subscription_key": subscription},
            token=f"Bearer {key}",
        )
        states = [job["status"] for job in status.get("jobs", [])]
        if "Failed" in states:
            raise RuntimeError(f"Hyper3D generation failed: {status}")
        if states and all(state == "Done" for state in states):
            break
        delay = min(delay + 5, 30)
    else:
        raise TimeoutError("Hyper3D generation timed out")
    download = _post_json(
        "https://api.hyper3d.com/api/v2/download",
        {"task_uuid": task_uuid},
        token=f"Bearer {key}",
    )
    url = download.get("url") or download.get("download_url")
    if not url:
        raise ValueError("Hyper3D download URL unavailable")
    destination = ROOT / "References" / f"RODIN_{task_uuid}.glb"
    path = _download(url, destination)
    _license(path, "hyper3d", task_uuid, "Check Hyper3D generated asset license")
    return {"provider": "hyper3d", "id": task_uuid, "path": str(path), "license": "Check Hyper3D generated asset license"}


def search_fab(query: str, limit: int = 10) -> dict:
    base = os.getenv("FAB_API_URL")
    token = os.getenv("FAB_API_TOKEN")
    if not base or not token:
        raise PermissionError("Set FAB_API_URL and FAB_API_TOKEN for the account-specific Fab API")
    url = base.rstrip("/") + "/search?" + urllib.parse.urlencode({"q": query, "limit": limit})
    data = _json(url, token=f"Bearer {token}")
    return {"provider": "fab", "results": data.get("results", [])}


def download_fab(asset_id: str, destination: Path) -> dict:
    base = os.getenv("FAB_API_URL")
    token = os.getenv("FAB_API_TOKEN")
    if not base or not token:
        raise PermissionError("Set FAB_API_URL and FAB_API_TOKEN for the account-specific Fab API")
    data = _json(base.rstrip("/") + f"/assets/{asset_id}/download", token=f"Bearer {token}")
    url = data.get("url")
    if not url:
        raise ValueError("Fab download URL unavailable")
    path = _download(url, destination.with_suffix(".glb"), token=f"Bearer {token}")
    license_name = data.get("license", "Check Fab asset license")
    _license(path, "fab", asset_id, license_name)
    return {"provider": "fab", "id": asset_id, "path": str(path), "license": license_name}
