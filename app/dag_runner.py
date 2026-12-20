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

"""Zero-GPU Topological DAG Execution Kernel with Content-Hash Memoization & SSE Telemetry.

Role:
    Backend DAG Execution Engine for AI Marketing Studio (Zero-GPU ComfyUI Fluidity Merge).

Purpose:
    Replaces sequential uncached node execution with a stdlib/FastAPI topological DAG
    runner: Kahn's wave sorting, cycle rejection, SHA-256 content-hash memoization
    (<1ms cache hits for unchanged upstream nodes), bounded `asyncio.gather` wave
    parallelism, live SSE telemetry via `app.telemetry_broker.StudioTelemetryBroker`,
    and handlers covering all 23 AI Marketing Studio workflow node types across Stages 1-6.

How It Is Used:
    - Mounted automatically on `app.studio_api.router` at `/api/studio/dag/*`
      (`POST /execute`, `POST /plan`, `GET /cache/stats`, `POST /cache/clear`).
    - Directly importable via `DAGRunner`, `DAGNodeSpec`, `DAGExecutionCache`,
      `build_studio_dag_handlers`, and `create_dag_router`.
    - Verified via `uv run pytest tests/unit/test_dag_runner.py`.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
import threading
import time
from collections import defaultdict, deque
from collections.abc import Awaitable, Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from fastapi import APIRouter, HTTPException
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from app.telemetry_broker import StudioTelemetryBroker, telemetry_broker

NodeHandler = Callable[["DAGNodeSpec", dict[str, Any]], Awaitable[Any]]


class DAGCycleError(ValueError):
    """Raised when a workflow graph contains a directed cycle."""

    def __init__(self, cycle_nodes: Sequence[str]) -> None:
        self.cycle_nodes = tuple(sorted(cycle_nodes))
        super().__init__(
            f"Cyclic dependency detected across nodes: {', '.join(self.cycle_nodes)}"
        )


@dataclass(frozen=True)
class DAGNodeSpec:
    node_id: str
    node_type: str
    params: dict[str, Any] = field(default_factory=dict)
    parent_ids: tuple[str, ...] = ()
    model: str = ""


@dataclass
class DAGNodeOutcome:
    node_id: str
    node_type: str
    wave: int
    content_hash: str
    status: str  # CACHED | COMPLETED | ERROR | SKIPPED
    elapsed_ms: float
    cache_hit: bool
    output: Any = None
    error: str = ""


@dataclass
class DAGExecutionResult:
    run_id: str
    waves: list[list[str]]
    outcomes: dict[str, DAGNodeOutcome]
    total_wall_ms: float
    cached_count: int
    executed_count: int
    error_count: int
    expansions: list[dict[str, Any]] = field(default_factory=list)


def canonical_node_hash(
    node_type: str,
    params: Mapping[str, Any],
    upstream_hashes: Mapping[str, str],
) -> str:
    """Computes a deterministic SHA-256 content hash for node memoization."""
    payload = {
        "node_type": str(node_type).strip(),
        "params": params,
        "upstream_hashes": {k: upstream_hashes[k] for k in sorted(upstream_hashes)},
    }
    encoded = json.dumps(
        payload, sort_keys=True, separators=(",", ":"), default=str
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def topological_waves(nodes: Sequence[DAGNodeSpec]) -> list[list[str]]:
    """Groups nodes into deterministic parallel execution waves via Kahn's algorithm."""
    node_map: dict[str, DAGNodeSpec] = {}
    for spec in nodes:
        if spec.node_id in node_map:
            raise ValueError(f"Duplicate node_id in DAG: {spec.node_id}")
        node_map[spec.node_id] = spec

    in_degree = {nid: 0 for nid in node_map}
    children: dict[str, list[str]] = defaultdict(list)
    for spec in nodes:
        for pid in dict.fromkeys(spec.parent_ids):
            if pid not in node_map:
                raise ValueError(
                    f"Node '{spec.node_id}' references unknown parent '{pid}'"
                )
            children[pid].append(spec.node_id)
            in_degree[spec.node_id] += 1

    ready = deque(sorted(nid for nid, deg in in_degree.items() if deg == 0))
    waves: list[list[str]] = []
    visited = 0
    while ready:
        wave = list(ready)
        ready.clear()
        waves.append(wave)
        next_ready: list[str] = []
        for nid in wave:
            visited += 1
            for cid in children[nid]:
                in_degree[cid] -= 1
                if in_degree[cid] == 0:
                    next_ready.append(cid)
        ready.extend(sorted(next_ready))

    if visited != len(node_map):
        raise DAGCycleError([nid for nid, deg in in_degree.items() if deg > 0])
    return waves


class DAGExecutionCache:
    """Thread-safe bounded in-memory content-hash memoization cache for Zero-GPU DAG nodes."""

    def __init__(self, max_entries: int = 512) -> None:
        self._max_entries = max(1, int(max_entries))
        self._lock = threading.Lock()
        self._store: dict[str, Any] = {}
        self.hits = 0
        self.misses = 0

    def has(self, content_hash: str) -> bool:
        with self._lock:
            return content_hash in self._store

    def get(self, content_hash: str) -> tuple[bool, Any]:
        with self._lock:
            if content_hash in self._store:
                self.hits += 1
                return True, self._store[content_hash]
            self.misses += 1
            return False, None

    def put(self, content_hash: str, value: Any) -> None:
        with self._lock:
            if len(self._store) >= self._max_entries and content_hash not in self._store:
                del self._store[next(iter(self._store))]
            self._store[content_hash] = value

    def clear(self) -> int:
        with self._lock:
            cleared = len(self._store)
            self._store.clear()
            self.hits = 0
            self.misses = 0
            return cleared

    def stats(self) -> dict[str, Any]:
        with self._lock:
            total = self.hits + self.misses
            hit_rate = round((self.hits / total) * 100.0, 2) if total > 0 else 0.0
            return {
                "entries": len(self._store),
                "max_entries": self._max_entries,
                "hits": self.hits,
                "misses": self.misses,
                "hit_rate_pct": hit_rate,
            }

    def __len__(self) -> int:
        with self._lock:
            return len(self._store)


class DAGRunner:
    """Executes topological workflow waves in parallel with memoization and SSE telemetry."""

    def __init__(
        self,
        broker: StudioTelemetryBroker | None = None,
        cache: DAGExecutionCache | None = None,
    ) -> None:
        self.broker = broker or telemetry_broker
        self.cache = cache if cache is not None else DAGExecutionCache()

    def _emit(
        self,
        spec: DAGNodeSpec,
        run_id: str,
        wave: int,
        dag_state: str,
        broker_state: str,
        progress_pct: int,
        msg: str,
        **extra: Any,
    ) -> None:
        meta = {
            "run_id": run_id,
            "dag_state": dag_state,
            "node_type": spec.node_type,
            "wave": wave,
            "parent_ids": list(spec.parent_ids),
            "emitted_at_ms": round(time.time() * 1000.0, 3),
            **extra,
        }
        self.broker.emit(
            spec.node_id,
            msg,
            state=broker_state,
            progress_pct=progress_pct,
            stage=f"dag_{dag_state.lower()}",
            model=spec.model,
            meta=meta,
        )

    def plan(
        self,
        nodes: Sequence[DAGNodeSpec],
        *,
        force_nodes: Sequence[str] = (),
    ) -> dict[str, Any]:
        """Computes topological waves and SHA-256 cache preview without executing handlers."""
        waves = topological_waves(nodes)
        node_map = {spec.node_id: spec for spec in nodes}
        forced = set(force_nodes)
        hashes: dict[str, str] = {}
        preview: dict[str, dict[str, Any]] = {}
        for w_idx, wave in enumerate(waves):
            for nid in wave:
                spec = node_map[nid]
                c_hash = canonical_node_hash(
                    spec.node_type,
                    spec.params,
                    {p: hashes[p] for p in spec.parent_ids},
                )
                hashes[nid] = c_hash
                would_hit = (nid not in forced) and self.cache.has(c_hash)
                preview[nid] = {
                    "node_type": spec.node_type,
                    "wave": w_idx,
                    "content_hash": c_hash,
                    "would_cache_hit": would_hit,
                }
        return {
            "cycle_free": True,
            "wave_count": len(waves),
            "waves": waves,
            "cache_preview": preview,
            "estimated_cache_hits": sum(
                1 for item in preview.values() if item["would_cache_hit"]
            ),
        }

    async def execute(
        self,
        nodes: Sequence[DAGNodeSpec],
        handlers: Mapping[str, NodeHandler],
        *,
        run_id: str = "",
        force_nodes: Sequence[str] = (),
        max_concurrency: int = 8,
        max_expansions: int = 8,
    ) -> DAGExecutionResult:
        """Executes a workflow graph wave-by-wave with content-hash caching, dynamic subgraph expansion, and SSE events."""
        run_key = run_id or f"dag_{int(time.time() * 1000)}"
        t_start = time.perf_counter()
        initial_waves = topological_waves(nodes)
        node_map: dict[str, DAGNodeSpec] = {spec.node_id: spec for spec in nodes}
        forced = set(force_nodes)
        semaphore = asyncio.Semaphore(max(1, int(max_concurrency)))
        hashes: dict[str, str] = {}
        outcomes: dict[str, DAGNodeOutcome] = {}
        failed_nodes: set[str] = set()
        expansions: list[dict[str, Any]] = []
        executed_waves: list[list[str]] = []
        remaining: set[str] = set(node_map.keys())

        for w_idx, wave in enumerate(initial_waves):
            for nid in wave:
                self._emit(
                    node_map[nid],
                    run_key,
                    w_idx,
                    "QUEUED",
                    "IDLE",
                    0,
                    f"Queued wave {w_idx}",
                )

        w_idx = 0
        while remaining:
            wave = sorted(
                nid
                for nid in remaining
                if all(p in outcomes for p in node_map[nid].parent_ids)
            )
            if not wave:
                raise DAGCycleError(sorted(remaining))
            executed_waves.append(wave)
            current_w_idx = w_idx

            async def _run_node(nid: str) -> tuple[DAGNodeOutcome, dict[str, Any] | None]:
                spec = node_map[nid]
                c_hash = canonical_node_hash(
                    spec.node_type,
                    spec.params,
                    {p: hashes[p] for p in spec.parent_ids},
                )
                hashes[nid] = c_hash
                blocked = [p for p in spec.parent_ids if p in failed_nodes]
                if blocked:
                    err = f"Skipped due to upstream failure: {', '.join(blocked)}"
                    self._emit(
                        spec,
                        run_key,
                        current_w_idx,
                        "ERROR",
                        "ERROR",
                        0,
                        err,
                        content_hash=c_hash,
                        blocked_by=blocked,
                    )
                    return (
                        DAGNodeOutcome(
                            nid,
                            spec.node_type,
                            current_w_idx,
                            c_hash,
                            "SKIPPED",
                            0.0,
                            False,
                            error=err,
                        ),
                        None,
                    )

                t0 = time.perf_counter()
                if nid not in forced:
                    hit, cached_val = self.cache.get(c_hash)
                    if hit:
                        ms = round((time.perf_counter() - t0) * 1000.0, 3)
                        self._emit(
                            spec,
                            run_key,
                            current_w_idx,
                            "CACHED",
                            "COMPLETED",
                            100,
                            f"Cache hit {c_hash[:10]}",
                            cache_hit=True,
                            content_hash=c_hash,
                            elapsed_ms=ms,
                        )
                        return (
                            DAGNodeOutcome(
                                nid,
                                spec.node_type,
                                current_w_idx,
                                c_hash,
                                "CACHED",
                                ms,
                                True,
                                output=cached_val,
                            ),
                            None,
                        )

                handler = handlers.get(spec.node_type)
                if handler is None:
                    raise KeyError(
                        f"No DAG handler registered for node_type '{spec.node_type}'"
                    )

                upstream_outputs = {p: outcomes[p].output for p in spec.parent_ids}
                async with semaphore:
                    self._emit(
                        spec,
                        run_key,
                        current_w_idx,
                        "RUNNING",
                        "RUNNING",
                        15,
                        f"Executing {spec.node_type}",
                        cache_hit=False,
                        content_hash=c_hash,
                    )
                    try:
                        raw_output = await handler(spec, upstream_outputs)
                    except Exception as exc:
                        ms = round((time.perf_counter() - t0) * 1000.0, 3)
                        self._emit(
                            spec,
                            run_key,
                            current_w_idx,
                            "ERROR",
                            "ERROR",
                            0,
                            f"Failed: {exc}",
                            content_hash=c_hash,
                            elapsed_ms=ms,
                        )
                        return (
                            DAGNodeOutcome(
                                nid,
                                spec.node_type,
                                current_w_idx,
                                c_hash,
                                "ERROR",
                                ms,
                                False,
                                error=str(exc),
                            ),
                            None,
                        )

                expand_directive: dict[str, Any] | None = None
                output = raw_output
                if isinstance(raw_output, dict) and "__dag_expand__" in raw_output:
                    expand_directive = raw_output.get("__dag_expand__")
                    output = {k: v for k, v in raw_output.items() if k != "__dag_expand__"}
                else:
                    # Only cache non-expanding terminal results so repair expansions always execute cleanly
                    self.cache.put(c_hash, output)

                ms = round((time.perf_counter() - t0) * 1000.0, 3)
                self._emit(
                    spec,
                    run_key,
                    current_w_idx,
                    "COMPLETED",
                    "COMPLETED",
                    100,
                    f"Completed in {ms:.1f}ms",
                    cache_hit=False,
                    content_hash=c_hash,
                    elapsed_ms=ms,
                )
                return (
                    DAGNodeOutcome(
                        nid,
                        spec.node_type,
                        current_w_idx,
                        c_hash,
                        "COMPLETED",
                        ms,
                        False,
                        output=output,
                    ),
                    expand_directive,
                )

            wave_results = await asyncio.gather(*(_run_node(nid) for nid in wave))
            for nid in wave:
                remaining.discard(nid)

            for out, expand_dir in wave_results:
                outcomes[out.node_id] = out
                if out.status in ("ERROR", "SKIPPED"):
                    failed_nodes.add(out.node_id)
                if expand_dir and len(expansions) < max(0, int(max_expansions)):
                    raw_new_nodes = expand_dir.get("nodes") or []
                    rewire_map = dict(expand_dir.get("rewire_downstream") or {})
                    reason = str(expand_dir.get("reason") or "Dynamic subgraph expansion")
                    added_ids: list[str] = []
                    for item in raw_new_nodes:
                        new_spec = (
                            item
                            if isinstance(item, DAGNodeSpec)
                            else DAGNodeSpec(
                                node_id=str(item["node_id"]),
                                node_type=str(item["node_type"]),
                                params=dict(item.get("params") or {}),
                                parent_ids=tuple(item.get("parent_ids") or ()),
                                model=str(item.get("model") or ""),
                            )
                        )
                        if new_spec.node_id in node_map:
                            continue
                        node_map[new_spec.node_id] = new_spec
                        remaining.add(new_spec.node_id)
                        added_ids.append(new_spec.node_id)
                        self._emit(
                            new_spec,
                            run_key,
                            current_w_idx + 1,
                            "EXPANDING",
                            "RUNNING",
                            10,
                            f"Dynamic repair subgraph: {reason}",
                            expanded_from=out.node_id,
                        )
                    if rewire_map:
                        for rem_id in list(remaining):
                            if rem_id in added_ids:
                                continue
                            rem_spec = node_map[rem_id]
                            new_parents = tuple(
                                rewire_map.get(pid, pid) for pid in rem_spec.parent_ids
                            )
                            if new_parents != rem_spec.parent_ids:
                                node_map[rem_id] = DAGNodeSpec(
                                    node_id=rem_spec.node_id,
                                    node_type=rem_spec.node_type,
                                    params=rem_spec.params,
                                    parent_ids=new_parents,
                                    model=rem_spec.model,
                                )
                    if added_ids:
                        topological_waves(list(node_map.values()))
                        expansions.append(
                            {
                                "triggered_by": out.node_id,
                                "wave": current_w_idx,
                                "reason": reason,
                                "added_nodes": added_ids,
                                "rewired_downstream": rewire_map,
                            }
                        )

            w_idx += 1

        return DAGExecutionResult(
            run_id=run_key,
            waves=executed_waves,
            outcomes=outcomes,
            total_wall_ms=round((time.perf_counter() - t_start) * 1000.0, 3),
            cached_count=sum(1 for o in outcomes.values() if o.status == "CACHED"),
            executed_count=sum(1 for o in outcomes.values() if o.status == "COMPLETED"),
            error_count=sum(
                1 for o in outcomes.values() if o.status in ("ERROR", "SKIPPED")
            ),
            expansions=expansions,
        )


