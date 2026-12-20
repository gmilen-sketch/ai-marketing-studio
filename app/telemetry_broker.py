# Copyright 2026 Enterprise Architect
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""Thread-safe live SSE/cursor telemetry broker for Studio nodes (Phase 3)."""

from __future__ import annotations

import asyncio
import json
import threading
import time
from collections.abc import AsyncIterator
from typing import Any


class StudioTelemetryBroker:
    """Broadcasts monotonic per-node logs and state transitions over SSE and cursor polling."""

    MAX_LOGS_PER_NODE = 250
    STALE_RUNNING_SECONDS = 60.0

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._seq: int = 0
        self._nodes: dict[str, dict[str, Any]] = {}
        self._subscribers: set[tuple[asyncio.AbstractEventLoop, asyncio.Queue[dict[str, Any]]]] = set()

    def _ensure_node_unlocked(self, node_id: str, now: float) -> dict[str, Any]:
        node = self._nodes.get(node_id)
        if node is None:
            node = {
                "node_id": node_id,
                "state": "IDLE",
                "progress_pct": 0,
                "stage": "",
                "model": "",
                "started_at": None,
                "updated_at": now,
                "logs": [],
            }
            self._nodes[node_id] = node
        return node

    def _expire_stale_unlocked(self, now: float) -> None:
        for node in self._nodes.values():
            if node.get("state") == "RUNNING":
                updated = float(node.get("updated_at") or now)
                if now - updated >= self.STALE_RUNNING_SECONDS:
                    node["state"] = "IDLE"
                    node["progress_pct"] = 0

    def emit(
        self,
        node_id: str,
        message: str,
        *,
        state: str | None = None,
        progress_pct: int | None = None,
        kind: str = "log",
        model: str = "",
        stage: str = "",
        thought_summary: str = "",
        meta: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Appends a log entry, updates node state, increments monotonic seq, and notifies SSE subscribers."""
        clean_node = (node_id or "studio_pipeline").strip() or "studio_pipeline"
        now = time.time()

        with self._lock:
            self._expire_stale_unlocked(now)
            self._seq += 1
            seq = self._seq
            node = self._ensure_node_unlocked(clean_node, now)

            if state is not None:
                norm_state = str(state).strip().upper()
                if norm_state in ("IDLE", "RUNNING", "COMPLETED", "ERROR"):
                    if norm_state == "RUNNING" and node.get("state") != "RUNNING":
                        node["started_at"] = now
                    elif norm_state in ("COMPLETED", "ERROR", "IDLE") and norm_state != "RUNNING":
                        if node.get("started_at") is None:
                            node["started_at"] = now
                    node["state"] = norm_state
            if progress_pct is not None:
                node["progress_pct"] = max(0, min(100, int(progress_pct)))
            elif state == "COMPLETED":
                node["progress_pct"] = 100
            if stage:
                node["stage"] = str(stage)
            if model:
                node["model"] = str(model)
            node["updated_at"] = now

            entry: dict[str, Any] = {
                "seq": seq,
                "node_id": clean_node,
                "ts": round(now, 3),
                "time_str": time.strftime("%H:%M:%S", time.localtime(now)),
                "kind": kind or "log",
                "state": node["state"],
                "progress_pct": node["progress_pct"],
                "stage": node["stage"],
                "model": node["model"],
                "message": str(message or ""),
            }
            if thought_summary:
                entry["thought_summary"] = str(thought_summary)
            if isinstance(meta, dict) and meta:
                entry["meta"] = dict(meta)
            logs = node["logs"]
            logs.append(entry)
            if len(logs) > self.MAX_LOGS_PER_NODE:
                del logs[: len(logs) - self.MAX_LOGS_PER_NODE]

            subs = list(self._subscribers)

        for loop, queue in subs:
            try:
                loop.call_soon_threadsafe(self._enqueue_nonblocking, queue, entry)
            except Exception:
                pass

        return entry

    @staticmethod
    def _enqueue_nonblocking(queue: asyncio.Queue[dict[str, Any]], item: dict[str, Any]) -> None:
        try:
            queue.put_nowait(item)
        except asyncio.QueueFull:
            try:
                queue.get_nowait()
                queue.put_nowait(item)
            except Exception:
                pass

    def snapshot(self, node_id: str | None = None, since_seq: int = 0) -> dict[str, Any]:
        """Returns current state + incremental log entries strictly newer than `since_seq`."""
        now = time.time()
        min_seq = max(0, int(since_seq or 0))
        with self._lock:
            self._expire_stale_unlocked(now)
            out_nodes: dict[str, dict[str, Any]] = {}
            active_running: list[str] = []

            target_ids = [node_id] if (node_id and node_id in self._nodes) else (
                [] if node_id else list(self._nodes.keys())
            )
            for nid in target_ids:
                node = self._nodes[nid]
                if node.get("state") == "RUNNING":
                    active_running.append(nid)
                filtered_logs = [
                    dict(entry) for entry in node.get("logs", []) if int(entry.get("seq", 0)) > min_seq
                ]
                out_nodes[nid] = {
                    "node_id": nid,
                    "state": node.get("state", "IDLE"),
                    "progress_pct": int(node.get("progress_pct", 0)),
                    "stage": node.get("stage", ""),
                    "model": node.get("model", ""),
                    "started_at": node.get("started_at"),
                    "updated_at": node.get("updated_at"),
                    "logs": filtered_logs,
                }

            return {
                "seq": self._seq,
                "active_running": active_running,
                "nodes": out_nodes,
            }

    def clear(self, node_id: str | None = None) -> dict[str, Any]:
        """Clears logs and resets state for one node or all tracked nodes."""
        with self._lock:
            if node_id:
                if node_id in self._nodes:
                    del self._nodes[node_id]
            else:
                self._nodes.clear()
            return {"status": "cleared", "node_id": node_id, "seq": self._seq}

    async def stream_sse(self, request: Any = None) -> AsyncIterator[str]:
        """Yields initial snapshot SSE event followed by live delta events with 15s keepalives."""
        loop = asyncio.get_running_loop()
        queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=256)
        sub_handle = (loop, queue)
        with self._lock:
            self._subscribers.add(sub_handle)

        try:
            init_snap = self.snapshot(since_seq=0)
            yield f"event: snapshot\ndata: {json.dumps(init_snap)}\n\n"
            while True:
                if request is not None:
                    try:
                        if await request.is_disconnected():
                            break
                    except Exception:
                        pass
                try:
                    entry = await asyncio.wait_for(queue.get(), timeout=15.0)
                    yield f"data: {json.dumps(entry)}\n\n"
                except asyncio.TimeoutError:
                    yield ": keepalive\n\n"
        finally:
            with self._lock:
                self._subscribers.discard(sub_handle)


telemetry_broker = StudioTelemetryBroker()
