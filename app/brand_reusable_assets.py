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

"""
Role: CloudHost Source Video Asset Extractor & Reusable Asset Vault Manager.
Purpose: Decomposes the two official videos provided by CloudHost (`reference video - graphics only.mp4`
and `video-for-revamping.mp4` + its 1080p revamped master) into reusable 1920x1080 PNG image keyframes
and 1920x1080 @ 30 FPS H.264 MP4 video segments, and manages catalog lookup so marketers can choose to
either reuse previous image/video assets or generate brand-new assets per scene/beat.
How It Is Used: Imported by `app/studio_api.py` to power `GET /api/studio/assets/reusable_catalog`,
`POST /api/studio/assets/extract_from_cloudhost_videos`, `POST /api/studio/images/generate`,
`POST /api/studio/images/to-video`, and `POST /api/studio/video/stitch`.
"""

import json
import os
import shutil
import subprocess
from typing import Any, Dict, List, Optional

PROJECT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MEDIA_DIR = os.path.join(PROJECT_DIR, "media")


# Canonical 6-scene decomposition of CloudHost Video 1 (`reference video - graphics only.mp4`)
BRAND_VIDEO_1_SPECS: List[Dict[str, Any]] = [
    {
        "beat_index": 1,
        "asset_id": "brand_ref_img_1",
        "segment_id": "brand_ref_seg_1",
        "source_video": "brand_video_1_reference_graphics",
        "source_label": "CloudHost Video 1 (reference video - graphics only.mp4)",
        "start_sec": 0.00,
        "end_sec": 1.35,
        "keyframe_sec": 0.65,
        "image_filename": "brand_ref_img_1_facetime_call.png",
        "segment_filename": "brand_ref_seg_1_facetime_call.mp4",
        "title": "Brand Video 1 [Beat 1]: FaceTime Incoming Call & Pointer Click",
        "category": "Brand Video 1 (Ref Graphics)",
        "prompt": "CloudHost Video 1 Reusable Asset: Frosted glass FaceTime video call notification pill with pointer click on green Accept button",
    },
    {
        "beat_index": 2,
        "asset_id": "brand_ref_img_2",
        "segment_id": "brand_ref_seg_2",
        "source_video": "brand_video_1_reference_graphics",
        "source_label": "CloudHost Video 1 (reference video - graphics only.mp4)",
        "start_sec": 1.35,
        "end_sec": 3.10,
        "keyframe_sec": 2.15,
        "image_filename": "brand_ref_img_2_presenter_slow_site.png",
        "segment_filename": "brand_ref_seg_2_presenter_slow_site.mp4",
        "title": "Brand Video 1 [Beat 2]: Live Presenter + [Slow site] Frosted Pill",
        "category": "Brand Video 1 (Ref Graphics)",
        "prompt": "CloudHost Video 1 Reusable Asset: Live presenter in rounded call window over dark emerald background with frosted [Slow site] pill",
    },
    {
        "beat_index": 3,
        "asset_id": "brand_ref_img_3",
        "segment_id": "brand_ref_seg_3",
        "source_video": "brand_video_1_reference_graphics",
        "source_label": "CloudHost Video 1 (reference video - graphics only.mp4)",
        "start_sec": 3.10,
        "end_sec": 5.80,
        "keyframe_sec": 4.45,
        "image_filename": "brand_ref_img_3_logo_reveal.png",
        "segment_filename": "brand_ref_seg_3_logo_reveal.mp4",
        "title": "Brand Video 1 [Beat 3]: Blurred Presenter + CloudHost Logo Reveal",
        "category": "Brand Video 1 (Ref Graphics)",
        "prompt": "CloudHost Video 1 Reusable Asset: Soft-blurred presenter backdrop with crisp white CloudHost logo and Enterprise-level features headline",
    },
    {
        "beat_index": 4,
        "asset_id": "brand_ref_img_4",
        "segment_id": "brand_ref_seg_4",
        "source_video": "brand_video_1_reference_graphics",
        "source_label": "CloudHost Video 1 (reference video - graphics only.mp4)",
        "start_sec": 5.80,
        "end_sec": 9.80,
        "keyframe_sec": 7.80,
        "image_filename": "brand_ref_img_4_monoline_pills.png",
        "segment_filename": "brand_ref_seg_4_monoline_pills.mp4",
        "title": "Brand Video 1 [Beat 4]: Presenter + 3 Frosted Monoline Feature Pills",
        "category": "Brand Video 1 (Ref Graphics)",
        "prompt": "CloudHost Video 1 Reusable Asset: Live presenter with 3 frosted 2px monoline icon pills (Blazing-fast speed, Robust security, Reliable uptime)",
    },
    {
        "beat_index": 5,
        "asset_id": "brand_ref_img_5",
        "segment_id": "brand_ref_seg_5",
        "source_video": "brand_video_1_reference_graphics",
        "source_label": "CloudHost Video 1 (reference video - graphics only.mp4)",
        "start_sec": 9.80,
        "end_sec": 12.40,
        "keyframe_sec": 11.10,
        "image_filename": "brand_ref_img_5_support_24_7.png",
        "segment_filename": "brand_ref_seg_5_support_24_7.mp4",
        "title": "Brand Video 1 [Beat 5]: Minimalist Emerald Browser + Real Human Support 24/7",
        "category": "Brand Video 1 (Ref Graphics)",
        "prompt": "CloudHost Video 1 Reusable Asset: Minimalist dark-emerald browser wireframe with 2px white monoline headset icon and Real human support 24/7",
    },
    {
        "beat_index": 6,
        "asset_id": "brand_ref_img_6",
        "segment_id": "brand_ref_seg_6",
        "source_video": "brand_video_1_reference_graphics",
        "source_label": "CloudHost Video 1 (reference video - graphics only.mp4)",
        "start_sec": 12.40,
        "end_sec": 15.00,
        "keyframe_sec": 13.80,
        "image_filename": "brand_ref_img_6_deal_endcard.png",
        "segment_filename": "brand_ref_seg_6_deal_endcard.mp4",
        "title": "Brand Video 1 [Beat 6]: Dark-Emerald 2.99/mo + GET THE DEAL End-Card",
        "category": "Brand Video 1 (Ref Graphics)",
        "prompt": "CloudHost Video 1 Reusable Asset: Dark-emerald conversion endcard with 24/7 Expert Support, 2.99 a month, Top performance and white pill GET THE DEAL button",
    },
]