def _first_upstream_str(
    upstream: Mapping[str, Any], key: str, default: str = ""
) -> str:
    for val in upstream.values():
        if isinstance(val, Mapping) and val.get(key):
            return str(val[key])
    return default


def build_studio_dag_handlers() -> dict[str, NodeHandler]:
    """Builds async Zero-GPU handlers for all 23 AI Marketing Studio node types."""

    async def handle_launcher(spec: DAGNodeSpec, upstream: dict[str, Any]) -> dict[str, Any]:
        return {
            "node_id": spec.node_id,
            "campaign_name": spec.params.get("campaign_name", "CloudHost Speed Blitz 2026"),
            "feature": spec.params.get("feature", "3X EdgeCache Speed Boost"),
            "audience": spec.params.get("audience", "WooCommerce Merchants"),
            "goal": spec.params.get("goal", "Win 20% EMEA market share"),
            "duration": str(spec.params.get("duration", "15")),
            "asset_mode": spec.params.get("asset_mode", "generate_new"),
        }

    async def handle_narrative(spec: DAGNodeSpec, upstream: dict[str, Any]) -> dict[str, Any]:
        feature = str(
            spec.params.get("feature") or _first_upstream_str(upstream, "feature", "3X EdgeCache Speed Boost")
        )
        audience = str(
            spec.params.get("audience") or _first_upstream_str(upstream, "audience", "WooCommerce Merchants")
        )
        angle = str(spec.params.get("angle") or spec.params.get("title") or "Speed Performance Blitz")
        script_text = str(
            spec.params.get("script")
            or f"[{angle}] Built for {audience}: unlock {feature} with Google Cloud NVMe speed."
        )
        return {
            "node_id": spec.node_id,
            "angle": angle,
            "feature": feature,
            "audience": audience,
            "script": script_text,
            "upstream_parents": sorted(upstream.keys()),
        }

    async def handle_image(spec: DAGNodeSpec, upstream: dict[str, Any]) -> dict[str, Any]:
        prompt = str(
            spec.params.get("prompt")
            or _first_upstream_str(upstream, "script", "CloudHost Ultra-Fast Cloud Hosting")
        )
        if spec.params.get("generate_asset"):
            from app.image_studio import generate_campaign_asset

            asset_type = str(spec.params.get("asset_type", "speed"))
            res = await run_in_threadpool(generate_campaign_asset, asset_type, prompt)
            return {"node_id": spec.node_id, "prompt": prompt, "asset": res}
        return {
            "node_id": spec.node_id,
            "prompt": prompt,
            "image_url": spec.params.get("image_url", ""),
            "status": "ready",
        }

    async def handle_clip(spec: DAGNodeSpec, upstream: dict[str, Any]) -> dict[str, Any]:
        prompt = str(
            spec.params.get("prompt")
            or spec.params.get("headline")
            or _first_upstream_str(upstream, "prompt", "1080p 30FPS Brand Motion Beat")
        )
        return {
            "node_id": spec.node_id,
            "beat_index": int(spec.params.get("beat_index", 1)),
            "prompt": prompt,
            "video_url": spec.params.get("video_url", ""),
            "duration": str(spec.params.get("duration", "4.5s")),
            "fps": 30,
        }

    async def handle_audio(spec: DAGNodeSpec, upstream: dict[str, Any]) -> dict[str, Any]:
        voice = str(spec.params.get("voice", "Aoede"))
        script = str(
            spec.params.get("script")
            or _first_upstream_str(upstream, "script", "CloudHost managed hosting on Google Cloud.")
        )
        return {
            "node_id": spec.node_id,
            "voice": voice,
            "track_type": str(spec.params.get("track_type", "voiceover")),
            "audio_url": spec.params.get("audio_url", ""),
            "script": script,
        }

    async def handle_master_video(spec: DAGNodeSpec, upstream: dict[str, Any]) -> dict[str, Any]:
        beat_entries: list[tuple[int, str, dict[str, Any]]] = []
        for pid, out in upstream.items():
            if isinstance(out, Mapping) and ("beat_index" in out or "video_url" in out or "video_path" in out):
                beat_entries.append((int(out.get("beat_index", 999)), pid, dict(out)))
        beat_entries.sort(key=lambda item: (item[0], item[1]))
        clip_ids = [pid for _, pid, _ in beat_entries]
        audio_ids = sorted(
            pid
            for pid, out in upstream.items()
            if isinstance(out, Mapping) and ("voice" in out or "audio_url" in out)
        )

        valid_beat_outs: list[dict[str, Any]] = []
        beat_video_paths: list[str] = []
        beat_durations: list[float] = []
        beat_captions: list[str] = []
        beat_audio_paths: list[str | None] = []
        beat_lipsync_flags: list[bool] = []
        for _, _, out in beat_entries:
            vp = str(out.get("video_path") or "")
            if vp and os.path.exists(vp):
                valid_beat_outs.append(out)
                beat_video_paths.append(vp)
                is_ls = bool(out.get("lipsync_applied"))
                bvo = str(out.get("beat_voiceover_path") or "")
                has_ls_vo = is_ls and bool(bvo) and os.path.exists(bvo)
                beat_lipsync_flags.append(has_ls_vo)
                beat_audio_paths.append(bvo if has_ls_vo else None)
                synced_dur = out.get("synced_duration_sec")
                if has_ls_vo and synced_dur:
                    dur_val = float(synced_dur)
                else:
                    dur_val = out.get("target_duration_seconds") or out.get("duration_seconds") or 0
                beat_durations.append(float(dur_val) if dur_val else 0.0)
                beat_captions.append(str(out.get("caption") or ""))

        video_url = str(spec.params.get("video_url", "") or "")
        video_path = ""
        master_meta: dict[str, Any] = {}
        voiceover_path = ""
        if beat_video_paths and (spec.params.get("render_media") or spec.params.get("stitch_beats", True)):
            from app.guided_video_renderer import derive_beat_caption_text, stitch_master_benchmark_video

            resolved_captions: list[str] = []
            for idx, out in enumerate(valid_beat_outs):
                resolved_captions.append(
                    derive_beat_caption_text(
                        str(out.get("prompt") or ""),
                        title=str(out.get("title") or ""),
                        explicit_caption=beat_captions[idx],
                    )
                )

            any_lipsync = any(beat_lipsync_flags)
            if any_lipsync:
                # Synthesize per-beat dry Gemini 3.8 TTS WAVs for non-talking B-roll beats so every beat stays aligned
                if spec.params.get("live_media") and spec.params.get("enable_tts", True):
                    try:
                        from app.genai_media_engines import synthesize_native_tts

                        for idx, cap_txt in enumerate(resolved_captions):
                            if beat_audio_paths[idx] or not cap_txt.strip():
                                continue
                            tts_hash = hashlib.sha256(
                                f"{spec.params.get('tts_voice', 'Aoede')}|b{idx + 1}|{cap_txt}".encode("utf-8")
                            ).hexdigest()[:10]
                            tts_target = os.path.join(
                                os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                                "media",
                                f"gs_tts_b{idx + 1}_{tts_hash}.wav",
                            )
                            tts_res = await run_in_threadpool(
                                synthesize_native_tts,
                                cap_txt,
                                voice_name=str(spec.params.get("tts_voice") or "Aoede"),
                                style="energetic, crisp 2026 performance social ad narration, punchy pacing, zero filler pauses",
                                output_path=tts_target,
                            )
                            if tts_res.get("ok") and tts_res.get("path") and os.path.exists(str(tts_res["path"])):
                                beat_audio_paths[idx] = str(tts_res["path"])
                    except Exception as tts_exc:
                        master_meta["broll_tts_warning"] = str(tts_exc)
            elif spec.params.get("live_media") and spec.params.get("enable_tts", True):
                # Existing single-pass Gemini 3.8 Flash TTS narration path when 0 beats use lip-sync
                narration_script = " ".join(c.rstrip(".") + "." for c in resolved_captions if c.strip())
                if narration_script.strip():
                    try:
                        from app.genai_media_engines import synthesize_native_tts

                        tts_hash = hashlib.sha256(
                            f"{spec.params.get('tts_voice', 'Aoede')}|{narration_script}".encode("utf-8")
                        ).hexdigest()[:10]
                        tts_target = os.path.join(
                            os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                            "media",
                            f"gs_tts_vo_{tts_hash}.wav",
                        )
                        tts_res = await run_in_threadpool(
                            synthesize_native_tts,
                            narration_script,
                            voice_name=str(spec.params.get("tts_voice") or "Aoede"),
                            style="energetic, crisp 2026 performance social ad narration, punchy pacing, zero filler pauses",
                            output_path=tts_target,
                        )
                        if tts_res.get("ok") and tts_res.get("path") and os.path.exists(str(tts_res["path"])):
                            voiceover_path = str(tts_res["path"])
                    except Exception:
                        voiceover_path = ""

            stitch_res = await run_in_threadpool(
                stitch_master_benchmark_video,
                beat_video_paths,
                aspect_ratio=str(spec.params.get("aspect_ratio", "16:9")),
                campaign_name=str(spec.params.get("campaign_name") or spec.params.get("title") or "AI Marketing Studio"),
                beat_durations=beat_durations if any(d > 0 for d in beat_durations) else None,
                beat_captions=resolved_captions if spec.params.get("enable_captions", True) else None,
                beat_audio_paths=beat_audio_paths if any_lipsync else None,
                beat_lipsync_flags=beat_lipsync_flags if any_lipsync else None,
                voiceover_audio_path=(None if any_lipsync else (voiceover_path or None)),
                transition_duration=float(spec.params.get("transition_duration", 0.25)),
                burn_captions=bool(spec.params.get("enable_captions", True)),
            )
            if stitch_res.get("ok"):
                video_path = str(stitch_res["path"])
                video_url = str(stitch_res["video_url"])
                master_meta = {
                    "filename": stitch_res.get("filename", ""),
                    "width": stitch_res.get("width", 0),
                    "height": stitch_res.get("height", 0),
                    "duration_sec": stitch_res.get("duration_sec", 0.0),
                    "has_audio": bool(stitch_res.get("has_audio", False)),
                    "size_bytes": int(stitch_res.get("size_bytes", 0)),
                    "beats_stitched": int(stitch_res.get("beats_stitched", len(beat_video_paths))),
                    "transitions_used": list(stitch_res.get("transitions_used") or []),
                    "captions_burned": bool(stitch_res.get("captions_burned", False)),
                    "audio_engine": str(stitch_res.get("audio_engine", "")),
                    "audio_sync_mode": str(
                        stitch_res.get(
                            "audio_sync_mode",
                            "per_beat_lipsync_aligned" if any_lipsync else "standard_single_pass",
                        )
                    ),
                    "lipsync_beats_count": int(
                        stitch_res.get("lipsync_beats_count", sum(1 for f in beat_lipsync_flags if f))
                    ),
                    "pacing_profile": str(stitch_res.get("pacing_profile", "")),
                    "voiceover_url": f"/media/{os.path.basename(voiceover_path)}" if voiceover_path else "",
                }

        return {
            "node_id": spec.node_id,
            "title": str(spec.params.get("title", "Master 1080p Stitched Ad")),
            "aspect_ratio": str(spec.params.get("aspect_ratio", "16:9")),
            "clips_merged": clip_ids,
            "audio_tracks_merged": audio_ids,
            "video_path": video_path,
            "video_url": video_url,
            **master_meta,
            "status": "stitched",
        }

    async def handle_expansion_matrix(spec: DAGNodeSpec, upstream: dict[str, Any]) -> dict[str, Any]:
        ratios = spec.params.get("aspect_ratios") or ["16:9", "9:16", "1:1"]
        return {
            "node_id": spec.node_id,
            "aspect_ratios": list(ratios),
            "source_nodes": sorted(upstream.keys()),
        }

    async def handle_strategy_dunford(spec: DAGNodeSpec, upstream: dict[str, Any]) -> dict[str, Any]:
        from app.strategy_engine import generate_dunford_positioning

        feat = str(spec.params.get("feature", "3X EdgeCache & NVMe Storage"))
        aud = str(spec.params.get("audience", "US High-Traffic WooCommerce Stores"))
        return await run_in_threadpool(generate_dunford_positioning, feature_focus=feat, target_audience=aud)

    async def handle_strategy_tows(spec: DAGNodeSpec, upstream: dict[str, Any]) -> dict[str, Any]:
        from app.strategy_engine import generate_tows_matrix

        return await run_in_threadpool(generate_tows_matrix)

    async def handle_strategy_5s(spec: DAGNodeSpec, upstream: dict[str, Any]) -> dict[str, Any]:
        from app.strategy_engine import generate_5s_objectives

        return await run_in_threadpool(generate_5s_objectives)

    async def handle_brief_master(spec: DAGNodeSpec, upstream: dict[str, Any]) -> dict[str, Any]:
        from app.briefing_engine import generate_master_creative_brief

        camp = str(spec.params.get("campaign_name", "CloudHost Speed Blitz 2026"))
        feat = str(spec.params.get("feature", "3X EdgeCache & NVMe Storage"))
        aud = str(spec.params.get("audience", "US High-Traffic WooCommerce Stores"))
        positioning = next(
            (v for v in upstream.values() if isinstance(v, Mapping) and "positioning_statement" in v),
            None,
        )
        return await run_in_threadpool(
            generate_master_creative_brief,
            campaign_name=camp,
            product_focus=feat,
            target_audience=aud,
            positioning_input=positioning,
        )

    async def handle_brief_specs(spec: DAGNodeSpec, upstream: dict[str, Any]) -> dict[str, Any]:
        from app.briefing_engine import generate_deliverable_spec_matrix

        return await run_in_threadpool(generate_deliverable_spec_matrix)

    async def handle_brief_raci(spec: DAGNodeSpec, upstream: dict[str, Any]) -> dict[str, Any]:
        from app.briefing_engine import generate_raci_matrix

        return await run_in_threadpool(generate_raci_matrix)

    async def handle_martech_consent(spec: DAGNodeSpec, upstream: dict[str, Any]) -> dict[str, Any]:
        from app.martech_engine import generate_consent_mode_v2_snippet

        mode = str(spec.params.get("mode", "advanced"))
        return await run_in_threadpool(generate_consent_mode_v2_snippet, mode=mode)

    async def handle_martech_sgtm(spec: DAGNodeSpec, upstream: dict[str, Any]) -> dict[str, Any]:
        from app.martech_engine import generate_sgtm_container_json

        return await run_in_threadpool(generate_sgtm_container_json)

    async def handle_martech_utm(spec: DAGNodeSpec, upstream: dict[str, Any]) -> dict[str, Any]:
        from app.martech_engine import generate_utm_taxonomy_sheet

        camp = str(spec.params.get("campaign_name", "cloudhost_speed_blitz_2026"))
        return await run_in_threadpool(generate_utm_taxonomy_sheet, campaign_name=camp)

    async def handle_execution_flighting(spec: DAGNodeSpec, upstream: dict[str, Any]) -> dict[str, Any]:
        from app.execution_engine import generate_race_flighting_schedule

        return await run_in_threadpool(generate_race_flighting_schedule)

    async def handle_execution_emails(spec: DAGNodeSpec, upstream: dict[str, Any]) -> dict[str, Any]:
        from app.execution_engine import generate_crm_lifecycle_emails

        camp = str(spec.params.get("campaign_name", "CloudHost Speed Blitz 2026"))
        feat = str(spec.params.get("feature", "3X EdgeCache & NVMe Storage"))
        return await run_in_threadpool(
            generate_crm_lifecycle_emails, campaign_name=camp, product_focus=feat
        )

    async def handle_execution_dco(spec: DAGNodeSpec, upstream: dict[str, Any]) -> dict[str, Any]:
        from app.execution_engine import generate_dco_catalog_feed

        return await run_in_threadpool(generate_dco_catalog_feed)

    async def handle_measurement_lift(spec: DAGNodeSpec, upstream: dict[str, Any]) -> dict[str, Any]:
        from app.measurement_engine import calculate_incremental_lift

        return await run_in_threadpool(calculate_incremental_lift)

    async def handle_measurement_triangulation(spec: DAGNodeSpec, upstream: dict[str, Any]) -> dict[str, Any]:
        from app.measurement_engine import generate_triangulated_dashboard

        return await run_in_threadpool(generate_triangulated_dashboard)

    async def handle_measurement_fatigue(spec: DAGNodeSpec, upstream: dict[str, Any]) -> dict[str, Any]:
        from app.measurement_engine import predict_creative_fatigue

        return await run_in_threadpool(predict_creative_fatigue)

    async def handle_measurement_postmortem(spec: DAGNodeSpec, upstream: dict[str, Any]) -> dict[str, Any]:
        from app.measurement_engine import generate_post_mortem_report

        camp = str(spec.params.get("campaign_name", "CloudHost Speed Blitz 2026"))
        return await run_in_threadpool(generate_post_mortem_report, campaign_name=camp)

    def _resolve_enrolled_spokesperson(presenter_id: str) -> dict[str, Any] | None:
        pid = str(presenter_id or "").strip()
        if not pid:
            return None
        try:
            from app.presenter_avatar_engine import PresenterStore

            prof = PresenterStore().get_presenter(pid)
            if prof and (prof.get("consent_recorded") or prof.get("consent_confirmed")):
                return prof
        except Exception:
            return None
        return None

    async def handle_nb3_keyframe_anchor(spec: DAGNodeSpec, upstream: dict[str, Any]) -> dict[str, Any]:
        from app.lipsync_engine import should_enable_lipsync
        from app.model_router import get_image_model

        beat_idx = int(spec.params.get("beat_index", 1))
        attempt = int(spec.params.get("attempt", 1))
        title = str(spec.params.get("title") or f"Beat {beat_idx}")
        caption = str(spec.params.get("caption") or "")
        campaign_name = str(spec.params.get("campaign_name") or _first_upstream_str(upstream, "campaign_name", "AI Marketing Studio"))
        brand_rules = str(spec.params.get("brand_rules") or _first_upstream_str(upstream, "brand_rules", ""))
        prompt = str(
            spec.params.get("prompt")
            or _first_upstream_str(upstream, "keyframe_anchor_prompt")
            or _first_upstream_str(upstream, "script", f"Locked brand hero keyframe for Beat {beat_idx}")
        )
        aspect_ratio = str(spec.params.get("aspect_ratio", "16:9"))
        model_used = str(spec.model or get_image_model())
        lipsync_mode_req = str(spec.params.get("lipsync_mode") or "auto")
        presenter_id_req = str(spec.params.get("presenter_id") or "").strip()
        first_frame_path = str(spec.params.get("first_frame_path") or "")
        last_frame_path = str(spec.params.get("last_frame_path") or "")
        upstream_spokesperson_locked = any(
            isinstance(v, Mapping) and bool(v.get("spokesperson_locked"))
            for v in upstream.values()
        )
        hero_ref_path = str(
            spec.params.get("hero_reference_path")
            or _first_upstream_str(upstream, "hero_reference_path", "")
            or (
                _first_upstream_str(upstream, "first_frame_path", "")
                if (beat_idx > 1 and not upstream_spokesperson_locked)
                else ""
            )
        )
        keyframe_url = f"/media/{os.path.basename(first_frame_path)}" if first_frame_path and os.path.exists(first_frame_path) else ""
        engine = "nb3_anchor_spec"
        live_error = ""
        keyframe_sanity: dict[str, Any] | None = None
        spokesperson_locked = False
        locked_presenter_id = ""
        locked_presenter_name = ""

        # Talking beat with enrolled marketer spokesperson -> lock real calibrated hero frame directly
        if presenter_id_req:
            ls_check = should_enable_lipsync(
                prompt, title=title, caption=caption, mode=lipsync_mode_req
            )
            if ls_check["enabled"]:
                spokesperson = _resolve_enrolled_spokesperson(presenter_id_req)
                if spokesperson:
                    hero_cand = str(
                        spokesperson.get("hero_image_path")
                        or spokesperson.get("portrait_path")
                        or ""
                    )
                    if hero_cand and os.path.exists(hero_cand):
                        first_frame_path = hero_cand
                        keyframe_url = str(
                            spokesperson.get("hero_image_url")
                            or spokesperson.get("portrait_url")
                            or f"/api/studio/presenters/{presenter_id_req}/hero"
                        )
                        engine = "spokesperson_hero_lock"
                        spokesperson_locked = True
                        locked_presenter_id = presenter_id_req
                        locked_presenter_name = str(
                            spokesperson.get("display_name") or spokesperson.get("name") or ""
                        )

        if spec.params.get("live_media") and not spokesperson_locked:
            from app.decision_benchmark_gate import inspect_keyframe_physical_realism
            from app.genai_media_engines import generate_nano_banana_image
            from app.guided_video_renderer import build_2026_camera_choreography_prompt

            total_beats = int(spec.params.get("total_beats", 3))
            ref_paths = [hero_ref_path] if (beat_idx > 1 and hero_ref_path and os.path.exists(hero_ref_path)) else None
            nb3_prompt = build_2026_camera_choreography_prompt(
                prompt,
                title=title,
                campaign_name=campaign_name,
                beat_index=beat_idx,
                total_beats=total_beats,
                aspect_ratio=aspect_ratio,
                brand_rules=brand_rules,
                stage="keyframe",
                has_hero_reference=bool(ref_paths),
            )
            for kf_try in range(1, 3):
                kf_hash = hashlib.sha256(
                    f"nb3_v2026_locked|{campaign_name}|{beat_idx}|{attempt}|{kf_try}|{aspect_ratio}|{nb3_prompt}|{hero_ref_path}".encode("utf-8")
                ).hexdigest()[:10]
                nb3_target = os.path.join(
                    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                    "media",
                    f"nb3_kf_b{beat_idx}_a{attempt}_r{kf_try}_{kf_hash}.png",
                )
                res = await run_in_threadpool(
                    generate_nano_banana_image,
                    nb3_prompt,
                    aspect_ratio=aspect_ratio,
                    image_size="1K",
                    reference_image_paths=ref_paths,
                    output_path=nb3_target,
                )
                if res.get("ok") and res.get("path") and os.path.exists(str(res["path"])):
                    first_frame_path = str(res["path"])
                    keyframe_url = f"/media/{os.path.basename(first_frame_path)}"
                    engine = str(res.get("engine") or "nano_banana_3")
                    live_error = ""
                    keyframe_sanity = await run_in_threadpool(
                        inspect_keyframe_physical_realism,
                        first_frame_path,
                        prompt=prompt,
                        brand_rules=brand_rules,
                        hero_reference_path=hero_ref_path if (beat_idx > 1 and hero_ref_path) else None,
                    )
                    if keyframe_sanity.get("passed", True) or kf_try >= 2:
                        break
                    defect_str = "; ".join(keyframe_sanity.get("defects") or [])
                    fix_str = str(keyframe_sanity.get("fix_instruction") or "").strip()
                    nb3_prompt = (
                        f"{nb3_prompt} MANDATORY PHYSICAL REPAIR (fix defects from prior draft: {defect_str}): "
                        f"{fix_str or 'Render exact real-world 2-panel hardware geometry, consistent camera lens count, and zero gibberish text.'}"
                    )
                else:
                    live_error = str(res.get("error") or "")
                    break

        if (spec.params.get("render_media") or spec.params.get("live_media")) and not (first_frame_path and os.path.exists(first_frame_path)):
            from app.guided_video_renderer import render_branded_keyframe_png

            kf_res = await run_in_threadpool(
                render_branded_keyframe_png,
                prompt,
                title=title,
                campaign_name=campaign_name,
                beat_index=beat_idx,
                attempt=attempt,
                aspect_ratio=aspect_ratio,
                brand_rules=brand_rules,
            )
            if kf_res.get("ok"):
                first_frame_path = str(kf_res["path"])
                keyframe_url = str(kf_res["keyframe_url"])
                engine = str(kf_res.get("engine") or "studio_keyframe_renderer")

        resolved_hero_ref = (
            ""
            if spokesperson_locked
            else (first_frame_path if beat_idx == 1 else (hero_ref_path or first_frame_path))
        )
        return {
            "node_id": spec.node_id,
            "beat_index": beat_idx,
            "title": title,
            "caption": caption,
            "campaign_name": campaign_name,
            "model_used": model_used,
            "engine": engine,
            "aspect_ratio": aspect_ratio,
            "prompt": prompt,
            "first_frame_path": first_frame_path,
            "last_frame_path": last_frame_path,
            "hero_reference_path": resolved_hero_ref,
            "keyframe_url": keyframe_url,
            "keyframe_sanity": keyframe_sanity,
            "live_error": live_error,
            "keyframe_locked": True,
            "spokesperson_locked": spokesperson_locked,
            "presenter_id": locked_presenter_id,
            "presenter_name": locked_presenter_name,
        }

    async def handle_omni_video_beat(spec: DAGNodeSpec, upstream: dict[str, Any]) -> dict[str, Any]:
        from app.lipsync_engine import (
            generate_lipsynced_beat_video,
            should_enable_lipsync,
            synthesize_cloned_spokesperson_tts,
        )
        from app.model_router import get_lipsync_model, get_video_fallback_model, get_video_model

        beat_idx = int(spec.params.get("beat_index", 1))
        attempt = int(spec.params.get("attempt", 1))
        title = str(spec.params.get("title") or _first_upstream_str(upstream, "title", f"Beat {beat_idx}"))
        caption = str(spec.params.get("caption") or _first_upstream_str(upstream, "caption", "") or "")
        campaign_name = str(spec.params.get("campaign_name") or _first_upstream_str(upstream, "campaign_name", "AI Marketing Studio"))
        model_used = str(spec.model or get_video_model())
        aspect_ratio = str(spec.params.get("aspect_ratio", "16:9"))
        duration_sec = int(spec.params.get("duration_seconds", 5))
        lipsync_mode_req = str(spec.params.get("lipsync_mode") or "auto")
        tts_voice = str(spec.params.get("tts_voice") or "Aoede")
        presenter_id_req = str(
            spec.params.get("presenter_id")
            or _first_upstream_str(upstream, "presenter_id", "")
            or ""
        ).strip()
        first_frame = str(
            spec.params.get("first_frame_path")
            or _first_upstream_str(upstream, "first_frame_path", "")
        )
        last_frame = str(
            spec.params.get("last_frame_path")
            or _first_upstream_str(upstream, "last_frame_path", "")
        )
        hero_ref_path = str(
            spec.params.get("hero_reference_path")
            or _first_upstream_str(upstream, "hero_reference_path", "")
            or first_frame
        )
        keyframe_url = str(
            spec.params.get("keyframe_url")
            or _first_upstream_str(upstream, "keyframe_url", "")
        )
        if not keyframe_url and first_frame and os.path.exists(first_frame):
            keyframe_url = f"/media/{os.path.basename(first_frame)}"
        prev_interaction_id = str(
            spec.params.get("previous_interaction_id")
            or _first_upstream_str(upstream, "interaction_id", "")
        ) or None
        prompt = str(
            spec.params.get("prompt")
            or _first_upstream_str(upstream, "surgical_edit_prompt")
            or _first_upstream_str(upstream, "prompt", f"Fluid commercial motion for Beat {beat_idx}")
        )
        task = str(spec.params.get("task") or ("edit" if prev_interaction_id else ("image_to_video" if first_frame else "reference_to_video")))
        video_path = str(spec.params.get("video_path") or "")
        video_url = str(spec.params.get("video_url") or "")
        interaction_id = f"omni_int_b{beat_idx}_a{attempt}_{hashlib.sha256(prompt.encode('utf-8')).hexdigest()[:8]}"
        engine = "gemini_omni_1.2_graph"
        live_error = ""

        ls_dec = should_enable_lipsync(
            prompt, title=title, caption=caption, mode=lipsync_mode_req
        )
        lipsync_mode = str(ls_dec["mode"])
        lipsync_applied = False
        lipsync_reason = str(ls_dec["reason"])
        beat_voiceover_path = ""
        synced_duration_sec: float | None = None

        spokesperson_prof: dict[str, Any] | None = None
        active_presenter_id = ""
        active_presenter_name = ""
        voice_cloned = False
        if ls_dec["enabled"] and presenter_id_req:
            spokesperson_prof = _resolve_enrolled_spokesperson(presenter_id_req)
            if spokesperson_prof:
                active_presenter_id = presenter_id_req
                active_presenter_name = str(
                    spokesperson_prof.get("display_name") or spokesperson_prof.get("name") or ""
                )
                hero_cand = str(
                    spokesperson_prof.get("hero_image_path")
                    or spokesperson_prof.get("portrait_path")
                    or ""
                )
                if hero_cand and os.path.exists(hero_cand):
                    first_frame = hero_cand
                    keyframe_url = str(
                        spokesperson_prof.get("hero_image_url")
                        or spokesperson_prof.get("portrait_url")
                        or keyframe_url
                    )

        if spec.params.get("live_media"):
            # Path 0: Built-in default-where-required Omni 1.2 Flash frozen_audio lip-sync for talking shots
            if ls_dec["enabled"] and first_frame and os.path.exists(first_frame):
                from app.genai_media_engines import synthesize_native_tts
                from app.guided_video_renderer import derive_beat_caption_text

                spoken_line = derive_beat_caption_text(
                    prompt, title=title, explicit_caption=caption
                )
                if spoken_line.strip():
                    ls_hash = hashlib.sha256(
                        f"lipsync_ls|{campaign_name}|{beat_idx}|{attempt}|{aspect_ratio}|{tts_voice}|{active_presenter_id}|{spoken_line}|{prompt}".encode("utf-8")
                    ).hexdigest()[:10]
                    media_root = os.path.join(
                        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                        "media",
                    )
                    dry_tts_target = os.path.join(
                        media_root, f"ls_dry_tts_b{beat_idx}_a{attempt}_{ls_hash}.wav"
                    )
                    ls_vid_target = os.path.join(
                        media_root, f"omni12_lipsync_b{beat_idx}_a{attempt}_{ls_hash}.mp4"
                    )
                    try:
                        voice_ref_wav = str(
                            (spokesperson_prof or {}).get("voice_ref_wav")
                            or (spokesperson_prof or {}).get("voice_ref_path")
                            or ""
                        )
                        if spokesperson_prof and voice_ref_wav and os.path.exists(voice_ref_wav):
                            tts_res = await run_in_threadpool(
                                synthesize_cloned_spokesperson_tts,
                                spoken_line,
                                voice_ref_wav=voice_ref_wav,
                                out_wav=dry_tts_target,
                                pronunciation_overrides=spokesperson_prof.get("pronunciation_overrides"),
                                fallback_voice_name=tts_voice,
                            )
                            voice_cloned = bool(tts_res.get("voice_cloned"))
                        else:
                            tts_res = await run_in_threadpool(
                                synthesize_native_tts,
                                spoken_line,
                                voice_name=tts_voice,
                                style="natural, clear commercial on-camera presenter speech, crisp articulation, zero filler pauses",
                                output_path=dry_tts_target,
                            )
                        if tts_res.get("ok") and tts_res.get("path") and os.path.exists(str(tts_res["path"])):
                            ls_res = await run_in_threadpool(
                                generate_lipsynced_beat_video,
                                prompt=prompt,
                                first_frame_path=first_frame,
                                dry_tts_wav=str(tts_res["path"]),
                                output_path=ls_vid_target,
                                aspect_ratio=aspect_ratio,
                                spokesperson_profile=spokesperson_prof,
                            )
                            if ls_res.get("ok") and ls_res.get("path") and os.path.exists(str(ls_res["path"])):
                                video_path = str(ls_res["path"])
                                video_url = f"/media/{os.path.basename(video_path)}"
                                engine = str(ls_res.get("engine") or "omni_12_lipsync_frozen_audio")
                                model_used = str(ls_res.get("model_used") or get_lipsync_model())
                                lipsync_applied = True
                                beat_voiceover_path = str(ls_res.get("beat_voiceover_path") or "")
                                synced_duration_sec = float(ls_res.get("duration_sec") or duration_sec)
                                duration_sec = max(1, int(round(synced_duration_sec)))
                            else:
                                fb_reason = str(ls_res.get("reason") or "lipsync_failed")
                                lipsync_reason = f"{lipsync_reason}; fallback:{fb_reason}"
                        else:
                            lipsync_reason = f"{lipsync_reason}; fallback:tts_unavailable"
                    except Exception as ls_exc:
                        lipsync_reason = f"{lipsync_reason}; fallback:{ls_exc}"

            if not lipsync_applied:
                from app.genai_media_engines import generate_omni_or_veo_video
                from app.guided_video_renderer import build_2026_camera_choreography_prompt

                total_beats = int(spec.params.get("total_beats", 3))
                brand_rules_vid = str(spec.params.get("brand_rules") or _first_upstream_str(upstream, "brand_rules", ""))
                choreo_prompt = build_2026_camera_choreography_prompt(
                    prompt,
                    title=title,
                    campaign_name=campaign_name,
                    beat_index=beat_idx,
                    total_beats=total_beats,
                    aspect_ratio=aspect_ratio,
                    brand_rules=brand_rules_vid,
                    stage="video",
                )
                # Request >=4s from Omni/Veo for fluid physics; stitcher applies subtractive 2026 hook trim down to target_duration_seconds
                api_duration_sec = max(4, int(duration_sec))
                vid_hash = hashlib.sha256(f"omni_v2026|{campaign_name}|{beat_idx}|{attempt}|{aspect_ratio}|{choreo_prompt}".encode("utf-8")).hexdigest()[:10]
                live_target = os.path.join(
                    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                    "media",
                    f"omni_beat_b{beat_idx}_a{attempt}_{vid_hash}.mp4",
                )
                gen_res = await run_in_threadpool(
                    generate_omni_or_veo_video,
                    choreo_prompt,
                    task=task,
                    aspect_ratio=aspect_ratio,
                    duration_seconds=api_duration_sec,
                    resolution="720p",
                    first_frame_path=first_frame or None,
                    last_frame_path=last_frame or None,
                    previous_interaction_id=prev_interaction_id if (prev_interaction_id and not prev_interaction_id.startswith("omni_int_")) else None,
                    model_choice=model_used,
                    output_path=live_target,
                    poll_interval=4.0,
                    max_wait_sec=150.0,
                )
                if not (gen_res.get("ok") and gen_res.get("path") and os.path.exists(str(gen_res.get("path")))):
                    live_error = str(gen_res.get("error") or "")
                    # Attempt Veo 3.1 Fast fallback on us-central1 before falling back to local draft preview
                    veo_target = os.path.join(
                        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                        "media",
                        f"veo_beat_b{beat_idx}_a{attempt}_{vid_hash}.mp4",
                    )
                    from app.model_router import create_genai_client

                    try:
                        veo_client = create_genai_client(location="us-central1")
                        veo_res = await run_in_threadpool(
                            generate_omni_or_veo_video,
                            choreo_prompt,
                            task="image_to_video" if first_frame else "text_to_video",
                            aspect_ratio=aspect_ratio,
                            duration_seconds=api_duration_sec,
                            reference_image_paths=[first_frame] if first_frame else None,
                            model_choice=get_video_fallback_model(),
                            output_path=veo_target,
                            poll_interval=4.0,
                            max_wait_sec=150.0,
                            client=veo_client,
                        )
                        if veo_res.get("ok") and veo_res.get("path") and os.path.exists(str(veo_res.get("path"))):
                            gen_res = veo_res
                            live_error = ""
                        elif veo_res.get("error"):
                            live_error = f"{live_error}; veo_fallback: {veo_res.get('error')}".strip("; ")
                    except Exception as veo_exc:
                        live_error = f"{live_error}; veo_fallback: {veo_exc}".strip("; ")

                if gen_res.get("ok") and gen_res.get("path") and os.path.exists(str(gen_res.get("path"))):
                    video_path = str(gen_res.get("path"))
                    video_url = f"/media/{os.path.basename(video_path)}"
                    interaction_id = str(gen_res.get("interaction_id") or interaction_id)
                    engine = str(gen_res.get("engine") or "gemini_omni_1.2")

        if (spec.params.get("render_media") or spec.params.get("live_media")) and not (video_path and os.path.exists(video_path)):
            from app.guided_video_renderer import render_studio_beat_mp4

            local_res = await run_in_threadpool(
                render_studio_beat_mp4,
                first_frame,
                prompt=prompt,
                title=title,
                campaign_name=campaign_name,
                beat_index=beat_idx,
                attempt=attempt,
                aspect_ratio=aspect_ratio,
                duration_seconds=duration_sec,
            )
            if local_res.get("ok"):
                video_path = str(local_res["path"])
                video_url = str(local_res["video_url"])
                if not first_frame and local_res.get("keyframe_path"):
                    first_frame = str(local_res["keyframe_path"])
                if not keyframe_url and local_res.get("keyframe_url"):
                    keyframe_url = str(local_res["keyframe_url"])
                engine = str(local_res.get("engine") or "studio_ffmpeg_motion")

        keyframe_locked = bool(
            spec.params.get("keyframe_locked")
            or any(
                isinstance(v, Mapping) and bool(v.get("keyframe_locked"))
                for v in upstream.values()
            )
            or bool(first_frame)
            or bool(prev_interaction_id)
        )
        return {
            "node_id": spec.node_id,
            "beat_index": beat_idx,
            "attempt": attempt,
            "title": title,
            "caption": caption,
            "campaign_name": campaign_name,
            "model_used": model_used,
            "engine": engine,
            "task_used": task,
            "aspect_ratio": aspect_ratio,
            "duration_seconds": duration_sec,
            "synced_duration_sec": synced_duration_sec,
            "lipsync_mode": lipsync_mode,
            "lipsync_applied": lipsync_applied,
            "lipsync_reason": lipsync_reason,
            "beat_voiceover_path": beat_voiceover_path,
            "presenter_id": active_presenter_id,
            "presenter_name": active_presenter_name,
            "voice_cloned": voice_cloned,
            "prompt": prompt,
            "first_frame_path": first_frame,
            "last_frame_path": last_frame,
            "hero_reference_path": hero_ref_path,
            "keyframe_url": keyframe_url,
            "keyframe_locked": keyframe_locked,
            "video_path": video_path,
            "video_url": video_url,
            "interaction_id": interaction_id,
            "previous_interaction_id": prev_interaction_id,
            "live_error": live_error,
        }

    async def handle_gemini4_repair_surgeon(spec: DAGNodeSpec, upstream: dict[str, Any]) -> dict[str, Any]:
        from app.decision_benchmark_gate import diagnose_benchmark_failures_with_gemini4

        scorecard = next(
            (v for v in upstream.values() if isinstance(v, Mapping) and "route_action" in v),
            dict(spec.params.get("scorecard") or {}),
        )
        orig_prompt = str(
            spec.params.get("original_prompt")
            or _first_upstream_str(upstream, "prompt", "Marketing video beat")
        )
        brand_rules = str(spec.params.get("brand_rules") or "")
        diag = await run_in_threadpool(
            diagnose_benchmark_failures_with_gemini4,
            dict(scorecard),
            original_prompt=orig_prompt,
            brand_rules=brand_rules,
            model_name=spec.model or None,
        )
        diag["node_id"] = spec.node_id
        diag["beat_index"] = int(spec.params.get("beat_index", 1))
        diag["attempt"] = int(spec.params.get("attempt", 1))
        if isinstance(scorecard, Mapping) and scorecard.get("interaction_id"):
            diag["interaction_id"] = scorecard["interaction_id"]
        return diag

    async def handle_decision1_benchmark_gate(spec: DAGNodeSpec, upstream: dict[str, Any]) -> dict[str, Any]:
        from app.decision_benchmark_gate import (
            DEFAULT_EDIT_THRESHOLD,
            DEFAULT_PASS_THRESHOLD,
            MARKETING_BENCHMARK_CRITERIA,
            evaluate_video_marketing_benchmarks,
            parse_decision1_response,
        )
        from app.model_router import (
            get_decision_model,
            get_image_model,
            get_strategy_critic_model,
            get_video_model,
        )

        beat_idx = int(spec.params.get("beat_index", 1))
        attempt = int(spec.params.get("attempt", 1))
        max_repair_rounds = int(spec.params.get("max_repair_rounds", 2))
        pass_threshold = float(spec.params.get("pass_threshold", DEFAULT_PASS_THRESHOLD))
        edit_threshold = float(spec.params.get("edit_threshold", DEFAULT_EDIT_THRESHOLD))
        aspect_ratio = str(spec.params.get("aspect_ratio", "16:9"))
        brand_rules = str(spec.params.get("brand_rules", ""))

        beat_out = next(
            (v for v in upstream.values() if isinstance(v, Mapping) and "interaction_id" in v),
            {},
        )
        prompt = str(
            spec.params.get("prompt")
            or (beat_out.get("prompt") if isinstance(beat_out, Mapping) else "")
            or _first_upstream_str(upstream, "prompt", f"Marketing video beat {beat_idx}")
        )
        video_path = str(
            spec.params.get("video_path")
            or (beat_out.get("video_path") if isinstance(beat_out, Mapping) else "")
            or ""
        )
        interaction_id = str(
            spec.params.get("interaction_id")
            or (beat_out.get("interaction_id") if isinstance(beat_out, Mapping) else "")
            or ""
        )
        first_frame = str(
            spec.params.get("first_frame_path")
            or (beat_out.get("first_frame_path") if isinstance(beat_out, Mapping) else "")
            or ""
        )
        hero_ref_path = str(
            spec.params.get("hero_reference_path")
            or (beat_out.get("hero_reference_path") if isinstance(beat_out, Mapping) else "")
            or ""
        )
        total_b = int(spec.params.get("total_beats") or 3)
        keyframe_locked = bool(
            spec.params.get("keyframe_locked")
            or (beat_out.get("keyframe_locked") if isinstance(beat_out, Mapping) else False)
            or bool(first_frame)
        )

        # Optional deterministic score overrides by attempt for tests / dry-run calibration demos
        sim_scores = spec.params.get("simulated_scores_by_attempt")
        if isinstance(sim_scores, Mapping) and str(attempt) in {str(k) for k in sim_scores}:
            raw_override = sim_scores.get(str(attempt), sim_scores.get(attempt))
            if isinstance(raw_override, (int, float)):
                p_val = max(0.01, min(0.99, float(raw_override)))
                sim_decisions = {
                    c.key: {"noul": p_val, "confidence": max(p_val, 1.0 - p_val)}
                    for c in MARKETING_BENCHMARK_CRITERIA
                }
                sim_decisions["broadcast_readiness"] = {"score": round(p_val * 4.0, 3)}
            else:
                sim_decisions = dict(raw_override or {})
            scorecard = parse_decision1_response(
                {"decisions": sim_decisions, "usage": {"total_input_tokens": 0, "total_output_tokens": 0}},
                pass_threshold=pass_threshold,
                edit_threshold=edit_threshold,
                model_used=spec.model or get_decision_model(),
                judge_mode="calibrated_simulation_override",
            )
        else:
            scorecard = await run_in_threadpool(
                evaluate_video_marketing_benchmarks,
                prompt=prompt,
                brand_rules=brand_rules,
                aspect_ratio=aspect_ratio,
                video_path=video_path or None,
                keyframe_paths=[first_frame] if first_frame else None,
                hero_reference_path=hero_ref_path if (beat_idx > 1 and hero_ref_path) else None,
                pass_threshold=pass_threshold,
                edit_threshold=edit_threshold,
                keyframe_locked=keyframe_locked,
                beat_index=beat_idx,
                total_beats=total_b,
                pre_overlay_stage=True,
                model_name=spec.model or get_decision_model(),
            )

        scorecard["node_id"] = spec.node_id
        scorecard["beat_index"] = beat_idx
        scorecard["attempt"] = attempt
        scorecard["title"] = str(spec.params.get("title") or (beat_out.get("title") if isinstance(beat_out, Mapping) else "") or f"Beat {beat_idx}")
        scorecard["prompt"] = prompt
        scorecard["caption"] = str(spec.params.get("caption") or (beat_out.get("caption") if isinstance(beat_out, Mapping) else "") or "")
        scorecard["target_duration_seconds"] = int(spec.params.get("duration_seconds") or (beat_out.get("duration_seconds") if isinstance(beat_out, Mapping) else 4) or 4)
        scorecard["video_path"] = video_path
        scorecard["video_url"] = str(beat_out.get("video_url", "")) if isinstance(beat_out, Mapping) else ""
        scorecard["keyframe_url"] = str(beat_out.get("keyframe_url", "")) if isinstance(beat_out, Mapping) else ""
        scorecard["hero_reference_path"] = hero_ref_path
        scorecard["engine"] = str(beat_out.get("engine", "")) if isinstance(beat_out, Mapping) else ""
        scorecard["interaction_id"] = interaction_id
        scorecard["lipsync_mode"] = str(
            (beat_out.get("lipsync_mode") if isinstance(beat_out, Mapping) else None)
            or spec.params.get("lipsync_mode")
            or "auto"
        )
        scorecard["lipsync_applied"] = bool(
            beat_out.get("lipsync_applied", False) if isinstance(beat_out, Mapping) else False
        )
        scorecard["lipsync_reason"] = str(
            beat_out.get("lipsync_reason", "") if isinstance(beat_out, Mapping) else ""
        )
        scorecard["beat_voiceover_path"] = str(
            beat_out.get("beat_voiceover_path", "") if isinstance(beat_out, Mapping) else ""
        )
        scorecard["synced_duration_sec"] = (
            beat_out.get("synced_duration_sec") if isinstance(beat_out, Mapping) else None
        )
        scorecard["presenter_id"] = str(
            (beat_out.get("presenter_id") if isinstance(beat_out, Mapping) else None) or ""
        )
        scorecard["presenter_name"] = str(
            (beat_out.get("presenter_name") if isinstance(beat_out, Mapping) else None) or ""
        )
        scorecard["voice_cloned"] = bool(
            beat_out.get("voice_cloned", False) if isinstance(beat_out, Mapping) else False
        )
        scorecard["first_frame_path"] = first_frame

        # Best-Attempt Ratchet: never degrade to a lower-scoring repair clip on the final attempt
        prior_best = spec.params.get("prior_best_candidate")
        if (
            isinstance(prior_best, Mapping)
            and not scorecard["passed"]
            and attempt > max_repair_rounds
            and float(prior_best.get("overall_score_pct") or 0.0) > float(scorecard.get("overall_score_pct") or 0.0)
            and prior_best.get("video_path")
            and os.path.exists(str(prior_best["video_path"]))
        ):
            scorecard["video_path"] = str(prior_best["video_path"])
            scorecard["video_url"] = str(prior_best.get("video_url") or scorecard["video_url"])
            scorecard["keyframe_url"] = str(prior_best.get("keyframe_url") or scorecard["keyframe_url"])
            scorecard["overall_score_pct"] = float(prior_best["overall_score_pct"])
            scorecard["overall_probability"] = round(float(prior_best["overall_score_pct"]) / 100.0, 4)
            scorecard["ratcheted_from_attempt"] = int(prior_best.get("attempt") or 1)
            if prior_best.get("lipsync_applied") is not None:
                scorecard["lipsync_applied"] = bool(prior_best.get("lipsync_applied"))
                scorecard["beat_voiceover_path"] = str(prior_best.get("beat_voiceover_path") or "")
                scorecard["synced_duration_sec"] = prior_best.get("synced_duration_sec")
                scorecard["engine"] = str(prior_best.get("engine") or scorecard["engine"])
                scorecard["presenter_id"] = str(prior_best.get("presenter_id") or scorecard["presenter_id"])
                scorecard["presenter_name"] = str(prior_best.get("presenter_name") or scorecard["presenter_name"])
                scorecard["voice_cloned"] = bool(prior_best.get("voice_cloned", scorecard["voice_cloned"]))
            if prior_best.get("visual_critique"):
                scorecard["visual_critique"] = str(prior_best["visual_critique"])

        best_candidate_for_next = (
            dict(prior_best)
            if (
                isinstance(prior_best, Mapping)
                and float(prior_best.get("overall_score_pct") or 0.0) >= float(scorecard.get("overall_score_pct") or 0.0)
                and prior_best.get("video_path")
            )
            else {
                "attempt": attempt,
                "overall_score_pct": float(scorecard.get("overall_score_pct") or 0.0),
                "video_path": video_path,
                "video_url": scorecard["video_url"],
                "keyframe_url": scorecard["keyframe_url"],
                "engine": scorecard["engine"],
                "lipsync_applied": scorecard["lipsync_applied"],
                "beat_voiceover_path": scorecard["beat_voiceover_path"],
                "synced_duration_sec": scorecard["synced_duration_sec"],
                "presenter_id": scorecard["presenter_id"],
                "presenter_name": scorecard["presenter_name"],
                "voice_cloned": scorecard["voice_cloned"],
                "visual_critique": str(scorecard.get("visual_critique") or ""),
            }
        )

        # ComfyUI-borrowed Dynamic Subgraph Expansion: self-heal ONLY this failing beat
        if not scorecard["passed"] and attempt <= max_repair_rounds:
            next_attempt = attempt + 1
            base_id = str(spec.params.get("beat_base_id") or f"beat_{beat_idx}")
            route_action = scorecard["route_action"]
            surgeon_id = f"{base_id}_repair_diag_a{next_attempt}"
            omni_id = f"{base_id}_omni_a{next_attempt}"
            next_gate_id = f"{base_id}_gate_a{next_attempt}"
            render_media_flag = bool(spec.params.get("render_media", False))
            live_media_flag = bool(spec.params.get("live_media", False))
            camp_name = str(spec.params.get("campaign_name") or (beat_out.get("campaign_name") if isinstance(beat_out, Mapping) else "") or "AI Marketing Studio")
            beat_title = str(spec.params.get("title") or (beat_out.get("title") if isinstance(beat_out, Mapping) else "") or f"Beat {beat_idx}")
            dur_s = int(spec.params.get("duration_seconds") or (beat_out.get("duration_seconds") if isinstance(beat_out, Mapping) else 4) or 4)
            total_b = int(spec.params.get("total_beats") or 3)
            cap_str = str(spec.params.get("caption") or "")
            ls_mode_pass = str(spec.params.get("lipsync_mode") or scorecard["lipsync_mode"] or "auto")
            tts_voice_pass = str(spec.params.get("tts_voice") or "Aoede")
            presenter_id_pass = str(spec.params.get("presenter_id") or scorecard["presenter_id"] or "")
            expanded_nodes: list[dict[str, Any]] = [
                {
                    "node_id": surgeon_id,
                    "node_type": "gemini4_repair_surgeon",
                    "model": get_strategy_critic_model(),
                    "parent_ids": [spec.node_id],
                    "params": {
                        "beat_index": beat_idx,
                        "attempt": next_attempt,
                        "original_prompt": prompt,
                        "brand_rules": brand_rules,
                    },
                }
            ]
            if route_action == "REGENERATE_NB3_ANCHOR":
                nb3_id = f"{base_id}_nb3_a{next_attempt}"
                expanded_nodes.append(
                    {
                        "node_id": nb3_id,
                        "node_type": "nb3_keyframe_anchor",
                        "model": get_image_model(),
                        "parent_ids": [surgeon_id],
                        "params": {
                            "beat_index": beat_idx,
                            "total_beats": total_b,
                            "attempt": next_attempt,
                            "title": beat_title,
                            "caption": cap_str,
                            "campaign_name": camp_name,
                            "brand_rules": brand_rules,
                            "aspect_ratio": aspect_ratio,
                            "lipsync_mode": ls_mode_pass,
                            "presenter_id": presenter_id_pass,
                            "hero_reference_path": hero_ref_path if beat_idx > 1 else "",
                            "live_media": live_media_flag,
                            "render_media": render_media_flag,
                        },
                    }
                )
                omni_parents = [surgeon_id, nb3_id]
                omni_task = "image_to_video"
                prev_int = None
            else:
                omni_parents = [surgeon_id]
                omni_task = "edit"
                prev_int = interaction_id

            expanded_nodes.append(
                {
                    "node_id": omni_id,
                    "node_type": "omni_video_beat",
                    "model": get_video_model(),
                    "parent_ids": omni_parents,
                    "params": {
                        "beat_index": beat_idx,
                        "total_beats": total_b,
                        "attempt": next_attempt,
                        "title": beat_title,
                        "caption": cap_str,
                        "campaign_name": camp_name,
                        "brand_rules": brand_rules,
                        "aspect_ratio": aspect_ratio,
                        "duration_seconds": dur_s,
                        "lipsync_mode": ls_mode_pass,
                        "tts_voice": tts_voice_pass,
                        "presenter_id": presenter_id_pass,
                        "first_frame_path": first_frame if route_action != "REGENERATE_NB3_ANCHOR" else "",
                        "hero_reference_path": hero_ref_path if beat_idx > 1 else "",
                        "keyframe_url": str(beat_out.get("keyframe_url", "")) if (isinstance(beat_out, Mapping) and route_action != "REGENERATE_NB3_ANCHOR") else "",
                        "task": omni_task,
                        "previous_interaction_id": prev_int,
                        "keyframe_locked": True,
                        "live_media": live_media_flag,
                        "render_media": render_media_flag,
                    },
                }
            )
            expanded_nodes.append(
                {
                    "node_id": next_gate_id,
                    "node_type": "decision1_benchmark_gate",
                    "model": get_decision_model(),
                    "parent_ids": [omni_id],
                    "params": {
                        "beat_index": beat_idx,
                        "total_beats": total_b,
                        "beat_base_id": base_id,
                        "title": beat_title,
                        "caption": cap_str,
                        "campaign_name": camp_name,
                        "duration_seconds": dur_s,
                        "lipsync_mode": ls_mode_pass,
                        "tts_voice": tts_voice_pass,
                        "presenter_id": presenter_id_pass,
                        "attempt": next_attempt,
                        "max_repair_rounds": max_repair_rounds,
                        "pass_threshold": pass_threshold,
                        "edit_threshold": edit_threshold,
                        "aspect_ratio": aspect_ratio,
                        "brand_rules": brand_rules,
                        "live_media": live_media_flag,
                        "render_media": render_media_flag,
                        "prior_best_candidate": best_candidate_for_next,
                        **(
                            {"simulated_scores_by_attempt": sim_scores}
                            if sim_scores is not None
                            else {}
                        ),
                    },
                }
            )
            scorecard["__dag_expand__"] = {
                "nodes": expanded_nodes,
                "reason": (
                    f"Beat {beat_idx} scored {scorecard['overall_score_pct']}% "
                    f"(< {pass_threshold * 100:.0f}%): expanding {route_action} repair round {next_attempt}"
                ),
                "rewire_downstream": {spec.node_id: next_gate_id},
            }

        return scorecard

    return {
        "launcher": handle_launcher,
        "narrative": handle_narrative,
        "image": handle_image,
        "clip": handle_clip,
        "audio": handle_audio,
        "master_video": handle_master_video,
        "expansion_matrix": handle_expansion_matrix,
        "strategy_dunford": handle_strategy_dunford,
        "strategy_tows": handle_strategy_tows,
        "strategy_5s": handle_strategy_5s,
        "brief_master": handle_brief_master,
        "brief_specs": handle_brief_specs,
        "brief_raci": handle_brief_raci,
        "martech_consent": handle_martech_consent,
        "martech_sgtm": handle_martech_sgtm,
        "martech_utm": handle_martech_utm,
        "execution_flighting": handle_execution_flighting,
        "execution_emails": handle_execution_emails,
        "execution_dco": handle_execution_dco,
        "measurement_lift": handle_measurement_lift,
        "measurement_triangulation": handle_measurement_triangulation,
        "measurement_fatigue": handle_measurement_fatigue,
        "measurement_postmortem": handle_measurement_postmortem,
        "nb3_keyframe_anchor": handle_nb3_keyframe_anchor,
        "omni_video_beat": handle_omni_video_beat,
        "gemini4_repair_surgeon": handle_gemini4_repair_surgeon,
        "decision1_benchmark_gate": handle_decision1_benchmark_gate,
    }


