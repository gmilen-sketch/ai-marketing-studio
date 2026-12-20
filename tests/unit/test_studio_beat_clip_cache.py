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

"""Regression tests for the content-addressed Studio beat clip and narration caches.

Guards against the cross-offering cache poisoning bug (2026-11-03): the beat clip cache
was keyed only by beat index and copied every cache hit onto the `beat_<k>`,
`brand_v2_beat_<k>` and `studio_gen_beat_<k>` aliases. Rendering Offering 3's
`agency_beat_<k>.mp4` therefore overwrote Offering 1's `studio_gen_beat_<k>.mp4`, and
the Offering 1 master video was stitched from Offering 3 visuals. The narration mix had
the same flaw (keyed by output filename only) plus a hard beat-window cap that cut words.
"""

from pathlib import Path

import pytest

from app import skia_canvas_video_engine as engine
from app import studio_api

C1_SPEC = {"beat_index": 1, "template": "customer_reviews", "badge": "190MS TTFB"}
AGENCY_SPEC = {"beat_index": 1, "template": "customer_reviews", "badge": "10X AGENCY OPS", "custom_campaign": True}
BEAT_STARTS_MS = [250, 4480, 8850, 14250, 19000, 23600]


@pytest.fixture
def fake_renderer(monkeypatch):
    """Replaces the headless Chromium + FFmpeg stream with a fast, deterministic fake."""
    calls = []

    def _fake_stream(**kwargs):
        target = Path(kwargs["target_path"])
        calls.append(target.name)
        target.write_bytes(f"render:{target.name}:{len(calls)}|".encode("utf-8") * 4000)

    monkeypatch.setattr(engine, "_stream_html_canvas_to_mp4", _fake_stream)
    return calls


def test_fingerprint_differs_between_offerings_for_same_beat():
    assert engine._studio_scene_spec_fingerprint(C1_SPEC, 1) != engine._studio_scene_spec_fingerprint(AGENCY_SPEC, 1)


def test_fingerprint_ignores_non_visual_plumbing_keys():
    noisy = {**C1_SPEC, "force_render": True, "keyframe_output_path": "/tmp/kf.png", "project_id": "p1", "custom_campaign": False}
    assert engine._studio_scene_spec_fingerprint(noisy, 1) == engine._studio_scene_spec_fingerprint(C1_SPEC, 1)


def test_cached_clip_requires_matching_sidecar(tmp_path):
    clip = tmp_path / "woo_beat_1.mp4"
    clip.write_bytes(b"x" * 60_000)
    fp_c1 = engine._studio_scene_spec_fingerprint(C1_SPEC, 1)
    fp_agency = engine._studio_scene_spec_fingerprint(AGENCY_SPEC, 1)

    assert not engine._studio_cached_clip_matches(str(clip), fp_c1)
    engine._studio_write_clip_fingerprint(str(clip), fp_c1)
    assert engine._studio_cached_clip_matches(str(clip), fp_c1)
    assert not engine._studio_cached_clip_matches(str(clip), fp_agency)


def test_other_offering_render_never_overwrites_offering_1_clip(tmp_path, fake_renderer):
    c1_clip = tmp_path / "studio_gen_beat_1.mp4"
    agency_clip = tmp_path / "agency_beat_1.mp4"

    first = engine.render_parameterized_studio_beat_clip(dict(C1_SPEC), str(c1_clip))
    c1_bytes = c1_clip.read_bytes()
    engine.render_parameterized_studio_beat_clip(dict(AGENCY_SPEC), str(agency_clip))
    # Re-request the agency clip as a cache hit: this is the path that used to overwrite the aliases.
    agency_hit = engine.render_parameterized_studio_beat_clip(dict(AGENCY_SPEC), str(agency_clip))
    again = engine.render_parameterized_studio_beat_clip(dict(C1_SPEC), str(c1_clip))

    assert first["cache_hit"] is False
    assert agency_hit["cache_hit"] is True
    assert again["cache_hit"] is True
    assert fake_renderer == ["studio_gen_beat_1.mp4", "agency_beat_1.mp4"]
    assert c1_clip.read_bytes() == c1_bytes
    assert agency_clip.read_bytes() != c1_bytes
    for alias in ("beat_1.mp4", "brand_v2_beat_1.mp4"):
        assert not (tmp_path / alias).exists()


def test_new_target_is_rendered_not_copied_from_another_offering(tmp_path, fake_renderer):
    (tmp_path / "studio_gen_beat_1.mp4").write_bytes(b"offering-1-clip|" * 4000)
    woo_clip = tmp_path / "woo_beat_1.mp4"

    meta = engine.render_parameterized_studio_beat_clip({**C1_SPEC, "badge": "3X CART SPEED"}, str(woo_clip))

    assert meta["cache_hit"] is False
    assert fake_renderer == ["woo_beat_1.mp4"]
    assert not woo_clip.read_bytes().startswith(b"offering-1-clip")


