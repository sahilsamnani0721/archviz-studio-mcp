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
            "downloadable": item.get("isDownloadable"), "author": item.get("user",{}).get("displayName"), "url":item.get("viewerUrl"),
            "preview": item.get("thumbnails", {}).get("images", [{}])[0].get("url"),
        })
    return {"provider": "sketchfab", "results": results}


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
            "license": "Review asset page",
            "url": f"https://poly.pizza/m/{asset_id}",
        })
    return {"provider": "polypizza", "results": results}

