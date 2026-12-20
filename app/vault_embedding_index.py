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

"""Gemini Embedding 2 Semantic Brand Asset Vault Index (Phase 4b).

Indexes reusable brand assets (`CLOUDHOST_RECEIVED_AND_PRODUCED_VAULT_SPECS` plus
local media/upload files) using `gemini-embedding-2` (768-D, persisted to
`artifacts/vault_embeddings_v1.json`) with a deterministic 768-D token/n-gram
cosine fallback when offline.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import re
import time
from pathlib import Path
from typing import Any

from google.genai import types
from PIL import Image

from app.model_router import create_genai_client, get_embedding_model, with_genai_retry

PROJECT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_INDEX_PATH = PROJECT_DIR / "artifacts" / "vault_embeddings_v1.json"
EMBEDDING_DIM = 768

_STOPWORDS = frozenset({
    "a", "an", "and", "are", "as", "at", "be", "by", "for", "from", "in",
    "is", "it", "of", "on", "or", "the", "to", "with", "into",
})


def _cosine_similarity(vec_a: list[float], vec_b: list[float]) -> float:
    if not vec_a or not vec_b or len(vec_a) != len(vec_b):
        return 0.0
    dot = sum(a * b for a, b in zip(vec_a, vec_b))
    norm_a = math.sqrt(sum(a * a for a in vec_a))
    norm_b = math.sqrt(sum(b * b for b in vec_b))
    if norm_a <= 1e-12 or norm_b <= 1e-12:
        return 0.0
    return float(dot / (norm_a * norm_b))


def _lexical_embed(text: str, dim: int = EMBEDDING_DIM) -> list[float]:
    """Deterministic 768-D signed feature-hashed unigram + bigram + char-trigram embedding."""
    tokens = [
        tok
        for tok in re.findall(r"[a-z0-9]+", (text or "").lower())
        if len(tok) >= 2 and tok not in _STOPWORDS
    ]
    if not tokens:
        return [0.0] * dim

    vec = [0.0] * dim
    features: list[tuple[str, float]] = []
    for i, tok in enumerate(tokens):
        features.append((f"u:{tok}", 2.0))
        if i + 1 < len(tokens):
            features.append((f"b:{tok}_{tokens[i + 1]}", 1.5))
        if len(tok) >= 4:
            for c_i in range(len(tok) - 2):
                features.append((f"c:{tok[c_i:c_i+3]}", 0.35))

    for feat, weight in features:
        digest = hashlib.blake2b(feat.encode("utf-8"), digest_size=8).digest()
        idx = int.from_bytes(digest[:4], "big") % dim
        sign = 1.0 if (digest[4] & 1) == 0 else -1.0
        vec[idx] += sign * weight

    norm = math.sqrt(sum(v * v for v in vec))
    if norm > 1e-12:
        vec = [round(v / norm, 6) for v in vec]
    return vec


class BrandVaultEmbeddingIndex:
    """Persisted multimodal/semantic embedding index over the Marketing Studio asset vault."""

    def __init__(self, index_path: str | Path | None = None):
        self.index_path = Path(index_path) if index_path else DEFAULT_INDEX_PATH
        self._cache: dict[str, Any] | None = None

    def build_catalog_items(self, extra_assets: list[dict[str, Any]] | None = None) -> list[dict[str, Any]]:
        """Collects reusable CloudHost vault specs plus uploaded media assets."""
        from app.studio_api import CLOUDHOST_RECEIVED_AND_PRODUCED_VAULT_SPECS

        items: list[dict[str, Any]] = []
        seen_filenames: set[str] = set()

        for spec in CLOUDHOST_RECEIVED_AND_PRODUCED_VAULT_SPECS:
            fn = str(spec.get("filename") or "").strip()
            if fn:
                seen_filenames.add(fn)
            item_type = str(spec.get("type") or "video")
            url = str(spec.get("url") or (f"/media/{fn}" if fn else ""))
            blob = " | ".join(
                str(part)
                for part in (
                    spec.get("title", ""),
                    spec.get("category", ""),
                    spec.get("source_video", ""),
                    item_type,
                    spec.get("aspect_ratio", ""),
                    spec.get("google_ads_status", ""),
                    spec.get("prompt", ""),
                    fn,
                )
                if part
            )
            items.append(
                {
                    "id": str(spec.get("id") or fn),
                    "title": str(spec.get("title") or fn),
                    "category": str(spec.get("category") or "Vault Asset"),
                    "asset_type": item_type,
                    "source_video": spec.get("source_video"),
                    "filename": fn,
                    "url": url,
                    "poster_url": spec.get("poster_url") or url,
                    "duration": spec.get("duration"),
                    "aspect_ratio": spec.get("aspect_ratio"),
                    "text_blob": blob,
                }
            )

        for extra in extra_assets or []:
            fn = str(extra.get("filename") or "").strip()
            item_id = str(extra.get("id") or fn or f"extra_{len(items)}")
            blob = " | ".join(
                str(extra.get(k) or "")
                for k in ("title", "category", "type", "asset_type", "prompt", "filename")
                if extra.get(k)
            )
            items.append(
                {
                    "id": item_id,
                    "title": str(extra.get("title") or fn or item_id),
                    "category": str(extra.get("category") or "Uploaded Asset"),
                    "asset_type": str(extra.get("asset_type") or extra.get("type") or "image"),
                    "source_video": extra.get("source_video"),
                    "filename": fn,
                    "url": str(extra.get("url") or extra.get("file_path") or (f"/media/{fn}" if fn else "")),
                    "poster_url": str(extra.get("poster_url") or extra.get("thumbnail") or ""),
                    "duration": extra.get("duration"),
                    "aspect_ratio": extra.get("aspect_ratio"),
                    "text_blob": blob,
                }
            )

        uploads_dir = PROJECT_DIR / "uploads"
        if uploads_dir.is_dir():
            for p in sorted(uploads_dir.iterdir()):
                if not p.is_file() or p.name in seen_filenames:
                    continue
                ext = p.suffix.lower()
                a_type = "video" if ext in {".mp4", ".mov", ".webm"} else ("audio" if ext in {".mp3", ".wav", ".ogg"} else "image")
                items.append(
                    {
                        "id": f"upload_{p.stem}",
                        "title": p.name,
                        "category": "Uploaded Media",
                        "asset_type": a_type,
                        "source_video": "uploaded",
                        "filename": p.name,
                        "url": f"/uploads/{p.name}",
                        "poster_url": f"/uploads/{p.name}" if a_type == "image" else "",
                        "duration": None,
                        "aspect_ratio": None,
                        "text_blob": f"{p.name} Uploaded Media {a_type}",
                    }
                )
        return items

    def _embed_via_gemini(
        self,
        contents: list[Any],
        *,
        task_type: str,
        client: Any = None,
    ) -> tuple[list[list[float]], str]:
        model_name = get_embedding_model()
        try:
            active_client = client or create_genai_client()
            resp = with_genai_retry(
                lambda: active_client.models.embed_content(
                    model=model_name,
                    contents=contents,
                    config=types.EmbedContentConfig(
                        task_type=task_type,
                        output_dimensionality=EMBEDDING_DIM,
                    ),
                )
            )
            embs = [list(e.values) for e in (getattr(resp, "embeddings", None) or [])]
            if len(embs) == len(contents) and all(len(v) > 0 for v in embs):
                return embs, "gemini-embedding-2"
        except Exception:
            pass
        return [_lexical_embed(str(c)) for c in contents], "lexical_fallback"

    def _load_persisted(self) -> dict[str, Any] | None:
        if self._cache is not None:
            return self._cache
        if self.index_path.is_file():
            try:
                data = json.loads(self.index_path.read_text(encoding="utf-8"))
                if isinstance(data, dict) and isinstance(data.get("items"), list):
                    self._cache = data
                    return data
            except Exception:
                return None
        return None

    def reindex(
        self,
        extra_assets: list[dict[str, Any]] | None = None,
        *,
        force: bool = True,
        client: Any = None,
    ) -> dict[str, Any]:
        """Rebuilds and persists vault embeddings to disk."""
        if not force:
            existing = self._load_persisted()
            if existing and existing.get("items"):
                return {
                    "status": "success",
                    "reindexed": False,
                    "count": len(existing["items"]),
                    "embedding_mode": existing.get("embedding_mode", "lexical_fallback"),
                    "index_path": str(self.index_path),
                }

        items = self.build_catalog_items(extra_assets=extra_assets)
        blobs = [it["text_blob"] for it in items]

        # Batch at 32 items to stay safely below API payload bounds
        vectors: list[list[float]] = []
        mode_used = "lexical_fallback"
        for start in range(0, len(blobs), 32):
            batch = blobs[start : start + 32]
            batch_vecs, batch_mode = self._embed_via_gemini(
                batch,
                task_type="RETRIEVAL_DOCUMENT",
                client=client,
            )
            vectors.extend(batch_vecs)
            mode_used = batch_mode

        indexed_items = []
        for item, vec in zip(items, vectors):
            rec = dict(item)
            rec["embedding"] = vec
            indexed_items.append(rec)

        payload = {
            "version": 1,
            "model": get_embedding_model(),
            "embedding_mode": mode_used,
            "dimensionality": len(vectors[0]) if vectors else EMBEDDING_DIM,
            "updated_at": int(time.time()),
            "items": indexed_items,
        }
        self.index_path.parent.mkdir(parents=True, exist_ok=True)
        self.index_path.write_text(json.dumps(payload), encoding="utf-8")
        self._cache = payload
        return {
            "status": "success",
            "reindexed": True,
            "count": len(indexed_items),
            "embedding_mode": mode_used,
            "dimensionality": payload["dimensionality"],
            "index_path": str(self.index_path),
        }

    def search(
        self,
        query: str,
        *,
        asset_type: str | None = None,
        top_k: int = 6,
        similarity_threshold: float = 0.25,
        image_path: str | None = None,
        client: Any = None,
    ) -> dict[str, Any]:
        """Performs semantic cosine search over indexed vault assets."""
        t0 = time.perf_counter()
        data = self._load_persisted()
        if not data or not data.get("items"):
            self.reindex(force=True, client=client)
            data = self._load_persisted() or {"items": [], "embedding_mode": "lexical_fallback"}

        index_mode = data.get("embedding_mode", "lexical_fallback")
        query_mode = index_mode
        query_vec: list[float]

        if client is not None or index_mode == "gemini-embedding-2":
            q_content: Any = query
            opened_img: Image.Image | None = None
            try:
                if image_path and os.path.exists(image_path):
                    opened_img = Image.open(image_path)
                    q_content = [query, opened_img]
                vecs, query_mode = self._embed_via_gemini(
                    [q_content],
                    task_type="RETRIEVAL_QUERY",
                    client=client,
                )
                query_vec = vecs[0]
            finally:
                if opened_img is not None:
                    try:
                        opened_img.close()
                    except Exception:
                        pass
        else:
            query_vec = _lexical_embed(query)

        # If persisted index was lexical but live client succeeded with gemini-embedding-2, reindex to match spaces
        if query_mode != index_mode and query_mode == "gemini-embedding-2":
            self.reindex(force=True, client=client)
            data = self._load_persisted() or data
            index_mode = data.get("embedding_mode", query_mode)

        filter_type = (asset_type or "").strip().lower()
        scored_hits: list[dict[str, Any]] = []
        for item in data.get("items") or []:
            if filter_type and str(item.get("asset_type") or "").lower() != filter_type:
                continue
            item_vec = item.get("embedding")
            if query_mode == "lexical_fallback" and index_mode != "lexical_fallback":
                item_vec = _lexical_embed(item.get("text_blob", ""))
            sim = round(_cosine_similarity(query_vec, item_vec or []), 4)
            if sim >= similarity_threshold:
                scored_hits.append(
                    {
                        "id": item.get("id"),
                        "title": item.get("title"),
                        "category": item.get("category"),
                        "asset_type": item.get("asset_type"),
                        "source_video": item.get("source_video"),
                        "filename": item.get("filename"),
                        "url": item.get("url"),
                        "poster_url": item.get("poster_url"),
                        "duration": item.get("duration"),
                        "aspect_ratio": item.get("aspect_ratio"),
                        "similarity_score": sim,
                    }
                )

        scored_hits.sort(key=lambda r: r["similarity_score"], reverse=True)
        limited = scored_hits[: max(1, int(top_k))]
        latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        return {
            "status": "success",
            "query": query,
            "asset_type": filter_type or None,
            "embedding_mode": query_mode,
            "model_used": get_embedding_model() if query_mode == "gemini-embedding-2" else "lexical-768d-fallback",
            "similarity_threshold": similarity_threshold,
            "cache_hit": len(limited) > 0,
            "total_indexed": len(data.get("items") or []),
            "count": len(limited),
            "latency_ms": latency_ms,
            "hits": limited,
        }


_DEFAULT_VAULT_INDEX: BrandVaultEmbeddingIndex | None = None


def get_vault_embedding_index() -> BrandVaultEmbeddingIndex:
    global _DEFAULT_VAULT_INDEX
    if _DEFAULT_VAULT_INDEX is None:
        _DEFAULT_VAULT_INDEX = BrandVaultEmbeddingIndex()
    return _DEFAULT_VAULT_INDEX