class _DAGNodeRequest(BaseModel):
    node_id: str
    node_type: str
    params: dict[str, Any] = Field(default_factory=dict)
    parent_ids: list[str] = Field(default_factory=list)
    model: str = ""


class _DAGExecuteRequest(BaseModel):
    run_id: str = ""
    nodes: list[_DAGNodeRequest]
    force_nodes: list[str] = Field(default_factory=list)
    max_concurrency: int = 8
    max_expansions: int = 8


class _BenchmarkBeatInput(BaseModel):
    title: str = ""
    script: str
    caption: str = ""
    duration_seconds: int = 4
    lipsync_mode: str = "auto"
    presenter_id: str = ""
    first_frame_path: str = ""
    video_path: str = ""


class _VideoBenchmarkPipelineRequest(BaseModel):
    run_id: str = ""
    campaign_name: str = "AI Marketing Studio Campaign"
    audience: str = "Performance Marketers & Enterprise Teams"
    goal: str = "Maximize 0-2s scroll-stop hook retention and paid-media conversion"
    brand_rules: str = "High-contrast typography, locked brand logo & palette, 9:16 TikTok/Shorts HUD safe zones, clear CTA"
    aspect_ratio: str = "16:9"
    compute_profile: str = "Balanced_Production"
    pass_threshold: float = 0.85
    edit_threshold: float = 0.60
    max_repair_rounds: int = 2
    live_media: bool = False
    render_media: bool = False
    enable_captions: bool = True
    enable_tts: bool = True
    tts_voice: str = "Aoede"
    lipsync_mode: str = "auto"
    presenter_id: str = ""
    transition_duration: float = 0.25
    beats: list[_BenchmarkBeatInput] = Field(default_factory=list)
    force_nodes: list[str] = Field(default_factory=list)
    simulated_beat_scores: dict[str, dict[str, Any]] = Field(default_factory=dict)