# Canonical 6-scene decomposition of CloudHost Video 2 Original (`video-for-revamping.mp4`)
BRAND_VIDEO_2_ORIG_SPECS: List[Dict[str, Any]] = [
    {
        "beat_index": 1,
        "asset_id": "brand_v2_orig_img_1",
        "segment_id": "brand_v2_orig_seg_1",
        "source_video": "brand_video_2_original",
        "source_label": "CloudHost Video 2 Original (video-for-revamping.mp4)",
        "start_sec": 0.00,
        "end_sec": 4.35,
        "keyframe_sec": 2.20,
        "image_filename": "brand_v2_orig_img_1_reviews.png",
        "segment_filename": "brand_v2_orig_seg_1_reviews.mp4",
        "title": "Brand Video 2 Orig [Beat 1]: Customer Speed Testimonial Ribbons (ULTRAFAST)",
        "category": "Brand Video 2 (Original)",
        "prompt": "CloudHost Video 2 Original Asset: Customer testimonial ribbons (Alex, Maya, Sam, Jordan) with ULTRAFAST headline",
    },
    {
        "beat_index": 2,
        "asset_id": "brand_v2_orig_img_2",
        "segment_id": "brand_v2_orig_seg_2",
        "source_video": "brand_video_2_original",
        "source_label": "CloudHost Video 2 Original (video-for-revamping.mp4)",
        "start_sec": 4.35,
        "end_sec": 8.50,
        "keyframe_sec": 6.80,
        "image_filename": "brand_v2_orig_img_2_cloud_stack.png",
        "segment_filename": "brand_v2_orig_seg_2_cloud_stack.mp4",
        "title": "Brand Video 2 Orig [Beat 2]: Isometric 3-Tier Google Cloud & Container Stack",
        "category": "Brand Video 2 (Original)",
        "prompt": "CloudHost Video 2 Original Asset: 3-tier isometric Google Cloud and Linux container stack with architectural lines",
    },
    {
        "beat_index": 3,
        "asset_id": "brand_v2_orig_img_3",
        "segment_id": "brand_v2_orig_seg_3",
        "source_video": "brand_video_2_original",
        "source_label": "CloudHost Video 2 Original (video-for-revamping.mp4)",
        "start_sec": 8.50,
        "end_sec": 14.00,
        "keyframe_sec": 11.00,
        "image_filename": "brand_v2_orig_img_3_isolation_cube.png",
        "segment_filename": "brand_v2_orig_seg_3_isolation_cube.mp4",
        "title": "Brand Video 2 Orig [Beat 3]: 3D Container Isolation Cube & Origami Pinwheels",
        "category": "Brand Video 2 (Original)",
        "prompt": "CloudHost Video 2 Original Asset: 3D wireframe container isolation cube with spinning 8-blade origami pinwheels",
    },
    {
        "beat_index": 4,
        "asset_id": "brand_v2_orig_img_4",
        "segment_id": "brand_v2_orig_seg_4",
        "source_video": "brand_video_2_original",
        "source_label": "CloudHost Video 2 Original (video-for-revamping.mp4)",
        "start_sec": 14.00,
        "end_sec": 18.80,
        "keyframe_sec": 15.60,
        "image_filename": "brand_v2_orig_img_4_paper_airplanes.png",
        "segment_filename": "brand_v2_orig_seg_4_paper_airplanes.mp4",
        "title": "Brand Video 2 Orig [Beat 4]: Kinetic Green Banner & 3D Paper Airplanes",
        "category": "Brand Video 2 (Original)",
        "prompt": "CloudHost Video 2 Original Asset: Kinetic green word-box banner with soaring 3D purple paper airplanes and tech medallions",
    },
    {
        "beat_index": 5,
        "asset_id": "brand_v2_orig_img_5",
        "segment_id": "brand_v2_orig_seg_5",
        "source_video": "brand_video_2_original",
        "source_label": "CloudHost Video 2 Original (video-for-revamping.mp4)",
        "start_sec": 18.80,
        "end_sec": 23.50,
        "keyframe_sec": 20.40,
        "image_filename": "brand_v2_orig_img_5_browser_gauge.png",
        "segment_filename": "brand_v2_orig_seg_5_browser_gauge.mp4",
        "title": "Brand Video 2 Orig [Beat 5]: Minimalist Browser Speed Gauge & Storefront UI",
        "category": "Brand Video 2 (Original)",
        "prompt": "CloudHost Video 2 Original Asset: Minimalist browser wireframe with speed gauge acceleration and storefront UI cards",
    },
    {
        "beat_index": 6,
        "asset_id": "brand_v2_orig_img_6",
        "segment_id": "brand_v2_orig_seg_6",
        "source_video": "brand_video_2_original",
        "source_label": "CloudHost Video 2 Original (video-for-revamping.mp4)",
        "start_sec": 23.50,
        "end_sec": 26.80,
        "keyframe_sec": 25.80,
        "image_filename": "brand_v2_orig_img_6_less_noise_endcard.png",
        "segment_filename": "brand_v2_orig_seg_6_less_noise_endcard.mp4",
        "title": "Brand Video 2 Orig [Beat 6]: CloudHost — LESS NOISE. MORE SPEED. End-Card",
        "category": "Brand Video 2 (Original)",
        "prompt": "CloudHost Video 2 Original Asset: Creator paper airplane launch into orbital CloudHost LESS NOISE. MORE SPEED. endcard",
    },
]