def test_legacy_v2_renderer_ignores_campaign_clips(tmp_path, fake_renderer):
    studio_clip = tmp_path / "studio_gen_beat_2.mp4"
    studio_clip.write_bytes(b"agency-clip|" * 6000)
    before = studio_clip.read_bytes()

    engine.render_single_v2_beat_clip(2, str(tmp_path / "beat_2.mp4"))

    assert fake_renderer == ["beat_2.mp4"]
    assert studio_clip.read_bytes() == before
    assert (tmp_path / "brand_v2_beat_2.mp4").read_bytes() == (tmp_path / "beat_2.mp4").read_bytes()


def test_vo_fingerprint_changes_with_beat_scripts_and_voice():
    lines = ["WooCommerce checkouts run three times faster on CloudHost.", "Dynamic Redis caching and NVMe storage crush cart lag."]
    edited = [lines[0], "Powered by EdgeCache and dedicated Redis object caching."]
    fp = studio_api._studio_vo_scripts_fingerprint("Aoede", lines)
    assert fp != studio_api._studio_vo_scripts_fingerprint("Aoede", edited)
    assert fp != studio_api._studio_vo_scripts_fingerprint("Kore", lines)


def test_vo_cache_requires_matching_sidecar(tmp_path):
    wav = tmp_path / "woo_surge_aoede_lyria_27s.wav"
    wav.write_bytes(b"\0" * 120_000)
    fp_old = studio_api._studio_vo_scripts_fingerprint("Aoede", ["old storyboard line"])
    fp_new = studio_api._studio_vo_scripts_fingerprint("Aoede", ["new storyboard line"])

    assert not studio_api._studio_vo_cache_matches(str(wav), fp_new)  # legacy WAV without a sidecar is never trusted
    Path(f"{wav}.scripts.sha256").write_text(fp_old, encoding="utf-8")
    assert studio_api._studio_vo_cache_matches(str(wav), fp_old)
    assert not studio_api._studio_vo_cache_matches(str(wav), fp_new)


@pytest.mark.parametrize(
    "speech_secs",
    [
        [3.62, 5.54, 4.74, 3.50, 3.80, 3.06],  # Offering 1 measured Aoede line lengths (beat 2 used to be cut)
        [3.93, 4.51, 4.06, 3.20, 3.68, 2.75],  # Offering 2
        [4.70, 3.53, 3.93, 3.42, 4.15, 3.36],  # Offering 3 (beats 1 and 6 used to be cut)
    ],
)
def test_vo_schedule_has_zero_overlap_no_truncation_and_fits_27s(speech_secs):
    plan = studio_api._studio_vo_fit_schedule(speech_secs, BEAT_STARTS_MS)

    for slot, speech in zip(plan, speech_secs):
        assert 1.0 <= slot["tempo"] <= 1.15
        assert abs(slot["dur_ms"] * slot["tempo"] / 1000.0 - speech) < 0.01  # whole line kept, only sped up
    for prev, nxt in zip(plan, plan[1:]):
        assert nxt["start_ms"] >= prev["end_ms"] + 250
    assert plan[-1]["end_ms"] <= 27000


def test_audio_routes_are_bound_to_synthesize_audio():
    endpoints = {route.path: route.endpoint.__name__ for route in studio_api.router.routes if hasattr(route, "endpoint")}
    assert endpoints["/api/studio/audio/synthesize"] == "synthesize_audio"
    assert endpoints["/api/studio/audio/generate"] == "synthesize_audio"


def test_no_private_helper_is_registered_as_a_route():
    routed = [route.endpoint.__name__ for route in studio_api.router.routes if hasattr(route, "endpoint")]
    assert [name for name in routed if name.startswith("_")] == []


