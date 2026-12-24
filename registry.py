"""Central capability registry and structured MCP response wrapper."""
from __future__ import annotations

import json
from dataclasses import dataclass
from functools import wraps
from typing import Any, Callable

from mcp.server.fastmcp import Image
from mcp.types import TextContent


@dataclass(frozen=True)
class Capability:
    name: str
    layer: str
    host: str
    destructive: bool
    backup: bool


class ToolRegistry:
    def __init__(self) -> None:
        self._capabilities: dict[str, Capability] = {}

    def register(
        self,
        name: str,
        *,
        layer: str,
        host: str = "both",
        destructive: bool = False,
        backup: bool = False,
    ) -> None:
        if layer not in {"perception", "declarative", "imperative", "fallback"}:
            raise ValueError("Unknown architecture layer")
        self._capabilities[name] = Capability(name, layer, host, destructive, backup)

    def tool(
        self,
        *,
        layer: str,
        host: str = "both",
        destructive: bool = False,
        backup: bool = False,
        name: str | None = None,
    ) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
        def decorate(fn: Callable[..., Any]) -> Callable[..., Any]:
            self.register(
                name or fn.__name__,
                layer=layer,
                host=host,
                destructive=destructive,
                backup=backup,
            )

            @wraps(fn)
            def wrapped(*args: Any, **kwargs: Any) -> Any:
                try:
                    result = fn(*args, **kwargs)
                    return structured_success(result)
                except Exception as exc:
                    return structured_error(exc)

            return wrapped

        return decorate

    def capabilities(self) -> list[dict[str, Any]]:
        return [
            {
                "name": c.name,
                "layer": c.layer,
                "host": c.host,
                "destructive": c.destructive,
                "backup": c.backup,
            }
            for c in sorted(self._capabilities.values(), key=lambda item: item.name)
        ]


def _image_metadata(image: Image) -> dict[str, Any]:
    return {"kind": "image", "format": image._format}


def structured_success(data: Any, warnings: list[str] | None = None) -> Any:
    envelope = {"ok": True, "data": data, "warnings": warnings or [], "error": None}
    if isinstance(data, Image):
        envelope["data"] = _image_metadata(data)
        return [TextContent(type="text", text=json.dumps(envelope)), data]
    if isinstance(data, (list, tuple)) and any(isinstance(v, Image) for v in data):
        values = list(data)
        images = [v for v in values if isinstance(v, Image)]
        values = [_image_metadata(v) if isinstance(v, Image) else v for v in values]
        envelope["data"] = values
        return [TextContent(type="text", text=json.dumps(envelope)), *images]
    return envelope


def structured_error(exc: Exception) -> dict[str, Any]:
    return {
        "ok": False,
        "data": None,
        "warnings": [],
        "error": {"type": type(exc).__name__, "message": str(exc)},
    }


registry = ToolRegistry()
