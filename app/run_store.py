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

"""Persistent campaign run manifest & projects store manager (Phase 3)."""

from __future__ import annotations

import copy
import json
import os
import re
import time
import uuid
from pathlib import Path
from typing import Any

from fastapi import HTTPException

PROJECT_DIR = Path(__file__).resolve().parent.parent
_SAFE_RUN_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,95}$")


def get_runs_root() -> Path:
    raw = os.environ.get("AMS_RUNS_DIR") or str(PROJECT_DIR / "artifacts" / "campaigns")
    return Path(raw).resolve()


def _validate_run_id(run_id: str, runs_root: Path) -> Path:
    raw = (run_id or "").strip()
    lower = raw.lower()
    if (
        not raw
        or "\x00" in raw
        or "/" in raw
        or "\\" in raw
        or "%2f" in lower
        or "%5c" in lower
        or ".." in raw
        or not _SAFE_RUN_ID_RE.match(raw)
    ):
        raise HTTPException(status_code=403, detail="Invalid run_id")

    target_dir = (runs_root / raw).resolve()
    if not target_dir.is_relative_to(runs_root) or target_dir == runs_root:
        raise HTTPException(status_code=403, detail="Invalid run_id")
    return target_dir


class WorkflowRunStore:
    """Manages persistent per-run manifests and project store snapshots."""

    def __init__(self, runs_dir: str | Path | None = None) -> None:
        self._explicit_dir = Path(runs_dir).resolve() if runs_dir else None
        self._active_run_id: str | None = None

    @property
    def runs_root(self) -> Path:
        root = self._explicit_dir or get_runs_root()
        root.mkdir(parents=True, exist_ok=True)
        return root

    def _allocate_run_id(self) -> str:
        stamp = time.strftime("%Y%m%d_%H%M%S", time.gmtime())
        short = uuid.uuid4().hex[:6]
        return f"run_{stamp}_{short}"

    def save_run(self, payload: dict[str, Any]) -> dict[str, Any]:
        root = self.runs_root
        raw_id = str(payload.get("run_id") or "").strip()
        run_id = raw_id or self._allocate_run_id()
        run_dir = _validate_run_id(run_id, root)
        run_dir.mkdir(parents=True, exist_ok=True)

        now = int(time.time())
        manifest_path = run_dir / "manifest.json"
        existing_created = now
        if manifest_path.is_file():
            try:
                old = json.loads(manifest_path.read_text(encoding="utf-8"))
                existing_created = int(old.get("created_at") or now)
            except Exception:
                pass

        manifest = {
            "run_id": run_id,
            "title": str(payload.get("title") or f"Campaign Run {run_id}"),
            "project_id": str(payload.get("project_id") or "proj_wp_speed"),
            "compute_profile": str(payload.get("compute_profile") or "Balanced_Production"),
            "active_stage": int(payload.get("active_stage") or 3),
            "canvas_nodes": list(payload.get("canvas_nodes") or []),
            "canvas_wires": list(payload.get("canvas_wires") or []),
            "summary_badge": str(payload.get("summary_badge") or f"{len(payload.get('canvas_nodes') or [])} nodes"),
            "models_used": dict(payload.get("models_used") or {}),
            "created_at": existing_created,
            "updated_at": now,
        }
        manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
        self._active_run_id = run_id
        return {
            "status": "success",
            "active_run_id": run_id,
            "manifest_path": str(manifest_path),
            "manifest": manifest,
        }

    def list_runs(self) -> dict[str, Any]:
        root = self.runs_root
        runs: list[dict[str, Any]] = []
        for child in root.iterdir():
            if not child.is_dir():
                continue
            mf = child / "manifest.json"
            if not mf.is_file():
                continue
            try:
                data = json.loads(mf.read_text(encoding="utf-8"))
                runs.append(
                    {
                        "run_id": data.get("run_id") or child.name,
                        "title": data.get("title") or child.name,
                        "project_id": data.get("project_id") or "proj_wp_speed",
                        "compute_profile": data.get("compute_profile") or "Balanced_Production",
                        "active_stage": data.get("active_stage", 3),
                        "summary_badge": data.get("summary_badge") or "",
                        "node_count": len(data.get("canvas_nodes") or []),
                        "updated_at": int(data.get("updated_at") or mf.stat().st_mtime),
                    }
                )
            except Exception:
                continue

        runs.sort(key=lambda r: int(r.get("updated_at", 0)), reverse=True)
        run_ids = {r["run_id"] for r in runs}
        active_id = (
            self._active_run_id
            if self._active_run_id and self._active_run_id in run_ids
            else (runs[0]["run_id"] if runs else None)
        )
        return {
            "status": "success",
            "active_run_id": active_id,
            "runs": runs,
        }

    def select_run(self, run_id: str | None = None, force_new: bool = False) -> dict[str, Any]:
        root = self.runs_root
        if force_new or not run_id:
            new_id = self._allocate_run_id()
            return self.save_run({"run_id": new_id, "title": f"New Run ({time.strftime('%H:%M:%S')})"})

        run_dir = _validate_run_id(run_id, root)
        mf = run_dir / "manifest.json"
        if not mf.is_file():
            raise HTTPException(status_code=404, detail=f"Run manifest '{run_id}' not found")
        manifest = json.loads(mf.read_text(encoding="utf-8"))
        self._active_run_id = run_id
        return {
            "status": "success",
            "active_run_id": run_id,
            "manifest": manifest,
        }

    def _projects_store_path(self) -> Path:
        return self.runs_root / "projects_store.json"

    def save_projects_store(self, store: dict[str, Any]) -> None:
        path = self._projects_store_path()
        path.write_text(json.dumps(store, indent=2), encoding="utf-8")

    def load_projects_store(self, default_store: dict[str, Any]) -> dict[str, Any]:
        path = self._projects_store_path()
        merged = copy.deepcopy(default_store)
        if path.is_file():
            try:
                saved = json.loads(path.read_text(encoding="utf-8"))
                if isinstance(saved, dict):
                    for k, v in saved.items():
                        if isinstance(v, dict):
                            merged[k] = v
            except Exception:
                pass
        return merged


_DEFAULT_RUN_STORE: WorkflowRunStore | None = None


def get_run_store() -> WorkflowRunStore:
    global _DEFAULT_RUN_STORE
    if _DEFAULT_RUN_STORE is None:
        _DEFAULT_RUN_STORE = WorkflowRunStore()
    return _DEFAULT_RUN_STORE