@pytest.mark.parametrize(
    "novel_id,speech_secs,base_durs",
    [
        # Novel 1 (Global Edge CDN): Beat 2 = 4.649s used to get chopped at 3.940s ("continent-") at the 3:17-3:18 transition
        ("novel_1_global_cdn", [4.617, 4.649, 5.583, 4.052, 5.314, 3.451], [4.333, 4.167, 5.500, 4.800, 4.700, 3.500]),
        # Novel 2 (Hybrid V2 Security): Beat 2 = 5.333s and Beat 6 = 4.142s used to chop "at the edge" and "today"
        ("novel_2_hybrid_v2", [4.645, 5.333, 4.791, 4.727, 4.692, 4.142], [4.333, 4.167, 5.500, 4.800, 4.700, 3.500]),
        # Novel 3 (Autonomous WP Migration): Beat 1 = 5.554s and Beat 2 = 4.791s used to chop "engineering hours" and "click"
        ("novel_3_migration", [5.554, 4.791, 4.446, 4.700, 4.935, 3.272], [4.333, 4.167, 5.500, 4.800, 4.700, 3.500]),
        # Short Brand Video 1 reused clips (2.5s each) must still expand smoothly so voiceover never cuts at scene boundaries
        ("short_reused_v1", [3.90, 4.10, 4.40, 3.80, 4.00, 3.20], [2.5, 2.5, 2.5, 2.5, 2.5, 2.5]),
    ],
)
def test_transition_sync_schedule_eliminates_beat_transition_cutoffs(novel_id, speech_secs, base_durs):
    sync = studio_api._studio_sync_beats_and_vo_schedule(speech_secs, base_clip_durs=base_durs)

    assert sync["truncated_beats"] == 0, novel_id
    assert sync["max_overlap_sec"] == 0.0, novel_id
    bounds = sync["scene_boundaries_sec"]
    assert len(bounds) == 7
    for idx, (slot, sp) in enumerate(zip(sync["plan"], speech_secs)):
        # Natural 1.0x-1.03x cadence preserved; 100% of every line spoken before visual transition
        assert 1.0 <= slot["tempo"] <= 1.03
        spoken_sec = slot["dur_ms"] * slot["tempo"] / 1000.0
        assert spoken_sec + 0.002 >= sp, f"{novel_id} beat {idx+1} truncated"
        assert slot["start_ms"] / 1000.0 >= bounds[idx] + 0.14
        assert slot["end_ms"] / 1000.0 <= bounds[idx + 1] - 0.27, f"{novel_id} beat {idx+1} crosses visual cut"
        assert slot["pre_transition_margin_sec"] >= 0.27
    # Final endcard holds an extra >= 0.48s breathing pad so fade-out never clips Beat 6's final word
    assert sync["plan"][-1]["pre_transition_margin_sec"] >= 0.48
    assert abs(sum(sync["slot_durations_sec"]) - sync["master_duration_sec"]) < 0.01
    assert sync["total_frames"] == int(round(sync["master_duration_sec"] * 30.0))


def test_transition_sync_keeps_compact_script_exact_27s_810_frames():
    compact = [3.20, 3.40, 4.20, 3.50, 3.60, 2.60]
    sync = studio_api._studio_sync_beats_and_vo_schedule(compact)
    assert sync["total_frames"] == 810
    assert sync["master_duration_sec"] == 27.0
    assert all(slot["tempo"] == 1.0 for slot in sync["plan"])


def test_stitch_videos_uses_timings_sidecar_for_elastic_sync_and_exact_srt(tmp_path, monkeypatch):
    import asyncio
    import json
    import subprocess
    from starlette.requests import Request

    proj = tmp_path / "proj"
    media = proj / "media"
    assets = proj / "assets"
    media.mkdir(parents=True)
    assets.mkdir(parents=True)
    monkeypatch.setattr(studio_api, "PROJECT_DIR", str(proj))

    # Create two short 1.0s 1080p@30fps clips whose Beat 1 needs to stretch to 2.0s to accommodate a 1.45s voiceover
    for i, color in ((1, "0x0B231C"), (2, "0x16382C")):
        subprocess.run(
            [
                "ffmpeg", "-y", "-v", "error",
                "-f", "lavfi", "-i", f"color=c={color}:s=1920x1080:r=30:d=1.0",
                "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
                str(media / f"unit_b{i}.mp4"),
            ],
            check=True,
        )
    wav_path = media / "unit_vo.wav"
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error",
            "-f", "lavfi", "-i", "sine=frequency=220:duration=3.20:sample_rate=48000",
            "-af", "volume=0.05,pan=stereo|c0=c0|c1=c0",
            str(wav_path),
        ],
        check=True,
    )
    Path(f"{wav_path}.timings.json").write_text(
        json.dumps({
            "schema_version": "studio-vo-timings-v2-transition-safe",
            "master_duration_sec": 3.20,
            "slot_durations_sec": [2.00, 1.20],
            "scene_boundaries_sec": [0.0, 2.00, 3.20],
            "beat_timings": [
                {"beat_index": 1, "start_sec": 0.16, "end_sec": 1.66, "text": "CloudHost Global Edge CDN caches content across six continents."},
                {"beat_index": 2, "start_sec": 2.16, "end_sec": 2.70, "text": "Activate CloudHost Global Edge CDN today."},
            ],
        }),
        encoding="utf-8",
    )

    payload = json.dumps({
        "preserve_1080p_30fps": True,
        "scene_clips": ["/media/unit_b1.mp4", "/media/unit_b2.mp4"],
        "audio_url": "/media/unit_vo.wav",
        "output_filename": "unit_stitched_sync.mp4",
    }).encode("utf-8")

    async def _receive():
        return {"type": "http.request", "body": payload, "more_body": False}

    req = Request({"type": "http", "method": "POST", "path": "/api/studio/video/stitch", "headers": []}, _receive)
    res = asyncio.run(studio_api.stitch_videos(req))

    assert res["status"] == "success"
    assert res["elastic_beat_sync"] is True
    assert res["frames"] == 96
    assert abs(res["duration_seconds"] - 3.20) <= 0.05
    srt_txt = (media / "unit_stitched_sync.srt").read_text(encoding="utf-8")
    assert "across six continents." in srt_txt
    assert "00:00:00,000 --> 00:00:02,000" in srt_txt
    assert "00:00:02,000 --> 00:00:03,200" in srt_txt