# Canonical 6-scene catalog of CloudHost Video 2 Revamped (`video_brand_revamped_tech_16_9.mp4` / `studio_gen_beat_1..6.mp4`)
BRAND_VIDEO_2_REVAMPED_SPECS: List[Dict[str, Any]] = [
    {
        "beat_index": 1,
        "asset_id": "brand_v2_rev_img_1",
        "segment_id": "brand_v2_rev_seg_1",
        "source_video": "brand_video_2_revamped_tech",
        "source_label": "CloudHost Video 2 Revamped (2026 Tech Refresh 1080p)",
        "start_sec": 0.00,
        "end_sec": 4.33,
        "keyframe_sec": 2.10,
        "image_filename": "keyframe_beat_1.png",
        "segment_filename": "studio_gen_beat_1.mp4",
        "title": "Brand Video 2 Revamped [Beat 1]: 190ms TTFB Reviews on Google Cloud C4D",
        "category": "Brand Video 2 (2026 Revamp)",
        "prompt": "CloudHost Video 2 Revamped Asset: Customer review bubbles (Maya & Alex) with 190ms TTFB badge on Google Cloud C4D",
    },
    {
        "beat_index": 2,
        "asset_id": "brand_v2_rev_img_2",
        "segment_id": "brand_v2_rev_seg_2",
        "source_video": "brand_video_2_revamped_tech",
        "source_label": "CloudHost Video 2 Revamped (2026 Tech Refresh 1080p)",
        "start_sec": 4.33,
        "end_sec": 8.50,
        "keyframe_sec": 6.40,
        "image_filename": "keyframe_beat_2.png",
        "segment_filename": "studio_gen_beat_2.mp4",
        "title": "Brand Video 2 Revamped [Beat 2]: 3-Tier Google Cloud C4D & NVMe Stack",
        "category": "Brand Video 2 (2026 Revamp)",
        "prompt": "CloudHost Video 2 Revamped Asset: 3-tier isometric Google Cloud C4D NVMe server stack with blueprint geometry",
    },
    {
        "beat_index": 3,
        "asset_id": "brand_v2_rev_img_3",
        "segment_id": "brand_v2_rev_seg_3",
        "source_video": "brand_video_2_revamped_tech",
        "source_label": "CloudHost Video 2 Revamped (2026 Tech Refresh 1080p)",
        "start_sec": 8.50,
        "end_sec": 14.00,
        "keyframe_sec": 11.20,
        "image_filename": "keyframe_beat_3.png",
        "segment_filename": "studio_gen_beat_3.mp4",
        "title": "Brand Video 2 Revamped [Beat 3]: 99.99% Uptime 3D Container Isolation Cube",
        "category": "Brand Video 2 (2026 Revamp)",
        "prompt": "CloudHost Video 2 Revamped Asset: 3D wireframe container isolation cube with origami pinwheels and 99.99% uptime",
    },
    {
        "beat_index": 4,
        "asset_id": "brand_v2_rev_img_4",
        "segment_id": "brand_v2_rev_seg_4",
        "source_video": "brand_video_2_revamped_tech",
        "source_label": "CloudHost Video 2 Revamped (2026 Tech Refresh 1080p)",
        "start_sec": 14.00,
        "end_sec": 18.80,
        "keyframe_sec": 16.40,
        "image_filename": "keyframe_beat_4.png",
        "segment_filename": "studio_gen_beat_4.mp4",
        "title": "Brand Video 2 Revamped [Beat 4]: Kinetic Lime Banner + 3D Paper Airplanes",
        "category": "Brand Video 2 (2026 Revamp)",
        "prompt": "CloudHost Video 2 Revamped Asset: CLOUD C4D TECH. MADE EFFORTLESS. kinetic lime banner with 3D purple paper airplanes",
    },
    {
        "beat_index": 5,
        "asset_id": "brand_v2_rev_img_5",
        "segment_id": "brand_v2_rev_seg_5",
        "source_video": "brand_video_2_revamped_tech",
        "source_label": "CloudHost Video 2 Revamped (2026 Tech Refresh 1080p)",
        "start_sec": 18.80,
        "end_sec": 23.50,
        "keyframe_sec": 21.10,
        "image_filename": "keyframe_beat_5.png",
        "segment_filename": "studio_gen_beat_5.mp4",
        "title": "Brand Video 2 Revamped [Beat 5]: Interactive Control Panel Storefront Speed UI",
        "category": "Brand Video 2 (2026 Revamp)",
        "prompt": "CloudHost Video 2 Revamped Asset: CloudHost Control Panel storefront wireframe UI with interactive pointer cursor",
    },
    {
        "beat_index": 6,
        "asset_id": "brand_v2_rev_img_6",
        "segment_id": "brand_v2_rev_seg_6",
        "source_video": "brand_video_2_revamped_tech",
        "source_label": "CloudHost Video 2 Revamped (2026 Tech Refresh 1080p)",
        "start_sec": 23.50,
        "end_sec": 27.00,
        "keyframe_sec": 25.40,
        "image_filename": "keyframe_beat_6.png",
        "segment_filename": "studio_gen_beat_6.mp4",
        "title": "Brand Video 2 Revamped [Beat 6]: CloudHost — LESS NOISE. MORE SPEED. End-Card",
        "category": "Brand Video 2 (2026 Revamp)",
        "prompt": "CloudHost Video 2 Revamped Asset: CloudHost LESS NOISE. MORE SPEED. minimalist orbital endcard with paper airplanes",
    },
]