class _EvaluateVideoBenchmarkRequest(BaseModel):
    prompt: str
    brand_rules: str = ""
    aspect_ratio: str = "16:9"
    video_path: str = ""
    video_uri: str = ""
    keyframe_paths: list[str] = Field(default_factory=list)
    audio_path: str = ""
    pass_threshold: float = 0.85
    edit_threshold: float = 0.60


APP_MODE_SUBGRAPHS: tuple[dict[str, Any], ...] = (
    {
        "id": "brand_brief_bible",
        "step": 1,
        "title": "Brief & Continuity Bible",
        "model_role": "Gemini 4",
        "node_types": ["launcher", "narrative", "strategy_dunford", "brief_master"],
        "exposed_params": ["campaign_name", "audience", "goal", "brand_rules", "aspect_ratio"],
    },
    {
        "id": "brand_nb3_anchors",
        "step": 2,
        "title": "Locked Keyframe Anchors",
        "model_role": "Nano Banana 3",
        "node_types": ["nb3_keyframe_anchor", "image"],
        "exposed_params": ["beat_scripts", "aspect_ratio", "brand_rules"],
    },
    {
        "id": "brand_omni_motion",
        "step": 3,
        "title": "Fluid Video & Audio Timeline",
        "model_role": "Gemini Omni 1.2",
        "node_types": ["omni_video_beat", "clip", "audio"],
        "exposed_params": ["duration_seconds", "task", "previous_interaction_id"],
    },
    {
        "id": "brand_decision1_gate",
        "step": 4,
        "title": "Marketing Benchmark Gate & Export",
        "model_role": "Decision 1 + Gemini 4 Repair",
        "node_types": ["decision1_benchmark_gate", "gemini4_repair_surgeon", "master_video"],
        "exposed_params": ["pass_threshold", "max_repair_rounds"],
    },
)


