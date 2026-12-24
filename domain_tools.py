"""Generated domain capability tools backed by the host domain dispatcher."""
from __future__ import annotations

from typing import Literal

from bridge import request


Host = Literal["blender"]
DOMAINS = (
    "scene", "object", "mesh", "boolean", "modifier", "architect",
    "material", "uv", "geometry", "lighting", "camera", "animation",
    "rigging", "sculpt", "curve", "physics", "render", "compositor",
    "sequencer", "file", "asset", "workflow",
)
ACTIONS = (
    "get_info", "create", "edit", "delete", "apply", "configure",
    "query", "list", "import", "export", "validate", "backup",
)


def register_domain_tools(app, registry) -> int:
    count = 0
    for domain in DOMAINS:
        for action in ACTIONS:
            op = f"{domain}_{action}"

            def make_handler(op_name: str):
                def handler(host: Host, args: dict) -> dict:
                    if not isinstance(args, dict):
                        raise ValueError("args must be a JSON object")
                    return request(host, "domain", {"op": op_name, "args": args}, 180)
                return handler

            handler = make_handler(op)

            handler.__name__ = op
            handler.__doc__ = f"Execute the {domain} {action.replace('_', ' ')} capability."
            destructive = action in {"create", "edit", "delete", "apply", "configure", "import"}
            backup = destructive
            layer = "perception" if action in {"get_info", "query", "list", "validate"} else "imperative"
            if domain in {"render", "workflow"}:
                layer = "fallback"
            wrapped = registry.tool(
                layer=layer,
                host="both",
                destructive=destructive,
                backup=backup,
                name=op,
            )(handler)
            app.tool(name=op, structured_output=False)(wrapped)
            count += 1
    return count