# Previously generated offerings (WooCommerce Surge & SiteBuilder AI Agency)
PREVIOUS_CAMPAIGN_SPECS: List[Dict[str, Any]] = [
    {
        "beat_index": i,
        "asset_id": f"prev_woo_img_{i}",
        "segment_id": f"prev_woo_seg_{i}",
        "source_video": "previous_campaigns_woocommerce",
        "source_label": "Previous Campaign: WooCommerce Holiday Surge",
        "start_sec": 0.0,
        "end_sec": 4.5,
        "keyframe_sec": 2.0,
        "image_filename": f"keyframe_woo_beat_{i}.png",
        "segment_filename": f"woo_beat_{i}.mp4",
        "title": f"WooCommerce Campaign [Beat {i}]: Reusable Asset",
        "category": "Previous Campaign (WooCommerce)",
        "prompt": f"Reusable WooCommerce Surge Beat {i} asset",
    }
    for i in range(1, 7)
] + [
    {
        "beat_index": i,
        "asset_id": f"prev_agency_img_{i}",
        "segment_id": f"prev_agency_seg_{i}",
        "source_video": "previous_campaigns_sitebuilder",
        "source_label": "Previous Campaign: SiteBuilder AI Agency Suite",
        "start_sec": 0.0,
        "end_sec": 4.5,
        "keyframe_sec": 2.0,
        "image_filename": f"keyframe_agency_beat_{i}.png",
        "segment_filename": f"agency_beat_{i}.mp4",
        "title": f"SiteBuilder AI Agency [Beat {i}]: Reusable Asset",
        "category": "Previous Campaign (SiteBuilder AI)",
        "prompt": f"Reusable SiteBuilder AI Agency Beat {i} asset",
    }
    for i in range(1, 7)
] + [
    {
        "beat_index": i,
        "asset_id": f"prev_security_img_{i}",
        "segment_id": f"prev_security_seg_{i}",
        "source_video": "previous_campaigns_security",
        "source_label": "Previous Campaign: AI Security Shield",
        "start_sec": 0.0,
        "end_sec": 4.5,
        "keyframe_sec": 2.0,
        "image_filename": f"keyframe_security_beat_{i}.png",
        "segment_filename": f"security_beat_{i}.mp4",
        "title": f"AI Security Shield [Beat {i}]: Reusable Asset",
        "category": "Previous Campaign (Security Shield)",
        "prompt": f"Reusable AI Security Shield Beat {i} asset",
    }
    for i in range(1, 7)
]


def _resolve_video_1_source_path() -> str:
    """Returns the 1080p master path for CloudHost Video 1 (`reference video - graphics only.mp4`)."""
    candidates = [
        os.path.join(MEDIA_DIR, "brand_reference_graphics_only.mp4"),
        os.path.join(PROJECT_DIR, "assets", "brand_reference_graphics_only.mp4"),
        os.path.join(MEDIA_DIR, "video_brand_ref_graphics_16_9.mp4"),
    ]
    for c in candidates:
        if os.path.exists(c):
            return c
    return candidates[0]


