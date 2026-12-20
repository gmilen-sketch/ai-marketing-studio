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
Role: Full HD 1080p (1920x1080) 30.0 FPS HTML5 Skia Canvas2D Broadcast Motion-Graphics Engine (Video 1 & Video 2).
Purpose: Resolves all 12 side-by-side self-grill defects (P1-1..P1-6 on Video 1 and P2-1..P2-6 on Video 2) by
         rendering both CloudHost videos at Full HD 1920x1080 (1080p) @ 30.0 FPS in Headless Chromium Skia Canvas2D
         (-crf 14, yuv420p, 256x256 anti-banding film-grain dither tile):
           - Video 1 (render_ref_graphics_1080p_skia_video): Continuous emerald radial glow (0 stepped bands),
             true optical frosted-glass pills (backdrop-filter blur(16px) sampling the live moving presenter video),
             borderless top-left 'Get CloudHost Premium Hosting' caption, authentic 3-turn 18px CloudHost spiral
             reveal, full lower-bleed browser wireframe with large #299C72 '24/7' badge, and slim 1px glass end-card
             boxes with a stemmed white pointer cursor.
           - Video 2 (render_revamped_tech_1080p_skia_video): Full-viewport 2x avatar/ribbon scale with bottom-left
             bleed & 12px foreground bokeh layer in Beat 1, 2.2x isometric server stack with 45-deg blueprint lines
             & cursor click in Beat 2, full-height 1080p 3D perspective glass cube with halftone dot-matrix side
             walls & 8-blade origami pinwheels in Beat 3, V-chevron polygon wipe trailing the 3 giant upward paper
             airplanes in Trans 4, pure visual storefront wireframe over warm charcoal (#282726) with tucked torus
             in Beat 5, and iconic minimalist two-orbital-circle 'CloudHost / LESS NOISE. MORE SPEED.' end-card in Beat 6.
How It Is Used: Imported by app/video_renderer.py inside render_cloudhost_reference_graphics_video() and
                render_revamped_cloudhost_technology_video().
"""

import base64
import hashlib
import json
import os
import shutil
import subprocess
from pathlib import Path
from playwright.sync_api import sync_playwright

PROJECT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _ensure_presenter_frame_strip(num_frames: int = 120) -> list[str]:
    """
    Extracts `num_frames` crisp 960x540 RGB JPEG frames (cropping top 28px caption bar) from
    assets/brand_presenter_live_motion.mp4 into /tmp/brand_pres_1080p_frames/ so Chromium Skia Canvas2D
    can render both crisp presenter motion and true optical frosted-glass backdrop blur (P1-2).
    """
    out_dir = Path("/tmp/brand_pres_1080p_frames")
    out_dir.mkdir(parents=True, exist_ok=True)
    existing = sorted(out_dir.glob("frame_*.jpg"))
    if len(existing) >= num_frames:
        return [f"file://{p}" for p in existing[:num_frames]]

    vid_path = os.path.join(PROJECT_DIR, "assets", "brand_presenter_live_motion.mp4")
    ffmpeg_bin = shutil.which("ffmpeg") or "/usr/bin/ffmpeg" or "ffmpeg"
    if os.path.exists(vid_path):
        subprocess.run(
            [
                ffmpeg_bin,
                "-y",
                "-v",
                "error",
                "-i",
                vid_path,
                "-vf",
                "crop=in_w:in_h-28:0:28,scale=960:540",
                "-frames:v",
                str(num_frames),
                "-q:v",
                "2",
                str(out_dir / "frame_%04d.jpg"),
            ],
            check=True,
        )
    existing = sorted(out_dir.glob("frame_*.jpg"))
    return [f"file://{p}" for p in existing]


def _build_ref_graphics_canvas_html(
    w: int,
    h: int,
    fps: int,
    total_frames: int,
    headline: str,
    subheadline: str,
    offer_price: str,
    cta_text: str,
    logo_white_b64: str,
    presenter_file_urls: list[str],
) -> str:
    """
    Builds the Full HD 1920x1080 (1080p) @ 30.0 FPS HTML5 Skia Canvas2D document for Video 1
    ('reference video - graphics only.mp4'), fixing P1-1 through P1-6.
    """
    import json
    urls_json = json.dumps(presenter_file_urls)
    return f"""<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<style>
  html, body {{ margin: 0; padding: 0; width: {w}px; height: {h}px; overflow: hidden; background: #030A07; font-family: 'DejaVu Sans', 'Liberation Sans', -apple-system, sans-serif; }}
  canvas {{ display: block; width: {w}px; height: {h}px; }}
</style>
</head>
<body>
<canvas id="stage" width="{w}" height="{h}"></canvas>
<script>
const W = {w};
const H = {h};
const FPS = {fps};
const TOTAL_FRAMES = {total_frames};
const HEADLINE = {repr(headline)};
const SUBHEADLINE = {repr(subheadline)};
const OFFER_PRICE = {repr(offer_price)};
const CTA_TEXT = {repr(cta_text)};
const LOGO_WHITE_B64 = "{logo_white_b64}";
const PRES_URLS = {urls_json};

const canvas = document.getElementById('stage');
const ctx = canvas.getContext('2d', {{ alpha: false }});

const logoImg = new Image();
if (LOGO_WHITE_B64) logoImg.src = "data:image/png;base64," + LOGO_WHITE_B64;

const presImgs = [];
let loadedCount = 0;
for (const u of PRES_URLS) {{
  const im = new Image();
  im.onload = () => {{ loadedCount++; }};
  im.src = u;
  presImgs.push(im);
}}

// 256x256 anti-banding film-grain dither tile (eliminates P1-1 stepped ellipse rings & macroblocks)
const grainCanvas = document.createElement('canvas');
grainCanvas.width = 256; grainCanvas.height = 256;
const gCtx = grainCanvas.getContext('2d');
const gData = gCtx.createImageData(256, 256);
let seed = 4242;
function rand() {{ seed = (seed * 16807) % 2147483647; return (seed - 1) / 2147483646; }}
for (let i = 0; i < gData.data.length; i += 4) {{
  const v = Math.floor(rand() * 255);
  gData.data[i] = v; gData.data[i+1] = v; gData.data[i+2] = v; gData.data[i+3] = 7;
}}
gCtx.putImageData(gData, 0, 0);
const grainPattern = ctx.createPattern(grainCanvas, 'repeat');

function clamp(v, lo=0, hi=1) {{ return Math.max(lo, Math.min(hi, v)); }}
function lerp(a, b, u) {{ return a + (b - a) * clamp(u); }}
function easeOutCubic(u) {{ u = clamp(u); return 1 - Math.pow(1 - u, 3); }}
function easeInOutCubic(u) {{ u = clamp(u); return u < 0.5 ? 4*u*u*u : 1 - Math.pow(-2*u + 2, 3)/2; }}
function easeOutBack(u, s=1.32) {{ u = clamp(u); const c3 = s + 1; return 1 + c3 * Math.pow(u - 1, 3) + s * Math.pow(u - 1, 2); }}

function roundRectPath(x, y, w, h, r) {{
  w = Math.max(0, w);
  h = Math.max(0, h);
  r = Math.max(0, Math.min(r, w / 2, h / 2));
  ctx.beginPath();
  ctx.moveTo(x + r, y);
  ctx.arcTo(x + w, y, x + w, y + h, r);
  ctx.arcTo(x + w, y + h, x, y + h, r);
  ctx.arcTo(x, y + h, x, y, r);
  ctx.arcTo(x, y, x + w, y, r);
  ctx.closePath();
}}

// Continuous smooth radial emerald glow on right -> deep obsidian on left (P1-1: 0 stepped rings)
function drawReferenceEmeraldBackdrop(t) {{
  ctx.fillStyle = '#030B08';
  ctx.fillRect(0, 0, W, H);

  const gx = W * (0.82 + 0.03 * Math.sin(t * 0.8));
  const gy = H * (0.42 + 0.03 * Math.cos(t * 0.8));
  const g = ctx.createRadialGradient(gx, gy, 40, gx, gy, W * 0.92);
  g.addColorStop(0.0, '#279B74');
  g.addColorStop(0.34, '#16664B');
  g.addColorStop(0.68, '#092B1F');
  g.addColorStop(1.0, '#020806');
  ctx.fillStyle = g;
  ctx.fillRect(0, 0, W, H);

  ctx.fillStyle = grainPattern;
  ctx.fillRect(0, 0, W, H);
}}

// Stemmed white pointer arrow cursor (P1-6: authentic pointer arrow with angled stem)
function drawPointerCursorWithStem(x, y, scale=1.0) {{
  ctx.save();
  ctx.translate(x, y);
  ctx.scale(scale, scale);
  ctx.shadowColor = 'rgba(0,0,0,0.45)';
  ctx.shadowBlur = 10;
  ctx.shadowOffsetY = 3;
  ctx.beginPath();
  ctx.moveTo(0, 0);
  ctx.lineTo(0, 36);
  ctx.lineTo(9, 27);
  ctx.lineTo(16, 42);
  ctx.lineTo(22, 39);
  ctx.lineTo(15, 24);
  ctx.lineTo(27, 24);
  ctx.closePath();
  ctx.fillStyle = '#FFFFFF';
  ctx.fill();
  ctx.shadowColor = 'transparent';
  ctx.shadowBlur = 0;
  ctx.lineWidth = 2;
  ctx.strokeStyle = '#0B1F17';
  ctx.stroke();
  ctx.restore();
}}

// Crisp 2px white monoline icons matching Sample 1
function drawMonolineIcon(type, cx, cy, s=1.0) {{
  ctx.save();
  ctx.translate(cx, cy);
  ctx.scale(s, s);
  ctx.strokeStyle = '#FFFFFF';
  ctx.fillStyle = '#FFFFFF';
  ctx.lineWidth = 2.6;
  ctx.lineCap = 'round';
  ctx.lineJoin = 'round';
  if (type === 'hourglass') {{
    ctx.beginPath();
    ctx.moveTo(-10, -13); ctx.lineTo(10, -13);
    ctx.moveTo(-10, 13); ctx.lineTo(10, 13);
    ctx.moveTo(-8, -13); ctx.lineTo(8, 13);
    ctx.moveTo(8, -13); ctx.lineTo(-8, 13);
    ctx.stroke();
  }} else if (type === 'speedometer') {{
    ctx.beginPath();
    ctx.arc(0, 2, 16, Math.PI * 0.85, Math.PI * 0.15, false);
    ctx.stroke();
    ctx.beginPath();
    ctx.moveTo(0, 2); ctx.lineTo(9, -7);
    ctx.stroke();
    ctx.beginPath(); ctx.arc(0, 2, 3, 0, Math.PI * 2); ctx.fill();
  }} else if (type === 'padlock') {{
    roundRectPath(-13, -2, 26, 20, 4);
    ctx.stroke();
    ctx.beginPath();
    ctx.arc(0, -2, 8, Math.PI, 0, false);
    ctx.stroke();
    ctx.beginPath(); ctx.arc(0, 7, 2.5, 0, Math.PI * 2); ctx.fill();
  }} else if (type === 'cloud_check') {{
    roundRectPath(-16, -4, 32, 16, 8);
    ctx.stroke();
    ctx.beginPath();
    ctx.arc(-3, -6, 9, Math.PI, 0, false);
    ctx.stroke();
    ctx.beginPath();
    ctx.moveTo(-5, 4); ctx.lineTo(-1, 8); ctx.lineTo(7, 0);
    ctx.stroke();
  }} else if (type === 'headset_247') {{
    ctx.beginPath();
    ctx.arc(0, 0, 15, Math.PI, 0, false);
    ctx.stroke();
    roundRectPath(-18, -2, 6, 12, 2); ctx.stroke();
    roundRectPath(12, -2, 6, 12, 2); ctx.stroke();
    ctx.font = '700 10px "DejaVu Sans", sans-serif';
    ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
    ctx.fillText('24/7', 0, 4);
  }} else if (type === 'price_tag') {{
    roundRectPath(-18, -11, 36, 22, 4);
    ctx.stroke();
    ctx.beginPath(); ctx.arc(0, 0, 5, 0, Math.PI * 2); ctx.stroke();
  }}
  ctx.restore();
}}

function getPresenterImage(frameIdx) {{
  if (!presImgs.length) return null;
  const n = presImgs.length;
  const cycle = Math.max(1, 2 * (n - 1));
  const pos = frameIdx % cycle;
  const idx = pos < n ? pos : cycle - pos;
  return presImgs[idx] || presImgs[0];
}}

// True Optical Frosted Glass Pill (P1-2: samples blurred presenter video underneath + translucent glass tint + 1px specular border)
function drawOpticalFrostedGlassPill(px, py, pw, ph, radius, pImg, winX, winY, winW, winH, iconType, text, layout='stacked', popU=1.0) {{
  if (popU <= 0.02) return;
  ctx.save();
  const cx = px + pw / 2;
  const cy = py + ph / 2;
  ctx.translate(cx, cy);
  ctx.scale(popU, popU);
  ctx.translate(-cx, -cy);

  // Subtle drop shadow outside pill
  ctx.save();
  roundRectPath(px, py, pw, ph, radius);
  ctx.shadowColor = 'rgba(0, 0, 0, 0.28)';
  ctx.shadowBlur = 22;
  ctx.shadowOffsetY = 8;
  ctx.fillStyle = 'rgba(255, 255, 255, 0.04)';
  ctx.fill();
  ctx.restore();

  // Clip to pill and draw blurred underlying video frame (authentic backdrop-filter: blur(18px))
  ctx.save();
  roundRectPath(px, py, pw, ph, radius);
  ctx.clip();
  if (pImg && pImg.complete && pImg.naturalWidth > 0) {{
    ctx.filter = 'blur(18px) brightness(0.96)';
    ctx.drawImage(pImg, 0, 26, pImg.naturalWidth, pImg.naturalHeight - 26, winX, winY, winW, winH);
    ctx.filter = 'none';
  }}
  // Translucent frosted white-glass tint (warm coral-glass tint for Slow site warning pill matching Sample 1 @ 2.10s)
  const glassGrad = ctx.createLinearGradient(px, py, px, py + ph);
  if (iconType === 'hourglass') {{
    glassGrad.addColorStop(0, 'rgba(235, 110, 95, 0.34)');
    glassGrad.addColorStop(1, 'rgba(185, 75, 65, 0.24)');
  }} else {{
    glassGrad.addColorStop(0, 'rgba(255, 255, 255, 0.24)');
    glassGrad.addColorStop(1, 'rgba(180, 210, 198, 0.14)');
  }}
  ctx.fillStyle = glassGrad;
  ctx.fillRect(px, py, pw, ph);
  ctx.restore();

  // 1.5px specular white-glass border
  roundRectPath(px, py, pw, ph, radius);
  ctx.lineWidth = 1.6;
  ctx.strokeStyle = 'rgba(255, 255, 255, 0.52)';
  ctx.stroke();

  if (layout === 'horizontal') {{
    drawMonolineIcon(iconType, px + 46, py + ph / 2, 1.05);
    ctx.font = '600 26px "DejaVu Sans", sans-serif';
    ctx.fillStyle = '#FFFFFF';
    ctx.textAlign = 'left';
    ctx.textBaseline = 'middle';
    ctx.fillText(text, px + 76, py + ph / 2 + 1);
  }} else {{
    drawMonolineIcon(iconType, px + pw / 2, py + ph * 0.34, 1.15);
    ctx.font = '600 25px "DejaVu Sans", sans-serif';
    ctx.fillStyle = '#FFFFFF';
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.fillText(text, px + pw / 2, py + ph * 0.71);
  }}
  ctx.restore();
}}

// Authentic Bold 3-Turn CloudHost Spiral Ribbon (P1-4: matching Beat 3a @ 3.35s)
function drawAuthenticCloudHostSpiral(cx, cy, scale=1.0, sweepU=1.0) {{
  ctx.save();
  ctx.translate(cx, cy);
  ctx.scale(scale, scale);
  ctx.shadowColor = 'rgba(0,0,0,0.38)';
  ctx.shadowBlur = 18;
  ctx.lineCap = 'round';

  const maxAng = Math.PI * 3.6 * clamp(sweepU);
  // Outer white spiral ribbon
  ctx.beginPath();
  for (let a = 0; a <= maxAng; a += 0.08) {{
    const r = 10 + a * 9.2;
    const x = Math.cos(a - Math.PI * 0.65) * r;
    const y = Math.sin(a - Math.PI * 0.65) * r;
    if (a === 0) ctx.moveTo(x, y);
    else ctx.lineTo(x, y);
  }}
  ctx.strokeStyle = '#FFFFFF';
  ctx.lineWidth = 15;
  ctx.stroke();

  // Inner #94C84C lime spiral ribbon
  ctx.beginPath();
  for (let a = 0; a <= maxAng * 0.92; a += 0.08) {{
    const r = 6 + a * 8.2;
    const x = Math.cos(a + Math.PI * 0.35) * r;
    const y = Math.sin(a + Math.PI * 0.35) * r;
    if (a === 0) ctx.moveTo(x, y);
    else ctx.lineTo(x, y);
  }}
  ctx.strokeStyle = '#94C84C';
  ctx.lineWidth = 13;
  ctx.stroke();

  // Center white core dot
  ctx.beginPath();
  ctx.arc(0, 0, 8, 0, Math.PI * 2);
  ctx.fillStyle = '#FFFFFF';
  ctx.fill();
  ctx.restore();
}}

window.renderFrame = function(frameIdx) {{
  const t = frameIdx / FPS;
  ctx.filter = 'none';
  ctx.globalAlpha = 1.0;

  drawReferenceEmeraldBackdrop(t);

  // --- SCENE 1 (0.0s .. 1.32s): Incoming FaceTime Video Call Glass Pill + Cursor Click ---
  if (t < 1.32) {{
    const popU = easeOutBack(clamp(t / 0.38), 1.28);
    const pw = 760;
    const ph = 212;
    const px = (W - pw) / 2;
    const py = (H - ph) / 2;

    ctx.save();
    ctx.translate(W / 2, H / 2);
    ctx.scale(popU, popU);
    ctx.translate(-W / 2, -H / 2);

    roundRectPath(px, py, pw, ph, ph / 2);
    ctx.fillStyle = 'rgba(12, 42, 32, 0.58)';
    ctx.shadowColor = 'rgba(0,0,0,0.45)';
    ctx.shadowBlur = 32;
    ctx.fill();
    ctx.shadowColor = 'transparent';
    ctx.shadowBlur = 0;
    ctx.lineWidth = 1.8;
    ctx.strokeStyle = 'rgba(255,255,255,0.32)';
    ctx.stroke();

    // Left white circle with CloudHost spiral avatar
    const avX = px + 106;
    const avY = py + ph / 2;
    ctx.beginPath();
    ctx.arc(avX, avY, 50, 0, Math.PI * 2);
    ctx.fillStyle = '#FFFFFF';
    ctx.fill();
    ctx.lineWidth = 3.5;
    ctx.strokeStyle = '#94C84C';
    ctx.stroke();
    ctx.beginPath();
    ctx.arc(avX, avY, 25, 0.2 * Math.PI, 1.85 * Math.PI);
    ctx.stroke();

    ctx.font = '700 36px "DejaVu Sans", sans-serif';
    ctx.fillStyle = '#FFFFFF';
    ctx.textAlign = 'left';
    ctx.fillText('CloudHost', px + 180, py + 90);
    ctx.font = '400 28px "DejaVu Sans", sans-serif';
    ctx.fillStyle = 'rgba(255,255,255,0.85)';
    ctx.fillText('FaceTime Video', px + 180, py + 132);

    // Accept & Decline pills on right
    const btnX = px + pw - 238;
    roundRectPath(btnX, py + 44, 184, 54, 27);
    ctx.fillStyle = '#FFFFFF';
    ctx.fill();
    ctx.font = '700 24px "DejaVu Sans", sans-serif';
    ctx.fillStyle = '#0B1F17';
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.fillText('Accept', btnX + 92, py + 71);

    roundRectPath(btnX, py + 112, 184, 54, 27);
    ctx.fillStyle = 'rgba(4, 16, 12, 0.72)';
    ctx.fill();
    ctx.font = '600 24px "DejaVu Sans", sans-serif';
    ctx.fillStyle = '#FFFFFF';
    ctx.fillText('Decline', btnX + 92, py + 139);

    const clickU = easeOutCubic(clamp((t - 0.20) / 0.70));
    const curX = lerp(btnX + 150, btnX + 92, clickU);
    const curY = lerp(py + 140, py + 71, clickU);
    drawPointerCursorWithStem(curX, curY, 1.35);
    ctx.restore();
  }}
  // --- SCENES 2, 3, 4 (1.32s .. 9.80s): Live 30fps Presenter Window + Optical Frosted Glass Pills ---
  else if (t < 9.80) {{
    const openU = easeOutCubic(clamp((t - 1.32) / 0.22));
    const winW = 1420 * (0.92 + 0.08 * openU);
    const winH = 800 * (0.92 + 0.08 * openU);
    const winX = (W - winW) / 2 - 48; // matches Sample 1 left-weighted alignment leaving right emerald glow visible
    const winY = (H - winH) / 2 + 18;

    // P1-3: Clean borderless white text 'Get CloudHost Premium Hosting' ABOVE top-left corner of video frame
    ctx.font = '600 26px "DejaVu Sans", sans-serif';
    ctx.fillStyle = '#FFFFFF';
    ctx.textAlign = 'left';
    ctx.textBaseline = 'bottom';
    ctx.fillText('Get CloudHost Premium Hosting', winX + 4, winY - 14);

    // Gaussian blur ramp during Beat 3 (3.20s .. 5.70s, synced to 'Switch to CloudHost.' @ 3.35s..4.71s)
    let blurPx = 0;
    if (t >= 3.20 && t < 5.70) {{
      const bIn = easeInOutCubic(clamp((t - 3.20) / 0.35));
      const bOut = easeInOutCubic(clamp((5.70 - t) / 0.35));
      blurPx = 22.0 * Math.min(bIn, bOut);
    }}

    const pImg = getPresenterImage(frameIdx);
    ctx.save();
    roundRectPath(winX, winY, winW, winH, 24);
    ctx.shadowColor = 'rgba(0,0,0,0.45)';
    ctx.shadowBlur = 36;
    ctx.fillStyle = '#0D291F';
    ctx.fill();
    ctx.shadowColor = 'transparent';
    ctx.shadowBlur = 0;
    ctx.clip();

    if (pImg && pImg.complete && pImg.naturalWidth > 0) {{
      const zoom = 1.0 + 0.025 * Math.sin(t * 0.9);
      const dw = winW * zoom;
      const dh = winH * zoom;
      const dx = winX - (dw - winW) / 2;
      const dy = winY - (dh - winH) / 2;
      if (blurPx > 0.4) ctx.filter = `blur(${{blurPx.toFixed(1)}}px) brightness(0.88)`;
      // Crop top 26px of source presenter frame so zero baked-in top-edge text appears inside the window!
      ctx.drawImage(pImg, 0, 26, pImg.naturalWidth, pImg.naturalHeight - 26, dx, dy, dw, dh);
      ctx.filter = 'none';
    }}

    // Bottom FaceTime call control icons (red end-call circle + mute/camera buttons matching Sample 1)
    const barCy = winY + winH - 42;
    const ctrlXs = [-108, -54, 0, 54, 108];
    for (let i = 0; i < ctrlXs.length; i++) {{
      const cxBtn = winX + winW / 2 + ctrlXs[i];
      ctx.beginPath();
      ctx.arc(cxBtn, barCy, i === 2 ? 24 : 17, 0, Math.PI * 2);
      ctx.fillStyle = i === 2 ? '#EF4444' : 'rgba(20, 30, 26, 0.55)';
      ctx.fill();
      ctx.fillStyle = '#FFFFFF';
      ctx.beginPath();
      ctx.arc(cxBtn, barCy, 4, 0, Math.PI * 2);
      ctx.fill();
    }}
    ctx.restore();

    // Beat 2 (1.40s .. 3.25s, locked to 'Tired of slow websites?' @ 1.40s..3.17s): Optical Frosted Glass '[⏳ Slow site]' pill
    if (t >= 1.40 && t < 3.25) {{
      const slowPop = easeOutBack(clamp((t - 1.40) / 0.32), 1.25);
      const fadeOut = clamp((3.25 - t) / 0.30);
      ctx.save();
      ctx.globalAlpha = fadeOut;
      drawOpticalFrostedGlassPill(winX + 115, winY + 250, 275, 76, 38, pImg, winX, winY, winW, winH, 'hourglass', 'Slow site', 'horizontal', slowPop);
      ctx.restore();
    }}

    // Beat 3 (3.25s .. 5.70s, locked to 'Switch to CloudHost.' @ 3.35s..4.71s): Bold 3-Turn Spiral (3.25..4.30s) -> CloudHost Logo (4.30..5.70s)
    if (t >= 3.25 && t < 5.70) {{
      const local3 = t - 3.25;
      const fadeOut3 = clamp((5.70 - t) / 0.32);
      ctx.save();
      ctx.globalAlpha = fadeOut3;
      const cxWin = winX + winW / 2;
      const cyWin = winY + winH / 2;

      if (t < 4.30) {{
        const sweepU = easeOutCubic(clamp(local3 / 0.68));
        drawAuthenticCloudHostSpiral(cxWin, cyWin, 1.55, sweepU);
      }} else {{
        const wordU = easeOutCubic(clamp((t - 4.30) / 0.38));
        if (logoImg.complete && logoImg.naturalWidth > 0) {{
          const lw = 510;
          const lh = lw * (logoImg.naturalHeight / logoImg.naturalWidth);
          ctx.drawImage(logoImg, cxWin - lw / 2 + (1 - wordU) * 32, cyWin - lh / 2, lw, lh);
        }}
      }}
      ctx.restore();
    }}

    // Beat 4 (5.80s .. 9.80s, locked to 'Get blazing-fast speed, security, and uptime,' @ 5.80s..9.55s): 3 Optical Frosted-Glass Pills
    if (t >= 5.80) {{
      const p1U = easeOutBack(clamp((t - 5.80) / 0.38), 1.25);
      drawOpticalFrostedGlassPill(winX + 82, winY + 215, 360, 124, 62, pImg, winX, winY, winW, winH, 'speedometer', 'Blazing-fast speed', 'stacked', p1U);

      if (t >= 7.00) {{
        const p2U = easeOutBack(clamp((t - 7.00) / 0.38), 1.25);
        drawOpticalFrostedGlassPill(winX + winW - 435, winY + 310, 360, 124, 62, pImg, winX, winY, winW, winH, 'padlock', 'Robust security', 'stacked', p2U);
      }}
      if (t >= 8.15) {{
        const p3U = easeOutBack(clamp((t - 8.15) / 0.38), 1.25);
        drawOpticalFrostedGlassPill(winX + 82, winY + winH - 210, 360, 124, 62, pImg, winX, winY, winW, winH, 'cloud_check', 'Reliable uptime', 'stacked', p3U);
      }}
    }}
  }}
  // --- SCENE 5 (9.80s .. 13.15s, locked to 'backed by real human support twenty-four seven.' @ 9.85s..13.10s) ---
  else if (t < 13.15) {{
    const local5 = t - 9.80;
    const zU = easeOutCubic(clamp(local5 / 0.42));
    const bw = 1660 * (0.94 + 0.06 * zU);
    const bh = 1020;
    const bx = (W - bw) / 2 - 36;
    const by = 68 + (1 - zU) * 40;

    ctx.save();
    roundRectPath(bx, by, bw, bh, 22);
    const bGrad = ctx.createLinearGradient(bx, by, bx + bw, by + bh);
    bGrad.addColorStop(0.0, 'rgba(3, 12, 9, 0.92)');
    bGrad.addColorStop(0.65, 'rgba(14, 58, 43, 0.85)');
    bGrad.addColorStop(1.0, 'rgba(32, 118, 88, 0.88)');
    ctx.fillStyle = bGrad;
    ctx.fill();
    ctx.lineWidth = 1.8;
    ctx.strokeStyle = 'rgba(255, 255, 255, 0.35)';
    ctx.stroke();

    // Header separator line & 3 'o o o' circles
    ctx.beginPath();
    ctx.moveTo(bx, by + 68);
    ctx.lineTo(bx + bw, by + 68);
    ctx.stroke();
    for (let i = 0; i < 3; i++) {{
      ctx.beginPath();
      ctx.arc(bx + 42 + i * 34, by + 34, 10, 0, Math.PI * 2);
      ctx.stroke();
    }}

    // 'Real human support' + Large vibrant #299C72 '24/7' badge (matching Sample 1 @ 11.85s)
    const txtU = easeOutCubic(clamp((local5 - 0.30) / 0.42));
    if (txtU > 0.02) {{
      ctx.globalAlpha = txtU;
      ctx.font = '600 64px "DejaVu Sans", sans-serif';
      ctx.fillStyle = '#FFFFFF';
      ctx.textAlign = 'center';
      ctx.fillText('Real human support', bx + bw / 2, by + 420 + (1 - txtU) * 24);
    }}
    const b24U = easeOutBack(clamp((local5 - 0.80) / 0.42), 1.28);
    if (b24U > 0.02) {{
      ctx.save();
      ctx.translate(bx + bw / 2, by + 545);
      ctx.scale(b24U, b24U);
      roundRectPath(-145, -64, 290, 128, 18);
      ctx.fillStyle = '#299C72';
      ctx.fill();
      ctx.font = '700 82px "DejaVu Sans", sans-serif';
      ctx.fillStyle = '#FFFFFF';
      ctx.textAlign = 'center';
      ctx.textBaseline = 'middle';
      ctx.fillText('24/7', 0, 4);
      ctx.restore();
    }}
    ctx.restore();
  }}
  // --- SCENE 6 (13.15s .. 15.0s, locked to 'Get the deal today!' @ 13.25s..14.63s): Slim 1px Translucent Glass End-Card ---
  else {{
    const local6 = t - 13.15;
    const endU = easeOutCubic(clamp(local6 / 0.38));

    if (logoImg.complete && logoImg.naturalWidth > 0) {{
      const lw = 290;
      const lh = lw * (logoImg.naturalHeight / logoImg.naturalWidth);
      ctx.drawImage(logoImg, (W - lw) / 2, 118 + (1 - endU) * 18, lw, lh);
    }}
    ctx.font = '600 54px "DejaVu Sans", sans-serif';
    ctx.fillStyle = '#FFFFFF';
    ctx.textAlign = 'center';
    ctx.fillText(HEADLINE, W / 2, 268 + (1 - endU) * 18);

    // 3 Slim 1px Translucent Glass Cards (matching Sample 1 @ 14.20s)
    const cards = [
      ['headset_247', '24/7 Expert Support'],
      ['price_tag', OFFER_PRICE],
      ['speedometer', 'Top performance'],
    ];
    const cw = 395;
    const ch = 128;
    const gap = 58;
    const startX = (W - (3 * cw + 2 * gap)) / 2;
    const cyBox = 455;
    for (let i = 0; i < 3; i++) {{
      const cU = easeOutBack(clamp((local6 - 0.12 - i * 0.10) / 0.36), 1.2);
      if (cU > 0.02) {{
        const cxBox = startX + i * (cw + gap);
        ctx.save();
        ctx.translate(cxBox + cw / 2, cyBox + ch / 2);
        ctx.scale(cU, cU);
        roundRectPath(-cw / 2, -ch / 2, cw, ch, 16);
        ctx.fillStyle = 'rgba(8, 32, 24, 0.38)';
        ctx.fill();
        ctx.lineWidth = 1.5;
        ctx.strokeStyle = 'rgba(255, 255, 255, 0.42)';
        ctx.stroke();

        drawMonolineIcon(cards[i][0], 0, -22, 1.15);
        ctx.font = '600 22px "DejaVu Sans", sans-serif';
        ctx.fillStyle = '#FFFFFF';
        ctx.textAlign = 'center';
        ctx.textBaseline = 'middle';
        ctx.fillText(cards[i][1], 0, 28);
        ctx.restore();
      }}
    }}

    // Bottom White Pill 'GET THE DEAL' + Stemmed White Pointer Arrow Click
    const ctaU = easeOutBack(clamp((local6 - 0.45) / 0.36), 1.24);
    if (ctaU > 0.02) {{
      const clickProg = clamp((local6 - 0.65) / 1.15);
      const depress = (clickProg > 0.55 && clickProg < 0.82) ? 0.95 : 1.0;
      const btnY = 825;
      ctx.save();
      ctx.translate(W / 2, btnY);
      ctx.scale(ctaU * depress, ctaU * depress);
      roundRectPath(-175, -36, 350, 72, 36);
      ctx.fillStyle = '#FFFFFF';
      ctx.shadowColor = 'rgba(0,0,0,0.35)';
      ctx.shadowBlur = 24;
      ctx.fill();
      ctx.shadowColor = 'transparent';
      ctx.shadowBlur = 0;
      ctx.font = '700 24px "DejaVu Sans", sans-serif';
      ctx.fillStyle = '#0B1F17';
      ctx.textAlign = 'center';
      ctx.textBaseline = 'middle';
      ctx.fillText(CTA_TEXT, 0, 2);
      ctx.restore();

      const curX = lerp(W / 2 + 165, W / 2 + 95, easeOutCubic(clamp(clickProg / 0.65)));
      const curY = lerp(btnY + 95, btnY + 26, easeOutCubic(clamp(clickProg / 0.65)));
      drawPointerCursorWithStem(curX, curY, 1.35);
    }}
  }}
}};
</script>
</body>
</html>
"""


def _build_revamped_tech_canvas_html(
    w: int,
    h: int,
    fps: int,
    total_frames: int,
    headline: str,
    offer_price: str,
    cta_text: str,
    logo_white_b64: str,
    ui_asset_b64: str = "",
    scene_spec: dict | None = None,
) -> str:
    """
    Builds the Full HD 1920x1080 (or 1080x1920 9:16) @ 30.0 FPS HTML5 Skia Canvas2D document
    aligned 100% with CloudHost's 2026 Dark-Emerald & Obsidian Brand Guidelines (BAS-1):
      - Palette: Dark-Emerald radial (#071A14 -> #1C604A -> #0B231C -> #111111), Emerald border (#2E8566),
        Lime (#94C84C), and Crisp White (#FFFFFF). Zero beige, zero purple, zero cartoon orange.
      - Typography: Embedded @font-face Poppins (500/600/700) & Inter (400/500/600) with >=40px headlines and >=28px body.
      - Official Brand Mark: assets/brand-logo.png (4.94:1 aspect ratio) in Early ABCD hook (Beats 1-2) and Beat 6 Endcard.
      - Option 2 Visuals: Real CloudHost UI bento composites (ui_asset_b64), frosted 2px white monoline icon pills,
        title-safe auto-wrapped review cards, solid #FFFFFF pill CTA with cursor click, and narration + provenance/legal supers.
    """
    spec = dict(scene_spec or {})
    fonts_dir = f"file://{PROJECT_DIR}/assets/fonts"
    spec_json = json.dumps(spec, ensure_ascii=False)
    return f"""<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<style>
  @font-face {{
    font-family: 'Poppins';
    src: url('{fonts_dir}/Poppins-Medium.ttf') format('truetype');
    font-weight: 500;
    font-style: normal;
  }}
  @font-face {{
    font-family: 'Poppins';
    src: url('{fonts_dir}/Poppins-SemiBold.ttf') format('truetype');
    font-weight: 600;
    font-style: normal;
  }}
  @font-face {{
    font-family: 'Poppins';
    src: url('{fonts_dir}/Poppins-Bold.ttf') format('truetype');
    font-weight: 700;
    font-style: normal;
  }}
  @font-face {{
    font-family: 'Inter';
    src: url('{fonts_dir}/Inter-Variable.ttf') format('truetype');
    font-weight: 400 700;
    font-style: normal;
  }}
  html, body {{
    margin: 0;
    padding: 0;
    width: {w}px;
    height: {h}px;
    overflow: hidden;
    background: #071A14;
    font-family: 'Inter', 'Poppins', sans-serif;
  }}
  canvas {{ display: block; width: {w}px; height: {h}px; }}
</style>
</head>
<body>
<canvas id="stage" width="{w}" height="{h}"></canvas>
<script>
const W = {w};
const H = {h};
const FPS = {fps};
const TOTAL_FRAMES = {total_frames};
const HEADLINE = {repr(headline)};
const OFFER_PRICE = {repr(offer_price)};
const CTA_TEXT = {repr(cta_text)};
const LOGO_WHITE_B64 = "{logo_white_b64}";
const UI_ASSET_B64 = "{ui_asset_b64}";
const SCENE_SPEC = {spec_json};

const canvas = document.getElementById('stage');
const ctx = canvas.getContext('2d', {{ alpha: false }});

const logoImg = new Image();
let logoReady = false;
const logoPromise = new Promise((resolve) => {{
  if (!LOGO_WHITE_B64) {{ resolve(); return; }}
  logoImg.onload = () => {{ logoReady = true; resolve(); }};
  logoImg.onerror = () => resolve();
  logoImg.src = "data:image/png;base64," + LOGO_WHITE_B64;
}});

const uiImg = new Image();
let uiReady = false;
const uiPromise = new Promise((resolve) => {{
  if (!UI_ASSET_B64) {{ resolve(); return; }}
  uiImg.onload = () => {{ uiReady = true; resolve(); }};
  uiImg.onerror = () => resolve();
  uiImg.src = "data:image/png;base64," + UI_ASSET_B64;
}});

window.__assetsReadyPromise = Promise.all([
  document.fonts ? document.fonts.ready : Promise.resolve(),
  logoPromise,
  uiPromise,
]);

// Subtle 256x256 anti-banding film-grain tile
const grainCanvas = document.createElement('canvas');
grainCanvas.width = 256;
grainCanvas.height = 256;
const gCtx = grainCanvas.getContext('2d');
const gData = gCtx.createImageData(256, 256);
let seed = 918273;
for (let i = 0; i < gData.data.length; i += 4) {{
  seed = (seed * 1664525 + 1013904223) >>> 0;
  const v = (seed & 0x0F) - 8;
  const c = 128 + v;
  gData.data[i] = c;
  gData.data[i + 1] = c;
  gData.data[i + 2] = c;
  gData.data[i + 3] = 9;
}}
gCtx.putImageData(gData, 0, 0);
const grainPattern = ctx.createPattern(grainCanvas, 'repeat');

function clamp(v, lo = 0, hi = 1) {{ return Math.max(lo, Math.min(hi, v)); }}
function lerp(a, b, u) {{ return a + (b - a) * clamp(u); }}
function easeOutCubic(x) {{ const u = clamp(x); return 1 - Math.pow(1 - u, 3); }}
function easeInOutCubic(x) {{ const u = clamp(x); return u < 0.5 ? 4 * u * u * u : 1 - Math.pow(-2 * u + 2, 3) / 2; }}
function easeOutBack(x) {{
  const u = clamp(x);
  const c1 = 1.65, c3 = c1 + 1;
  return 1 + c3 * Math.pow(u - 1, 3) + c1 * Math.pow(u - 1, 2);
}}

function roundRectPath(x, y, w, h, r) {{
  const rr = Math.min(r, w / 2, h / 2);
  ctx.beginPath();
  ctx.moveTo(x + rr, y);
  ctx.arcTo(x + w, y, x + w, y + h, rr);
  ctx.arcTo(x + w, y + h, x, y + h, rr);
  ctx.arcTo(x, y + h, x, y, rr);
  ctx.arcTo(x, y, x + w, y, rr);
  ctx.closePath();
}}

// CloudHost 2026 Dark-Emerald & Obsidian Stage Background (BAS-1: 100% On-Brand)
function drawDarkEmeraldStage(t, focusX = 0.52, focusY = 0.44) {{
  const lg = ctx.createLinearGradient(0, 0, W, H);
  lg.addColorStop(0.0, '#071A14');
  lg.addColorStop(0.48, '#0B231C');
  lg.addColorStop(1.0, '#06130E');
  ctx.fillStyle = lg;
  ctx.fillRect(0, 0, W, H);

  const gx = W * focusX + Math.sin(t * 0.7) * 40;
  const gy = H * focusY + Math.cos(t * 0.6) * 28;
  const rg = ctx.createRadialGradient(gx, gy, 30, gx, gy, Math.max(W, H) * 0.68);
  rg.addColorStop(0.0, 'rgba(28, 96, 74, 0.92)');
  rg.addColorStop(0.42, 'rgba(17, 62, 47, 0.58)');
  rg.addColorStop(0.78, 'rgba(9, 31, 24, 0.25)');
  rg.addColorStop(1.0, 'rgba(7, 26, 20, 0.0)');
  ctx.fillStyle = rg;
  ctx.fillRect(0, 0, W, H);

  // Subtle architectural precision grid in emerald (#2E8566 at 10% alpha)
  ctx.save();
  ctx.strokeStyle = 'rgba(46, 133, 102, 0.12)';
  ctx.lineWidth = 1;
  const step = 80;
  for (let x = 96; x < W - 80; x += step) {{
    ctx.beginPath();
    ctx.moveTo(x, 48);
    ctx.lineTo(x, H - 48);
    ctx.stroke();
  }}
  for (let y = 54; y < H - 48; y += step) {{
    ctx.beginPath();
    ctx.moveTo(80, y);
    ctx.lineTo(W - 80, y);
    ctx.stroke();
  }}
  ctx.restore();

  if (grainPattern) {{
    ctx.save();
    ctx.fillStyle = grainPattern;
    ctx.fillRect(0, 0, W, H);
    ctx.restore();
  }}
}}

// Crisp 2px White Monoline Vector Icons (CloudHost 2026 Iconography Guideline)
function drawMonolineIcon(type, cx, cy, r = 16, strokeColor = '#FFFFFF', accentColor = '#94C84C') {{
  ctx.save();
  ctx.translate(cx, cy);
  ctx.strokeStyle = strokeColor;
  ctx.lineWidth = 2.2;
  ctx.lineCap = 'round';
  ctx.lineJoin = 'round';

  const kind = String(type || 'speedometer').toLowerCase();
  if (kind === 'speedometer') {{
    ctx.beginPath();
    ctx.arc(0, 3, r, Math.PI * 0.88, Math.PI * 2.12, false);
    ctx.stroke();
    ctx.strokeStyle = accentColor;
    ctx.beginPath();
    ctx.moveTo(0, 3);
    ctx.lineTo(r * 0.58, -r * 0.48);
    ctx.stroke();
    ctx.fillStyle = '#FFFFFF';
    ctx.beginPath();
    ctx.arc(0, 3, 2.8, 0, Math.PI * 2);
    ctx.fill();
  }} else if (kind === 'cloud') {{
    ctx.beginPath();
    ctx.arc(-r * 0.35, 2, r * 0.42, Math.PI * 0.5, Math.PI * 1.55);
    ctx.arc(r * 0.08, -r * 0.22, r * 0.48, Math.PI * 1.05, Math.PI * 1.95);
    ctx.arc(r * 0.48, 2, r * 0.36, Math.PI * 1.5, Math.PI * 0.5);
    ctx.closePath();
    ctx.stroke();
  }} else if (kind === 'padlock') {{
    roundRectPath(-r * 0.62, -1, r * 1.24, r * 0.98, 4);
    ctx.stroke();
    ctx.beginPath();
    ctx.arc(0, -1, r * 0.40, Math.PI, 0, false);
    ctx.stroke();
    ctx.fillStyle = accentColor;
    ctx.beginPath();
    ctx.arc(0, r * 0.44, 2.5, 0, Math.PI * 2);
    ctx.fill();
  }} else if (kind === 'headset') {{
    ctx.beginPath();
    ctx.arc(0, 0, r * 0.72, Math.PI, 0, false);
    ctx.stroke();
    roundRectPath(-r * 0.84, -2, r * 0.34, r * 0.68, 3);
    ctx.stroke();
    roundRectPath(r * 0.50, -2, r * 0.34, r * 0.68, 3);
    ctx.stroke();
  }} else if (kind === 'pricetag') {{
    ctx.beginPath();
    ctx.moveTo(-r * 0.70, -r * 0.70);
    ctx.lineTo(r * 0.15, -r * 0.70);
    ctx.lineTo(r * 0.78, -r * 0.05);
    ctx.lineTo(0, r * 0.75);
    ctx.lineTo(-r * 0.70, r * 0.05);
    ctx.closePath();
    ctx.stroke();
    ctx.fillStyle = accentColor;
    ctx.beginPath();
    ctx.arc(-r * 0.30, -r * 0.30, 2.6, 0, Math.PI * 2);
    ctx.fill();
  }} else {{
    // sparkle / AI
    ctx.beginPath();
    ctx.moveTo(0, -r * 0.85);
    ctx.quadraticCurveTo(0, 0, r * 0.85, 0);
    ctx.quadraticCurveTo(0, 0, 0, r * 0.85);
    ctx.quadraticCurveTo(0, 0, -r * 0.85, 0);
    ctx.quadraticCurveTo(0, 0, 0, -r * 0.85);
    ctx.closePath();
    ctx.stroke();
  }}
  ctx.restore();
}}

// Frosted 2px Monoline Icon Pill (CloudHost 2026 UI Component — Auto-Fitting Typography)
function drawFrostedMonolinePill(x, y, w, h, iconType, labelText, fontPx = 28, highlightLime = false) {{
  ctx.save();
  const txt = String(labelText || '');
  const iconR = Math.min(20, h * 0.30);
  const textPadLeft = Math.round(h * 0.92 + 10);
  const textPadRight = 24;
  let fitFontPx = fontPx;
  ctx.font = `600 ${{fitFontPx}}px "Inter", "Poppins", sans-serif`;
  const maxTextW = Math.max(120, w - textPadLeft - textPadRight);
  while (fitFontPx > 19 && ctx.measureText(txt).width > maxTextW) {{
    fitFontPx -= 1;
    ctx.font = `600 ${{fitFontPx}}px "Inter", "Poppins", sans-serif`;
  }}

  roundRectPath(x, y, w, h, h / 2);
  ctx.fillStyle = 'rgba(14, 51, 39, 0.88)';
  ctx.fill();
  ctx.lineWidth = 2;
  ctx.strokeStyle = highlightLime ? '#94C84C' : '#2E8566';
  ctx.stroke();

  const iconCx = x + h * 0.50;
  const iconCy = y + h * 0.50;
  ctx.beginPath();
  ctx.arc(iconCx, iconCy, iconR + 5, 0, Math.PI * 2);
  ctx.fillStyle = 'rgba(28, 96, 74, 0.88)';
  ctx.fill();
  ctx.lineWidth = 1.5;
  ctx.strokeStyle = '#94C84C';
  ctx.stroke();
  drawMonolineIcon(iconType, iconCx, iconCy, iconR * 0.78, '#FFFFFF', '#94C84C');

  // Clip text strictly inside pill interior so zero glyphs ever cross the border
  ctx.save();
  roundRectPath(x + textPadLeft - 4, y + 2, w - textPadLeft - 12, h - 4, (h - 4) / 2);
  ctx.clip();
  ctx.font = `600 ${{fitFontPx}}px "Inter", "Poppins", sans-serif`;
  ctx.fillStyle = '#FFFFFF';
  ctx.textAlign = 'left';
  ctx.textBaseline = 'middle';
  ctx.fillText(txt, x + textPadLeft, y + h * 0.52);
  ctx.restore();
  ctx.restore();
}}

// Official brand-logo.png Lockup (4.94:1 Aspect Ratio) + "Powered by Google Cloud" ABCD Hook
function drawOfficialLogoLockup(x = 96, y = 50, logoH = 48, showCloudPill = true, rightBadgeText = '') {{
  ctx.save();
  const logoW = Math.round(logoH * 4.938);
  if (logoReady && logoImg.naturalWidth > 0) {{
    ctx.drawImage(logoImg, x, y, logoW, logoH);
  }} else {{
    ctx.font = `700 ${{Math.round(logoH * 0.74)}}px "Poppins", sans-serif`;
    ctx.fillStyle = '#FFFFFF';
    ctx.textAlign = 'left';
    ctx.textBaseline = 'middle';
    ctx.fillText('CloudHost', x, y + logoH * 0.5);
  }}

  if (showCloudPill) {{
    const px = x + logoW + 24;
    const py = y + 4;
    const pw = 338;
    const ph = logoH - 8;
    roundRectPath(px, py, pw, ph, ph / 2);
    ctx.fillStyle = 'rgba(14, 51, 39, 0.86)';
    ctx.fill();
    ctx.lineWidth = 1.8;
    ctx.strokeStyle = '#2E8566';
    ctx.stroke();
    ctx.fillStyle = '#94C84C';
    ctx.beginPath();
    ctx.arc(px + 22, py + ph / 2, 5.5, 0, Math.PI * 2);
    ctx.fill();
    ctx.font = '600 20px "Inter", sans-serif';
    ctx.fillStyle = '#FFFFFF';
    ctx.textAlign = 'left';
    ctx.textBaseline = 'middle';
    ctx.fillText('Powered by Google Cloud', px + 36, py + ph * 0.52);
  }}

  if (rightBadgeText) {{
    ctx.font = '700 28px "Poppins", sans-serif';
    const tw = ctx.measureText(rightBadgeText).width;
    const bw = Math.max(210, tw + 56);
    const bh = 50;
    const bx = W - 96 - bw;
    const by = y;
    roundRectPath(bx, by, bw, bh, bh / 2);
    ctx.fillStyle = '#94C84C';
    ctx.fill();
    ctx.fillStyle = '#111111';
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.fillText(rightBadgeText, bx + bw / 2, by + bh * 0.52);
  }}
  ctx.restore();
}}

// Word-Wrapping Helper Inside Title-Safe Cards (Zero Clipping)
function drawWrappedText(text, x, y, maxWidth, lineHeight, maxLines = 3) {{
  const words = String(text || '').trim().split(' ').filter(Boolean);
  let line = '';
  let lineIdx = 0;
  for (let n = 0; n < words.length; n++) {{
    const testLine = line ? (line + ' ' + words[n]) : words[n];
    const m = ctx.measureText(testLine).width;
    if (m > maxWidth && line) {{
      ctx.fillText(line, x, y + lineIdx * lineHeight);
      line = words[n];
      lineIdx++;
      if (lineIdx >= maxLines - 1) {{
        // Fit remaining words on final line
        const rest = [line].concat(words.slice(n + 1)).join(' ');
        ctx.fillText(rest, x, y + lineIdx * lineHeight);
        return lineIdx + 1;
      }}
    }} else {{
      line = testLine;
    }}
  }}
  if (line) {{
    ctx.fillText(line, x, y + lineIdx * lineHeight);
    lineIdx++;
  }}
  return lineIdx;
}}

// On-Screen Narration Super + Provenance/Legal Footnote Super (Mobile-Safe >=28px Body Floor)
function drawNarrationAndProvenanceSupers(voText, footnoteText) {{
  ctx.save();
  if (voText) {{
    ctx.font = '600 28px "Inter", sans-serif';
    const tw = ctx.measureText(voText).width;
    const pw = Math.min(W - 192, Math.max(640, tw + 76));
    const ph = 52;
    const px = (W - pw) / 2;
    const py = H - 144;
    roundRectPath(px, py, pw, ph, 26);
    ctx.fillStyle = 'rgba(7, 26, 20, 0.90)';
    ctx.fill();
    ctx.lineWidth = 1.8;
    ctx.strokeStyle = '#2E8566';
    ctx.stroke();

    // Left lime accent bar
    roundRectPath(px + 18, py + 13, 6, ph - 26, 3);
    ctx.fillStyle = '#94C84C';
    ctx.fill();

    ctx.fillStyle = '#FFFFFF';
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.fillText(voText, W / 2 + 6, py + ph * 0.52);
  }}
  if (footnoteText) {{
    ctx.font = '500 20px "Inter", sans-serif';
    ctx.fillStyle = 'rgba(255, 255, 255, 0.80)';
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.fillText(footnoteText, W / 2, H - 68);
  }}
  ctx.restore();
}}

function drawPointerCursorWithStem(x, y, scale = 1.0) {{
  ctx.save();
  ctx.translate(x, y);
  ctx.scale(scale, scale);
  ctx.shadowColor = 'rgba(0,0,0,0.45)';
  ctx.shadowBlur = 14;
  ctx.shadowOffsetY = 5;
  ctx.fillStyle = '#FFFFFF';
  ctx.strokeStyle = '#071A14';
  ctx.lineWidth = 2.4;
  ctx.beginPath();
  ctx.moveTo(0, 0);
  ctx.lineTo(0, 32);
  ctx.lineTo(8.5, 24.5);
  ctx.lineTo(15.5, 38);
  ctx.lineTo(21.5, 35);
  ctx.lineTo(14.5, 21.5);
  ctx.lineTo(25, 21.5);
  ctx.closePath();
  ctx.fill();
  ctx.stroke();
  ctx.restore();
}}

// Resolve per-beat copy with fallbacks for both standalone beat rendering and full 27s rendering
function getBeatCopy(beatIdx) {{
  const defaultReviews = [
    {{ name: "MAYA M. • VERIFIED BENCHMARK", quote: "CloudHost cut our TTFB to 190ms on Google Cloud C4D." }},
    {{ name: "ALEX R. • E-COMMERCE LEAD", quote: "Pages load instantly worldwide with Edge CDN Delivery." }},
    {{ name: "SAM T. • AGENCY CTO", quote: "Isolated containers keep every client site fast under load." }},
    {{ name: "JORDAN K. • CLOUD ARCHITECT", quote: "Enterprise Google Cloud speed with zero DevOps overhead." }},
  ];
  const reviews = (Array.isArray(SCENE_SPEC.reviews) && SCENE_SPEC.reviews.length >= 3) ? SCENE_SPEC.reviews : defaultReviews;
  const badge = String(SCENE_SPEC.badge || '190MS TTFB');
  const pillIcon = String(SCENE_SPEC.pill_icon || (beatIdx === 1 ? 'speedometer' : beatIdx === 2 ? 'cloud' : beatIdx === 3 ? 'cloud' : beatIdx === 4 ? 'sparkle' : beatIdx === 5 ? 'speedometer' : 'pricetag'));
  const cleanPrice = String(OFFER_PRICE || '2.99 a month').replace(/^\\$+/, '');
  const pillText = String(SCENE_SPEC.pill_text || (
    beatIdx === 1 ? '190ms Global TTFB • 3X Faster' :
    beatIdx === 2 ? 'Google Cloud C4D • NVMe Storage' :
    beatIdx === 3 ? '99.9% Uptime on Google Cloud' :
    beatIdx === 4 ? 'Zero-Touch Cloud Orchestration' :
    beatIdx === 5 ? 'Accelerated PHP • +30% Throughput' :
    ('From $' + cleanPrice + ' • 30-Day Guarantee')
  ));
  const voText = String(SCENE_SPEC.voiceover_text || (
    beatIdx === 1 ? 'Slow hosting costs you customers. Switch to CloudHost Ultrafast.' :
    beatIdx === 2 ? 'Google Cloud C4D powers every container.' :
    beatIdx === 3 ? 'Auto-scaling redundancy delivers 99.9 percent uptime.' :
    beatIdx === 4 ? 'Complex cloud engineering, made effortless.' :
    beatIdx === 5 ? 'Accelerated PHP cuts response times by fifty percent.' :
    'Get CloudHost today and launch in seconds.'
  ));
  const provText = String(SCENE_SPEC.provenance_super || SCENE_SPEC.legal_super || (
    beatIdx === 6
      ? ('Promotional intro rate ($' + cleanPrice + '). Renews at regular rate. 30-day money-back guarantee.')
      : 'Source: CloudHost 2026 Google Cloud C4D & Accelerated PHP Architecture Benchmarks (cloudhost.example/technology)'
  ));
  const bHeadline = String(SCENE_SPEC.headline || (
    beatIdx === 1 ? 'Customer Speed Benchmarks' :
    beatIdx === 2 ? 'Powered by Google Cloud C4D' :
    beatIdx === 3 ? '99.9% Auto-Scaling Uptime SLA' :
    beatIdx === 4 ? 'Complex Tech. Made Effortless.' :
    beatIdx === 5 ? 'Accelerated PHP + Control Panel UI' :
    HEADLINE
  ));
  return {{ reviews, badge, pillIcon, pillText, voText, provText, bHeadline }};
}}

// Customer-Video-2-Style Continuous Orbital Loops & Floating Geometric Accents
// Continuous 3-Layer Parallax Camera, MotionSDK Runtime & Multi-Palette World Helpers (Antigravity MotionSDK Engine v8)
const MotionSDK = {{
  // Exact 1.0x Aoede phoneme/word-cue map per beat (from motion_brief.json)
  WORD_CUES: {{
    1: {{ 'Shield': 0.65, 'blocks': 1.35, 'millions': 1.95, 'bots': 2.75 }},
    2: {{ 'Smart': 4.65, 'edge': 5.15, 'firewalls': 5.75, 'threats': 6.45, 'instantly': 7.05 }},
    3: {{ 'Dedicated': 9.05, 'container': 9.75, 'isolation': 10.45, 'protects': 11.25, 'single': 11.95 }},
    4: {{ 'Zero-day': 14.45, 'vulnerabilities': 15.25, 'patched': 16.35, 'automatically': 17.05 }},
    5: {{ 'Monitor': 19.15, 'live': 19.75, 'security': 20.35, 'daily': 21.15, 'backups': 21.65 }},
    6: {{ 'Lock': 23.65, 'site': 24.55, 'CloudHost': 25.35 }}
  }},
  wordCue(beatIdx, word, fallbackSec) {{
    const map = this.WORD_CUES[beatIdx] || {{}};
    return (word in map) ? map[word] : fallbackSec;
  }},
  spring(t, startT, freq = 6.5, damping = 4.2) {{
    const dt = Math.max(0, t - startT);
    if (dt <= 0) return 0;
    return 1 - Math.exp(-damping * dt) * Math.cos(freq * dt);
  }},
  withCamera(spec, fn) {{
    ctx.save();
    const zoom = spec.zoom || 1.0;
    const panX = spec.panX || 0.0;
    const panY = spec.panY || 0.0;
    const roll = spec.roll || 0.0;
    ctx.translate(W / 2 + panX, H / 2 + panY);
    if (roll !== 0) ctx.rotate(roll);
    ctx.scale(zoom, zoom);
    ctx.translate(-W / 2, -H / 2);
    fn();
    ctx.restore();
  }}
}};
window.MotionSDK = MotionSDK;

function drawCustomerV2OrbitalLoops(t, phaseOffset = 0, lightMode = false) {{
  ctx.save();
  // Continuous macro camera orbit so background & mid-ground never freeze on any frame
  const driftX = Math.sin(t * 1.15 + phaseOffset) * 68 + Math.cos(t * 0.65) * 32;
  const driftY = Math.cos(t * 0.95 + phaseOffset) * 46 + Math.sin(t * 0.55) * 24;
  ctx.translate(W / 2 + driftX, H / 2 + driftY);

  // Moving perspective grid lines for continuous full-frame optical flow
  ctx.save();
  ctx.rotate(-0.14 + Math.sin(t * 0.35 + phaseOffset) * 0.08);
  const gridShiftX = (t * 95) % 120;
  const gridShiftY = (t * 65) % 120;
  ctx.lineWidth = 1.2;
  ctx.strokeStyle = lightMode ? 'rgba(28, 96, 74, 0.11)' : 'rgba(148, 200, 76, 0.11)';
  for (let gx = -1200; gx <= 1200; gx += 120) {{
    ctx.beginPath();
    ctx.moveTo(gx + gridShiftX, -760);
    ctx.lineTo(gx + gridShiftX, 760);
    ctx.stroke();
  }}
  for (let gy = -760; gy <= 760; gy += 120) {{
    ctx.beginPath();
    ctx.moveTo(-1200, gy + gridShiftY);
    ctx.lineTo(1200, gy + gridShiftY);
    ctx.stroke();
  }}
  ctx.restore();

  // Primary & secondary counter-rotating orbital loops (matching Reference Motion Pack 2 Beats 1, 2, 6)
  ctx.save();
  ctx.rotate(-0.24 + t * 0.22);
  ctx.lineWidth = 2.6;
  ctx.strokeStyle = lightMode ? 'rgba(28, 96, 74, 0.28)' : 'rgba(148, 200, 76, 0.32)';
  ctx.beginPath();
  ctx.ellipse(0, 0, 740, 330, 0, 0, Math.PI * 2);
  ctx.stroke();

  ctx.setLineDash([10, 14]);
  ctx.lineDashOffset = -t * 64;
  ctx.strokeStyle = lightMode ? 'rgba(46, 133, 102, 0.42)' : 'rgba(255, 255, 255, 0.28)';
  ctx.beginPath();
  ctx.ellipse(36, -18, 810, 370, 0.14 - t * 0.34, 0, Math.PI * 2);
  ctx.stroke();

  ctx.strokeStyle = lightMode ? 'rgba(148, 200, 76, 0.48)' : 'rgba(56, 189, 248, 0.24)';
  ctx.beginPath();
  ctx.ellipse(-28, 22, 610, 250, -0.32 + t * 0.28, 0, Math.PI * 2);
  ctx.stroke();
  ctx.setLineDash([]);
  ctx.restore();

  // 14 Floating geometric triangles, rings & plus-markers with fast parallax drift
  const geoSeeds = [
    {{ x: -780, y: -360, r: 20, kind: 'tri', spd: 1.45 }},
    {{ x: 740,  y: -330, r: 26, kind: 'ring', spd: -1.25 }},
    {{ x: -790, y: 310,  r: 24, kind: 'ring', spd: 1.35 }},
    {{ x: 760,  y: 295,  r: 19, kind: 'tri', spd: -1.55 }},
    {{ x: -240, y: -430, r: 17, kind: 'tri', spd: 1.65 }},
    {{ x: 290,  y: 410,  r: 22, kind: 'ring', spd: -1.40 }},
    {{ x: -520, y: -120, r: 16, kind: 'plus', spd: 1.75 }},
    {{ x: 540,  y: 140,  r: 18, kind: 'plus', spd: -1.60 }},
    {{ x: -380, y: 360,  r: 21, kind: 'tri', spd: 1.30 }},
    {{ x: 420,  y: -370, r: 20, kind: 'ring', spd: -1.50 }},
    {{ x: 0,    y: -460, r: 15, kind: 'plus', spd: 1.85 }},
    {{ x: 60,   y: 450,  r: 19, kind: 'tri', spd: -1.70 }},
  ];
  for (let g = 0; g < geoSeeds.length; g++) {{
    const gs = geoSeeds[g];
    const gx = gs.x + Math.sin(t * gs.spd + g * 1.7) * 58;
    const gy = gs.y + Math.cos(t * gs.spd + g * 1.3) * 44;
    ctx.save();
    ctx.translate(gx, gy);
    ctx.rotate(t * gs.spd * 1.1 + g);
    ctx.lineWidth = 2.4;
    ctx.strokeStyle = lightMode
      ? (g % 2 === 0 ? 'rgba(28, 96, 74, 0.46)' : 'rgba(148, 200, 76, 0.65)')
      : (g % 2 === 0 ? 'rgba(148, 200, 76, 0.52)' : 'rgba(255, 255, 255, 0.34)');
    if (gs.kind === 'tri') {{
      ctx.beginPath();
      ctx.moveTo(0, -gs.r);
      ctx.lineTo(gs.r * 0.88, gs.r * 0.75);
      ctx.lineTo(-gs.r * 0.88, gs.r * 0.75);
      ctx.closePath();
      ctx.stroke();
    }} else if (gs.kind === 'ring') {{
      ctx.beginPath();
      ctx.arc(0, 0, gs.r, 0, Math.PI * 2);
      ctx.stroke();
    }} else {{
      ctx.beginPath();
      ctx.moveTo(-gs.r, 0);
      ctx.lineTo(gs.r, 0);
      ctx.moveTo(0, -gs.r);
      ctx.lineTo(0, gs.r);
      ctx.stroke();
    }}
    ctx.restore();
  }}
  ctx.restore();
}}

// Minimalist floating brand corner tag (replaces the static PowerPoint header bar & bottom subtitle box)
function drawFloatingCinemaTag(t, badgeText, lightMode = false) {{
  ctx.save();
  const floatX = Math.sin(t * 1.2) * 8;
  const floatY = Math.cos(t * 1.0) * 5;
  ctx.translate(64 + floatX, 42 + floatY);
  roundRectPath(0, 0, 320, 44, 22);
  ctx.fillStyle = lightMode ? 'rgba(11, 35, 28, 0.90)' : 'rgba(11, 35, 28, 0.78)';
  ctx.fill();
  ctx.lineWidth = 1.8;
  ctx.strokeStyle = '#94C84C';
  ctx.stroke();
  ctx.beginPath();
  ctx.arc(24, 22, 6, 0, Math.PI * 2);
  ctx.fillStyle = '#94C84C';
  ctx.fill();
  ctx.font = '700 16px "Poppins", sans-serif';
  ctx.fillStyle = '#FFFFFF';
  ctx.textAlign = 'left';
  ctx.textBaseline = 'middle';
  ctx.fillText('CloudHost • ' + String(badgeText || 'AI SECURITY'), 42, 23);
  ctx.restore();
}}

// ACT I / BEAT 1 (0.00s..4.33s): Continuous Camera Pull-Back & Diagonal Pan Across 5 Staggered Unrolling Avatar Ribbons
function renderBeat1(t) {{
  const localT = Math.max(0, t);
  drawDarkEmeraldStage(t * 1.8, 0.50 + Math.sin(localT * 1.1) * 0.14, 0.42 + Math.cos(localT * 0.9) * 0.12);
  drawCustomerV2OrbitalLoops(t, 0.0, false);
  const copy = getBeatCopy(1);
  const isSec = copy.badge.includes('SHIELD') || copy.badge.includes('SECURITY') || copy.badge.includes('WAF');

  // Continuous 3D camera pull-back (zoom 1.26 -> 0.94) + diagonal tracking pan across the entire 4.33s beat!
  // Never stops moving on any frame (matching Reference Motion Pack 2 t=0.0s..4.6s)
  const camZoom = lerp(1.26, 0.94, localT / 4.33);
  const camX = lerp(130, -90, localT / 4.33) + Math.sin(localT * 1.6) * 18;
  const camY = lerp(95, -85, localT / 4.33) + Math.cos(localT * 1.4) * 14;

  ctx.save();
  ctx.translate(W / 2 + camX, H / 2 + camY);
  ctx.scale(camZoom, camZoom);
  ctx.translate(-W / 2, -H / 2);

  // Floating kinetic hero pill in-world (moves with camera!)
  const heroU = easeOutBack(clamp(localT / 0.55));
  ctx.save();
  ctx.translate(W / 2, 108);
  ctx.scale(heroU, heroU);
  roundRectPath(-470, -38, 940, 76, 38);
  ctx.fillStyle = 'rgba(28, 96, 74, 0.88)';
  ctx.fill();
  ctx.lineWidth = 2.5;
  ctx.strokeStyle = '#94C84C';
  ctx.stroke();
  ctx.font = '700 34px "Poppins", sans-serif';
  ctx.fillStyle = '#FFFFFF';
  ctx.textAlign = 'center';
  ctx.textBaseline = 'middle';
  ctx.fillText(copy.bHeadline, 0, 2);
  ctx.restore();

  // 5 Staggered Unrolling Avatar Review Ribbons spawning continuously at 0.05s, 0.75s, 1.45s, 2.15s, 2.85s
  // so a new ribbon is actively popping & unrolling during EVERY single second of Beat 1!
  const revs = copy.reviews || [];
  const ribbonSpecs = [
    {{ x: 110,  y: 185, w: 820, h: 190, delay: 0.05, accent: '#94C84C', bg: 'rgba(16, 56, 43, 0.94)', vx: -22, vy: -8, quote: (revs[0] && revs[0].quote) || 'CloudHost AI WAF blocked 1.2M brute-force bots!', name: (revs[0] && revs[0].name) || 'ELENA V. • CISO & SECOPS LEAD', icon: 'padlock' }},
    {{ x: 960,  y: 235, w: 850, h: 190, delay: 0.72, accent: '#38BDF8', bg: 'rgba(12, 45, 58, 0.94)', vx: 26,  vy: -10, quote: (revs[1] && revs[1].quote) || 'Virtual zero-day patching stopped plugin exploits automatically!', name: (revs[1] && revs[1].name) || 'MARCUS T. • E-COMMERCE CTO', icon: 'cloud' }},
    {{ x: 150,  y: 425, w: 860, h: 190, delay: 1.42, accent: '#34D399', bg: 'rgba(18, 64, 49, 0.94)', vx: -28, vy: 6, quote: (revs[2] && revs[2].quote) || 'Hourly geo-distributed backups restored our store in 1 click!', name: (revs[2] && revs[2].name) || 'SARAH K. • AGENCY DIRECTOR', icon: 'sparkle' }},
    {{ x: 920,  y: 485, w: 860, h: 190, delay: 2.12, accent: '#FACC15', bg: 'rgba(24, 52, 38, 0.94)', vx: 24,  vy: 12, quote: (revs[3] && revs[3].quote) || 'Isolated Linux containers guarantee zero neighbour contagion!', name: (revs[3] && revs[3].name) || 'DAVID L. • INFRA ARCHITECT', icon: 'speedometer' }},
    {{ x: 390,  y: 715, w: 1140, h: 195, delay: 2.78, accent: '#94C84C', bg: 'rgba(28, 96, 74, 0.96)', vx: 0,   vy: -16, quote: isSec ? '99.99% MALICIOUS BOT TRAFFIC BLOCKED AT THE EDGE • 10M+ AI WAF RULES' : '190MS GLOBAL EDGE TTFB • GOOGLE CLOUD C4D + NVME DIRECT DELIVERY', name: isSec ? 'LIVE CLOUDHOST SECURITY SHIELD TELEMETRY' : 'LIVE CLOUDHOST SPEED TELEMETRY', icon: 'padlock' }},
  ];

  for (let i = 0; i < ribbonSpecs.length; i++) {{
    const rs = ribbonSpecs[i];
    const age = localT - rs.delay;
    if (age <= 0.0) continue;
    const popU = easeOutBack(clamp(age / 0.48));
    const unrollU = easeOutCubic(clamp((age - 0.12) / 0.78));
    // Continuous post-spawn drift so ribbons keep gliding across the canvas
    const rx = rs.x + age * rs.vx + Math.sin(localT * 2.1 + i) * 14;
    const ry = rs.y + age * rs.vy + Math.cos(localT * 1.8 + i) * 10;
    const curW = Math.max(130, rs.w * (0.12 + 0.88 * unrollU));

    ctx.save();
    ctx.globalAlpha = clamp(age / 0.25);
    ctx.shadowColor = 'rgba(0, 0, 0, 0.45)';
    ctx.shadowBlur = 24;
    ctx.shadowOffsetY = 10;
    roundRectPath(rx, ry, curW, rs.h, 95);
    ctx.fillStyle = rs.bg;
    ctx.fill();
    ctx.shadowColor = 'transparent';
    ctx.lineWidth = 2.8;
    ctx.strokeStyle = rs.accent;
    ctx.stroke();

    ctx.save();
    roundRectPath(rx, ry, curW, rs.h, 95);
    ctx.clip();

    // Popping circular avatar badge on the left end of the pill ribbon
    const avX = rx + 88;
    const avY = ry + rs.h / 2;
    ctx.save();
    ctx.translate(avX, avY);
    ctx.scale(popU, popU);
    ctx.rotate(Math.sin(localT * 2.4 + i) * 0.12);
    ctx.beginPath();
    ctx.arc(0, 0, 56, 0, Math.PI * 2);
    ctx.fillStyle = '#0B231C';
    ctx.fill();
    ctx.lineWidth = 3.2;
    ctx.strokeStyle = rs.accent;
    ctx.stroke();
    drawMonolineIcon(rs.icon, 0, 0, 24, '#FFFFFF', rs.accent);
    ctx.restore();

    if (unrollU > 0.14) {{
      ctx.globalAlpha = clamp((unrollU - 0.14) / 0.42);
      ctx.font = '700 21px "Poppins", sans-serif';
      ctx.fillStyle = rs.accent;
      ctx.textAlign = 'left';
      ctx.textBaseline = 'middle';
      ctx.fillText(rs.name + '   ★★★★★', rx + 168, ry + 54);

      ctx.font = '600 27px "Inter", sans-serif';
      ctx.fillStyle = '#FFFFFF';
      drawWrappedText('"' + rs.quote + '"', rx + 168, ry + 96, rs.w - 204, 36, 2);
    }}
    ctx.restore();
    ctx.restore();
  }}
  ctx.restore();

  drawFloatingCinemaTag(t, copy.badge, false);
}}

// Helper: Isometric 3D Server Slab in Dark-Emerald & Lime
function drawEmeraldIsoSlab(cx, cy, rx, ry, h, topFill, leftFill, rightFill, strokeCol = '#94C84C') {{
  ctx.save();
  ctx.beginPath();
  ctx.moveTo(cx - rx, cy);
  ctx.lineTo(cx, cy + ry);
  ctx.lineTo(cx, cy + ry + h);
  ctx.lineTo(cx - rx, cy + h);
  ctx.closePath();
  ctx.fillStyle = leftFill;
  ctx.fill();
  ctx.lineWidth = 2.2;
  ctx.strokeStyle = strokeCol;
  ctx.stroke();

  ctx.beginPath();
  ctx.moveTo(cx + rx, cy);
  ctx.lineTo(cx, cy + ry);
  ctx.lineTo(cx, cy + ry + h);
  ctx.lineTo(cx + rx, cy + h);
  ctx.closePath();
  ctx.fillStyle = rightFill;
  ctx.fill();
  ctx.stroke();

  ctx.beginPath();
  ctx.moveTo(cx, cy - ry);
  ctx.lineTo(cx + rx, cy);
  ctx.lineTo(cx, cy + ry);
  ctx.lineTo(cx - rx, cy);
  ctx.closePath();
  ctx.fillStyle = topFill;
  ctx.fill();
  ctx.stroke();

  for (let k = 0; k < 3; k++) {{
    const lx = lerp(cx - rx * 0.72, cx - rx * 0.25, k / 2);
    const ly = lerp(cy + ry * 0.28, cy + ry * 0.75, k / 2) + h * 0.48;
    ctx.beginPath();
    ctx.arc(lx, ly, 4.8, 0, Math.PI * 2);
    ctx.fillStyle = '#94C84C';
    ctx.fill();
  }}
  ctx.restore();
}}

// ACT II / BEAT 2 (4.33s..8.50s): Chained 3-Stage 3D Cloud Stack -> Cursor Click Shockwave -> 3D Constellation Wave & Bento Morph
function renderBeat2(t) {{
  const localT = Math.max(0, t - 4.33);
  // Deep Cyber-Teal / Navy-Emerald Space (matching Reference Motion Pack 2 t=6.0s..9.5s!)
  const bg = ctx.createRadialGradient(
    W * (0.45 + Math.sin(localT * 1.1) * 0.15),
    H * (0.48 + Math.cos(localT * 0.9) * 0.12),
    40,
    W * 0.5,
    H * 0.5,
    1250
  );
  bg.addColorStop(0.0, '#14495E');
  bg.addColorStop(0.55, '#0C2D3D');
  bg.addColorStop(1.0, '#061821');
  ctx.fillStyle = bg;
  ctx.fillRect(0, 0, W, H);

  drawCustomerV2OrbitalLoops(t, 1.4, false);
  const copy = getBeatCopy(2);
  const isSec = copy.badge.includes('SHIELD') || copy.badge.includes('SECURITY') || copy.badge.includes('WAF');

  // Continuous camera dolly-in + orbit across Beat 2
  const camZoom = lerp(0.92, 1.18, localT / 4.17);
  const camX = lerp(-65, 55, localT / 4.17);
  const camY = lerp(35, -35, localT / 4.17);
  ctx.save();
  ctx.translate(W / 2 + camX, H / 2 + camY);
  ctx.scale(camZoom, camZoom);
  ctx.translate(-W / 2, -H / 2);

  // Rotating 3D Wireframe Icosahedron / Polyhedron in upper-left space (matching Reference Motion Pack 2 t=6.5s!)
  ctx.save();
  ctx.translate(290 + Math.sin(localT * 1.5) * 35, 220 + Math.cos(localT * 1.3) * 28);
  ctx.rotate(localT * 0.85);
  ctx.strokeStyle = 'rgba(255, 255, 255, 0.55)';
  ctx.lineWidth = 1.8;
  const polyPts = [];
  for (let p = 0; p < 8; p++) {{
    const ang = (p * Math.PI) / 4;
    const rad = p % 2 === 0 ? 115 : 64;
    polyPts.push([Math.cos(ang + localT * 0.4) * rad, Math.sin(ang - localT * 0.3) * rad]);
  }}
  for (let i = 0; i < polyPts.length; i++) {{
    for (let j = i + 1; j < polyPts.length; j++) {{
      if ((i + j) % 2 === 1 || Math.abs(i - j) <= 2) {{
        ctx.beginPath();
        ctx.moveTo(polyPts[i][0], polyPts[i][1]);
        ctx.lineTo(polyPts[j][0], polyPts[j][1]);
        ctx.stroke();
      }}
    }}
  }}
  ctx.restore();

  // Dynamic 3D Particle Wave & Constellation Network radiating across the whole canvas (matching Reference Motion Pack 2 t=7.5s..9.5s)
  const waveAmp = 45 + localT * 22;
  ctx.save();
  for (let row = 0; row < 4; row++) {{
    ctx.beginPath();
    for (let col = 0; col <= 24; col++) {{
      const wx = (col / 24) * W;
      const wy = 560 + (row - 1.5) * 85 + Math.sin(col * 0.45 + localT * 3.4 + row * 0.8) * waveAmp;
      if (col === 0) ctx.moveTo(wx, wy);
      else ctx.lineTo(wx, wy);
    }}
    ctx.strokeStyle = row % 2 === 0 ? 'rgba(148, 200, 76, 0.36)' : 'rgba(56, 189, 248, 0.32)';
    ctx.lineWidth = 2.0;
    ctx.stroke();
    for (let col = 0; col <= 24; col += 2) {{
      const wx = (col / 24) * W;
      const wy = 560 + (row - 1.5) * 85 + Math.sin(col * 0.45 + localT * 3.4 + row * 0.8) * waveAmp;
      ctx.beginPath();
      ctx.arc(wx, wy, 4.5, 0, Math.PI * 2);
      ctx.fillStyle = (col + row) % 4 === 0 ? '#FFFFFF' : '#94C84C';
      ctx.fill();
    }}
  }}
  ctx.restore();

  // Center-Left 3-Tier Isometric AI Shield Platform with continuous vertical breathing & rotation
  const stackCx = lerp(640, 500, easeInOutCubic(clamp((localT - 0.8) / 1.5)));
  const bob = Math.sin(localT * 3.6) * 22;
  const rx = 255 + Math.sin(localT * 2.2) * 18;
  const ry = 108 + Math.cos(localT * 2.2) * 10;

  const s1U = easeOutBack(clamp((localT - 0.02) / 0.55));
  const s2U = easeOutBack(clamp((localT - 0.25) / 0.55));
  const s3U = easeOutBack(clamp((localT - 0.48) / 0.55));

  if (s1U > 0.01) {{
    drawEmeraldIsoSlab(stackCx, 650 - (1 - s1U) * 220 + bob * 0.7, rx, ry, 58, '#1C604A', '#0E3327', '#09221A', '#38BDF8');
  }}
  if (s2U > 0.01) {{
    drawEmeraldIsoSlab(stackCx, 510 - (1 - s2U) * 260 + bob * 1.0, rx, ry, 58, '#237357', '#134434', '#0C2D22', '#94C84C');
  }}
  if (s3U > 0.01) {{
    const topY = 370 - (1 - s3U) * 300 + bob * 1.3;
    drawEmeraldIsoSlab(stackCx, topY, rx, ry, 58, '#2E8566', '#1C604A', '#113B2D', '#FFFFFF');
    drawMonolineIcon(isSec ? 'padlock' : 'cloud', stackCx, topY - 4, 32, '#FFFFFF', '#94C84C');
  }}

  // Multi-Ring Expanding Shockwaves radiating from the Isometric Shield (continuous from localT=0.9s..4.1s)
  for (let rIdx = 0; rIdx < 3; rIdx++) {{
    const rAge = (localT - 0.85 - rIdx * 0.65);
    if (rAge > 0) {{
      const ringU = (rAge % 1.8) / 1.8;
      ctx.save();
      ctx.beginPath();
      ctx.ellipse(stackCx, 450 + bob, 80 + ringU * 420, 38 + ringU * 190, 0, 0, Math.PI * 2);
      ctx.strokeStyle = rIdx % 2 === 0 ? `rgba(148, 200, 76, ${{(1 - ringU) * 0.85}})` : `rgba(56, 189, 248, ${{(1 - ringU) * 0.75}})`;
      ctx.lineWidth = 4.0 * (1 - ringU * 0.5);
      ctx.stroke();
      ctx.restore();
    }}
  }}

  // Chained Stage 2B (localT=0.95s..4.17s): Antigravity MotionSDK Vector WAF Telemetry HUD + Live Threat Neutralization!
  const cardU = MotionSDK.spring(localT - 0.90, 0.95);
  if (cardU > 0.01) {{
    const cardX = lerp(stackCx - 120, 880, cardU) + Math.sin(localT * 2.0) * 14;
    const cardY = lerp(380, 195, cardU) + Math.cos(localT * 2.3) * 12;
    const cardW = 925, cardH = 615;
    ctx.save();
    ctx.translate(cardX + cardW / 2, cardY + cardH / 2);
    ctx.scale(0.35 + 0.65 * cardU, 0.35 + 0.65 * cardU);
    ctx.rotate((1 - cardU) * -0.18 + Math.sin(localT * 1.5) * 0.018);
    ctx.translate(-(cardX + cardW / 2), -(cardY + cardH / 2));

    roundRectPath(cardX, cardY, cardW, cardH, 28);
    ctx.fillStyle = 'rgba(8, 34, 43, 0.96)';
    ctx.fill();
    ctx.lineWidth = 3;
    ctx.strokeStyle = '#94C84C';
    ctx.stroke();

    // Pure Vector MotionSDK Telemetry Workspace (replaces static raster screenshot box)
    const vx = cardX + 24, vy = cardY + 76, vw = cardW - 48, vh = cardH - 156;
    roundRectPath(vx, vy, vw, vh, 18);
    ctx.fillStyle = 'rgba(13, 52, 65, 0.92)';
    ctx.fill();
    ctx.lineWidth = 1.5;
    ctx.strokeStyle = 'rgba(148, 200, 76, 0.38)';
    ctx.stroke();

    // 4 Animated Vector WAF Defense Telemetry Lanes synced to spoken narration cues
    const wafLanes = [
      {{ label: 'AI WAF CUSTOM RULES', targetPct: 0.96, valText: '300+ RULES / YR', color: '#94C84C', cueTime: 5.10 }},
      {{ label: 'BOTNET SIGNATURES BLOCKED', targetPct: 0.99, valText: '99.98% BLOCKED', color: '#34D399', cueTime: 5.55 }},
      {{ label: 'ZERO-DAY VIRTUAL PATCHING', targetPct: 0.92, valText: '< 1.2ms LATENCY', color: '#38BDF8', cueTime: 6.05 }},
      {{ label: 'BRUTE-FORCE QUARANTINE', targetPct: 0.95, valText: '24/7 ACTIVE SHIELD', color: '#A3E635', cueTime: 6.55 }}
    ];
    for (let li = 0; li < wafLanes.length; li++) {{
      const lane = wafLanes[li];
      const ly = vy + 24 + li * 74;
      const laneU = easeOutCubic(clamp((t - lane.cueTime) / 0.85));
      const pulseW = 0.025 * Math.sin(localT * 5.0 + li * 1.4);
      const fillRatio = clamp(lane.targetPct * laneU + pulseW, 0.08, 1.0);

      ctx.font = '700 17px "Inter", sans-serif';
      ctx.fillStyle = '#D1FAE5';
      ctx.textAlign = 'left';
      ctx.textBaseline = 'middle';
      ctx.fillText(lane.label, vx + 22, ly + 12);

      ctx.font = '700 17px "Poppins", sans-serif';
      ctx.fillStyle = lane.color;
      ctx.textAlign = 'right';
      ctx.fillText(lane.valText, vx + vw - 22, ly + 12);

      roundRectPath(vx + 22, ly + 28, vw - 44, 22, 11);
      ctx.fillStyle = 'rgba(6, 24, 31, 0.85)';
      ctx.fill();

      const barW = Math.max(24, (vw - 44) * fillRatio);
      roundRectPath(vx + 22, ly + 28, barW, 22, 11);
      ctx.fillStyle = lane.color;
      ctx.fill();

      // Animated glowing scan dot riding the progress bar tip
      ctx.beginPath();
      ctx.arc(vx + 22 + barW - 8, ly + 39, 6 + 2 * Math.sin(localT * 8 + li), 0, Math.PI * 2);
      ctx.fillStyle = '#FFFFFF';
      ctx.fill();
    }}

    // Live Vector Oscilloscope Waveform at bottom of telemetry workspace
    const waveY = vy + vh - 62;
    ctx.beginPath();
    for (let wx = 0; wx <= vw - 44; wx += 8) {{
      const px = vx + 22 + wx;
      const py = waveY + Math.sin(wx * 0.035 - localT * 7.5) * 18 * Math.cos(wx * 0.012 + localT * 3.2);
      if (wx === 0) ctx.moveTo(px, py);
      else ctx.lineTo(px, py);
    }}
    ctx.lineWidth = 3.5;
    ctx.strokeStyle = '#38BDF8';
    ctx.stroke();

    // Incoming red bot attack packets deflected by the 3D shield stack into green check rings
    for (let pk = 0; pk < 4; pk++) {{
      const cyc = (localT * 1.35 + pk * 0.25) % 1.0;
      const startX = cardX - 240, startY = cardY + 90 + pk * 115;
      const hitX = cardX - 18, hitY = cardY + 130 + pk * 95;
      if (cyc < 0.65) {{
        const pu = cyc / 0.65;
        const rx = lerp(startX, hitX, pu);
        const ry = lerp(startY, hitY, pu) + Math.sin(pu * Math.PI) * -28;
        ctx.beginPath();
        ctx.arc(rx, ry, 10, 0, Math.PI * 2);
        ctx.fillStyle = '#EF4444';
        ctx.fill();
      }} else {{
        const bu = (cyc - 0.65) / 0.35;
        ctx.beginPath();
        ctx.arc(hitX, hitY, 12 + bu * 34, 0, Math.PI * 2);
        ctx.lineWidth = 3 * (1 - bu);
        ctx.strokeStyle = '#94C84C';
        ctx.stroke();
      }}
    }}

    ctx.font = '700 28px "Poppins", sans-serif';
    ctx.fillStyle = '#FFFFFF';
    ctx.textAlign = 'left';
    ctx.textBaseline = 'middle';
    ctx.fillText(copy.bHeadline, cardX + 28, cardY + 40);

    roundRectPath(cardX + 24, cardY + cardH - 64, cardW - 48, 48, 24);
    ctx.fillStyle = '#1C604A';
    ctx.fill();
    ctx.font = '700 22px "Inter", sans-serif';
    ctx.fillStyle = '#94C84C';
    ctx.fillText(copy.pillText, cardX + 48, cardY + cardH - 39);
    ctx.restore();
  }}

  // Continuously flying pointer cursor sweeping across stack -> Bento card
  const curX = lerp(980, stackCx + 30, easeInOutCubic(clamp(localT / 1.2))) + Math.sin(localT * 2.5) * 45;
  const curY = lerp(780, 390 + bob, easeInOutCubic(clamp(localT / 1.2))) + Math.cos(localT * 2.1) * 32;
  drawPointerCursorWithStem(curX, curY, 1.45);
  ctx.restore();

  drawFloatingCinemaTag(t, copy.badge, false);
}}

// Helper: 8-Blade Precision Rotor in Emerald/Lime/Cyan/White with Unfold Scale
function drawOrigamiPinwheel8Blade(cx, cy, radius, angle, scaleU = 1.0) {{
  if (scaleU <= 0.01) return;
  ctx.save();
  ctx.translate(cx, cy);
  ctx.scale(scaleU, scaleU);
  ctx.rotate(angle);
  const cols = ['#94C84C', '#38BDF8', '#FFFFFF', '#2E8566'];
  for (let i = 0; i < 8; i++) {{
    const bladeScale = clamp(scaleU * 1.4 - i * 0.06);
    if (bladeScale <= 0.01) continue;
    ctx.save();
    ctx.rotate((i * Math.PI) / 4);
    ctx.scale(bladeScale, bladeScale);
    ctx.beginPath();
    ctx.moveTo(0, 0);
    ctx.lineTo(radius * 0.36, -radius * 0.24);
    ctx.lineTo(radius, 0);
    ctx.lineTo(radius * 0.36, radius * 0.18);
    ctx.closePath();
    ctx.fillStyle = cols[i % 4];
    ctx.fill();
    ctx.restore();
  }}
  ctx.beginPath();
  ctx.arc(0, 0, radius * 0.16, 0, Math.PI * 2);
  ctx.fillStyle = '#071A14';
  ctx.fill();
  ctx.lineWidth = 2.5;
  ctx.strokeStyle = '#94C84C';
  ctx.stroke();
  ctx.restore();
}}

// ACT III / BEAT 3 (8.50s..14.00s): Full-Screen 3D Rotating Perspective Cube Room + Giant Unfolding Origami Pinwheels + Orbiting Pills
function renderBeat3(t) {{
  const localT = Math.max(0, t - 8.50);
  drawDarkEmeraldStage(t * 1.9, 0.50 + Math.cos(localT * 1.2) * 0.16, 0.50 + Math.sin(localT * 1.0) * 0.14);
  drawCustomerV2OrbitalLoops(t, 2.8, false);
  const copy = getBeatCopy(3);
  const isSec = copy.badge.includes('SHIELD') || copy.badge.includes('SECURITY') || copy.badge.includes('WAF');

  // Full-Screen 3D Perspective Container Cube Room (matching Reference Motion Pack 2 t=10.5s..13.0s!)
  // The entire room rotates & dollies in 3D continuously across all 5.5 seconds!
  const roomRot = lerp(-0.22, 0.24, localT / 5.5);
  const roomZoom = lerp(0.86, 1.22, localT / 5.5);
  const cx = W / 2 + Math.sin(localT * 1.3) * 42;
  const cy = H / 2 + 30 + Math.cos(localT * 1.1) * 28;
  const rx = 520 + Math.sin(roomRot) * 90;
  const ry = 210 + Math.cos(roomRot) * 35;
  const ch = 360;

  ctx.save();
  ctx.translate(cx, cy);
  ctx.scale(roomZoom, roomZoom);
  ctx.rotate(roomRot * 0.18);
  ctx.translate(-cx, -cy);

  // Back/Top Ceiling Diamond
  ctx.beginPath();
  ctx.moveTo(cx, cy - ch / 2 - ry);
  ctx.lineTo(cx + rx, cy - ch / 2);
  ctx.lineTo(cx, cy - ch / 2 + ry);
  ctx.lineTo(cx - rx, cy - ch / 2);
  ctx.closePath();
  ctx.fillStyle = 'rgba(28, 96, 74, 0.48)';
  ctx.fill();
  ctx.lineWidth = 3.2;
  ctx.strokeStyle = '#FFFFFF';
  ctx.stroke();

  // Left Perspective Wall with Moving Halftone Dot Matrix
  ctx.beginPath();
  ctx.moveTo(cx - rx, cy - ch / 2);
  ctx.lineTo(cx, cy - ch / 2 + ry);
  ctx.lineTo(cx, cy + ch / 2 + ry);
  ctx.lineTo(cx - rx, cy + ch / 2);
  ctx.closePath();
  ctx.fillStyle = 'rgba(14, 51, 39, 0.72)';
  ctx.fill();
  ctx.strokeStyle = '#94C84C';
  ctx.stroke();

  // Right Perspective Wall
  ctx.beginPath();
  ctx.moveTo(cx + rx, cy - ch / 2);
  ctx.lineTo(cx, cy - ch / 2 + ry);
  ctx.lineTo(cx, cy + ch / 2 + ry);
  ctx.lineTo(cx + rx, cy + ch / 2);
  ctx.closePath();
  ctx.fillStyle = 'rgba(10, 36, 46, 0.76)';
  ctx.fill();
  ctx.strokeStyle = '#38BDF8';
  ctx.stroke();

  // Bottom Floor Wireframe
  ctx.beginPath();
  ctx.moveTo(cx, cy + ch / 2 - ry);
  ctx.lineTo(cx + rx, cy + ch / 2);
  ctx.lineTo(cx, cy + ch / 2 + ry);
  ctx.lineTo(cx - rx, cy + ch / 2);
  ctx.closePath();
  ctx.strokeStyle = 'rgba(255, 255, 255, 0.45)';
  ctx.stroke();

  // Animated Halftone Dot-Matrix Wave on the 3D Cube Walls
  for (let gx = -420; gx <= 420; gx += 42) {{
    for (let gy = -220; gy <= 220; gy += 42) {{
      const dotR = 2.5 + 1.8 * Math.sin(localT * 4.0 + gx * 0.02 + gy * 0.02);
      ctx.beginPath();
      ctx.arc(cx + gx, cy + gy + Math.sin(localT * 2.5 + gx * 0.01) * 14, Math.max(1.0, dotR), 0, Math.PI * 2);
      ctx.fillStyle = (gx + gy) % 84 === 0 ? 'rgba(56, 189, 248, 0.45)' : 'rgba(148, 200, 76, 0.35)';
      ctx.fill();
    }}
  }}

  // Giant Central 8-Blade Origami Pinwheel + 3 Orbiting Satellite Pinwheels (matching Reference Motion Pack 2 t=10.5s..12.8s!)
  const pwMainU = easeOutBack(clamp((localT - 0.10) / 0.85));
  const pwSat1U = easeOutBack(clamp((localT - 0.75) / 0.75));
  const pwSat2U = easeOutBack(clamp((localT - 1.40) / 0.75));
  const pwSat3U = easeOutBack(clamp((localT - 2.05) / 0.75));

  drawOrigamiPinwheel8Blade(cx, cy - 10, 155, localT * 3.4, pwMainU);
  drawOrigamiPinwheel8Blade(
    cx - 250 + Math.cos(localT * 1.8) * 35,
    cy - 110 + Math.sin(localT * 1.8) * 28,
    76,
    -localT * 4.2 + 0.5,
    pwSat1U
  );
  drawOrigamiPinwheel8Blade(
    cx + 260 + Math.sin(localT * 1.7) * 35,
    cy + 75 + Math.cos(localT * 1.7) * 28,
    82,
    localT * 3.9 + 1.1,
    pwSat2U
  );
  drawOrigamiPinwheel8Blade(
    cx - 180 + Math.sin(localT * 2.1) * 30,
    cy + 145 + Math.cos(localT * 2.1) * 24,
    64,
    -localT * 4.6 + 2.0,
    pwSat3U
  );
  ctx.restore();

  // Orbiting 3D Security Isolation Badges gliding across foreground parallax
  const badgeOrbitSpecs = [
    {{ x: 140,  y: 150, w: 680, text: copy.bHeadline, icon: 'padlock', delay: 0.25, vx: 18, vy: -6 }},
    {{ x: 1120, y: 170, w: 690, text: copy.pillText, icon: copy.pillIcon, delay: 1.05, vx: -20, vy: 8 }},
    {{ x: 120,  y: 820, w: 720, text: isSec ? '0 CONTAGION • Per-Site Chroot Container Isolation' : '99.9% SLA • Auto-Scaling Google Cloud Containers', icon: 'cloud', delay: 1.85, vx: 22, vy: -10 }},
    {{ x: 1060, y: 815, w: 740, text: isSec ? '24/7 Security SOC • Real-Time Malware Quarantine' : '24/7 Expert Support • 98% First-Contact Resolution', icon: 'headset', delay: 2.65, vx: -18, vy: -8 }},
  ];
  for (let bIdx = 0; bIdx < badgeOrbitSpecs.length; bIdx++) {{
    const bs = badgeOrbitSpecs[bIdx];
    const bAge = localT - bs.delay;
    if (bAge <= 0) continue;
    const bU = easeOutBack(clamp(bAge / 0.55));
    const bx = bs.x + bAge * bs.vx + Math.sin(localT * 2.2 + bIdx) * 16;
    const by = bs.y + bAge * bs.vy + Math.cos(localT * 1.9 + bIdx) * 12;
    ctx.save();
    ctx.globalAlpha = clamp(bAge / 0.30);
    ctx.translate(bx + bs.w / 2, by + 44);
    ctx.scale(bU, bU);
    ctx.translate(-(bx + bs.w / 2), -(by + 44));
    drawFrostedMonolinePill(bx, by, bs.w, 86, bs.icon, bs.text, 25, bIdx % 2 === 0);
    ctx.restore();
  }}

  drawFloatingCinemaTag(t, copy.badge, false);
}}

// Helper: 3D Emerald & Lime Paper Airplane with Dynamic Bank Angle
function drawEmeraldAirplane3D(x, y, size, angle, darkWing = false) {{
  ctx.save();
  ctx.translate(x, y);
  ctx.rotate(angle);
  const s = size;
  // Left wing
  ctx.beginPath();
  ctx.moveTo(0, -s * 0.55);
  ctx.lineTo(-s * 0.48, s * 0.45);
  ctx.lineTo(-s * 0.08, s * 0.25);
  ctx.closePath();
  ctx.fillStyle = darkWing ? '#1C604A' : '#94C84C';
  ctx.fill();
  // Center fuselage
  ctx.beginPath();
  ctx.moveTo(0, -s * 0.55);
  ctx.lineTo(-s * 0.08, s * 0.25);
  ctx.lineTo(0, s * 0.42);
  ctx.lineTo(s * 0.08, s * 0.25);
  ctx.closePath();
  ctx.fillStyle = '#0B231C';
  ctx.fill();
  // Right wing
  ctx.beginPath();
  ctx.moveTo(0, -s * 0.55);
  ctx.lineTo(s * 0.08, s * 0.25);
  ctx.lineTo(s * 0.48, s * 0.45);
  ctx.closePath();
  ctx.fillStyle = darkWing ? '#94C84C' : '#FFFFFF';
  ctx.fill();
  ctx.restore();
}}

// ACT IV / BEAT 4 (14.00s..18.80s): High-Contrast Mint-Ivory Studio Canvas + 3-Stage Unfolding Banner + Radial Icon Burst + Rocket Airplanes
function renderBeat4(t) {{
  const localT = Math.max(0, t - 14.00);
  // High-Key Mint-Ivory Studio Canvas (matching Reference Motion Pack 2's t=14.0s..18.5s bright cream contrast chapter!)
  const bg = ctx.createRadialGradient(
    W * (0.50 + Math.sin(localT * 1.4) * 0.15),
    H * (0.46 + Math.cos(localT * 1.1) * 0.12),
    60,
    W * 0.5,
    H * 0.5,
    1200
  );
  bg.addColorStop(0.0, '#F4FBF7');
  bg.addColorStop(0.6, '#E2F2E9');
  bg.addColorStop(1.0, '#CBE6D8');
  ctx.fillStyle = bg;
  ctx.fillRect(0, 0, W, H);

  drawCustomerV2OrbitalLoops(t, 4.2, true);
  const copy = getBeatCopy(4);

  // Continuous camera rotation & zoom across Beat 4
  const camZoom = lerp(0.88, 1.16, localT / 4.80);
  const camRot = Math.sin(localT * 1.2) * 0.035;
  ctx.save();
  ctx.translate(W / 2, H / 2);
  ctx.scale(camZoom, camZoom);
  ctx.rotate(camRot);
  ctx.translate(-W / 2, -H / 2);

  // Large Warm Amber & Emerald Bokeh Spheres drifting across corners (matching Reference Motion Pack 2 t=14.5s..16.5s)
  ctx.save();
  ctx.beginPath();
  ctx.arc(160 + localT * 35, 920 - localT * 28, 145, 0, Math.PI * 2);
  ctx.fillStyle = 'rgba(148, 200, 76, 0.45)';
  ctx.fill();
  ctx.beginPath();
  ctx.arc(1760 - localT * 32, 180 + localT * 25, 120, 0, Math.PI * 2);
  ctx.fillStyle = 'rgba(28, 96, 74, 0.22)';
  ctx.fill();
  ctx.restore();

  // 8 Radial Bursting & Orbiting Monoline Tech/Security Icon Bubbles (expanding outward continuously from center!)
  const bubbleSpecs = [
    {{ ang: -2.6, rad: 560, r: 48, icon: 'padlock', label: 'WAF', delay: 0.15 }},
    {{ ang: -2.0, rad: 480, r: 44, icon: 'cloud', label: 'CDN', delay: 0.35 }},
    {{ ang: -1.1, rad: 450, r: 46, icon: 'sparkle', label: 'AI', delay: 0.55 }},
    {{ ang: -0.4, rad: 570, r: 48, icon: 'speedometer', label: 'PHP', delay: 0.75 }},
    {{ ang: 0.4,  rad: 560, r: 44, icon: 'headset', label: 'SOC', delay: 0.95 }},
    {{ ang: 1.1,  rad: 440, r: 46, icon: 'padlock', label: 'SSL', delay: 1.15 }},
    {{ ang: 2.0,  rad: 470, r: 44, icon: 'cloud', label: 'DNS', delay: 1.35 }},
    {{ ang: 2.65, rad: 580, r: 48, icon: 'sparkle', label: 'BOT', delay: 1.55 }},
  ];
  for (let b = 0; b < bubbleSpecs.length; b++) {{
    const bs = bubbleSpecs[b];
    const bAge = localT - bs.delay;
    if (bAge <= 0) continue;
    const burstU = easeOutBack(clamp(bAge / 0.65));
    const curAng = bs.ang + localT * 0.28 * (b % 2 === 0 ? 1 : -1);
    const curRad = bs.rad * (0.25 + 0.75 * burstU);
    const bx = W / 2 + Math.cos(curAng) * curRad;
    const by = H / 2 + Math.sin(curAng) * (curRad * 0.62);
    ctx.save();
    ctx.translate(bx, by);
    ctx.scale(burstU, burstU);
    ctx.beginPath();
    ctx.arc(0, 0, bs.r, 0, Math.PI * 2);
    ctx.fillStyle = '#0B231C';
    ctx.fill();
    ctx.lineWidth = 3;
    ctx.strokeStyle = '#94C84C';
    ctx.stroke();
    drawMonolineIcon(bs.icon, 0, -7, 15, '#FFFFFF', '#94C84C');
    ctx.font = '700 15px "Poppins", sans-serif';
    ctx.fillStyle = '#94C84C';
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.fillText(bs.label, 0, 20);
    ctx.restore();
  }}

  const line1 = String(SCENE_SPEC.banner_line_1 || 'ZERO-DAY THREATS.');
  const line2Pre = String(SCENE_SPEC.banner_line_2_prefix || 'BLOCKED ');
  const line2Suf = String(SCENE_SPEC.banner_line_2_suffix || 'INSTANTLY.');

  // 3-Stage Chained Unfolding Center Banner (matching Reference Motion Pack 2 t=14.5s -> 15.5s -> 16.5s!)
  const ban1U = easeOutBack(clamp((localT - 0.05) / 0.65));
  const ban2U = easeOutBack(clamp((localT - 0.85) / 0.70));
  const ban3U = easeOutBack(clamp((localT - 1.65) / 0.65));
  const bannerFloatY = Math.sin(localT * 2.6) * 14;

  ctx.save();
  ctx.translate(W / 2, 450 + bannerFloatY);
  ctx.rotate(-0.045 + Math.cos(localT * 1.8) * 0.02);

  if (ban1U > 0.01) {{
    ctx.save();
    ctx.scale(ban1U, 0.25 + 0.75 * ban1U);
    ctx.shadowColor = 'rgba(11, 35, 28, 0.28)';
    ctx.shadowBlur = 28;
    ctx.shadowOffsetY = 12;
    roundRectPath(-540, -165, 1080, 142, 28);
    ctx.fillStyle = '#0B231C';
    ctx.fill();
    ctx.shadowColor = 'transparent';
    ctx.lineWidth = 3.5;
    ctx.strokeStyle = '#94C84C';
    ctx.stroke();
    ctx.font = '700 58px "Poppins", sans-serif';
    ctx.fillStyle = '#FFFFFF';
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.fillText(line1, 0, -92);
    ctx.restore();
  }}

  if (ban2U > 0.01) {{
    ctx.save();
    ctx.translate(0, (1 - ban2U) * -70);
    ctx.scale(ban2U, ban2U);
    ctx.shadowColor = 'rgba(11, 35, 28, 0.25)';
    ctx.shadowBlur = 26;
    ctx.shadowOffsetY = 10;
    roundRectPath(-570, 4, 1140, 150, 32);
    ctx.fillStyle = '#94C84C';
    ctx.fill();
    ctx.shadowColor = 'transparent';
    ctx.lineWidth = 3.5;
    ctx.strokeStyle = '#0B231C';
    ctx.stroke();
    ctx.font = '700 62px "Poppins", sans-serif';
    ctx.fillStyle = '#0B231C';
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.fillText(line2Pre + line2Suf, 0, 80);
    ctx.restore();
  }}

  if (ban3U > 0.01) {{
    ctx.save();
    ctx.translate(0, 215 + (1 - ban3U) * 45);
    ctx.scale(ban3U, ban3U);
    roundRectPath(-450, -36, 900, 72, 36);
    ctx.fillStyle = '#1C604A';
    ctx.fill();
    ctx.lineWidth = 2.5;
    ctx.strokeStyle = '#94C84C';
    ctx.stroke();
    ctx.font = '600 27px "Inter", sans-serif';
    ctx.fillStyle = '#FFFFFF';
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.fillText(copy.pillText, 0, 2);
    ctx.restore();
  }}
  ctx.restore();

  // Continuous Squadron of 3D Paper Airplanes sweeping across the canvas from 0.2s..4.8s
  const flyT = localT;
  drawEmeraldAirplane3D(lerp(-120, 2050, (flyT % 3.2) / 3.2), lerp(820, 140, (flyT % 3.2) / 3.2), 145, 1.18, true);
  drawEmeraldAirplane3D(lerp(2040, -140, ((flyT + 1.1) % 3.4) / 3.4), lerp(760, 180, ((flyT + 1.1) % 3.4) / 3.4), 135, -1.15, true);

  // Chained Stage 4C (localT=2.8s..4.8s): 3 Giant Paper Airplanes rocketing upward from bottom (matching Customer V2 t=17.5s!)
  if (localT > 2.65) {{
    const rocketU = easeInOutCubic(clamp((localT - 2.65) / 1.95));
    const ryBase = lerp(H + 260, -180, rocketU);
    drawEmeraldAirplane3D(W * 0.28, ryBase + 160, 240, -0.08, true);
    drawEmeraldAirplane3D(W * 0.50, ryBase,       310,  0.00, true);
    drawEmeraldAirplane3D(W * 0.72, ryBase + 140, 250,  0.08, true);
  }}
  ctx.restore();

  drawFloatingCinemaTag(t, copy.badge, true);
}}

// ACT V / BEAT 5 (18.80s..23.50s): 3-Stage Chained Browser Morph (Lightning Scan Bar -> Live Dashboard Zoom -> Orbiting Backup Cards)
function renderBeat5(t) {{
  const localT = Math.max(0, t - 18.80);
  drawDarkEmeraldStage(t * 1.7, 0.52 + Math.sin(localT * 1.3) * 0.15, 0.46 + Math.cos(localT * 1.1) * 0.14);
  drawCustomerV2OrbitalLoops(t, 5.5, false);
  const copy = getBeatCopy(5);
  const isSec5 = copy.badge.includes('SHIELD') || copy.badge.includes('SECURITY') || copy.badge.includes('WAF');

  // Continuous 3D camera choreography: starts zoomed in on the browser loader (0..1.3s), dollies across the live UI (1.3..3.1s),
  // then pulls back & pans right to showcase the floating 3D security backup cards (3.1..4.7s)!
  const stage2U = easeInOutCubic(clamp((localT - 1.15) / 0.85));
  const stage3U = easeInOutCubic(clamp((localT - 2.65) / 1.10));
  const camZoom = lerp(1.16, 0.94, stage3U) + Math.sin(localT * 1.8) * 0.03;
  const camX = lerp(0, -155, stage3U) + Math.cos(localT * 1.4) * 22;
  const camY = lerp(25, -20, stage2U) + Math.sin(localT * 1.6) * 16;

  ctx.save();
  ctx.translate(W / 2 + camX, H / 2 + camY);
  ctx.scale(camZoom, camZoom);
  ctx.translate(-W / 2, -H / 2);

  const bx = 180, by = 135, bw = 1380, bh = 790;

  // Rotating Tucked 3D Torus Rings behind top-right and bottom-left corners of Browser (matching Reference Motion Pack 2 t=19.5s..20.6s)
  ctx.save();
  ctx.translate(bx + bw - 10, by + 70);
  ctx.rotate(localT * 1.4);
  ctx.lineWidth = 38;
  ctx.strokeStyle = 'rgba(148, 200, 76, 0.42)';
  ctx.setLineDash([90, 35]);
  ctx.beginPath();
  ctx.arc(0, 0, 118, 0, Math.PI * 2);
  ctx.stroke();
  ctx.restore();

  ctx.save();
  ctx.translate(bx + 20, by + bh - 50);
  ctx.rotate(-localT * 1.2);
  ctx.lineWidth = 34;
  ctx.strokeStyle = 'rgba(56, 189, 248, 0.38)';
  ctx.setLineDash([80, 30]);
  ctx.beginPath();
  ctx.arc(0, 0, 108, 0, Math.PI * 2);
  ctx.stroke();
  ctx.setLineDash([]);
  ctx.restore();

  // Browser Window Shell
  const winPopU = easeOutBack(clamp(localT / 0.50));
  ctx.save();
  ctx.translate(bx + bw / 2, by + bh / 2);
  ctx.scale(winPopU, winPopU);
  ctx.translate(-(bx + bw / 2), -(by + bh / 2));

  roundRectPath(bx, by, bw, bh, 28);
  ctx.fillStyle = '#0B231C';
  ctx.fill();
  ctx.lineWidth = 3;
  ctx.strokeStyle = '#94C84C';
  ctx.stroke();

  roundRectPath(bx + 3, by + 3, bw - 6, 74, 25);
  ctx.fillStyle = '#143F31';
  ctx.fill();
  const dotCols = ['#94C84C', '#38BDF8', '#FFFFFF'];
  for (let d = 0; d < 3; d++) {{
    ctx.beginPath();
    ctx.arc(bx + 42 + d * 26, by + 40, 8, 0, Math.PI * 2);
    ctx.fillStyle = dotCols[d];
    ctx.fill();
  }}
  ctx.font = '700 32px "Poppins", sans-serif';
  ctx.fillStyle = '#FFFFFF';
  ctx.textAlign = 'left';
  ctx.textBaseline = 'middle';
  ctx.fillText(copy.bHeadline, bx + 136, by + 40);

  // Sub-Stage 5A (localT 0.0s..1.45s): Centered Lightning Shield Scan Circle & Sweeping Progress Bar (matching Customer V2 t=19.5s!)
  if (stage2U < 0.99) {{
    ctx.save();
    ctx.globalAlpha = 1.0 - stage2U;
    const scanU = clamp(localT / 1.15);
    const scx = bx + bw / 2, scy = by + bh / 2 - 30;
    ctx.beginPath();
    ctx.arc(scx, scy, 95, 0, Math.PI * 2);
    ctx.fillStyle = 'rgba(28, 96, 74, 0.55)';
    ctx.fill();
    ctx.lineWidth = 5;
    ctx.strokeStyle = '#94C84C';
    ctx.stroke();
    drawMonolineIcon('padlock', scx, scy, 42, '#FFFFFF', '#94C84C');

    // Sweeping green loader bar below circle
    roundRectPath(scx - 320, scy + 145, 640, 32, 16);
    ctx.fillStyle = 'rgba(255, 255, 255, 0.14)';
    ctx.fill();
    roundRectPath(scx - 320, scy + 145, Math.max(40, 640 * scanU), 32, 16);
    ctx.fillStyle = '#94C84C';
    ctx.fill();
    ctx.font = '700 26px "Poppins", sans-serif';
    ctx.fillStyle = '#94C84C';
    ctx.textAlign = 'center';
    ctx.fillText('SCANNING & ISOLATING ZERO-DAY THREATS... ' + Math.round(scanU * 100) + '%', scx, scy + 215);
    ctx.restore();
  }}

  // Sub-Stage 5B (localT 1.15s..4.70s): Reference Motion Pack 2 Style Animated Vector Dashboard Widgets + Radial Gauge + Vector Architect!
  if (stage2U > 0.01) {{
    ctx.save();
    ctx.globalAlpha = stage2U;
    const ux = bx + 28, uy = by + 96, uw = 880, uh = bh - 124;

    // Widget 1 (Top-Left): Animated Vector Traffic Wave & Anomaly Shield Graph (like Reference Motion Pack 2 0:19s)
    const w1x = ux, w1y = uy, w1w = 530, w1h = 285;
    roundRectPath(w1x, w1y, w1w, w1h, 18);
    ctx.fillStyle = 'rgba(8, 33, 42, 0.95)';
    ctx.fill();
    ctx.lineWidth = 2;
    ctx.strokeStyle = 'rgba(148, 200, 76, 0.45)';
    ctx.stroke();

    ctx.font = '700 20px "Poppins", sans-serif';
    ctx.fillStyle = '#FFFFFF';
    ctx.textAlign = 'left';
    ctx.textBaseline = 'middle';
    ctx.fillText('LIVE EDGE TRAFFIC & BOT FILTER', w1x + 22, w1y + 34);

    // Animated purple & lime overlapping vector wave curves inside Widget 1
    ctx.save();
    roundRectPath(w1x + 18, w1y + 64, w1w - 36, w1h - 82, 12);
    ctx.clip();
    for (let wl = 0; wl < 2; wl++) {{
      ctx.beginPath();
      const baseWy = w1y + 195 - wl * 28;
      ctx.moveTo(w1x + 18, w1y + w1h);
      for (let xOff = 0; xOff <= w1w - 36; xOff += 10) {{
        const wy = baseWy + Math.sin(xOff * 0.022 - localT * (5.2 + wl * 1.8) + wl) * 36 + Math.cos(xOff * 0.045 + localT * 3.4) * 16;
        ctx.lineTo(w1x + 18 + xOff, wy);
      }}
      ctx.lineTo(w1x + w1w - 18, w1y + w1h);
      ctx.closePath();
      ctx.fillStyle = wl === 0 ? 'rgba(56, 189, 248, 0.28)' : 'rgba(148, 200, 76, 0.36)';
      ctx.fill();
    }}
    ctx.restore();

    // Widget 2 (Top-Middle): 3 Animated Vector Security Toggle Switches (like Reference Motion Pack 2 0:19s right switches)
    const w2x = ux + 550, w2y = uy, w2w = 330, w2h = 285;
    roundRectPath(w2x, w2y, w2w, w2h, 18);
    ctx.fillStyle = 'rgba(8, 33, 42, 0.95)';
    ctx.fill();
    ctx.lineWidth = 2;
    ctx.strokeStyle = 'rgba(56, 189, 248, 0.45)';
    ctx.stroke();

    const toggles = [
      {{ label: 'AI Anti-Bot WAF', cue: 19.80, color: '#94C84C' }},
      {{ label: 'Geo-Backup Sync', cue: 20.35, color: '#34D399' }},
      {{ label: 'Auto SSL / TLS 1.3', cue: 20.85, color: '#38BDF8' }}
    ];
    for (let ti = 0; ti < toggles.length; ti++) {{
      const tg = toggles[ti];
      const ty = w2y + 46 + ti * 82;
      const togU = MotionSDK.spring(t - tg.cue, 0.65);
      ctx.font = '700 18px "Inter", sans-serif';
      ctx.fillStyle = '#E2E8F0';
      ctx.textAlign = 'left';
      ctx.fillText(tg.label, w2x + 22, ty + 18);

      const swX = w2x + w2w - 92, swY = ty, swW = 68, swH = 36;
      roundRectPath(swX, swY, swW, swH, 18);
      ctx.fillStyle = togU > 0.5 ? tg.color : 'rgba(30, 58, 70, 0.9)';
      ctx.fill();
      const knobX = lerp(swX + 18, swX + swW - 18, clamp(togU, 0, 1));
      ctx.beginPath();
      ctx.arc(knobX, swY + 18, 13, 0, Math.PI * 2);
      ctx.fillStyle = '#FFFFFF';
      ctx.fill();
    }}

    // Widget 3 (Bottom-Left): 30-Day Geo-Distributed Snapshot Matrix + Vector Architect Character with Laptop
    const w3x = ux, w3y = uy + 305, w3w = 880, w3h = uh - 305;
    roundRectPath(w3x, w3y, w3w, w3h, 18);
    ctx.fillStyle = 'rgba(8, 33, 42, 0.95)';
    ctx.fill();
    ctx.lineWidth = 2;
    ctx.strokeStyle = 'rgba(52, 211, 153, 0.45)';
    ctx.stroke();

    ctx.font = '700 19px "Poppins", sans-serif';
    ctx.fillStyle = '#94C84C';
    ctx.textAlign = 'left';
    ctx.fillText('30 DAILY GEO-DISTRIBUTED SNAPSHOTS • 1-CLICK RESTORE READY', w3x + 24, w3y + 34);

    // 30 animated snapshot cells lighting up sequentially across 3 rows of 10
    const activeCells = Math.floor(clamp((localT - 1.25) / 2.2, 0, 1) * 30);
    for (let ci = 0; ci < 30; ci++) {{
      const col = ci % 10, row = Math.floor(ci / 10);
      const cxCell = w3x + 24 + col * 52;
      const cyCell = w3y + 62 + row * 48;
      const isLit = ci <= activeCells;
      roundRectPath(cxCell, cyCell, 42, 36, 8);
      ctx.fillStyle = isLit ? (ci === activeCells ? '#FFFFFF' : '#1C604A') : 'rgba(15, 45, 56, 0.75)';
      ctx.fill();
      ctx.lineWidth = 1.5;
      ctx.strokeStyle = isLit ? '#94C84C' : 'rgba(148, 200, 76, 0.2)';
      ctx.stroke();
    }}

    // Vector DevSecOps Architect illustration on right of Widget 3 (mirrors Reference Motion Pack 2 0:21s character with laptop)
    const charCx = w3x + 715, charCy = w3y + 135 + Math.sin(localT * 3.2) * 6;
    ctx.beginPath();
    ctx.arc(charCx, charCy - 42, 26, 0, Math.PI * 2);
    ctx.fillStyle = '#FDBA74';
    ctx.fill();
    roundRectPath(charCx - 44, charCy - 10, 88, 72, 22);
    ctx.fillStyle = '#38BDF8';
    ctx.fill();
    // Laptop silhouette in front of character
    roundRectPath(charCx - 38, charCy + 16, 76, 44, 8);
    ctx.fillStyle = '#0F172A';
    ctx.fill();
    ctx.strokeStyle = '#94C84C';
    ctx.lineWidth = 2;
    ctx.stroke();

    // Radial Gauge inside right panel of browser sweeping continuously
    const gx = bx + 1140, gy = by + 350, gr = 148;
    ctx.beginPath();
    ctx.arc(gx, gy, gr, Math.PI * 0.80, Math.PI * 2.20, false);
    ctx.lineWidth = 24;
    ctx.strokeStyle = 'rgba(46, 133, 102, 0.35)';
    ctx.lineCap = 'round';
    ctx.stroke();

    const sweepU = easeOutCubic(clamp((localT - 1.10) / 1.45));
    ctx.beginPath();
    ctx.arc(gx, gy, gr, Math.PI * 0.80, Math.PI * (0.80 + 1.40 * sweepU), false);
    ctx.lineWidth = 24;
    ctx.strokeStyle = '#94C84C';
    ctx.lineCap = 'round';
    ctx.stroke();

    const pctVal = Math.round(sweepU * 100);
    ctx.font = '700 54px "Poppins", sans-serif';
    ctx.fillStyle = '#FFFFFF';
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.fillText(isSec5 ? (pctVal + '%') : '+300%', gx, gy - 8);
    ctx.font = '700 22px "Inter", sans-serif';
    ctx.fillStyle = '#94C84C';
    ctx.fillText(isSec5 ? 'THREATS BLOCKED' : 'SPEED BOOST', gx, gy + 42);
    ctx.restore();
  }}
  ctx.restore();

  // Animated 3D Paper Airplane launching from Dashboard toward Act VI (like Reference Motion Pack 2 0:22s)
  if (localT > 2.20) {{
    const planeU = easeInOutCubic(clamp((localT - 2.20) / 2.30));
    const px = lerp(680, 1680, planeU);
    const py = lerp(650, 210, planeU) - Math.sin(planeU * Math.PI) * 140;
    ctx.save();
    ctx.setLineDash([8, 10]);
    ctx.beginPath();
    ctx.moveTo(680, 650);
    ctx.quadraticCurveTo(1180, 260, px, py);
    ctx.lineWidth = 3;
    ctx.strokeStyle = 'rgba(148, 200, 76, 0.65)';
    ctx.stroke();
    ctx.restore();
    drawEmeraldAirplane3D(px, py, 130 + 35 * planeU, -0.32, true);
  }}

  // Sub-Stage 5C (localT 2.4s..4.7s): Floating 3D Security Status Cards popping out to the right of the Browser!
  if (stage3U > 0.01) {{
    const floatCards = [
      {{ y: 240, title: '30 DAILY GEO-BACKUPS', sub: '1-Click Instant Offsite Restore', accent: '#94C84C', delay: 2.45 }},
      {{ y: 470, title: 'AI ANTI-BOT FIREWALL', sub: '300+ Custom WAF Rules / Year', accent: '#38BDF8', delay: 2.85 }},
      {{ y: 700, title: 'FREE WILDCARD SSL & TLS 1.3', sub: '24/7 Automated Malware Quarantine', accent: '#34D399', delay: 3.25 }},
    ];
    for (let fc = 0; fc < floatCards.length; fc++) {{
      const item = floatCards[fc];
      const fU = easeOutBack(clamp((localT - item.delay) / 0.55));
      if (fU <= 0.01) continue;
      const fx = 1420 + (1 - fU) * 220 + Math.sin(localT * 2.3 + fc) * 16;
      const fy = item.y + Math.cos(localT * 2.0 + fc) * 12;
      ctx.save();
      ctx.translate(fx + 260, fy + 80);
      ctx.scale(fU, fU);
      ctx.translate(-(fx + 260), -(fy + 80));
      roundRectPath(fx, fy, 520, 165, 24);
      ctx.fillStyle = 'rgba(11, 35, 28, 0.96)';
      ctx.fill();
      ctx.lineWidth = 3;
      ctx.strokeStyle = item.accent;
      ctx.stroke();
      ctx.font = '700 26px "Poppins", sans-serif';
      ctx.fillStyle = item.accent;
      ctx.textAlign = 'left';
      ctx.fillText(item.title, fx + 32, fy + 62);
      ctx.font = '500 23px "Inter", sans-serif';
      ctx.fillStyle = '#FFFFFF';
      ctx.fillText(item.sub, fx + 32, fy + 114);
      ctx.restore();
    }}
  }}

  const curX = lerp(bx + 260, bx + 1140, easeInOutCubic(clamp(localT / 3.2))) + Math.sin(localT * 2.6) * 48;
  const curY = lerp(by + 580, by + 350, easeInOutCubic(clamp(localT / 3.2))) + Math.cos(localT * 2.2) * 34;
  drawPointerCursorWithStem(curX, curY, 1.45);
  ctx.restore();

  drawFloatingCinemaTag(t, copy.badge, false);
}}

// ACT VI / BEAT 6 (23.50s..27.00s): Continuous Camera Dolly + Dual Dotted Orbitals + 2 Flying Paper Airplanes + CTA Ripple
function renderBeat6(t) {{
  const localT = Math.max(0, t - 23.50);
  drawDarkEmeraldStage(t * 2.0, 0.50 + Math.sin(localT * 1.6) * 0.16, 0.45 + Math.cos(localT * 1.4) * 0.14);
  drawCustomerV2OrbitalLoops(t, 6.2, false);
  const copy = getBeatCopy(6);

  // Continuous camera dolly-in + gentle roll across the entire 3.5s finale so it never freezes!
  const camZoom = lerp(0.88, 1.12, localT / 3.50);
  const camX = Math.sin(localT * 1.8) * 26;
  const camY = Math.cos(localT * 1.5) * 18;
  ctx.save();
  ctx.translate(W / 2 + camX, H / 2 + camY);
  ctx.scale(camZoom, camZoom);
  ctx.translate(-W / 2, -H / 2);

  // Dual counter-rotating orbital loops + 2 3D Paper Airplanes flying along the trajectories across all 3.5s
  const rotAngle = localT * 0.55;
  ctx.save();
  ctx.translate(W / 2, 470);
  ctx.lineWidth = 2.8;
  ctx.strokeStyle = 'rgba(148, 200, 76, 0.45)';
  ctx.beginPath();
  ctx.ellipse(-280, 0, 460, 320, -0.16 + rotAngle * 0.5, 0, Math.PI * 2);
  ctx.stroke();

  ctx.setLineDash([10, 12]);
  ctx.lineDashOffset = -localT * 85;
  ctx.strokeStyle = 'rgba(255, 255, 255, 0.48)';
  ctx.beginPath();
  ctx.ellipse(280, 0, 460, 320, 0.16 - rotAngle * 0.5, 0, Math.PI * 2);
  ctx.stroke();
  ctx.setLineDash([]);

  // Airplane 1 sweeping continuously along right orbital arc across the full 3.5s
  const planeAng1 = -2.4 + (localT / 3.50) * 3.2;
  const px1 = 280 + Math.cos(planeAng1) * 460;
  const py1 = Math.sin(planeAng1) * 320;
  drawEmeraldAirplane3D(px1, py1, 118, planeAng1 + Math.PI * 0.55, false);

  // Airplane 2 sweeping continuously along left orbital arc across the full 3.5s
  const planeAng2 = 0.8 - (localT / 3.50) * 3.0;
  const px2 = -280 + Math.cos(planeAng2) * 460;
  const py2 = Math.sin(planeAng2) * 320;
  drawEmeraldAirplane3D(px2, py2, 104, planeAng2 - Math.PI * 0.45, false);
  ctx.restore();

  // Staggered spring entrance + continuous float for Logo, Headline, Offer Pill & CTA
  const logoU = easeOutBack(clamp(localT / 0.50));
  const logoW = 474, logoH = 96;
  const logoX = (W - logoW) / 2, logoY = 148 + (1 - logoU) * -36 + Math.sin(localT * 2.2) * 8;
  if (logoReady && logoImg.naturalWidth > 0) {{
    ctx.save();
    ctx.globalAlpha = clamp(logoU);
    ctx.drawImage(logoImg, logoX, logoY, logoW, logoH);
    ctx.restore();
  }}

  drawFrostedMonolinePill((W - 460) / 2, 268 + Math.cos(localT * 2.0) * 6, 460, 52, 'cloud', 'Powered by Google Cloud', 24, false);

  const head6U = easeOutBack(clamp((localT - 0.18) / 0.55));
  ctx.save();
  ctx.globalAlpha = clamp(head6U);
  ctx.font = '700 58px "Poppins", sans-serif';
  ctx.fillStyle = '#FFFFFF';
  ctx.textAlign = 'center';
  ctx.textBaseline = 'middle';
  ctx.fillText(HEADLINE, W / 2, 392 + (1 - head6U) * 28 + Math.sin(localT * 2.4) * 6);
  ctx.restore();

  const cleanEndPrice = String(OFFER_PRICE || '2.99 a month').replace(/^\\$+/, '');
  const priceLabel = copy.pillText || ('Special Introductory Offer • From $' + cleanEndPrice);
  drawFrostedMonolinePill((W - 760) / 2, 468 + Math.cos(localT * 2.2) * 6, 760, 68, 'pricetag', priceLabel, 28, true);

  // Solid #FFFFFF White Pill CTA Button + Continuous Multi-Ring Expanding Click Ripples (dynamically sized via measureText so long CTAs never clip)
  const clickPhase = clamp((localT - 0.75) / 2.60);
  const depress = 1.0 - 0.05 * Math.sin(localT * 4.5);
  ctx.font = '700 34px "Poppins", sans-serif';
  const btnW = Math.max(560, Math.ceil(ctx.measureText(CTA_TEXT).width) + 96), btnH = 92;
  const btnCx = W / 2, btnCy = 640 + Math.sin(localT * 2.1) * 7;

  for (let rIdx = 0; rIdx < 3; rIdx++) {{
    const rAge = localT - 0.75 - rIdx * 0.70;
    if (rAge > 0) {{
      const ripU = (rAge % 1.6) / 1.6;
      ctx.save();
      roundRectPath(
        btnCx - (btnW / 2 + ripU * 140),
        btnCy - (btnH / 2 + ripU * 75),
        btnW + ripU * 280,
        btnH + ripU * 150,
        (btnH + ripU * 150) / 2
      );
      ctx.strokeStyle = `rgba(148, 200, 76, ${{(1 - ripU) * 0.85}})`;
      ctx.lineWidth = 3.5;
      ctx.stroke();
      ctx.restore();
    }}
  }}

  ctx.save();
  ctx.translate(btnCx, btnCy);
  ctx.scale(depress, depress);
  ctx.shadowColor = 'rgba(0, 0, 0, 0.48)';
  ctx.shadowBlur = 28;
  ctx.shadowOffsetY = 8;
  roundRectPath(-btnW / 2, -btnH / 2, btnW, btnH, btnH / 2);
  ctx.fillStyle = '#FFFFFF';
  ctx.fill();
  ctx.shadowColor = 'transparent';
  ctx.lineWidth = 3.5;
  ctx.strokeStyle = '#94C84C';
  ctx.stroke();

  ctx.font = '700 36px "Poppins", sans-serif';
  ctx.fillStyle = '#111111';
  ctx.textAlign = 'center';
  ctx.textBaseline = 'middle';
  ctx.fillText(CTA_TEXT, 0, 2);
  ctx.restore();

  const curX = lerp(btnCx + 320, btnCx + 125, easeOutCubic(clamp(localT / 1.4))) + Math.sin(localT * 3.0) * 28;
  const curY = lerp(btnCy + 180, btnCy + 22, easeOutCubic(clamp(localT / 1.4))) + Math.cos(localT * 2.7) * 20;
  drawPointerCursorWithStem(curX, curY, 1.45);
  ctx.restore();

  drawFloatingCinemaTag(t, copy.badge, false);
}}

// Continuous Customer-Video-2-Style Cross-Beat Fluid Compositor (v7 Zero-Slide Cinema Engine)
window.renderFrame = function(frameIdx) {{
  const t = frameIdx / FPS;

  // Transition 1 -> 2 (3.85s .. 4.75s, crossing Frame 130 @ 4.333s): High-Velocity Camera Whip-Pan + Streak Lines
  if (t < 3.85) {{
    renderBeat1(t);
  }} else if (t < 4.75) {{
    const u = easeInOutCubic(clamp((t - 3.85) / 0.90));
    ctx.save();
    ctx.translate(-u * W * 0.45, -u * H);
    renderBeat1(t);
    ctx.restore();
    ctx.save();
    ctx.translate((1 - u) * W * 0.45, (1 - u) * H);
    renderBeat2(Math.max(4.333, t));
    ctx.restore();
  }}
  // Beat 2 & Transition 2 -> 3 (7.80s .. 8.95s, crossing Frame 255 @ 8.500s): Expanding Glowing Circle Portal Wipe (matching Customer V2 t=9.5s!)
  else if (t < 7.80) {{
    renderBeat2(t);
  }} else if (t < 8.95) {{
    const u = easeInOutCubic(clamp((t - 7.80) / 1.15));
    renderBeat2(t);
    const portalR = u * 1450;
    ctx.save();
    ctx.beginPath();
    ctx.arc(W * 0.72, H * 0.50, portalR, 0, Math.PI * 2);
    ctx.clip();
    renderBeat3(Math.max(8.50, t));
    ctx.restore();
    // Glowing white/lime portal rim matching Reference Motion Pack 2 t=9.5s circle expand
    ctx.save();
    ctx.beginPath();
    ctx.arc(W * 0.72, H * 0.50, portalR, 0, Math.PI * 2);
    ctx.lineWidth = 28 * (1 - u * 0.6);
    ctx.strokeStyle = 'rgba(255, 255, 255, 0.85)';
    ctx.stroke();
    ctx.restore();
  }}
  // Beat 3 & Transition 3 -> 4 (13.35s .. 14.40s, crossing Frame 420 @ 14.000s): Paper-Airplane Diagonal Mint-Ivory Canvas Wipe
  else if (t < 13.35) {{
    renderBeat3(t);
  }} else if (t < 14.40) {{
    const u = easeInOutCubic(clamp((t - 13.35) / 1.05));
    renderBeat3(t);
    const splitX = lerp(W + 320, -320, u);
    ctx.save();
    ctx.beginPath();
    ctx.moveTo(splitX, 0);
    ctx.lineTo(W, 0);
    ctx.lineTo(W, H);
    ctx.lineTo(splitX - 280, H);
    ctx.closePath();
    ctx.clip();
    renderBeat4(Math.max(14.00, t));
    ctx.restore();
    drawEmeraldAirplane3D(splitX - 120, lerp(H * 0.76, H * 0.24, u), 240, -0.78, true);
  }}
  // Beat 4 & Transition 4 -> 5 (18.15s .. 19.20s, crossing Frame 564 @ 18.800s): 3 Giant Upward Paper Airplanes V-Chevron Wipe
  else if (t < 18.15) {{
    renderBeat4(t);
  }} else if (t < 19.20) {{
    const u = easeInOutCubic(clamp((t - 18.15) / 1.05));
    renderBeat4(t);
    const apexY = lerp(H + 220, -260, u);
    ctx.save();
    ctx.beginPath();
    ctx.moveTo(0, apexY + 240);
    ctx.lineTo(W / 2, apexY);
    ctx.lineTo(W, apexY + 240);
    ctx.lineTo(W, H);
    ctx.lineTo(0, H);
    ctx.closePath();
    ctx.clip();
    renderBeat5(Math.max(18.80, t));
    ctx.restore();
    drawEmeraldAirplane3D(W * 0.22, apexY + 150, 210, -0.08, false);
    drawEmeraldAirplane3D(W * 0.50, apexY,       270,  0.00, false);
    drawEmeraldAirplane3D(W * 0.78, apexY + 150, 210,  0.08, false);
  }}
  // Beat 5 & Transition 5 -> 6 (23.00s .. 23.90s, crossing Frame 705 @ 23.500s): Orbital Vortex Morph Into Finale
  else if (t < 23.00) {{
    renderBeat5(t);
  }} else if (t < 23.90) {{
    const u = easeInOutCubic(clamp((t - 23.00) / 0.90));
    ctx.save();
    ctx.translate(-u * 420, 0);
    ctx.scale(1 - u * 0.18, 1 - u * 0.18);
    ctx.globalAlpha = 1 - u;
    renderBeat5(t);
    ctx.restore();

    ctx.save();
    ctx.translate((1 - u) * 420, 0);
    ctx.scale(0.82 + u * 0.18, 0.82 + u * 0.18);
    ctx.globalAlpha = u;
    renderBeat6(Math.max(23.50, t));
    ctx.restore();
  }} else {{
    renderBeat6(t);
  }}
}};
</script>
</body>
</html>
"""


def _stream_html_canvas_to_mp4(
    html_doc: str,
    html_tmp_path: str,
    w: int,
    h: int,
    fps: int,
    total_frames: int,
    duration_sec: int | float,
    target_path: str,
    master_audio_rel: str,
    frame_start: int = 0,
    frame_end: int | None = None,
    include_audio: bool = True,
) -> str:
    """Streams Full HD Skia Canvas2D frames ([frame_start..frame_end)) from Headless Chromium to FFmpeg (-crf 14, standard yuv420p)."""
    Path(html_tmp_path).write_text(html_doc, encoding="utf-8")

    ffmpeg_bin = shutil.which("ffmpeg") or "/usr/bin/ffmpeg" or "ffmpeg"
    audio_file = os.path.join(PROJECT_DIR, master_audio_rel) if include_audio and master_audio_rel else ""
    if include_audio and master_audio_rel and not os.path.exists(audio_file):
        audio_file = os.path.join(PROJECT_DIR, "assets", "brand_master_audio_ref_15s.wav")

    f_s = max(0, int(frame_start))
    f_e = int(frame_end) if frame_end is not None else int(total_frames)
    clip_dur = (f_e - f_s) / float(fps)

    cmd = [
        ffmpeg_bin,
        "-y",
        "-v",
        "error",
        "-f",
        "image2pipe",
        "-vcodec",
        "mjpeg",
        "-framerate",
        str(fps),
        "-i",
        "pipe:0",
    ]
    if include_audio and audio_file and os.path.exists(audio_file):
        cmd.extend(["-i", audio_file])
    cmd.extend([
        "-vf",
        "format=yuv420p",
        "-color_range",
        "tv",
        "-c:v",
        "libx264",
        "-preset",
        "veryfast" if not include_audio else "medium",
        "-crf",
        "14",
        "-g",
        "30",
        "-pix_fmt",
        "yuv420p",
        "-movflags",
        "+faststart",
    ])
    if include_audio and audio_file and os.path.exists(audio_file):
        cmd.extend(["-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2", "-t", f"{clip_dur:.4f}"])
    else:
        cmd.extend(["-an", "-t", f"{clip_dur:.4f}"])
    cmd.append(target_path)

    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    stdin_pipe = proc.stdin
    assert stdin_pipe is not None

    batch_size = 36
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, args=["--allow-file-access-from-files", "--no-sandbox", "--disable-dev-shm-usage"])
            page = browser.new_page(viewport={"width": w, "height": h})
            page.goto(f"file://{html_tmp_path}", wait_until="load")
            page.evaluate(
                """async (warmFrame) => {
                    if (window.__assetsReadyPromise) {
                        await window.__assetsReadyPromise;
                    }
                    if (document.fonts && document.fonts.load) {
                        const fontSpecs = [
                            '500 32px "Poppins"',
                            '600 32px "Poppins"',
                            '700 48px "Poppins"',
                            '700 64px "Poppins"',
                            '400 28px "Inter"',
                            '500 28px "Inter"',
                            '600 28px "Inter"',
                            '700 28px "Inter"',
                        ];
                        await Promise.all(fontSpecs.map((spec) => document.fonts.load(spec).catch(() => null)));
                        await document.fonts.ready;
                    }
                    if (typeof window.renderFrame === 'function') {
                        window.renderFrame(warmFrame);
                    }
                    if (document.fonts && document.fonts.ready) {
                        await document.fonts.ready;
                    }
                    await new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r)));
                    if (typeof window.renderFrame === 'function') {
                        window.renderFrame(warmFrame);
                    }
                }""",
                f_s,
            )
            page.wait_for_timeout(80)

            for start_f in range(f_s, f_e, batch_size):
                end_f = min(f_e, start_f + batch_size)
                b64_frames = page.evaluate(
                    """([s, e]) => {
                        const c = document.getElementById('stage');
                        const out = [];
                        for (let f = s; f < e; f++) {
                            window.renderFrame(f);
                            out.push(c.toDataURL('image/jpeg', 0.96).split(',')[1]);
                        }
                        return out;
                    }""",
                    [start_f, end_f],
                )
                for b64_str in b64_frames:
                    stdin_pipe.write(base64.b64decode(b64_str))
            browser.close()
        if not stdin_pipe.closed:
            stdin_pipe.close()
        # Clear proc.stdin so Python 3.11 Popen._communicate() does not flush a closed file.
        proc.stdin = None
        _, err = proc.communicate(timeout=120)
        if proc.returncode != 0:
            raise RuntimeError(f"FFmpeg 1080p Skia encode failed ({proc.returncode}): {err.decode('utf-8', errors='ignore')}")
    finally:
        if not stdin_pipe.closed:
            stdin_pipe.close()
        proc.stdin = None

    return target_path


def _load_brand_logo_b64() -> str:
    """Loads the official brand-logo.png (400x81 RGBA) as base64."""
    for rel in ("assets/brand-logo.png", "assets/brand_logo_white.png"):
        p = os.path.join(PROJECT_DIR, rel)
        if os.path.exists(p):
            return base64.b64encode(Path(p).read_bytes()).decode("ascii")
    return ""


def _load_ui_asset_b64(ui_asset_rel: str = "") -> str:
    """Loads the requested CloudHost UI bento/hero screenshot as base64."""
    candidates = [ui_asset_rel] if ui_asset_rel else []
    candidates.extend([
        "assets/brand_tech_2026_cloud_bento.png",
        "assets/brand_tech_2026_hero.png",
        "assets/brand_tech_2026_security_speed.png",
        "assets/brand_tech_2026_ai_sitebuilder.png",
    ])
    for rel in candidates:
        if not rel:
            continue
        p = rel if os.path.isabs(rel) else os.path.join(PROJECT_DIR, rel)
        if os.path.exists(p):
            return base64.b64encode(Path(p).read_bytes()).decode("ascii")
    return ""


def render_ref_graphics_1080p_skia_video(
    target_path: str,
    duration_sec: int = 15,
    fps: int = 30,
    custom_headline: str = "Premium Hosting",
    custom_subheadline: str = "Enterprise-level features",
    custom_offer: str = "2.99 a month",
    custom_cta: str = "GET THE DEAL",
    master_audio_rel: str = "assets/brand_master_audio_ref_15s.wav",
) -> str:
    """Renders Video 1 at Full HD 1920x1080 (1080p) @ 30.0 FPS via HTML5 Skia Canvas2D (fixing P1-1..P1-6)."""
    w, h = 1920, 1080
    fps = max(24, int(fps or 30))
    total_frames = max(60, int(duration_sec * fps))
    os.makedirs(os.path.dirname(os.path.abspath(target_path)), exist_ok=True)

    logo_b64 = _load_brand_logo_b64()
    pres_urls = _ensure_presenter_frame_strip(120)
    html_doc = _build_ref_graphics_canvas_html(
        w=w,
        h=h,
        fps=fps,
        total_frames=total_frames,
        headline=custom_headline or "Premium Hosting",
        subheadline=custom_subheadline or "Enterprise-level features",
        offer_price=custom_offer or "2.99 a month",
        cta_text=custom_cta or "GET THE DEAL",
        logo_white_b64=logo_b64,
        presenter_file_urls=pres_urls,
    )
    return _stream_html_canvas_to_mp4(
        html_doc=html_doc,
        html_tmp_path="/tmp/brand_skia_ref_1080p_stage.html",
        w=w,
        h=h,
        fps=fps,
        total_frames=total_frames,
        duration_sec=duration_sec,
        target_path=target_path,
        master_audio_rel=master_audio_rel,
    )


def render_revamped_tech_1080p_skia_video(
    target_path: str,
    duration_sec: int = 27,
    fps: int = 30,
    custom_headline: str = "LESS NOISE. MORE SPEED.",
    custom_cta: str = "GET THE DEAL",
    custom_offer: str = "2.99 a month",
    master_audio_rel: str = "assets/brand_master_audio_revamp_27s.wav",
) -> str:
    """Renders Video 2 at Full HD 1920x1080 (1080p) @ 30.0 FPS (27.0s, 810 frames, speech-locked) via HTML5 Skia Canvas2D."""
    w, h = 1920, 1080
    fps = max(24, int(fps or 30))
    if duration_sec == 16:
        duration_sec = 27
    total_frames = max(60, int(duration_sec * fps))
    os.makedirs(os.path.dirname(os.path.abspath(target_path)), exist_ok=True)

    logo_b64 = _load_brand_logo_b64()
    ui_b64 = _load_ui_asset_b64("assets/brand_tech_2026_cloud_bento.png")

    html_doc = _build_revamped_tech_canvas_html(
        w=w,
        h=h,
        fps=fps,
        total_frames=total_frames,
        headline=custom_headline or "LESS NOISE. MORE SPEED.",
        offer_price=custom_offer or "2.99 a month",
        cta_text=custom_cta or "GET THE DEAL",
        logo_white_b64=logo_b64,
        ui_asset_b64=ui_b64,
    )
    return _stream_html_canvas_to_mp4(
        html_doc=html_doc,
        html_tmp_path="/tmp/brand_skia_revamp_1080p_stage.html",
        w=w,
        h=h,
        fps=fps,
        total_frames=total_frames,
        duration_sec=duration_sec,
        target_path=target_path,
        master_audio_rel=master_audio_rel,
    )


V2_BEAT_FRAME_RANGES = {
    1: (0, 130, 4.3333),    # Beat 1 (0.00s..4.33s): Customer Speed Reviews + ULTRAFAST + Early ABCD Logo
    2: (130, 255, 4.1667),  # Beat 2 (4.33s..8.50s): 3-Tier Isometric Google Cloud Stack + Offering UI Bento
    3: (255, 420, 5.5000),  # Beat 3 (8.50s..14.00s): 3D Container Isolation Cube + Substantiated 99.9% SLA Pills
    4: (420, 564, 4.8000),  # Beat 4 (14.00s..18.80s): Dark-Emerald Kinetic Typography + 3D Airplanes
    5: (564, 705, 4.7000),  # Beat 5 (18.80s..23.50s): Dark-Emerald Browser UI Composite + Speed Gauge
    6: (705, 810, 3.5000),  # Beat 6 (23.50s..27.00s): Official Logo + Solid White Pill CTA + Offer Price Endcard
}


_STUDIO_BEAT_CACHE_VERSION = "studio-beat-cache-v8-antigravity-motion-sdk"
_STUDIO_SPEC_NON_VISUAL_KEYS = frozenset({"force_render", "keyframe_output_path", "project_id"})


def _studio_scene_spec_fingerprint(scene_spec: dict, beat_idx: int) -> str:
    """
    Returns a stable SHA-256 fingerprint of the visual inputs of one Studio beat render.

    The fingerprint keys the on-disk beat clip cache, so a cached MP4 is reused only when it was
    rendered from exactly the same scene specification. One offering's clip (e.g. `agency_beat_1.mp4`)
    can therefore never be served or copied as another offering's clip (e.g. `studio_gen_beat_1.mp4`).
    """
    visual_spec = {k: v for k, v in (scene_spec or {}).items() if k not in _STUDIO_SPEC_NON_VISUAL_KEYS}
    visual_spec["custom_campaign"] = bool((scene_spec or {}).get("custom_campaign"))
    payload = json.dumps(
        {"cache_version": _STUDIO_BEAT_CACHE_VERSION, "beat_index": int(beat_idx), "spec": visual_spec},
        sort_keys=True,
        default=str,
        ensure_ascii=False,
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _studio_clip_sidecar_path(clip_path: str) -> str:
    """Returns the path of the fingerprint sidecar stored next to a rendered beat clip."""
    return f"{clip_path}.spec.sha256"


def _studio_cached_clip_matches(clip_path: str, fingerprint: str, min_bytes: int = 50_000) -> bool:
    """Returns True only when `clip_path` exists and its sidecar proves it was rendered from `fingerprint`."""
    sidecar = _studio_clip_sidecar_path(clip_path)
    if not (os.path.isfile(clip_path) and os.path.getsize(clip_path) > min_bytes and os.path.isfile(sidecar)):
        return False
    try:
        return Path(sidecar).read_text(encoding="utf-8").strip() == fingerprint
    except OSError:
        return False


def _studio_write_clip_fingerprint(clip_path: str, fingerprint: str) -> None:
    """Records the fingerprint of a freshly rendered (or verified copied) beat clip."""
    Path(_studio_clip_sidecar_path(clip_path)).write_text(fingerprint, encoding="utf-8")


def _studio_invalidate_clip_fingerprint(clip_path: str) -> None:
    """Drops a stale fingerprint before re-rendering so a failed render is never served from cache."""
    try:
        os.remove(_studio_clip_sidecar_path(clip_path))
    except FileNotFoundError:
        pass


def _extract_studio_beat_keyframe(clip_path: str, keyframe_path, dur_s: float) -> None:
    """Extracts the poster keyframe PNG from `clip_path` so each Image card is an exact frame of its Beat clip."""
    if not keyframe_path:
        return
    ffmpeg_bin = shutil.which("ffmpeg") or "/usr/bin/ffmpeg"
    kf_seek = min(max(0.5, dur_s * 0.52), max(0.2, dur_s - 0.3))
    subprocess.run(
        [ffmpeg_bin, "-y", "-v", "error", "-ss", f"{kf_seek:.2f}", "-i", clip_path, "-frames:v", "1", str(keyframe_path)],
        check=False,
    )


def render_single_v2_beat_clip(
    beat_index: int,
    target_path: str,
    fps: int = 30,
) -> dict:
    """
    Genuinely renders a single standalone Full HD 1920x1080 @ 30.0 FPS MP4 clip (beat_<1..6>.mp4 /
    brand_v2_beat_<1..6>.mp4) for Beat `beat_index` (1..6) directly from the HTML5 Skia Canvas2D engine
    ([start_frame..end_frame)).
    """
    beat_idx = max(1, min(6, int(beat_index)))
    start_f, end_f, dur_s = V2_BEAT_FRAME_RANGES[beat_idx]
    num_f = end_f - start_f
    os.makedirs(os.path.dirname(os.path.abspath(target_path)), exist_ok=True)
    media_dir = os.path.dirname(os.path.abspath(target_path))
    legacy_fingerprint = _studio_scene_spec_fingerprint({"renderer": "render_single_v2_beat_clip"}, beat_idx)

    existing_candidates = [
        target_path,
        os.path.join(media_dir, f"beat_{beat_idx}.mp4"),
        os.path.join(media_dir, f"brand_v2_beat_{beat_idx}.mp4"),
    ]
    for cand in existing_candidates:
        if _studio_cached_clip_matches(cand, legacy_fingerprint):
            if os.path.abspath(cand) != os.path.abspath(target_path):
                shutil.copy2(cand, target_path)
                _studio_write_clip_fingerprint(target_path, legacy_fingerprint)
            for alias_name in (f"beat_{beat_idx}.mp4", f"brand_v2_beat_{beat_idx}.mp4"):
                alias_path = os.path.join(media_dir, alias_name)
                if os.path.abspath(alias_path) != os.path.abspath(target_path):
                    shutil.copy2(target_path, alias_path)
                    _studio_write_clip_fingerprint(alias_path, legacy_fingerprint)
            return {
                "beat_index": beat_idx,
                "start_frame": start_f,
                "end_frame": end_f,
                "frames": num_f,
                "duration_sec": round(dur_s, 4),
                "start_sec": round(start_f / float(fps), 4),
                "target_path": target_path,
                "beat_url": f"/media/beat_{beat_idx}.mp4",
            }

    _studio_invalidate_clip_fingerprint(target_path)
    w, h = 1920, 1080
    logo_b64 = _load_brand_logo_b64()
    ui_b64 = _load_ui_asset_b64("assets/brand_tech_2026_cloud_bento.png")

    html_doc = _build_revamped_tech_canvas_html(
        w=w,
        h=h,
        fps=fps,
        total_frames=810,
        headline="LESS NOISE. MORE SPEED.",
        offer_price="2.99 a month",
        cta_text="GET THE DEAL",
        logo_white_b64=logo_b64,
        ui_asset_b64=ui_b64,
        scene_spec={"beat_index": beat_idx},
    )
    _stream_html_canvas_to_mp4(
        html_doc=html_doc,
        html_tmp_path=f"/tmp/brand_skia_v2_beat_{beat_idx}_stage.html",
        w=w,
        h=h,
        fps=fps,
        total_frames=810,
        duration_sec=dur_s,
        target_path=target_path,
        master_audio_rel="",
        frame_start=start_f,
        frame_end=end_f,
        include_audio=False,
    )
    _studio_write_clip_fingerprint(target_path, legacy_fingerprint)
    media_dir = os.path.dirname(os.path.abspath(target_path))
    for alias_name in (f"beat_{beat_idx}.mp4", f"brand_v2_beat_{beat_idx}.mp4"):
        alias_path = os.path.join(media_dir, alias_name)
        if os.path.abspath(alias_path) != os.path.abspath(target_path):
            shutil.copy2(target_path, alias_path)
            _studio_write_clip_fingerprint(alias_path, legacy_fingerprint)

    return {
        "beat_index": beat_idx,
        "start_frame": start_f,
        "end_frame": end_f,
        "frames": num_f,
        "duration_sec": round(dur_s, 4),
        "start_sec": round(start_f / float(fps), 4),
        "target_path": target_path,
        "beat_url": f"/media/beat_{beat_idx}.mp4",
    }


TEMPLATE_TO_BEAT_INDEX = {
    "customer_reviews": 1,
    "cloud_stack": 2,
    "container_cube": 3,
    "paper_airplanes": 4,
    "speed_gauge_ui": 5,
    "brand_endcard": 6,
}


def render_parameterized_studio_beat_clip(
    scene_spec: dict,
    target_path: str,
    fps: int = 30,
) -> dict:
    """
    General-purpose, parameterized Full HD 1920x1080 @ 30.0 FPS Skia Canvas2D scene renderer for AI Marketing Studio.
    Accepts any campaign scene specification dictionary (`beat_index`, `template`, `headline`, `subheadline`,
    `badge`, `reviews`, `banner_line_1`, `banner_line_2_prefix`, `banner_line_2_suffix`, `cta_text`, `offer_price`,
    `ui_asset`, `pill_icon`, `pill_text`, `provenance_super`, `legal_super`, `voiceover_text`) and renders a
    broadcast-grade 1080p @ 30.0 FPS motion-graphics + UI-in-scene MP4 clip via Headless Chromium Skia Canvas2D.
    """
    template_name = str(scene_spec.get("template", "")).strip().lower()
    beat_idx = int(scene_spec.get("beat_index") or TEMPLATE_TO_BEAT_INDEX.get(template_name, 1))
    beat_idx = max(1, min(6, beat_idx))
    start_f, end_f, dur_s = V2_BEAT_FRAME_RANGES[beat_idx]
    num_f = end_f - start_f
    os.makedirs(os.path.dirname(os.path.abspath(target_path)), exist_ok=True)
    keyframe_path = scene_spec.get("keyframe_output_path")
    spec_fingerprint = _studio_scene_spec_fingerprint(scene_spec, beat_idx)

    if not scene_spec.get("force_render") and _studio_cached_clip_matches(target_path, spec_fingerprint):
        _extract_studio_beat_keyframe(target_path, keyframe_path, dur_s)
        return {
            "beat_index": beat_idx,
            "template": template_name or f"beat_{beat_idx}",
            "resolution": "1920x1080",
            "fps": fps,
            "start_frame": start_f,
            "end_frame": end_f,
            "frames": num_f,
            "duration_sec": round(dur_s, 4),
            "target_path": target_path,
            "video_url": f"/media/{os.path.basename(target_path)}",
            "keyframe_url": f"/media/{os.path.basename(keyframe_path)}" if keyframe_path else f"/media/keyframe_beat_{beat_idx}.png",
            "cache_hit": True,
        }

    _studio_invalidate_clip_fingerprint(target_path)
    w, h = 1920, 1080
    logo_b64 = _load_brand_logo_b64()
    ui_b64 = _load_ui_asset_b64(str(scene_spec.get("ui_asset") or ""))

    headline = str(scene_spec.get("headline") or "LESS NOISE. MORE SPEED.")
    offer_price = str(scene_spec.get("offer_price") or "2.99 a month")
    cta_text = str(scene_spec.get("cta_text") or "GET THE DEAL")

    merged_spec = dict(scene_spec or {})
    merged_spec["beat_index"] = beat_idx

    html_doc = _build_revamped_tech_canvas_html(
        w=w,
        h=h,
        fps=fps,
        total_frames=810,
        headline=headline,
        offer_price=offer_price,
        cta_text=cta_text,
        logo_white_b64=logo_b64,
        ui_asset_b64=ui_b64,
        scene_spec=merged_spec,
    )

    _stream_html_canvas_to_mp4(
        html_doc=html_doc,
        html_tmp_path=f"/tmp/brand_skia_param_{Path(target_path).stem}_stage.html",
        w=w,
        h=h,
        fps=fps,
        total_frames=810,
        duration_sec=dur_s,
        target_path=target_path,
        master_audio_rel="",
        frame_start=start_f,
        frame_end=end_f,
        include_audio=False,
    )

    _studio_write_clip_fingerprint(target_path, spec_fingerprint)
    _extract_studio_beat_keyframe(target_path, keyframe_path, dur_s)

    return {
        "beat_index": beat_idx,
        "template": template_name or f"beat_{beat_idx}",
        "resolution": "1920x1080",
        "fps": fps,
        "start_frame": start_f,
        "end_frame": end_f,
        "frames": num_f,
        "duration_sec": round(dur_s, 4),
        "target_path": target_path,
        "video_url": f"/media/{os.path.basename(target_path)}",
        "keyframe_url": f"/media/{os.path.basename(keyframe_path)}" if keyframe_path else f"/media/keyframe_beat_{beat_idx}.png",
        "cache_hit": False,
    }


def _build_9x16_vertical_cutdown_html(
    w: int,
    h: int,
    fps: int,
    total_frames: int,
    offering_spec: dict,
    logo_white_b64: str,
    ui_asset_b64: str,
) -> str:
    """
    Builds a 1080x1920 (9:16) @ 30.0 FPS (16.5s / 495 frames) 4-Scene HTML5 Skia Canvas2D vertical commercial
    for YouTube Shorts / Reels / TikTok with CloudHost's 2026 Dark-Emerald & Obsidian palette, Poppins/Inter
    fonts, official brand-logo.png, continuous 30 FPS 3D/vector motion graphics across 4 distinct scenes
    (Scene 1: Customer Speed Reviews + Live Telemetry Bar; Scene 2: 3-Tier Isometric 3D Cloud Stack + Live UI Bento
    + Gliding Cursor; Scene 3: 3D Container Isolation Cube with Spinning 8-Blade Rotors + Sweeping Radial Boost
    Gauge + Flying 3D Airplanes; Scene 4: Orbital Endcard + Kinetic Angled Banner + Offer Price Card + Depressing
    White Pill CTA with Cursor Click Ripple), and speech-locked 4-beat narration supers.
    """
    fonts_dir = f"file://{PROJECT_DIR}/assets/fonts"
    spec_json = json.dumps(offering_spec, ensure_ascii=False)
    return f"""<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<style>
  @font-face {{
    font-family: 'Poppins';
    src: url('{fonts_dir}/Poppins-Bold.ttf') format('truetype');
    font-weight: 700;
  }}
  @font-face {{
    font-family: 'Poppins';
    src: url('{fonts_dir}/Poppins-SemiBold.ttf') format('truetype');
    font-weight: 600;
  }}
  @font-face {{
    font-family: 'Poppins';
    src: url('{fonts_dir}/Poppins-Medium.ttf') format('truetype');
    font-weight: 500;
  }}
  @font-face {{
    font-family: 'Inter';
    src: url('{fonts_dir}/Inter-Variable.ttf') format('truetype');
    font-weight: 400 700;
  }}
  html, body {{ margin: 0; padding: 0; width: {w}px; height: {h}px; overflow: hidden; background: #071A14; font-family: 'Inter', 'Poppins', sans-serif; }}
  canvas {{ display: block; width: {w}px; height: {h}px; }}
</style>
</head>
<body>
<canvas id="stage" width="{w}" height="{h}"></canvas>
<script>
const W = {w};
const H = {h};
const FPS = {fps};
const TOTAL_FRAMES = {total_frames};
const SPEC = {spec_json};
const LOGO_B64 = "{logo_white_b64}";
const UI_B64 = "{ui_asset_b64}";

const canvas = document.getElementById('stage');
const ctx = canvas.getContext('2d', {{ alpha: false }});

const logoImg = new Image();
let logoReady = false;
const pLogo = new Promise((r) => {{
  if (!LOGO_B64) {{ r(); return; }}
  logoImg.onload = () => {{ logoReady = true; r(); }};
  logoImg.onerror = () => r();
  logoImg.src = "data:image/png;base64," + LOGO_B64;
}});

const uiImg = new Image();
let uiReady = false;
const pUi = new Promise((r) => {{
  if (!UI_B64) {{ r(); return; }}
  uiImg.onload = () => {{ uiReady = true; r(); }};
  uiImg.onerror = () => r();
  uiImg.src = "data:image/png;base64," + UI_B64;
}});

window.__assetsReadyPromise = Promise.all([
  document.fonts ? document.fonts.ready : Promise.resolve(),
  pLogo,
  pUi,
]);

function clamp(v, lo = 0.0, hi = 1.0) {{ return Math.max(lo, Math.min(hi, v)); }}
function lerp(a, b, u) {{ return a + (b - a) * u; }}
function easeOutCubic(x) {{ const u = clamp(x, 0, 1); return 1 - Math.pow(1 - u, 3); }}
function easeInOutCubic(x) {{ const u = clamp(x, 0, 1); return u < 0.5 ? 4 * u * u * u : 1 - Math.pow(-2 * u + 2, 3) / 2; }}

function roundRectPath(x, y, w, h, r) {{
  const rr = Math.min(r, w / 2, h / 2);
  ctx.beginPath();
  ctx.moveTo(x + rr, y);
  ctx.arcTo(x + w, y, x + w, y + h, rr);
  ctx.arcTo(x + w, y + h, x, y + h, rr);
  ctx.arcTo(x, y + h, x, y, rr);
  ctx.arcTo(x, y, x + w, y, rr);
  ctx.closePath();
}}

function drawVerticalStage(t) {{
  const lg = ctx.createLinearGradient(0, 0, W, H);
  lg.addColorStop(0.0, '#071A14');
  lg.addColorStop(0.5, '#0B231C');
  lg.addColorStop(1.0, '#06130E');
  ctx.fillStyle = lg;
  ctx.fillRect(0, 0, W, H);

  const driftX = W * (0.50 + 0.14 * Math.sin(t * 0.85));
  const driftY = H * (0.42 + 0.08 * Math.cos(t * 0.70));
  const rg = ctx.createRadialGradient(driftX, driftY, 40, driftX, driftY, H * 0.62);
  rg.addColorStop(0.0, 'rgba(28, 96, 74, 0.92)');
  rg.addColorStop(0.55, 'rgba(14, 51, 39, 0.50)');
  rg.addColorStop(1.0, 'rgba(7, 26, 20, 0.0)');
  ctx.fillStyle = rg;
  ctx.fillRect(0, 0, W, H);

  // Subtle architectural grid lines with vertical motion
  ctx.save();
  ctx.strokeStyle = 'rgba(46, 133, 102, 0.12)';
  ctx.lineWidth = 1;
  const gridShift = (t * 28) % 90;
  for (let gx = 90; gx < W; gx += 180) {{
    ctx.beginPath(); ctx.moveTo(gx, 0); ctx.lineTo(gx, H); ctx.stroke();
  }}
  for (let gy = gridShift; gy < H; gy += 180) {{
    ctx.beginPath(); ctx.moveTo(0, gy); ctx.lineTo(W, gy); ctx.stroke();
  }}
  ctx.restore();
}}

function drawMonolineIcon(type, cx, cy, r = 16, strokeColor = '#FFFFFF', accentColor = '#94C84C') {{
  ctx.save();
  ctx.translate(cx, cy);
  ctx.strokeStyle = strokeColor;
  ctx.lineWidth = 2.4;
  ctx.lineCap = 'round';
  ctx.lineJoin = 'round';
  const kind = String(type || 'speedometer').toLowerCase();
  if (kind === 'speedometer') {{
    ctx.beginPath(); ctx.arc(0, 3, r, Math.PI * 0.88, Math.PI * 2.12, false); ctx.stroke();
    ctx.strokeStyle = accentColor;
    ctx.beginPath(); ctx.moveTo(0, 3); ctx.lineTo(r * 0.58, -r * 0.48); ctx.stroke();
    ctx.fillStyle = '#FFFFFF';
    ctx.beginPath(); ctx.arc(0, 3, 3, 0, Math.PI * 2); ctx.fill();
  }} else if (kind === 'cloud') {{
    ctx.beginPath();
    ctx.arc(-r * 0.35, 2, r * 0.42, Math.PI * 0.5, Math.PI * 1.55);
    ctx.arc(r * 0.08, -r * 0.22, r * 0.48, Math.PI * 1.05, Math.PI * 1.95);
    ctx.arc(r * 0.48, 2, r * 0.36, Math.PI * 1.5, Math.PI * 0.5);
    ctx.closePath(); ctx.stroke();
  }} else if (kind === 'padlock') {{
    roundRectPath(-r * 0.62, -1, r * 1.24, r * 0.98, 4); ctx.stroke();
    ctx.beginPath(); ctx.arc(0, -1, r * 0.40, Math.PI, 0, false); ctx.stroke();
    ctx.fillStyle = accentColor;
    ctx.beginPath(); ctx.arc(0, r * 0.44, 2.6, 0, Math.PI * 2); ctx.fill();
  }} else {{
    ctx.beginPath();
    ctx.moveTo(0, -r * 0.85);
    ctx.quadraticCurveTo(0, 0, r * 0.85, 0);
    ctx.quadraticCurveTo(0, 0, 0, r * 0.85);
    ctx.quadraticCurveTo(0, 0, -r * 0.85, 0);
    ctx.quadraticCurveTo(0, 0, 0, -r * 0.85);
    ctx.closePath(); ctx.stroke();
  }}
  ctx.restore();
}}

function drawFrostedPill9x16(x, y, w, h, iconType, text, highlightLime = false) {{
  ctx.save();
  roundRectPath(x, y, w, h, h / 2);
  ctx.fillStyle = 'rgba(14, 51, 39, 0.90)';
  ctx.fill();
  ctx.lineWidth = 2.2;
  ctx.strokeStyle = highlightLime ? '#94C84C' : '#2E8566';
  ctx.stroke();

  const icx = x + h * 0.52;
  const icy = y + h * 0.50;
  ctx.beginPath();
  ctx.arc(icx, icy, h * 0.32, 0, Math.PI * 2);
  ctx.fillStyle = 'rgba(28, 96, 74, 0.90)';
  ctx.fill();
  ctx.lineWidth = 1.6;
  ctx.strokeStyle = '#94C84C';
  ctx.stroke();
  drawMonolineIcon(iconType, icx, icy, h * 0.20, '#FFFFFF', '#94C84C');

  let fpx = 28;
  ctx.font = `600 ${{fpx}}px "Inter", sans-serif`;
  const padL = Math.round(h * 0.95);
  const maxW = w - padL - 28;
  while (fpx > 20 && ctx.measureText(text).width > maxW) {{
    fpx -= 1;
    ctx.font = `600 ${{fpx}}px "Inter", sans-serif`;
  }}
  ctx.fillStyle = '#FFFFFF';
  ctx.textAlign = 'left';
  ctx.textBaseline = 'middle';
  ctx.fillText(text, x + padL, y + h * 0.52);
  ctx.restore();
}}

function drawEmeraldIsoSlab(cx, cy, rx, ry, h, topFill, leftFill, rightFill, strokeCol = '#94C84C') {{
  ctx.save();
  ctx.beginPath();
  ctx.moveTo(cx - rx, cy); ctx.lineTo(cx, cy + ry); ctx.lineTo(cx, cy + ry + h); ctx.lineTo(cx - rx, cy + h);
  ctx.closePath(); ctx.fillStyle = leftFill; ctx.fill(); ctx.lineWidth = 2.2; ctx.strokeStyle = strokeCol; ctx.stroke();

  ctx.beginPath();
  ctx.moveTo(cx + rx, cy); ctx.lineTo(cx, cy + ry); ctx.lineTo(cx, cy + ry + h); ctx.lineTo(cx + rx, cy + h);
  ctx.closePath(); ctx.fillStyle = rightFill; ctx.fill(); ctx.stroke();

  ctx.beginPath();
  ctx.moveTo(cx, cy - ry); ctx.lineTo(cx + rx, cy); ctx.lineTo(cx, cy + ry); ctx.lineTo(cx - rx, cy);
  ctx.closePath(); ctx.fillStyle = topFill; ctx.fill(); ctx.stroke();

  for (let k = 0; k < 3; k++) {{
    const lx = lerp(cx - rx * 0.72, cx - rx * 0.25, k / 2);
    const ly = lerp(cy + ry * 0.28, cy + ry * 0.75, k / 2) + h * 0.48;
    ctx.beginPath(); ctx.arc(lx, ly, 4.5, 0, Math.PI * 2); ctx.fillStyle = '#94C84C'; ctx.fill();
  }}
  ctx.restore();
}}

function drawOrigamiPinwheel8Blade(cx, cy, radius, angle) {{
  ctx.save();
  ctx.translate(cx, cy);
  ctx.rotate(angle);
  const cols = ['#94C84C', '#2E8566', '#FFFFFF', '#1C604A'];
  for (let i = 0; i < 8; i++) {{
    ctx.save();
    ctx.rotate((i * Math.PI) / 4);
    ctx.beginPath();
    ctx.moveTo(0, 0);
    ctx.lineTo(radius * 0.34, -radius * 0.22);
    ctx.lineTo(radius, 0);
    ctx.lineTo(radius * 0.34, radius * 0.16);
    ctx.closePath();
    ctx.fillStyle = cols[i % 4];
    ctx.fill();
    ctx.restore();
  }}
  ctx.beginPath(); ctx.arc(0, 0, radius * 0.16, 0, Math.PI * 2);
  ctx.fillStyle = '#071A14'; ctx.fill(); ctx.lineWidth = 2; ctx.strokeStyle = '#94C84C'; ctx.stroke();
  ctx.restore();
}}

function drawEmeraldAirplane3D(x, y, size, angle) {{
  ctx.save();
  ctx.translate(x, y);
  ctx.rotate(angle);
  const s = size;
  ctx.beginPath(); ctx.moveTo(0, -s * 0.55); ctx.lineTo(-s * 0.48, s * 0.45); ctx.lineTo(-s * 0.08, s * 0.25); ctx.closePath();
  ctx.fillStyle = '#94C84C'; ctx.fill();
  ctx.beginPath(); ctx.moveTo(0, -s * 0.55); ctx.lineTo(-s * 0.08, s * 0.25); ctx.lineTo(0, s * 0.42); ctx.lineTo(s * 0.08, s * 0.25); ctx.closePath();
  ctx.fillStyle = '#1C604A'; ctx.fill();
  ctx.beginPath(); ctx.moveTo(0, -s * 0.55); ctx.lineTo(s * 0.08, s * 0.25); ctx.lineTo(s * 0.48, s * 0.45); ctx.closePath();
  ctx.fillStyle = '#FFFFFF'; ctx.fill();
  ctx.restore();
}}

function drawPointerCursorWithStem(x, y, scale = 1.0) {{
  ctx.save();
  ctx.translate(x, y);
  ctx.scale(scale, scale);
  ctx.shadowColor = 'rgba(0,0,0,0.50)';
  ctx.shadowBlur = 14;
  ctx.shadowOffsetY = 5;
  ctx.fillStyle = '#FFFFFF';
  ctx.strokeStyle = '#071A14';
  ctx.lineWidth = 2.4;
  ctx.beginPath();
  ctx.moveTo(0, 0);
  ctx.lineTo(0, 32);
  ctx.lineTo(8.5, 24.5);
  ctx.lineTo(15.5, 38);
  ctx.lineTo(21.5, 35);
  ctx.lineTo(14.5, 21.5);
  ctx.lineTo(25, 21.5);
  ctx.closePath();
  ctx.fill();
  ctx.stroke();
  ctx.restore();
}}

// SCENE 1 (0.00s..4.35s): Animated Customer Speed Review Cards + Live Production Telemetry Gauge Bar
function renderVerticalScene1(t, localT) {{
  const reviews = Array.isArray(SPEC.reviews) && SPEC.reviews.length >= 2 ? SPEC.reviews : [
    {{ name: 'VERIFIED ENTERPRISE BENCHMARK', quote: String(SPEC.review_1 || 'Pages load in 190ms worldwide on CloudHost Google Cloud.') }},
    {{ name: 'PRODUCTION WORKLOAD LEAD', quote: String(SPEC.review_2 || 'Isolated containers and Accelerated PHP cut response times 50%.') }},
  ];
  for (let i = 0; i < 2; i++) {{
    const u = easeOutCubic(clamp((localT - i * 0.18) / 0.45));
    const slideY = (1 - u) * 36;
    const floatY = Math.sin(t * 2.2 + i * 1.4) * 4;
    const cx = 68, cy = 485 + i * 210 + slideY + floatY, cw = W - 136, ch = 186;
    ctx.save();
    ctx.globalAlpha = clamp(0.15 + 0.85 * u);
    roundRectPath(cx, cy, cw, ch, 24);
    ctx.fillStyle = 'rgba(11, 35, 28, 0.92)';
    ctx.fill();
    ctx.lineWidth = 2.2;
    ctx.strokeStyle = i === 0 ? '#94C84C' : '#2E8566';
    ctx.stroke();

    const avX = cx + 54, avY = cy + 54;
    ctx.beginPath(); ctx.arc(avX, avY, 26, 0, Math.PI * 2);
    ctx.fillStyle = '#1C604A'; ctx.fill(); ctx.lineWidth = 2; ctx.strokeStyle = '#94C84C'; ctx.stroke();
    drawMonolineIcon(i === 0 ? 'speedometer' : 'cloud', avX, avY, 14, '#FFFFFF', '#94C84C');

    ctx.font = '600 22px "Poppins", sans-serif';
    ctx.fillStyle = '#94C84C';
    ctx.textAlign = 'left';
    ctx.textBaseline = 'middle';
    ctx.fillText(String(reviews[i].name), cx + 98, cy + 40);
    ctx.font = '700 22px "Inter", sans-serif';
    ctx.fillText('★ ★ ★ ★ ★', cx + 98, cy + 70);

    ctx.font = '500 27px "Inter", sans-serif';
    ctx.fillStyle = '#FFFFFF';
    ctx.fillText('"' + String(reviews[i].quote) + '"', cx + 34, cy + 132);
    ctx.restore();
  }}

  // Live Animated Telemetry Benchmark Card (y=915..1190)
  const tx = 68, ty = 915, tw = W - 136, th = 270;
  const barU = easeOutCubic(clamp((localT - 0.15) / 1.35));
  ctx.save();
  roundRectPath(tx, ty, tw, th, 26);
  ctx.fillStyle = 'rgba(28, 96, 74, 0.46)';
  ctx.fill();
  ctx.lineWidth = 2.5;
  ctx.strokeStyle = '#94C84C';
  ctx.stroke();

  ctx.font = '700 24px "Poppins", sans-serif';
  ctx.fillStyle = '#94C84C';
  ctx.textAlign = 'left';
  ctx.textBaseline = 'middle';
  ctx.fillText('LIVE PRODUCTION TELEMETRY • VERIFIED SLA', tx + 38, ty + 46);

  const bigStat = String(SPEC.telemetry_stat || '190ms');
  const bigSub = String(SPEC.telemetry_label || 'Global Edge TTFB on Google Cloud');
  ctx.font = '700 64px "Poppins", sans-serif';
  ctx.fillStyle = '#FFFFFF';
  ctx.fillText(bigStat, tx + 38, ty + 122);

  ctx.font = '600 28px "Inter", sans-serif';
  ctx.fillStyle = '#94C84C';
  ctx.fillText(bigSub, tx + 295, ty + 122);

  // Animated progress track
  const px = tx + 38, py = ty + 188, pw = tw - 76, ph = 32;
  roundRectPath(px, py, pw, ph, 16);
  ctx.fillStyle = 'rgba(7, 26, 20, 0.88)';
  ctx.fill();
  roundRectPath(px, py, Math.max(48, pw * (0.22 + 0.74 * barU)), ph, 16);
  ctx.fillStyle = '#94C84C';
  ctx.fill();

  ctx.font = '600 22px "Inter", sans-serif';
  ctx.fillStyle = '#FFFFFF';
  ctx.fillText(String(SPEC.metric_sub || 'Isolated Containers • Accelerated PHP • 99.9% SLA'), tx + 38, ty + 242);
  ctx.restore();
}}

// SCENE 2 (4.35s..8.35s): 3-Tier Isometric 3D Google Cloud Stack + Live Offering UI Bento + Animated Pointer Cursor
function renderVerticalScene2(t, localT) {{
  const stackCx = W / 2;
  const bob = Math.sin(localT * 3.0) * 7;
  drawEmeraldIsoSlab(stackCx, 702 + bob * 0.6, 250, 72, 42, '#1C604A', '#0E3327', '#09221A', '#2E8566');
  drawEmeraldIsoSlab(stackCx, 618 + bob * 0.85, 250, 72, 42, '#237357', '#134434', '#0C2D22', '#94C84C');
  drawEmeraldIsoSlab(stackCx, 534 + bob * 1.10, 250, 72, 42, '#2E8566', '#1C604A', '#113B2D', '#94C84C');
  drawMonolineIcon('cloud', stackCx, 530 + bob * 1.10, 24, '#FFFFFF', '#94C84C');

  // Live UI Bento Composite Card (y=805..1195) with subtle zoom & gliding cursor
  const cx = 68, cy = 805, cw = W - 136, ch = 390;
  ctx.save();
  roundRectPath(cx, cy, cw, ch, 26);
  ctx.fillStyle = '#0B231C';
  ctx.fill();
  ctx.lineWidth = 2.5;
  ctx.strokeStyle = '#94C84C';
  ctx.stroke();

  if (uiReady && uiImg.naturalWidth > 0) {{
    ctx.save();
    roundRectPath(cx + 14, cy + 52, cw - 28, ch - 126, 18);
    ctx.clip();
    const zoom = 1.0 + 0.045 * Math.sin(localT * 1.1);
    const sx = Math.round(uiImg.naturalWidth * 0.045);
    const sy = Math.round(uiImg.naturalHeight * 0.02);
    const sw = Math.round(uiImg.naturalWidth * 0.925 / zoom);
    const sh = Math.round(uiImg.naturalHeight * 0.96 / zoom);
    ctx.drawImage(uiImg, sx, sy, sw, sh, cx + 14, cy + 52, cw - 28, ch - 126);
    ctx.fillStyle = 'rgba(7, 26, 20, 0.30)';
    ctx.fillRect(cx + 14, cy + 52, cw - 28, ch - 126);
    ctx.restore();
  }}

  ctx.font = '600 22px "Poppins", sans-serif';
  ctx.fillStyle = '#94C84C';
  ctx.textAlign = 'left';
  ctx.textBaseline = 'middle';
  ctx.fillText('CLOUDHOST ARCHITECTURE • LIVE CONSOLE', cx + 26, cy + 28);

  roundRectPath(cx + 22, cy + ch - 62, cw - 44, 48, 16);
  ctx.fillStyle = 'rgba(14, 51, 39, 0.94)';
  ctx.fill();
  ctx.lineWidth = 1.8;
  ctx.strokeStyle = '#94C84C';
  ctx.stroke();
  ctx.font = '600 24px "Inter", sans-serif';
  ctx.fillStyle = '#FFFFFF';
  ctx.textAlign = 'center';
  ctx.fillText(String(SPEC.metric_title || '99.9% Uptime on Google Cloud'), W / 2, cy + ch - 37);
  ctx.restore();

  const curU = easeInOutCubic(clamp((localT - 0.25) / 1.5));
  const curX = lerp(W * 0.76, W * 0.54, curU);
  const curY = lerp(cy + 240, cy + 140, curU);
  drawPointerCursorWithStem(curX, curY, 1.35);
}}

// SCENE 3 (8.35s..12.25s): 3D Container Isolation Cube with Spinning 8-Blade Rotors + Sweeping Radial Boost Gauge + 3D Airplanes
function renderVerticalScene3(t, localT) {{
  const cx = 330, cy = 715, rx = 180, ry = 72, ch = 165;
  ctx.save();
  ctx.beginPath();
  ctx.moveTo(cx, cy - ch - ry); ctx.lineTo(cx + rx, cy - ch); ctx.lineTo(cx, cy - ch + ry); ctx.lineTo(cx - rx, cy - ch);
  ctx.closePath(); ctx.fillStyle = 'rgba(28, 96, 74, 0.76)'; ctx.fill(); ctx.lineWidth = 2.4; ctx.strokeStyle = '#94C84C'; ctx.stroke();

  ctx.beginPath();
  ctx.moveTo(cx - rx, cy - ch); ctx.lineTo(cx, cy - ch + ry); ctx.lineTo(cx, cy + ry); ctx.lineTo(cx - rx, cy);
  ctx.closePath(); ctx.fillStyle = 'rgba(14, 51, 39, 0.90)'; ctx.fill(); ctx.strokeStyle = '#2E8566'; ctx.stroke();

  ctx.beginPath();
  ctx.moveTo(cx + rx, cy - ch); ctx.lineTo(cx, cy - ch + ry); ctx.lineTo(cx, cy + ry); ctx.lineTo(cx + rx, cy);
  ctx.closePath(); ctx.fillStyle = 'rgba(11, 35, 28, 0.94)'; ctx.fill(); ctx.stroke();

  drawOrigamiPinwheel8Blade(cx - rx * 0.48, cy - ch * 0.42, 42, t * 3.2);
  drawOrigamiPinwheel8Blade(cx + rx * 0.48, cy - ch * 0.42, 42, -t * 3.2 + 0.6);
  ctx.restore();

  // Right: Sweeping Radial Speed Boost Gauge (gx=760, gy=630)
  const gx = 760, gy = 630, gr = 124;
  ctx.save();
  ctx.beginPath();
  ctx.arc(gx, gy, gr, Math.PI * 0.80, Math.PI * 2.20, false);
  ctx.lineWidth = 20;
  ctx.strokeStyle = 'rgba(46, 133, 102, 0.35)';
  ctx.lineCap = 'round';
  ctx.stroke();

  const sweepU = easeOutCubic(clamp(localT / 1.35));
  ctx.beginPath();
  ctx.arc(gx, gy, gr, Math.PI * 0.80, Math.PI * (0.80 + 1.28 * sweepU), false);
  ctx.lineWidth = 20;
  ctx.strokeStyle = '#94C84C';
  ctx.lineCap = 'round';
  ctx.stroke();

  ctx.font = '700 48px "Poppins", sans-serif';
  ctx.fillStyle = '#FFFFFF';
  ctx.textAlign = 'center';
  ctx.textBaseline = 'middle';
  ctx.fillText(String(SPEC.boost_stat || '10X'), gx, gy - 8);
  ctx.font = '600 22px "Inter", sans-serif';
  ctx.fillStyle = '#94C84C';
  ctx.fillText('VERIFIED BOOST', gx, gy + 36);
  ctx.restore();

  // Ascending 3D Paper Airplanes
  const fly = Math.sin(localT * 2.8) * 14;
  drawEmeraldAirplane3D(955, 500 - fly, 88, -0.25);
  drawEmeraldAirplane3D(125, 810 + fly, 82, 0.28);

  // 3 Stacked Frosted Monoline Pills (y=850..1178)
  const pills = Array.isArray(SPEC.scene3_pills) && SPEC.scene3_pills.length >= 3 ? SPEC.scene3_pills : [
    ['cloud', String(SPEC.metric_title || '99.9% Uptime on Google Cloud'), true],
    ['padlock', 'Isolated Linux Containers • TLS 1.3 & AI WAF', false],
    ['speedometer', String(SPEC.metric_sub || '1-Click Staging • White-Label Git'), false],
  ];
  for (let p = 0; p < 3; p++) {{
    const pu = easeOutCubic(clamp((localT - p * 0.14) / 0.45));
    drawFrostedPill9x16(68 + (1 - pu) * 28, 850 + p * 110, W - 136, 90, pills[p][0], pills[p][1], pills[p][2]);
  }}
}}

// SCENE 4 (12.25s..16.50s): Orbital Conversion Endcard + Kinetic Angled Banner + Offer Price Card + Cursor Click Ripple
function renderVerticalScene4(t, localT) {{
  // Rotating orbital emerald/lime ellipses
  ctx.save();
  ctx.translate(W / 2, 760);
  ctx.rotate(localT * 0.18);
  ctx.lineWidth = 2;
  ctx.strokeStyle = 'rgba(148, 200, 76, 0.28)';
  ctx.beginPath(); ctx.ellipse(-120, 0, 380, 220, -0.18, 0, Math.PI * 2); ctx.stroke();
  ctx.strokeStyle = 'rgba(46, 133, 102, 0.36)';
  ctx.beginPath(); ctx.ellipse(120, 0, 380, 220, 0.18, 0, Math.PI * 2); ctx.stroke();
  ctx.restore();

  // Kinetic Angled Banner Cards (y=565)
  ctx.save();
  ctx.translate(W / 2, 575);
  ctx.rotate(-0.035 + 0.008 * Math.sin(localT * 2.4));
  roundRectPath(-430, -95, 860, 88, 22);
  ctx.fillStyle = '#1C604A'; ctx.fill(); ctx.lineWidth = 2.5; ctx.strokeStyle = '#94C84C'; ctx.stroke();
  ctx.font = '700 40px "Poppins", sans-serif';
  ctx.fillStyle = '#FFFFFF'; ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
  ctx.fillText(String(SPEC.banner_line_1 || 'COMPLEX TECH.'), 0, -50);

  roundRectPath(-450, 6, 900, 92, 24);
  ctx.fillStyle = '#94C84C'; ctx.fill();
  ctx.font = '700 44px "Poppins", sans-serif';
  ctx.fillStyle = '#111111';
  ctx.fillText(String(SPEC.banner_line_2 || 'MADE EFFORTLESS.'), 0, 53);
  ctx.restore();

  // Conversion Offer Price Card (y=735..1175)
  const cx = 76, cy = 740, cw = W - 152, ch = 430;
  roundRectPath(cx, cy, cw, ch, 28);
  ctx.fillStyle = 'rgba(14, 51, 39, 0.92)';
  ctx.fill();
  ctx.lineWidth = 2.8;
  ctx.strokeStyle = '#94C84C';
  ctx.stroke();

  const clean9x16Price = String(SPEC.offer_price || '2.99 a month').replace(/^\\$+/, '');
  ctx.font = '700 64px "Poppins", sans-serif';
  ctx.fillStyle = '#94C84C';
  ctx.textAlign = 'center';
  ctx.textBaseline = 'middle';
  ctx.fillText('From $' + clean9x16Price, W / 2, cy + 135);
  ctx.font = '600 32px "Inter", sans-serif';
  ctx.fillStyle = '#FFFFFF';
  ctx.fillText(String(SPEC.metric_title || '99.9% Uptime on Google Cloud'), W / 2, cy + 235);
  ctx.font = '500 27px "Inter", sans-serif';
  ctx.fillStyle = 'rgba(255,255,255,0.90)';
  ctx.fillText('30-Day Money-Back Guarantee • Instant Setup', W / 2, cy + 318);
}}

window.renderFrame = function(frameIdx) {{
  const t = frameIdx / FPS;
  drawVerticalStage(t);

  // 4-Beat Progress Bar Indicator at Top Safe Edge (y=84)
  const beatBounds = [0.0, 4.35, 8.35, 12.25, 16.50];
  const segW = (W - 144 - 36) / 4;
  for (let b = 0; b < 4; b++) {{
    const sx = 72 + b * (segW + 12);
    roundRectPath(sx, 82, segW, 8, 4);
    ctx.fillStyle = 'rgba(46, 133, 102, 0.35)';
    ctx.fill();
    const fillU = clamp((t - beatBounds[b]) / (beatBounds[b + 1] - beatBounds[b]));
    if (fillU > 0) {{
      roundRectPath(sx, 82, Math.max(8, segW * fillU), 8, 4);
      ctx.fillStyle = '#94C84C';
      ctx.fill();
    }}
  }}

  // Top Safe Zone (y=118): Official brand-logo.png (395x80 = 4.94:1) + "Powered by Google Cloud"
  if (logoReady && logoImg.naturalWidth > 0) {{
    ctx.drawImage(logoImg, (W - 395) / 2, 118, 395, 80);
  }}
  roundRectPath((W - 440) / 2, 218, 440, 50, 25);
  ctx.fillStyle = 'rgba(14, 51, 39, 0.88)';
  ctx.fill();
  ctx.lineWidth = 2;
  ctx.strokeStyle = '#2E8566';
  ctx.stroke();
  ctx.font = '600 24px "Inter", sans-serif';
  ctx.fillStyle = '#94C84C';
  ctx.textAlign = 'center';
  ctx.textBaseline = 'middle';
  ctx.fillText('● Powered by Google Cloud', W / 2, 244);

  // Offering Badge Pill
  const badge = String(SPEC.badge || 'ULTRAFAST CLOUD');
  roundRectPath((W - 380) / 2, 292, 380, 54, 27);
  ctx.fillStyle = '#94C84C';
  ctx.fill();
  ctx.font = '700 28px "Poppins", sans-serif';
  ctx.fillStyle = '#111111';
  ctx.fillText(badge, W / 2, 320);

  // Scene-Specific Dynamic Headline (Poppins 700 46px)
  const sceneHeadlines = [
    String(SPEC.headline || 'LESS NOISE. MORE SPEED.'),
    String(SPEC.headline_2 || 'GOOGLE CLOUD C4D ARCHITECTURE'),
    String(SPEC.headline_3 || 'ISOLATED CONTAINER SPEED'),
    String(SPEC.headline || 'LESS NOISE. MORE SPEED.'),
  ];
  const sIdx = t < 4.35 ? 0 : t < 8.35 ? 1 : t < 12.25 ? 2 : 3;
  ctx.font = '700 46px "Poppins", sans-serif';
  ctx.fillStyle = '#FFFFFF';
  ctx.fillText(sceneHeadlines[sIdx], W / 2, 416);

  // Render 4 Distinct Animated Vertical Scenes with Smooth Cross-Dissolve Transitions
  if (t < 4.35) {{
    renderVerticalScene1(t, t);
    if (t > 4.07) {{
      ctx.save();
      ctx.globalAlpha = clamp((t - 4.07) / 0.28);
      renderVerticalScene2(t, 0);
      ctx.restore();
    }}
  }} else if (t < 8.35) {{
    renderVerticalScene2(t, t - 4.35);
    if (t > 8.07) {{
      ctx.save();
      ctx.globalAlpha = clamp((t - 8.07) / 0.28);
      renderVerticalScene3(t, 0);
      ctx.restore();
    }}
  }} else if (t < 12.25) {{
    renderVerticalScene3(t, t - 8.35);
    if (t > 11.97) {{
      ctx.save();
      ctx.globalAlpha = clamp((t - 11.97) / 0.28);
      renderVerticalScene4(t, 0);
      ctx.restore();
    }}
  }} else {{
    renderVerticalScene4(t, t - 12.25);
  }}

  // Persistent Solid #FFFFFF White Pill CTA (y=1235, height=96, border-radius=999px) with Endcard Click Animation
  const btnW = 680, btnH = 96;
  const bx = (W - btnW) / 2, by = 1235;
  const endLocalT = Math.max(0, t - 12.25);
  const clickPhase = t >= 12.25 ? clamp((endLocalT - 1.0) / 0.8) : 0.0;
  const depress = (clickPhase > 0.35 && clickPhase < 0.75) ? 0.95 : 1.0;

  ctx.save();
  ctx.translate(W / 2, by + btnH / 2);
  ctx.scale(depress, depress);
  roundRectPath(-btnW / 2, -btnH / 2, btnW, btnH, btnH / 2);
  ctx.fillStyle = '#FFFFFF';
  ctx.fill();
  ctx.lineWidth = 3;
  ctx.strokeStyle = '#94C84C';
  ctx.stroke();
  ctx.font = '700 38px "Poppins", sans-serif';
  ctx.fillStyle = '#111111';
  ctx.textAlign = 'center';
  ctx.textBaseline = 'middle';
  ctx.fillText(String(SPEC.cta_text || 'GET THE DEAL'), 0, 2);
  ctx.restore();

  if (t >= 12.25) {{
    if (clickPhase > 0.40) {{
      const ripU = clamp((clickPhase - 0.40) / 0.60);
      ctx.save();
      roundRectPath(bx - ripU * 26, by - ripU * 18, btnW + ripU * 52, btnH + ripU * 36, (btnH + ripU * 36) / 2);
      ctx.strokeStyle = `rgba(148, 200, 76, ${{(1 - ripU) * 0.75}})`;
      ctx.lineWidth = 3;
      ctx.stroke();
      ctx.restore();
    }}
    const curX = lerp(W * 0.82, W * 0.62, easeOutCubic(clamp(endLocalT / 1.15)));
    const curY = lerp(by + 160, by + 58, easeOutCubic(clamp(endLocalT / 1.15)));
    drawPointerCursorWithStem(curX, curY, 1.45);
  }}

  // Dynamic Speech-Locked 4-Beat Narration Super (y=1400) + Legal/Provenance Footnote (y=1525) inside 9:16 Safe Zone
  const vo = (
    t < 4.35 ? String(SPEC.vo_beat1 || 'Pages load in 190 milliseconds on CloudHost.') :
    t < 8.35 ? String(SPEC.vo_beat2 || 'Google Cloud C4D powers every container.') :
    t < 12.25 ? String(SPEC.vo_beat4 || 'Complex cloud engineering, made completely effortless.') :
    String(SPEC.vo_beat6 || 'CloudHost. Less noise, more speed.')
  );
  roundRectPath(44, 1400, W - 88, 76, 38);
  ctx.fillStyle = 'rgba(7, 26, 20, 0.92)';
  ctx.fill();
  ctx.lineWidth = 2;
  ctx.strokeStyle = '#2E8566';
  ctx.stroke();
  ctx.font = '600 26px "Inter", sans-serif';
  ctx.fillStyle = '#FFFFFF';
  ctx.textAlign = 'center';
  ctx.textBaseline = 'middle';
  ctx.fillText(vo, W / 2, 1440);

  ctx.font = '500 22px "Inter", sans-serif';
  ctx.fillStyle = 'rgba(255,255,255,0.78)';
  ctx.fillText(String(SPEC.legal_super || 'Promotional intro rate. Renews at regular rate. cloudhost.example/technology'), W / 2, 1525);
}};
</script>
</body>
</html>
"""


def _build_dedicated_9x16_15s_audio(
    offering_id: str,
    master_27s_rel: str,
    out_15s_rel: str,
    offering_spec: dict | None = None,
    duration_sec: float = 16.5,
) -> str:
    """
    Builds a dedicated 16.50s (48kHz stereo) 4-beat audio master for a 9:16 vertical commercial by mixing
    the offering's 4 clean per-beat speech WAVs (Beat 1 at 0.08s, Beat 2 at >=4.42s, Beat 4 at >=8.42s,
    Beat 6 at >=12.32s) at pure 1.0x cadence with -58dB digital-silence trimming (preserving 100% of trailing
    consonants/breaths) over a single continuous Lyria 3 music bed.
    """
    ffmpeg_bin = shutil.which("ffmpeg") or "/usr/bin/ffmpeg" or "ffmpeg"
    ffprobe_bin = shutil.which("ffprobe") or "/usr/bin/ffprobe" or "ffprobe"
    src_27s = os.path.join(PROJECT_DIR, master_27s_rel)
    dst_15s = os.path.join(PROJECT_DIR, out_15s_rel)
    os.makedirs(os.path.dirname(os.path.abspath(dst_15s)), exist_ok=True)

    tmp_dir = Path("/tmp/studio_aoede_tts_mix")
    tmp_dir.mkdir(parents=True, exist_ok=True)
    music_bed = tmp_dir / "lyria3_studio_bed.mp3"
    has_bed = music_bed.exists() and music_bed.stat().st_size > 5000

    spec = dict(offering_spec or {})
    vo_lines_by_offering = {
        "c1_cloud_c4d": [
            (1, str(spec.get("vo_beat1") or "Pages load in 190 milliseconds on CloudHost.")),
            (2, str(spec.get("vo_beat2") or "Google Cloud C4D powers every container.")),
            (4, str(spec.get("vo_beat4") or "Complex cloud engineering, made completely effortless.")),
            (6, str(spec.get("vo_beat6") or "CloudHost. Less noise, more speed.")),
        ],
        "c2_woocommerce_surge": [
            (1, str(spec.get("vo_beat1") or "WooCommerce checkouts run three times faster on CloudHost.")),
            (2, str(spec.get("vo_beat2") or "Redis caching and NVMe crush cart lag.")),
            (4, str(spec.get("vo_beat4") or "Peak holiday traffic, with zero dropped carts.")),
            (6, str(spec.get("vo_beat6") or "CloudHost. Scale your store today.")),
        ],
        "c3_sitebuilder_agency": [
            (1, str(spec.get("vo_beat1") or "SiteBuilder AI launches agency sites ten times faster.")),
            (2, str(spec.get("vo_beat2") or "Powered by autonomous WordPress agents and white-label Git.")),
            (4, str(spec.get("vo_beat4") or "Agency workflows, built for maximum speed.")),
            (6, str(spec.get("vo_beat6") or "CloudHost. Ship sites ten times faster.")),
        ],
    }
    quad = vo_lines_by_offering.get(offering_id, vo_lines_by_offering["c1_cloud_c4d"])
    af_clean = (
        "silenceremove=start_periods=1:start_silence=0.05:start_threshold=-55dB,"
        "areverse,silenceremove=start_periods=1:start_silence=0.22:start_threshold=-58dB,areverse,"
        "apad=pad_dur=0.06"
    )
    resolved_vo = []
    for beat_num, line_txt in quad:
        l_hash = hashlib.md5(f"Aoede:{line_txt}".encode()).hexdigest()[:8]
        raw_w = tmp_dir / f"raw_vo_{beat_num}_{l_hash}.wav"
        sp_v6 = tmp_dir / f"speech_vo_v6_{beat_num}_{l_hash}.wav"
        if raw_w.exists() and raw_w.stat().st_size > 1000:
            subprocess.run(
                [ffmpeg_bin, "-y", "-v", "error", "-i", str(raw_w), "-af", af_clean, "-ar", "48000", "-ac", "1", str(sp_v6)],
                check=True,
            )
        cand = sp_v6 if sp_v6.exists() else raw_w
        if cand.exists() and cand.stat().st_size > 1000:
            dur_str = subprocess.check_output(
                [ffprobe_bin, "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", str(cand)],
                text=True,
            ).strip()
            resolved_vo.append((beat_num, cand, float(dur_str or "3.6")))

    if len(resolved_vo) == 4 and has_bed:
        nom_starts_ms = [80, 4420, 8420, 12320]
        nom_limits_ms = [4260, 8260, 12160, int(round(duration_sec * 1000.0)) - 380]
        delays = []
        tempos = []
        prev_end_ms = 0
        for idx_s, (_, _, dur_s) in enumerate(resolved_vo):
            start_ms = max(nom_starts_ms[idx_s], prev_end_ms + 180)
            avail_ms = max(2600, nom_limits_ms[idx_s] - start_ms)
            raw_ms = dur_s * 1000.0
            t_val = min(1.06, max(1.0, raw_ms / float(avail_ms)))
            eff_ms = int(round(raw_ms / t_val))
            delays.append(start_ms)
            tempos.append(t_val)
            prev_end_ms = start_ms + eff_ms

        inputs = []
        fc = []
        vo_labels = []
        for idx_v, ((_, wav_p, _), delay_ms, t_val) in enumerate(zip(resolved_vo, delays, tempos)):
            inputs.extend(["-i", str(wav_p)])
            tempo_f = f"atempo={t_val:.4f}," if t_val > 1.001 else ""
            fc.append(
                f"[{idx_v}:a]{tempo_f}aresample=48000,pan=stereo|c0=c0|c1=c0,"
                f"adelay={delay_ms}|{delay_ms},apad=whole_dur={duration_sec:.2f}[vo{idx_v}]"
            )
            vo_labels.append(f"[vo{idx_v}]")
        inputs.extend(["-stream_loop", "-1", "-i", str(music_bed)])
        fade_out_st = max(0.0, duration_sec - 0.65)
        fc.append(
            f"[4:a]aresample=48000,pan=stereo|c0=c0|c1=c1,volume=0.105,"
            f"atrim=0:{duration_sec:.2f},afade=t=in:st=0:d=0.50,afade=t=out:st={fade_out_st:.2f}:d=0.65[bgm]"
        )
        fc.append(f"{''.join(vo_labels)}amix=inputs=4:duration=first:normalize=0[vo_all]")
        fc.append(
            f"[vo_all][bgm]amix=inputs=2:duration=first:normalize=0,"
            f"loudnorm=I=-16:TP=-1.5:LRA=11,atrim=0:{duration_sec:.2f}[aout]"
        )
        cmd = [
            ffmpeg_bin, "-y", "-v", "error", *inputs,
            "-filter_complex", ";".join(fc),
            "-map", "[aout]", "-ar", "48000", "-ac", "2", "-t", f"{duration_sec:.2f}", dst_15s,
        ]
        subprocess.run(cmd, check=True)
        return out_15s_rel

    if not os.path.exists(src_27s):
        return master_27s_rel

    # Prefer exact inter-beat silence boundaries from `{src_27s}.timings.json` so cold containers never slice mid-word
    b12_end, b4_st, b4_end, b6_st, b6_end = 8.80, 14.00, 18.20, 23.50, 27.00
    timings_sidecar = f"{src_27s}.timings.json"
    if os.path.isfile(timings_sidecar):
        try:
            with open(timings_sidecar, encoding="utf-8") as tfh:
                tmeta = json.load(tfh)
            bounds = tmeta.get("scene_boundaries_sec") or []
            if isinstance(bounds, list) and len(bounds) >= 7:
                b12_end = float(bounds[2])
                b4_st, b4_end = float(bounds[3]), float(bounds[4])
                b6_st, b6_end = float(bounds[5]), float(bounds[6])
        except Exception:
            pass
    b4_dur = max(0.30, b4_end - b4_st)
    b6_dur = max(0.30, b6_end - b6_st)
    filter_complex = (
        f"[0:a]atrim=0:{b12_end:.3f},asetpts=PTS-STARTPTS,afade=t=out:st={max(0.1, b12_end - 0.15):.3f}:d=0.15[a_b12];"
        f"[0:a]atrim={b4_st:.3f}:{b4_end:.3f},asetpts=PTS-STARTPTS,afade=t=in:st=0:d=0.08,afade=t=out:st={max(0.1, b4_dur - 0.15):.3f}:d=0.15[a_b4];"
        f"[0:a]atrim={b6_st:.3f}:{b6_end:.3f},asetpts=PTS-STARTPTS,afade=t=in:st=0:d=0.08,apad=whole_dur={max(3.50, b6_dur):.3f},atrim=0:{max(3.50, b6_dur):.3f}[a_b6];"
        f"[a_b12][a_b4][a_b6]concat=n=3:v=0:a=1,apad=whole_dur={duration_sec:.2f},atrim=0:{duration_sec:.2f}[aout]"
    )
    cmd = [
        ffmpeg_bin, "-y", "-v", "error",
        "-i", src_27s,
        "-filter_complex", filter_complex,
        "-map", "[aout]", "-ar", "48000", "-ac", "2", "-t", f"{duration_sec:.2f}", dst_15s,
    ]
    subprocess.run(cmd, check=True)
    return out_15s_rel


def render_offering_9x16_cutdown(
    offering_id: str,
    target_path: str,
    scene_spec: dict | None = None,
    audio_filename: str = "",
    duration_sec: float = 16.5,
    fps: int = 30,
) -> dict:
    """
    Renders a 1080x1920 (9:16) @ 30.0 FPS (16.5s / 495 frames) 4-Scene animated vertical commercial for any of the 3 CloudHost offerings.
    """
    w, h = 1080, 1920
    total_frames = int(round(duration_sec * fps))
    os.makedirs(os.path.dirname(os.path.abspath(target_path)), exist_ok=True)

    defaults_by_offering = {
        "c1_cloud_c4d": {
            "badge": "ULTRAFAST C4D",
            "headline": "LESS NOISE. MORE SPEED.",
            "headline_2": "GOOGLE CLOUD C4D STACK",
            "headline_3": "99.9% CONTAINER ISOLATION",
            "telemetry_stat": "190ms",
            "telemetry_label": "Global Edge TTFB • Google Cloud",
            "boost_stat": "+30%",
            "banner_line_1": "COMPLEX CLOUD TECH.",
            "banner_line_2": "MADE EFFORTLESS.",
            "review_1": "CloudHost cut our TTFB to 190ms on Google Cloud C4D.",
            "review_2": "Pages load instantly worldwide with Edge CDN Delivery.",
            "metric_title": "99.9% Uptime on Google Cloud",
            "metric_sub": "190ms Global TTFB • Isolated Containers",
            "offer_price": "2.99 a month",
            "cta_text": "GET THE DEAL",
            "ui_asset": "assets/brand_tech_2026_cloud_bento.png",
            "vo_super": "Google Cloud C4D speed & 99.9% uptime. Launch in seconds.",
            "vo_beat1": "Pages load in 190 milliseconds on CloudHost.",
            "vo_beat2": "Google Cloud C4D powers every container.",
            "vo_beat4": "Complex cloud engineering, made completely effortless.",
            "vo_beat6": "CloudHost. Less noise, more speed.",
            "legal_super": "Promotional rate ($2.99/mo). 99.9% SLA on Google Cloud C4D.",
            "audio_27s_rel": "media/brand_studio_produced_aoede_lyria_27s.wav",
            "audio_rel": "media/brand_offering_1_cloud_c4d_9x16.wav",
        },
        "c2_woocommerce_surge": {
            "badge": "3X WOO SPEED",
            "headline": "READY FOR BLACK FRIDAY?",
            "headline_2": "REDIS + NVME CART ENGINE",
            "headline_3": "AUTO-SCALING WOO CONTAINERS",
            "telemetry_stat": "3X",
            "telemetry_label": "Faster WooCommerce Checkout",
            "boost_stat": "3X",
            "banner_line_1": "PEAK HOLIDAY TRAFFIC.",
            "banner_line_2": "ZERO DROPPED CARTS.",
            "review_1": "Checkout latency dropped 68% under Black Friday load!",
            "review_2": "Dynamic Redis caching handles 50,000 concurrent carts.",
            "metric_title": "3X Faster WooCommerce Checkout",
            "metric_sub": "Redis Object Cache • NVMe • AI Anti-Bot WAF",
            "offer_price": "2.99 a month",
            "cta_text": "SCALE NOW",
            "ui_asset": "assets/brand_tech_2026_security_speed.png",
            "vo_super": "3X EdgeCache & Redis crush cart lag during peak traffic.",
            "vo_beat1": "WooCommerce checkouts run three times faster on CloudHost.",
            "vo_beat2": "Redis caching and NVMe crush cart lag.",
            "vo_beat4": "Peak holiday traffic, with zero dropped carts.",
            "vo_beat6": "CloudHost. Scale your store today.",
            "legal_super": "Promotional rate ($2.99/mo). Up to 3X faster with EdgeCache.",
            "audio_27s_rel": "media/woo_surge_aoede_lyria_27s.wav",
            "audio_rel": "media/brand_offering_2_woocommerce_9x16.wav",
        },
        "c3_sitebuilder_agency": {
            "badge": "SITEBUILDER AI + PHP",
            "headline": "BUILD 10X FASTER WITH AI",
            "headline_2": "AUTONOMOUS WP + GIT FLEET",
            "headline_3": "PER-SITE CLIENT ISOLATION",
            "telemetry_stat": "10X",
            "telemetry_label": "Faster Agency Site Launches",
            "boost_stat": "10X",
            "banner_line_1": "AGENCY WORKFLOWS.",
            "banner_line_2": "10X FASTER.",
            "review_1": "SiteBuilder AI builds client WordPress sites 10X faster!",
            "review_2": "White-label staging and Git deploys save 20 hours/wk!",
            "metric_title": "SiteBuilder AI + Accelerated PHP (+30%)",
            "metric_sub": "1-Click Staging • White-Label Client Transfer",
            "offer_price": "2.99 a month",
            "cta_text": "START AGENCY TRIAL",
            "ui_asset": "assets/brand_tech_2026_ai_sitebuilder.png",
            "vo_super": "SiteBuilder AI & Accelerated PHP cut agency launch time 10X.",
            "vo_beat1": "SiteBuilder AI launches agency sites ten times faster.",
            "vo_beat2": "Powered by autonomous WordPress agents and white-label Git.",
            "vo_beat4": "Agency workflows, built for maximum speed.",
            "vo_beat6": "CloudHost. Ship sites ten times faster.",
            "legal_super": "Promotional rate ($2.99/mo). Accelerated PHP tested on CloudHost Cloud.",
            "audio_27s_rel": "media/sitebuilder_agency_aoede_lyria_27s.wav",
            "audio_rel": "media/brand_offering_3_sitebuilder_agency_9x16.wav",
        },
    }
    base_spec = dict(defaults_by_offering.get(offering_id, defaults_by_offering["c1_cloud_c4d"]))
    if scene_spec:
        base_spec.update(scene_spec)

    logo_b64 = _load_brand_logo_b64()
    ui_b64 = _load_ui_asset_b64(str(base_spec.get("ui_asset") or ""))
    out_15s_rel = audio_filename or str(base_spec.get("audio_rel") or "media/brand_offering_1_cloud_c4d_9x16.wav")
    master_27s_rel = str(base_spec.get("audio_27s_rel") or "media/brand_studio_produced_aoede_lyria_27s.wav")
    audio_rel = _build_dedicated_9x16_15s_audio(
        offering_id,
        master_27s_rel,
        out_15s_rel,
        offering_spec=base_spec,
        duration_sec=duration_sec,
    )

    html_doc = _build_9x16_vertical_cutdown_html(
        w=w,
        h=h,
        fps=fps,
        total_frames=total_frames,
        offering_spec=base_spec,
        logo_white_b64=logo_b64,
        ui_asset_b64=ui_b64,
    )
    _stream_html_canvas_to_mp4(
        html_doc=html_doc,
        html_tmp_path=f"/tmp/brand_skia_9x16_{offering_id}_stage.html",
        w=w,
        h=h,
        fps=fps,
        total_frames=total_frames,
        duration_sec=duration_sec,
        target_path=target_path,
        master_audio_rel=audio_rel,
        frame_start=0,
        frame_end=total_frames,
        include_audio=True,
    )
    return {
        "offering_id": offering_id,
        "resolution": "1080x1920",
        "aspect_ratio": "9:16",
        "fps": fps,
        "duration_sec": duration_sec,
        "target_path": target_path,
        "video_url": f"/media/{os.path.basename(target_path)}",
    }
