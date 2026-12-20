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

"""Unit and FastAPI integration tests for Zero-GPU topological DAG runner (app/dag_runner.py)."""

from __future__ import annotations

import asyncio
import time

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.dag_runner import (
    DAGCycleError,
    DAGExecutionCache,
    DAGNodeSpec,
    DAGRunner,
    build_studio_dag_handlers,
    canonical_node_hash,
    create_dag_router,
    topological_waves,
)
from app.studio_api import router as studio_router
from app.telemetry_broker import StudioTelemetryBroker


EXPECTED_23_NODE_TYPES = frozenset({
    "audio",
    "brief_master",
    "brief_raci",
    "brief_specs",
    "clip",
    "execution_dco",
    "execution_emails",
    "execution_flighting",
    "expansion_matrix",
    "image",
    "launcher",
    "martech_consent",
    "martech_sgtm",
    "martech_utm",
    "master_video",
    "measurement_fatigue",
    "measurement_lift",
    "measurement_postmortem",
    "measurement_triangulation",
    "narrative",
    "strategy_5s",
    "strategy_dunford",
    "strategy_tows",
})


def _stage3_graph(beat3_prompt: str = "beat 3 original") -> list[DAGNodeSpec]:
    nodes = [
        DAGNodeSpec("launcher", "launcher", {"feature": "3X EdgeCache"}),
        DAGNodeSpec("narrative", "narrative", {"angle": "Speed Blitz"}, ("launcher",)),
    ]
    beat_ids = []
    for i in range(1, 7):
        bid = f"beat_{i}"
        beat_ids.append(bid)
        prompt = beat3_prompt if i == 3 else f"beat {i} prompt"
        nodes.append(DAGNodeSpec(bid, "clip", {"beat_index": i, "prompt": prompt}, ("narrative",)))
    nodes.append(DAGNodeSpec("audio_tts", "audio", {"voice": "Aoede"}, ("narrative",)))
    nodes.append(DAGNodeSpec("audio_lyria", "audio", {"track_type": "music"}, ("narrative",)))
    nodes.append(
        DAGNodeSpec(
            "master_video",
            "master_video",
            {"title": "Master 1080p"},
            tuple(beat_ids + ["audio_tts", "audio_lyria"]),
        )
    )
    return nodes


def test_topological_waves_stage3_fanout_and_determinism():
    waves = topological_waves(_stage3_graph())
    assert waves[0] == ["launcher"]
    assert waves[1] == ["narrative"]
    assert waves[2] == [
        "audio_lyria",
        "audio_tts",
        "beat_1",
        "beat_2",
        "beat_3",
        "beat_4",
        "beat_5",
        "beat_6",
    ]
    assert waves[3] == ["master_video"]


def test_topological_waves_rejects_cycles_duplicates_and_unknown_parents():
    cyclic = [
        DAGNodeSpec("a", "launcher", {}, ("b",)),
        DAGNodeSpec("b", "narrative", {}, ("a",)),
    ]
    with pytest.raises(DAGCycleError) as exc_info:
        topological_waves(cyclic)
    assert exc_info.value.cycle_nodes == ("a", "b")

    with pytest.raises(ValueError, match="Duplicate node_id"):
        topological_waves([DAGNodeSpec("a", "launcher"), DAGNodeSpec("a", "launcher")])

    with pytest.raises(ValueError, match="unknown parent"):
        topological_waves([DAGNodeSpec("a", "narrative", {}, ("missing",))])