def _resolve_video_2_orig_source_path() -> str:
    """Returns the source path for CloudHost Video 2 Original (`video-for-revamping.mp4`)."""
    candidates = [
        os.path.join(MEDIA_DIR, "brand_legacy_video_for_revamping.mp4"),
        os.path.join(PROJECT_DIR, "assets", "brand_legacy_video_for_revamping.mp4"),
        os.path.join(MEDIA_DIR, "video_brand_revamped_tech_16_9.mp4"),
    ]
    for c in candidates:
        if os.path.exists(c):
            return c
    return candidates[0]


def _resolve_video_2_revamped_source_path() -> str:
    """Returns the v8 1080p MotionSDK master path for CloudHost Video 2 Revamped."""
    candidates = [
        os.path.join(MEDIA_DIR, "brand_studio_native_produced_1080p.mp4"),
        os.path.join(MEDIA_DIR, "video_brand_revamped_tech_16_9.mp4"),
        os.path.join(MEDIA_DIR, "brand_produced_revamped_tech_16x9.mp4"),
        os.path.join(MEDIA_DIR, "brand_revamped_technology_video_16x9.mp4"),
        os.path.join(MEDIA_DIR, "brand_legacy_video_for_revamping.mp4"),
    ]
    for c in candidates:
        if os.path.exists(c):
            return c
    return candidates[0]


def _probe_video_duration_sec(video_path: str) -> float:
    """Returns video duration in seconds via ffprobe, or 0.0 if unavailable."""
    ffprobe_bin = shutil.which("ffprobe") or "/usr/bin/ffprobe" or "ffprobe"
    try:
        out = subprocess.check_output(
            [
                ffprobe_bin,
                "-v",
                "error",
                "-show_entries",
                "format=duration",
                "-of",
                "default=nw=1:nk=1",
                video_path,
            ],
            text=True,
            stderr=subprocess.DEVNULL,
        ).strip()
        return max(0.0, float(out or 0.0))
    except Exception:
        return 0.0


def _compute_spec_window(spec: Dict[str, Any], src_dur: float, time_scale: float) -> tuple[float, float, float]:
    """Computes clamped (start_t, end_t, keyframe_t) timestamps for a spec within src_dur."""
    start_t = float(spec["start_sec"]) * time_scale
    end_t = max(start_t + 0.5, float(spec["end_sec"]) * time_scale)
    if src_dur > 0.5:
        end_t = min(end_t, max(0.5, src_dur - 0.05))
        start_t = min(start_t, max(0.0, end_t - 0.5))
    kf_t = min(max(start_t, float(spec["keyframe_sec"]) * time_scale), max(0.0, end_t - 0.05))
    return start_t, end_t, kf_t


def _extract_spec_files(
    src_video: str,
    spec: Dict[str, Any],
    src_dur: float,
    time_scale: float,
    effective_force: bool = False,
    extract_image: bool = True,
    extract_segment: bool = True,
) -> tuple[str, str]:
    """Extracts the PNG keyframe and/or 1080p MP4 segment for a single spec using fast input-seeking."""
    os.makedirs(MEDIA_DIR, exist_ok=True)
    ffmpeg_bin = shutil.which("ffmpeg") or "/usr/bin/ffmpeg" or "ffmpeg"
    fast_ci = os.environ.get("AMS_FAST_PIL_RENDER") == "1"
    scale_flags = "fast_bilinear" if fast_ci else "lanczos"
    x264_preset = "ultrafast" if fast_ci else "veryfast"

    img_out = os.path.join(MEDIA_DIR, spec["image_filename"])
    seg_out = os.path.join(MEDIA_DIR, spec["segment_filename"])
    start_t, end_t, kf_t = _compute_spec_window(spec, src_dur, time_scale)
    seg_dur = max(0.5, end_t - start_t)

    if extract_image and (effective_force or not os.path.exists(img_out) or os.path.getsize(img_out) < 1024):
        cmd_img = [
            ffmpeg_bin,
            "-y",
            "-v",
            "error",
            "-ss",
            f"{kf_t:.2f}",
            "-i",
            src_video,
            "-frames:v",
            "1",
            "-vf",
            f"scale=1920:1080:flags={scale_flags},setsar=1",
            img_out,
        ]
        subprocess.run(cmd_img, check=False)
        if not os.path.exists(img_out) or os.path.getsize(img_out) < 1024:
            cmd_img_fb = [
                ffmpeg_bin,
                "-y",
                "-v",
                "error",
                "-i",
                src_video,
                "-ss",
                f"{kf_t:.2f}",
                "-frames:v",
                "1",
                "-vf",
                f"scale=1920:1080:flags={scale_flags},setsar=1",
                img_out,
            ]
            subprocess.run(cmd_img_fb, check=False)

    if extract_segment and (effective_force or not os.path.exists(seg_out) or os.path.getsize(seg_out) < 4096):
        cmd_seg = [
            ffmpeg_bin,
            "-y",
            "-v",
            "error",
            "-ss",
            f"{start_t:.2f}",
            "-i",
            src_video,
            "-t",
            f"{seg_dur:.2f}",
            "-vf",
            f"scale=1920:1080:flags={scale_flags},setsar=1,fps=30",
            "-c:v",
            "libx264",
            "-preset",
            x264_preset,
            "-crf",
            "18" if fast_ci else "16",
            "-pix_fmt",
            "yuv420p",
            "-an",
            "-movflags",
            "+faststart",
            seg_out,
        ]
        subprocess.run(cmd_seg, check=False)
        if not os.path.exists(seg_out) or os.path.getsize(seg_out) < 4096:
            cmd_seg_fb = [
                ffmpeg_bin,
                "-y",
                "-v",
                "error",
                "-i",
                src_video,
                "-ss",
                f"{start_t:.2f}",
                "-to",
                f"{end_t:.2f}",
                "-vf",
                f"scale=1920:1080:flags={scale_flags},setsar=1,fps=30",
                "-c:v",
                "libx264",
                "-preset",
                x264_preset,
                "-crf",
                "18" if fast_ci else "16",
                "-pix_fmt",
                "yuv420p",
                "-an",
                "-movflags",
                "+faststart",
                seg_out,
            ]
            subprocess.run(cmd_seg_fb, check=False)

    return img_out, seg_out


