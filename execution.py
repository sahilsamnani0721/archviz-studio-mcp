"""Thread-safe, main-thread execution queue with render-aware deferral."""
from __future__ import annotations

import heapq
import threading
from typing import Any, Callable


class ExecutionQueue:
    def __init__(self) -> None:
        self._heap: list[tuple[int, int, dict[str, Any]]] = []
        self._counter = 0
        self._lock = threading.RLock()
        self._rendering = False

    def submit(self, action: str, payload: dict, *, priority: int = 50) -> None:
        with self._lock:
            self._counter += 1
            heapq.heappush(self._heap, (priority, self._counter, {"action": action, "payload": payload}))

    def drain(
        self,
        dispatch: Callable[[str, dict], Any],
        *,
        max_jobs: int = 4,
    ) -> list[dict[str, Any]]:
        results: list[dict[str, Any]] = []
        for _ in range(max_jobs):
            with self._lock:
                if not self._heap:
                    break
                _, _, job = heapq.heappop(self._heap)
                action = job["action"]
                if self._rendering and action != "render":
                    heapq.heappush(self._heap, (50, self._counter + 1, job))
                    self._counter += 1
                    continue
                if action == "render":
                    self._rendering = True
            try:
                result = dispatch(action, job["payload"])
                results.append({"result": result})
            except Exception as exc:
                results.append({"error": str(exc)})
            finally:
                if action == "render":
                    with self._lock:
                        self._rendering = False
        return results