def test_sha256_memoization_and_one_beat_partial_recompute():
    broker = StudioTelemetryBroker()
    runner = DAGRunner(broker=broker, cache=DAGExecutionCache())
    calls: list[str] = []

    async def fast_handler(spec: DAGNodeSpec, upstream: dict) -> dict:
        calls.append(spec.node_id)
        await asyncio.sleep(0.01)
        return {"id": spec.node_id, "params": spec.params, "parents": sorted(upstream.keys())}

    handlers = {t: fast_handler for t in ("launcher", "narrative", "clip", "audio", "master_video")}

    cold = asyncio.run(runner.execute(_stage3_graph("beat 3 v1"), handlers, run_id="r_cold"))
    assert cold.executed_count == 11
    assert cold.cached_count == 0
    assert cold.error_count == 0
    assert len(calls) == 11

    calls.clear()
    warm = asyncio.run(runner.execute(_stage3_graph("beat 3 v2 edited"), handlers, run_id="r_warm"))
    assert warm.executed_count == 2
    assert warm.cached_count == 9
    assert sorted(calls) == ["beat_3", "master_video"]
    for cached_id in ("launcher", "narrative", "beat_1", "beat_2", "beat_4", "beat_5", "beat_6", "audio_tts", "audio_lyria"):
        assert warm.outcomes[cached_id].status == "CACHED"
        assert warm.outcomes[cached_id].cache_hit is True
        assert warm.outcomes[cached_id].elapsed_ms < 5.0


def test_parallel_wave_execution_runs_concurrently():
    broker = StudioTelemetryBroker()
    runner = DAGRunner(broker=broker, cache=DAGExecutionCache())

    async def timed_handler(spec: DAGNodeSpec, upstream: dict) -> dict:
        delay = 0.06 if spec.node_type == "clip" else 0.01
        await asyncio.sleep(delay)
        return {"id": spec.node_id}

    handlers = {t: timed_handler for t in ("launcher", "narrative", "clip", "audio", "master_video")}
    t0 = time.perf_counter()
    res = asyncio.run(runner.execute(_stage3_graph(), handlers, max_concurrency=8))
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    assert res.executed_count == 11
    # 6 clips x 60ms sequentially = 360ms+; parallel wave must finish well under 240ms
    assert elapsed_ms < 240.0


def test_force_nodes_and_upstream_failure_skip_cascade():
    broker = StudioTelemetryBroker()
    runner = DAGRunner(broker=broker, cache=DAGExecutionCache())
    fail_b = False

    async def handler(spec: DAGNodeSpec, upstream: dict) -> dict:
        if spec.node_id == "b" and fail_b:
            raise RuntimeError("synthetic failure")
        return {"id": spec.node_id, "up": upstream}

    nodes = [
        DAGNodeSpec("a", "launcher", {"k": 1}),
        DAGNodeSpec("b", "narrative", {"k": 2}, ("a",)),
        DAGNodeSpec("c", "master_video", {"k": 3}, ("b",)),
    ]
    handlers = {"launcher": handler, "narrative": handler, "master_video": handler}

    r1 = asyncio.run(runner.execute(nodes, handlers))
    assert r1.executed_count == 3

    r2 = asyncio.run(runner.execute(nodes, handlers, force_nodes=("b",)))
    assert r2.outcomes["a"].status == "CACHED"
    assert r2.outcomes["b"].status == "COMPLETED"
    assert r2.outcomes["c"].status == "CACHED"

    fail_b = True
    r3 = asyncio.run(runner.execute(nodes, handlers, force_nodes=("b",)))
    assert r3.outcomes["b"].status == "ERROR"
    assert r3.outcomes["c"].status == "SKIPPED"
    assert r3.error_count == 2


def test_live_sse_telemetry_emitted_with_dag_states():
    broker = StudioTelemetryBroker()
    runner = DAGRunner(broker=broker, cache=DAGExecutionCache())

    async def ok_handler(spec: DAGNodeSpec, upstream: dict) -> dict:
        return {"ok": True}

    nodes = [
        DAGNodeSpec("root", "launcher"),
        DAGNodeSpec("child", "narrative", {}, ("root",)),
    ]
    asyncio.run(runner.execute(nodes, {"launcher": ok_handler, "narrative": ok_handler}, run_id="sse_1"))
    snap = broker.snapshot()
    assert "root" in snap["nodes"] and "child" in snap["nodes"]
    states = [lg["meta"]["dag_state"] for lg in snap["nodes"]["child"]["logs"]]
    assert states == ["QUEUED", "RUNNING", "COMPLETED"]

    asyncio.run(runner.execute(nodes, {"launcher": ok_handler, "narrative": ok_handler}, run_id="sse_2"))
    snap2 = broker.snapshot(node_id="child")
    states2 = [lg["meta"]["dag_state"] for lg in snap2["nodes"]["child"]["logs"]]
    assert "CACHED" in states2