def _build_spec_catalog_entries(spec: Dict[str, Any], img_out: str, seg_out: str) -> tuple[Dict[str, Any], Dict[str, Any]]:
    """Builds canonical (image_entry, segment_entry) dicts for a spec."""
    dur = round(float(spec["end_sec"]) - float(spec["start_sec"]), 2)
    img_size_kb = round(os.path.getsize(img_out) / 1024, 1) if os.path.exists(img_out) else 0.0
    seg_size_kb = round(os.path.getsize(seg_out) / 1024, 1) if os.path.exists(seg_out) else 0.0

    img_entry = {
        "id": spec["asset_id"],
        "beat_index": spec["beat_index"],
        "title": spec["title"],
        "category": spec["category"],
        "source_video": spec["source_video"],
        "source_label": spec["source_label"],
        "type": "image",
        "file_path": f"/media/{spec['image_filename']}",
        "image_url": f"/media/{spec['image_filename']}",
        "paired_segment_id": spec["segment_id"],
        "paired_video_url": f"/media/{spec['segment_filename']}",
        "thumbnail": f"/media/{spec['image_filename']}",
        "dimensions": "1920x1080",
        "size_kb": img_size_kb,
        "prompt": spec["prompt"],
        "reusable": True,
    }
    seg_entry = {
        "id": spec["segment_id"],
        "beat_index": spec["beat_index"],
        "title": spec["title"],
        "category": spec["category"],
        "source_video": spec["source_video"],
        "source_label": spec["source_label"],
        "type": "video",
        "file_path": f"/media/{spec['segment_filename']}",
        "video_url": f"/media/{spec['segment_filename']}",
        "paired_asset_id": spec["asset_id"],
        "thumbnail": f"/media/{spec['image_filename']}",
        "duration": f"{dur:.2f}s",
        "duration_sec": dur,
        "resolution": "1920x1080",
        "fps": 30,
        "size_kb": seg_size_kb,
        "prompt": spec["prompt"],
        "description": f"{spec['source_label']} ({spec['start_sec']:.2f}s–{spec['end_sec']:.2f}s)",
        "reusable": True,
    }
    return img_entry, seg_entry


def _group_time_scale(src_video: str, specs: List[Dict[str, Any]]) -> tuple[float, float]:
    """Returns (src_dur, time_scale) for a source video and its spec list."""
    src_dur = _probe_video_duration_sec(src_video)
    max_spec_end = max((float(s["end_sec"]) for s in specs), default=0.0)
    time_scale = (
        min(1.0, (src_dur - 0.15) / max_spec_end)
        if (src_dur > 1.0 and max_spec_end > 0.0 and src_dur < max_spec_end)
        else 1.0
    )
    return src_dur, time_scale