def create_dag_router(
    runner: DAGRunner,
    handlers: Mapping[str, NodeHandler],
    *,
    prefix: str = "/dag",
) -> APIRouter:
    """Creates a FastAPI router exposing Zero-GPU topological DAG execution, dynamic expansion, and App Mode subgraphs."""
    router = APIRouter(prefix=prefix, tags=["Zero-GPU DAG Execution"])

    @router.post("/plan")
    async def plan_dag(req: _DAGExecuteRequest) -> dict[str, Any]:
        specs = [
            DAGNodeSpec(n.node_id, n.node_type, n.params, tuple(n.parent_ids), n.model)
            for n in req.nodes
        ]
        try:
            return runner.plan(specs, force_nodes=req.force_nodes)
        except (DAGCycleError, ValueError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @router.post("/execute")
    async def execute_dag(req: _DAGExecuteRequest) -> dict[str, Any]:
        specs = [
            DAGNodeSpec(n.node_id, n.node_type, n.params, tuple(n.parent_ids), n.model)
            for n in req.nodes
        ]
        try:
            res = await runner.execute(
                specs,
                handlers,
                run_id=req.run_id,
                force_nodes=req.force_nodes,
                max_concurrency=req.max_concurrency,
                max_expansions=req.max_expansions,
            )
        except (DAGCycleError, ValueError, KeyError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        total_nodes = len(res.outcomes)
        hit_rate = (
            round((res.cached_count / total_nodes) * 100.0, 2) if total_nodes > 0 else 0.0
        )
        return {
            "run_id": res.run_id,
            "waves": res.waves,
            "total_wall_ms": res.total_wall_ms,
            "cached_count": res.cached_count,
            "executed_count": res.executed_count,
            "error_count": res.error_count,
            "expansion_count": len(res.expansions),
            "expansions": res.expansions,
            "cache_hit_rate_pct": hit_rate,
            "outcomes": {
                nid: {
                    "node_type": o.node_type,
                    "wave": o.wave,
                    "content_hash": o.content_hash,
                    "status": o.status,
                    "elapsed_ms": o.elapsed_ms,
                    "cache_hit": o.cache_hit,
                    "output": o.output,
                    "error": o.error,
                }
                for nid, o in res.outcomes.items()
            },
        }

    @router.post("/video-benchmark-pipeline")
    async def run_video_benchmark_pipeline(
        req: _VideoBenchmarkPipelineRequest,
    ) -> dict[str, Any]:
        """Executes the 4-Model Self-Healing Benchmark Video Pipeline with Dynamic Subgraph Expansion."""
        from app.model_router import (
            get_agent_model,
            get_decision_model,
            get_image_model,
            get_lipsync_model,
            get_strategy_critic_model,
            get_video_model,
        )

        beats = req.beats or [
            _BenchmarkBeatInput(
                title="0-2s Pattern-Interrupt Hook",
                script=f"Rapid handheld push-in on an energetic founder reacting to an instant speed surge for {req.campaign_name}, high-contrast editorial lighting aimed at {req.audience}.",
                caption="Still losing clicks to slow pages?",
                duration_seconds=2,
            ),
            _BenchmarkBeatInput(
                title="2-6s Product Proof & Speed Demo",
                script=f"Crisp tactile macro tracking shot of the live product interface accelerating checkout performance aligned to {req.goal} with locked brand palette.",
                caption="3X faster loads on Google Cloud.",
                duration_seconds=4,
            ),
            _BenchmarkBeatInput(
                title="6-9s Offer & Safe-Zone CTA",
                script=f"Clean locked-off hero product showcase with uncluttered center-lower-third space for {req.campaign_name} conversion callout.",
                caption="Launch faster today. Start free.",
                duration_seconds=3,
            ),
        ]

        brief_id = "brief_bible"
        specs: list[DAGNodeSpec] = [
            DAGNodeSpec(
                node_id=brief_id,
                node_type="launcher",
                model=get_agent_model(),
                params={
                    "campaign_name": req.campaign_name,
                    "audience": req.audience,
                    "goal": req.goal,
                    "brand_rules": req.brand_rules,
                    "aspect_ratio": req.aspect_ratio,
                    "compute_profile": req.compute_profile,
                    "presenter_id": req.presenter_id,
                },
            )
        ]

        total_beats = len(beats)
        gate_ids: list[str] = []
        hero_nb3_id = "beat_1_nb3_a1"
        for idx, beat in enumerate(beats, start=1):
            base_id = f"beat_{idx}"
            nb3_id = f"{base_id}_nb3_a1"
            omni_id = f"{base_id}_omni_a1"
            gate_id = f"{base_id}_gate_a1"
            gate_ids.append(gate_id)
            effective_lipsync_mode = (
                beat.lipsync_mode
                if "lipsync_mode" in getattr(beat, "model_fields_set", set())
                else req.lipsync_mode
            )
            effective_presenter_id = (beat.presenter_id or req.presenter_id or "").strip()
            nb3_parents = (brief_id, hero_nb3_id) if (req.live_media and idx > 1) else (brief_id,)
            specs.append(
                DAGNodeSpec(
                    node_id=nb3_id,
                    node_type="nb3_keyframe_anchor",
                    model=get_image_model(),
                    parent_ids=nb3_parents,
                    params={
                        "beat_index": idx,
                        "total_beats": total_beats,
                        "attempt": 1,
                        "title": beat.title or f"Beat {idx}",
                        "caption": beat.caption,
                        "campaign_name": req.campaign_name,
                        "brand_rules": req.brand_rules,
                        "prompt": beat.script,
                        "aspect_ratio": req.aspect_ratio,
                        "lipsync_mode": effective_lipsync_mode,
                        "presenter_id": effective_presenter_id,
                        "first_frame_path": beat.first_frame_path,
                        "live_media": req.live_media,
                        "render_media": req.render_media,
                    },
                )
            )
            specs.append(
                DAGNodeSpec(
                    node_id=omni_id,
                    node_type="omni_video_beat",
                    model=get_video_model(),
                    parent_ids=(nb3_id,),
                    params={
                        "beat_index": idx,
                        "total_beats": total_beats,
                        "attempt": 1,
                        "title": beat.title or f"Beat {idx}",
                        "caption": beat.caption,
                        "campaign_name": req.campaign_name,
                        "brand_rules": req.brand_rules,
                        "prompt": beat.script,
                        "aspect_ratio": req.aspect_ratio,
                        "duration_seconds": beat.duration_seconds,
                        "lipsync_mode": effective_lipsync_mode,
                        "tts_voice": req.tts_voice,
                        "presenter_id": effective_presenter_id,
                        "video_path": beat.video_path,
                        "live_media": req.live_media,
                        "render_media": req.render_media,
                    },
                )
            )
            gate_params: dict[str, Any] = {
                "beat_index": idx,
                "total_beats": total_beats,
                "beat_base_id": base_id,
                "title": beat.title or f"Beat {idx}",
                "caption": beat.caption,
                "campaign_name": req.campaign_name,
                "duration_seconds": beat.duration_seconds,
                "lipsync_mode": effective_lipsync_mode,
                "tts_voice": req.tts_voice,
                "presenter_id": effective_presenter_id,
                "attempt": 1,
                "max_repair_rounds": req.max_repair_rounds,
                "pass_threshold": req.pass_threshold,
                "edit_threshold": req.edit_threshold,
                "aspect_ratio": req.aspect_ratio,
                "brand_rules": req.brand_rules,
                "live_media": req.live_media,
                "render_media": req.render_media,
            }
            if str(idx) in req.simulated_beat_scores:
                gate_params["simulated_scores_by_attempt"] = req.simulated_beat_scores[str(idx)]
            specs.append(
                DAGNodeSpec(
                    node_id=gate_id,
                    node_type="decision1_benchmark_gate",
                    model=get_decision_model(),
                    parent_ids=(omni_id,),
                    params=gate_params,
                )
            )

        specs.append(
            DAGNodeSpec(
                node_id="master_video_export",
                node_type="master_video",
                model=get_video_model(),
                parent_ids=tuple(gate_ids),
                params={
                    "title": f"{req.campaign_name} ({req.aspect_ratio} 2026 ABCD Master)",
                    "campaign_name": req.campaign_name,
                    "aspect_ratio": req.aspect_ratio,
                    "live_media": req.live_media,
                    "render_media": req.render_media or req.live_media,
                    "enable_captions": req.enable_captions,
                    "enable_tts": req.enable_tts,
                    "tts_voice": req.tts_voice,
                    "transition_duration": req.transition_duration,
                },
            )
        )

        res = await runner.execute(
            specs,
            handlers,
            run_id=req.run_id,
            force_nodes=req.force_nodes,
            max_expansions=max(2, len(beats) * max(1, req.max_repair_rounds)),
        )

        # Summarize per-beat final scorecard and repair history for Guided Studio (App Mode)
        beat_summaries: list[dict[str, Any]] = []
        for idx, beat in enumerate(beats, start=1):
            prefix_gate = f"beat_{idx}_gate_a"
            beat_gates = [
                (nid, o)
                for nid, o in res.outcomes.items()
                if nid.startswith(prefix_gate) and isinstance(o.output, Mapping)
            ]
            beat_gates.sort(key=lambda pair: int(pair[1].output.get("attempt", 1)))
            final_gate = beat_gates[-1][1] if beat_gates else None
            final_out = dict(final_gate.output) if final_gate else {}
            beat_summaries.append(
                {
                    "beat_index": idx,
                    "title": beat.title or f"Beat {idx}",
                    "script": beat.script,
                    "attempts": len(beat_gates),
                    "repaired": len(beat_gates) > 1,
                    "cache_hit": bool(final_gate.cache_hit) if final_gate else False,
                    "passed": bool(final_out.get("passed", False)),
                    "overall_score_pct": float(final_out.get("overall_score_pct", 0.0)),
                    "route_action": str(final_out.get("route_action", "")),
                    "interaction_id": str(final_out.get("interaction_id", "")),
                    "video_url": str(final_out.get("video_url", "")),
                    "video_path": str(final_out.get("video_path", "")),
                    "keyframe_url": str(final_out.get("keyframe_url", "")),
                    "engine": str(final_out.get("engine", "")),
                    "lipsync_mode": str(final_out.get("lipsync_mode", beat.lipsync_mode or req.lipsync_mode)),
                    "lipsync_applied": bool(final_out.get("lipsync_applied", False)),
                    "lipsync_reason": str(final_out.get("lipsync_reason", "")),
                    "beat_voiceover_path": str(final_out.get("beat_voiceover_path", "")),
                    "synced_duration_sec": final_out.get("synced_duration_sec"),
                    "first_frame_path": str(final_out.get("first_frame_path", "")),
                    "presenter_id": str(final_out.get("presenter_id", "")),
                    "presenter_name": str(final_out.get("presenter_name", "")),
                    "voice_cloned": bool(final_out.get("voice_cloned", False)),
                    "judge_mode": str(final_out.get("judge_mode", "")),
                    "judge_model_used": str(final_out.get("model_used", "")),
                    "visual_inspection_performed": bool(final_out.get("visual_inspection_performed", False)),
                    "defects_found": list(final_out.get("defects_found") or []),
                    "visual_critique": str(final_out.get("visual_critique", "")),
                    "criteria": list(final_out.get("criteria") or []),
                    "history": [
                        {
                            "node_id": nid,
                            "attempt": int(o.output.get("attempt", 1)),
                            "overall_score_pct": float(o.output.get("overall_score_pct", 0.0)),
                            "route_action": str(o.output.get("route_action", "")),
                            "passed": bool(o.output.get("passed", False)),
                        }
                        for nid, o in beat_gates
                    ],
                }
            )

        all_passed = bool(beat_summaries) and all(b["passed"] for b in beat_summaries)
        avg_score = (
            round(sum(b["overall_score_pct"] for b in beat_summaries) / len(beat_summaries), 1)
            if beat_summaries
            else 0.0
        )
        total_nodes = len(res.outcomes)
        hit_rate = round((res.cached_count / total_nodes) * 100.0, 2) if total_nodes > 0 else 0.0
        judge_modes = sorted({b["judge_mode"] for b in beat_summaries if b.get("judge_mode")})
        visual_audit_active = bool(beat_summaries) and all(b.get("visual_inspection_performed") for b in beat_summaries)
        active_presenter_names = [b["presenter_name"] for b in beat_summaries if b.get("presenter_name")]
        return {
            "status": "success",
            "run_id": res.run_id,
            "campaign_name": req.campaign_name,
            "aspect_ratio": req.aspect_ratio,
            "presenter_id": req.presenter_id,
            "presenter_name": active_presenter_names[0] if active_presenter_names else "",
            "all_benchmarks_passed": all_passed,
            "overall_score_pct": avg_score,
            "pass_threshold_pct": round(req.pass_threshold * 100.0, 1),
            "judge_modes": judge_modes,
            "visual_inspection_performed": visual_audit_active,
            "models": {
                "director": get_agent_model(),
                "repair_surgeon": get_strategy_critic_model(),
                "keyframes": get_image_model(),
                "video": get_video_model(),
                "lipsync": get_lipsync_model(),
                "benchmark_gate": get_decision_model(),
            },
            "beats": beat_summaries,
            "waves": res.waves,
            "expansions": res.expansions,
            "expansion_count": len(res.expansions),
            "cached_count": res.cached_count,
            "executed_count": res.executed_count,
            "cache_hit_rate_pct": hit_rate,
            "total_wall_ms": res.total_wall_ms,
            "master_video": res.outcomes.get("master_video_export").output
            if "master_video_export" in res.outcomes
            else None,
        }

    @router.post("/evaluate-video")
    async def evaluate_video_benchmark(req: _EvaluateVideoBenchmarkRequest) -> dict[str, Any]:
        """Evaluates a single marketing video clip across 8 calibrated Gemini Decision 1 benchmarks."""
        from app.decision_benchmark_gate import evaluate_video_marketing_benchmarks

        return await run_in_threadpool(
            evaluate_video_marketing_benchmarks,
            prompt=req.prompt,
            brand_rules=req.brand_rules,
            aspect_ratio=req.aspect_ratio,
            video_path=req.video_path or None,
            video_uri=req.video_uri or None,
            keyframe_paths=req.keyframe_paths,
            audio_path=req.audio_path or None,
            pass_threshold=req.pass_threshold,
            edit_threshold=req.edit_threshold,
        )

    @router.get("/subgraphs")
    async def list_app_mode_subgraphs() -> dict[str, Any]:
        """Returns the 4 parameterized App Mode Subgraph blueprints for Guided Studio UI."""
        return {"subgraphs": list(APP_MODE_SUBGRAPHS)}

    @router.get("/cache/stats")
    async def get_dag_cache_stats() -> dict[str, Any]:
        return runner.cache.stats()

    @router.post("/cache/clear")
    async def clear_dag_cache() -> dict[str, Any]:
        return {"cleared": runner.cache.clear()}

    return router


studio_dag_runner = DAGRunner(broker=telemetry_broker)
studio_dag_handlers = build_studio_dag_handlers()
dag_router = create_dag_router(studio_dag_runner, studio_dag_handlers, prefix="/dag")
