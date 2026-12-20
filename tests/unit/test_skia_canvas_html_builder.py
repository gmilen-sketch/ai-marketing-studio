# Copyright 2026 Enterprise Architect
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     https://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.
"""Unit verification for Skia Canvas2D 1080p HTML template builders."""


def test_skia_canvas_html_builders() -> None:
    """Verifies Full HD 1080p Skia Canvas2D HTML builders include optical frosted glass and V-chevron wipe."""
    from app.skia_canvas_video_engine import (
        _build_ref_graphics_canvas_html,
        _build_revamped_tech_canvas_html,
    )

    h1 = _build_ref_graphics_canvas_html(
        1920,
        1080,
        30,
        450,
        "Premium Hosting",
        "Enterprise-level features",
        "2.99 a month",
        "GET THE DEAL",
        "",
        [],
    )
    h2 = _build_revamped_tech_canvas_html(
        1920,
        1080,
        30,
        480,
        "LESS NOISE. MORE SPEED.",
        "2.99 a month",
        "GET THE DEAL",
        "",
    )
    assert "drawOpticalFrostedGlassPill" in h1 and "drawAuthenticCloudHostSpiral" in h1
    assert "drawOrigamiPinwheel8Blade" in h2 and "apexY" in h2
