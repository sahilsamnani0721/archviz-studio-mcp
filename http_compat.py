"""Compatibility filter for MCP's expected HTTP shutdown race."""
from __future__ import annotations

import logging

from anyio import ClosedResourceError


class _ClosedResourceFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        if record.exc_info:
            return not isinstance(record.exc_info[1], ClosedResourceError)
        return True


def install_http_compat() -> None:
    from mcp.server import streamable_http

    logger = streamable_http.logger
    if not any(isinstance(item, _ClosedResourceFilter) for item in logger.filters):
        logger.addFilter(_ClosedResourceFilter())