def test_studio_dag_handlers_cover_all_23_node_types_and_api_routes():
    handlers = build_studio_dag_handlers()
    expected_with_benchmark_loop = EXPECTED_23_NODE_TYPES | frozenset(
        {
            "nb3_keyframe_anchor",
            "omni_video_beat",
            "gemini4_repair_surgeon",
            "decision1_benchmark_gate",
        }
    )
    assert set(handlers.keys()) == expected_with_benchmark_loop

    app = FastAPI()
    app.include_router(studio_router)
    client = TestClient(app)

    clear_r = client.post("/api/studio/dag/cache/clear")
    assert clear_r.status_code == 200

    payload = {
        "run_id": "api_stage3_test",
        "nodes": [
            {"node_id": "launcher_1", "node_type": "launcher", "params": {"feature": "3X EdgeCache"}, "parent_ids": []},
            {"node_id": "narrative_1", "node_type": "narrative", "params": {"angle": "Speed"}, "parent_ids": ["launcher_1"]},
            {"node_id": "clip_1", "node_type": "clip", "params": {"beat_index": 1, "prompt": "Hook"}, "parent_ids": ["narrative_1"]},
            {"node_id": "clip_2", "node_type": "clip", "params": {"beat_index": 2, "prompt": "Proof"}, "parent_ids": ["narrative_1"]},
            {"node_id": "audio_1", "node_type": "audio", "params": {"voice": "Aoede"}, "parent_ids": ["narrative_1"]},
            {"node_id": "master_1", "node_type": "master_video", "params": {"title": "Final"}, "parent_ids": ["clip_1", "clip_2", "audio_1"]},
        ],
    }

    plan_r = client.post("/api/studio/dag/plan", json=payload)
    assert plan_r.status_code == 200
    assert plan_r.json()["cycle_free"] is True
    assert plan_r.json()["wave_count"] == 4
    assert plan_r.json()["estimated_cache_hits"] == 0

    exec1 = client.post("/api/studio/dag/execute", json=payload)
    assert exec1.status_code == 200
    body1 = exec1.json()
    assert body1["executed_count"] == 6
    assert body1["cached_count"] == 0
    assert body1["error_count"] == 0

    # Edit clip_2 only -> 4/6 cached, 2/6 executed (clip_2 + master_1)
    payload["nodes"][3]["params"]["prompt"] = "Proof v2"
    plan2 = client.post("/api/studio/dag/plan", json=payload)
    assert plan2.status_code == 200
    assert plan2.json()["estimated_cache_hits"] == 4

    exec2 = client.post("/api/studio/dag/execute", json=payload)
    assert exec2.status_code == 200
    body2 = exec2.json()
    assert body2["cached_count"] == 4
    assert body2["executed_count"] == 2
    assert body2["outcomes"]["clip_1"]["cache_hit"] is True
    assert body2["outcomes"]["clip_2"]["cache_hit"] is False
    assert body2["outcomes"]["master_1"]["cache_hit"] is False

    stats_r = client.get("/api/studio/dag/cache/stats")
    assert stats_r.status_code == 200
    assert stats_r.json()["hits"] >= 4

    # Cycle must return HTTP 400
    bad_r = client.post(
        "/api/studio/dag/execute",
        json={
            "nodes": [
                {"node_id": "x", "node_type": "launcher", "parent_ids": ["y"]},
                {"node_id": "y", "node_type": "narrative", "parent_ids": ["x"]},
            ]
        },
    )
    assert bad_r.status_code == 400


def test_canonical_node_hash_is_key_order_independent():
    h1 = canonical_node_hash("clip", {"a": 1, "b": 2}, {"p2": "hh2", "p1": "hh1"})
    h2 = canonical_node_hash("clip", {"b": 2, "a": 1}, {"p1": "hh1", "p2": "hh2"})
    assert h1 == h2
    h3 = canonical_node_hash("clip", {"a": 1, "b": 3}, {"p1": "hh1", "p2": "hh2"})
    assert h1 != h3
