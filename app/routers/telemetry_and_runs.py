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

"""Live SSE telemetry, cursor log polling, and persistent campaign run routes (Phase 3)."""

from __future__ import annotations

from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse

from app.run_store import get_run_store
from app.telemetry_broker import telemetry_broker

router = APIRouter(tags=["Telemetry & Runs"])


@router.get("/stream/logs")
async def stream_telemetry_logs(request: Request):
    """Streams live per-node execution telemetry & model logs over Server-Sent Events (SSE)."""
    return StreamingResponse(
        telemetry_broker.stream_sse(request=request),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )


@router.get("/node_logs")
async def get_node_logs(node_id: str | None = None, since_seq: int = 0):
    """Returns monotonic cursor-filtered per-node telemetry snapshot."""
    return telemetry_broker.snapshot(node_id=node_id, since_seq=since_seq)


@router.post("/node_logs/clear")
async def clear_node_logs(request: Request):
    """Clears buffered logs for one node or the entire session."""
    node_id = None
    if request.headers.get("content-type", "").startswith("application/json"):
        try:
            body = await request.json()
            if isinstance(body, dict):
                node_id = body.get("node_id")
        except Exception:
            pass
    return telemetry_broker.clear(node_id=node_id)


@router.get("/runs")
async def list_campaign_runs():
    """Lists all persisted campaign run manifests sorted newest-first."""
    return get_run_store().list_runs()


@router.post("/runs/save")
async def save_campaign_run(request: Request):
    """Persists a campaign workbench snapshot (nodes, wires, compute profile, active stage)."""
    body = await request.json()
    res = get_run_store().save_run(body if isinstance(body, dict) else {})
    telemetry_broker.emit(
        "run_store",
        f"Saved campaign run manifest {res['active_run_id']}",
        state="COMPLETED",
        progress_pct=100,
        stage="run_save",
    )
    return res


@router.post("/runs/select")
async def select_campaign_run(request: Request):
    """Selects an existing persisted run manifest or initializes a fresh run."""
    body = await request.json() if request.headers.get("content-type", "").startswith("application/json") else {}
    run_id = body.get("run_id") if isinstance(body, dict) else None
    force_new = bool(body.get("force_new")) if isinstance(body, dict) else False
    return get_run_store().select_run(run_id=run_id, force_new=force_new)