def extract_reusable_assets_from_cloudhost_videos(force: bool = False) -> Dict[str, Any]:
    """
    Extracts 1920x1080 PNG keyframes and 1920x1080 @ 30 FPS MP4 segments from both
    CloudHost videos (`reference video - graphics only.mp4` and `video-for-revamping.mp4`).
    Caches extracted files in `media/` so subsequent calls are instantaneous.
    Native v8 `studio_gen_beat_1..6.mp4` masters are preserved on `force=True` unless missing.
    """
    os.makedirs(MEDIA_DIR, exist_ok=True)

    v1_src = _resolve_video_1_source_path()
    v2_orig_src = _resolve_video_2_orig_source_path()
    v2_rev_src = _resolve_video_2_revamped_source_path()

    extracted_images: List[Dict[str, Any]] = []
    extracted_segments: List[Dict[str, Any]] = []

    all_extraction_groups = [
        (v1_src, BRAND_VIDEO_1_SPECS, True),
        (v2_orig_src, BRAND_VIDEO_2_ORIG_SPECS, True),
        (v2_rev_src, BRAND_VIDEO_2_REVAMPED_SPECS, False),
    ]

    for src_video, specs, allow_force_overwrite in all_extraction_groups:
        if not os.path.exists(src_video):
            continue
        effective_force = bool(force and allow_force_overwrite)
        src_dur, time_scale = _group_time_scale(src_video, specs)
        for spec in specs:
            img_out, seg_out = _extract_spec_files(
                src_video=src_video,
                spec=spec,
                src_dur=src_dur,
                time_scale=time_scale,
                effective_force=effective_force,
                extract_image=True,
                extract_segment=True,
            )
            img_entry, seg_entry = _build_spec_catalog_entries(spec, img_out, seg_out)
            extracted_images.append(img_entry)
            extracted_segments.append(seg_entry)

    # Also append existing previous-campaign reusable assets (WooCommerce & SiteBuilder AI) if present on disk
    for spec in PREVIOUS_CAMPAIGN_SPECS:
        img_p = os.path.join(MEDIA_DIR, spec["image_filename"])
        seg_p = os.path.join(MEDIA_DIR, spec["segment_filename"])
        if os.path.exists(img_p):
            extracted_images.append(
                {
                    "id": spec["asset_id"],
                    "beat_index": spec["beat_index"],
                    "title": spec["title"],
                    "category": spec["category"],
                    "source_video": spec["source_video"],
                    "source_label": spec["source_label"],
                    "type": "image",
                    "file_path": f"/media/{spec['image_filename']}",
                    "image_url": f"/media/{spec['image_filename']}",
                    "paired_segment_id": spec["segment_id"],
                    "paired_video_url": f"/media/{spec['segment_filename']}",
                    "thumbnail": f"/media/{spec['image_filename']}",
                    "dimensions": "1920x1080",
                    "size_kb": round(os.path.getsize(img_p) / 1024, 1),
                    "prompt": spec["prompt"],
                    "reusable": True,
                }
            )
        if os.path.exists(seg_p):
            extracted_segments.append(
                {
                    "id": spec["segment_id"],
                    "beat_index": spec["beat_index"],
                    "title": spec["title"],
                    "category": spec["category"],
                    "source_video": spec["source_video"],
                    "source_label": spec["source_label"],
                    "type": "video",
                    "file_path": f"/media/{spec['segment_filename']}",
                    "video_url": f"/media/{spec['segment_filename']}",
                    "paired_asset_id": spec["asset_id"],
                    "thumbnail": f"/media/{spec['image_filename']}",
                    "duration": "4.50s",
                    "duration_sec": 4.5,
                    "resolution": "1920x1080",
                    "fps": 30,
                    "size_kb": round(os.path.getsize(seg_p) / 1024, 1),
                    "prompt": spec["prompt"],
                    "description": spec["source_label"],
                    "reusable": True,
                }
            )

    grouped = {
        "brand_video_1_reference_graphics": {
            "label": "CloudHost Video 1: Reference Graphics Only (15.0s • 6 Scenes)",
            "source_file": f"/media/{os.path.basename(v1_src)}",
            "images": [x for x in extracted_images if x["source_video"] == "brand_video_1_reference_graphics"],
            "segments": [x for x in extracted_segments if x["source_video"] == "brand_video_1_reference_graphics"],
        },
        "brand_video_2_original": {
            "label": "CloudHost Video 2: Original Video for Revamping (26.8s • 6 Scenes)",
            "source_file": f"/media/{os.path.basename(v2_orig_src)}",
            "images": [x for x in extracted_images if x["source_video"] == "brand_video_2_original"],
            "segments": [x for x in extracted_segments if x["source_video"] == "brand_video_2_original"],
        },
        "brand_video_2_revamped_tech": {
            "label": "CloudHost Video 2: 2026 Revamped Tech Master (27.0s • 6 Scenes)",
            "source_file": f"/media/{os.path.basename(v2_rev_src)}",
            "images": [x for x in extracted_images if x["source_video"] == "brand_video_2_revamped_tech"],
            "segments": [x for x in extracted_segments if x["source_video"] == "brand_video_2_revamped_tech"],
        },
        "previous_campaigns": {
            "label": "Previously Generated Campaign Offerings (WooCommerce, SiteBuilder AI & Security Shield)",
            "images": [x for x in extracted_images if x["source_video"].startswith("previous_campaigns")],
            "segments": [x for x in extracted_segments if x["source_video"].startswith("previous_campaigns")],
        },
    }

    return {
        "status": "success",
        "total_reusable_images": len(extracted_images),
        "total_reusable_segments": len(extracted_segments),
        "images": extracted_images,
        "segments": extracted_segments,
        "sources": grouped,
    }


def _normalize_source_video_alias(source_video: str) -> str:
    """Normalizes friendly source_video aliases to canonical spec group names."""
    src_norm = source_video.lower().strip()
    if src_norm in ("brand_video_1", "video_1", "reference_graphics", "reuse_brand_video_1", "brand_video_1_reference_graphics"):
        return "brand_video_1_reference_graphics"
    if src_norm in ("brand_video_2_orig", "video_2_orig", "reuse_brand_video_2_orig", "brand_video_2_original"):
        return "brand_video_2_original"
    if src_norm in ("brand_video_2", "brand_video_2_revamped", "reuse_brand_video_2_revamped", "brand_video_2_revamped_tech"):
        return "brand_video_2_revamped_tech"
    if "woo" in src_norm:
        return "previous_campaigns_woocommerce"
    if "agency" in src_norm or "sitebuilder" in src_norm:
        return "previous_campaigns_sitebuilder"
    if "security" in src_norm or "shield" in src_norm:
        return "previous_campaigns_security"
    return source_video


def resolve_reusable_asset_or_segment(
    identifier: Optional[str] = None,
    beat_index: Optional[int] = None,
    source_video: Optional[str] = None,
    want_video: bool = False,
) -> Optional[Dict[str, Any]]:
    """
    Looks up a reusable image asset or video segment by ID, URL/filename, or (source_video, beat_index).
    Extracts ONLY the matched asset on demand so single-clip / stitch lookups on a pristine checkout
    never block extracting unrelated videos.
    """
    source_groups = [
        (_resolve_video_1_source_path, BRAND_VIDEO_1_SPECS),
        (_resolve_video_2_orig_source_path, BRAND_VIDEO_2_ORIG_SPECS),
        (_resolve_video_2_revamped_source_path, BRAND_VIDEO_2_REVAMPED_SPECS),
    ]

    def _materialize(src_resolver, specs: List[Dict[str, Any]], spec: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        src_video = src_resolver()
        if not os.path.exists(src_video):
            return None
        target_path = os.path.join(MEDIA_DIR, spec["segment_filename"] if want_video else spec["image_filename"])
        min_bytes = 4096 if want_video else 1024
        if not os.path.exists(target_path) or os.path.getsize(target_path) < min_bytes:
            src_dur, time_scale = _group_time_scale(src_video, specs)
            img_out, seg_out = _extract_spec_files(
                src_video=src_video,
                spec=spec,
                src_dur=src_dur,
                time_scale=time_scale,
                effective_force=False,
                extract_image=not want_video,
                extract_segment=want_video,
            )
        else:
            img_out = os.path.join(MEDIA_DIR, spec["image_filename"])
            seg_out = os.path.join(MEDIA_DIR, spec["segment_filename"])
        img_entry, seg_entry = _build_spec_catalog_entries(spec, img_out, seg_out)
        return seg_entry if want_video else img_entry

    def _materialize_prev(spec: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        img_p = os.path.join(MEDIA_DIR, spec["image_filename"])
        seg_p = os.path.join(MEDIA_DIR, spec["segment_filename"])
        if want_video and os.path.exists(seg_p):
            return {
                "id": spec["segment_id"],
                "beat_index": spec["beat_index"],
                "title": spec["title"],
                "category": spec["category"],
                "source_video": spec["source_video"],
                "source_label": spec["source_label"],
                "type": "video",
                "file_path": f"/media/{spec['segment_filename']}",
                "video_url": f"/media/{spec['segment_filename']}",
                "paired_asset_id": spec["asset_id"],
                "thumbnail": f"/media/{spec['image_filename']}",
                "duration": "4.50s",
                "duration_sec": 4.5,
                "resolution": "1920x1080",
                "fps": 30,
                "size_kb": round(os.path.getsize(seg_p) / 1024, 1),
                "prompt": spec["prompt"],
                "description": spec["source_label"],
                "reusable": True,
            }
        if not want_video and os.path.exists(img_p):
            return {
                "id": spec["asset_id"],
                "beat_index": spec["beat_index"],
                "title": spec["title"],
                "category": spec["category"],
                "source_video": spec["source_video"],
                "source_label": spec["source_label"],
                "type": "image",
                "file_path": f"/media/{spec['image_filename']}",
                "image_url": f"/media/{spec['image_filename']}",
                "paired_segment_id": spec["segment_id"],
                "paired_video_url": f"/media/{spec['segment_filename']}",
                "thumbnail": f"/media/{spec['image_filename']}",
                "dimensions": "1920x1080",
                "size_kb": round(os.path.getsize(img_p) / 1024, 1),
                "prompt": spec["prompt"],
                "reusable": True,
            }
        return None

    if identifier:
        clean_id = os.path.basename(str(identifier).split("?")[0]).strip()
        for src_resolver, specs in source_groups:
            for spec in specs:
                id_matches = (
                    spec["segment_id"] == identifier
                    or spec["segment_id"] == clean_id
                    or spec["asset_id"] == identifier
                    or spec["asset_id"] == clean_id
                    or spec["segment_filename"] == clean_id
                    or spec["image_filename"] == clean_id
                )
                if id_matches:
                    return _materialize(src_resolver, specs, spec)
        for spec in PREVIOUS_CAMPAIGN_SPECS:
            if (
                spec["segment_id"] == identifier
                or spec["segment_id"] == clean_id
                or spec["asset_id"] == identifier
                or spec["asset_id"] == clean_id
                or spec["segment_filename"] == clean_id
                or spec["image_filename"] == clean_id
            ):
                res = _materialize_prev(spec)
                if res:
                    return res

    if source_video:
        target_src = _normalize_source_video_alias(source_video)
        b_idx = max(1, min(6, int(beat_index or 1)))
        for src_resolver, specs in source_groups:
            for spec in specs:
                if spec["source_video"] == target_src and int(spec["beat_index"]) == b_idx:
                    return _materialize(src_resolver, specs, spec)
        for spec in PREVIOUS_CAMPAIGN_SPECS:
            if spec["source_video"] == target_src and int(spec["beat_index"]) == b_idx:
                res = _materialize_prev(spec)
                if res:
                    return res

    return None
