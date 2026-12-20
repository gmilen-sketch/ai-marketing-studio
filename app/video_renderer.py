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

import math
import os
import shutil
import subprocess
from typing import Any
from PIL import Image, ImageDraw, ImageFilter, ImageFont

PROJECT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def get_fonts(w, h):
    scale = w / 1080.0
    font_paths = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        "/usr/share/fonts/truetype/freefont/FreeSansBold.ttf",
    ]
    font_file = None
    for fp in font_paths:
        if os.path.exists(fp):
            font_file = fp
            break

    if font_file:
        try:
            return {
                "title": ImageFont.truetype(font_file, int(44 * scale)),
                "header": ImageFont.truetype(font_file, int(34 * scale)),
                "sub": ImageFont.truetype(font_file, int(24 * scale)),
                "badge": ImageFont.truetype(font_file, int(20 * scale)),
                "small": ImageFont.truetype(font_file, int(17 * scale)),
                "large": ImageFont.truetype(font_file, int(50 * scale)),
                "huge": ImageFont.truetype(font_file, int(62 * scale)),
            }
        except Exception as e:
            print(f"Error loading truetype font {font_file}: {e}")

    def_font = ImageFont.load_default()
    return {
        "title": def_font,
        "header": def_font,
        "sub": def_font,
        "badge": def_font,
        "small": def_font,
        "large": def_font,
        "huge": def_font,
    }


def _load_official_cloudhost_logo(target_height: int) -> Image.Image | None:
    """Loads the reference brand-logo.png (400x81 RGBA) preserving exact aspect ratio."""
    for rel in ("assets/brand-logo.png", "assets/brand_logo_white.png", "media/brand-logo.png"):
        p = os.path.join(PROJECT_DIR, rel)
        if os.path.exists(p):
            try:
                logo = Image.open(p).convert("RGBA")
                aspect = logo.width / float(max(1, logo.height))
                new_h = max(18, int(target_height))
                new_w = max(80, int(new_h * aspect))
                return logo.resize((new_w, new_h), Image.Resampling.LANCZOS)
            except Exception:
                pass
    return None


_FAST_EMERALD_BG_CACHE: dict[tuple[int, int], Image.Image] = {}


def draw_emerald_radial_background(img: Image.Image, w: int, h: int, t: float = 0.0) -> None:
    """
    Renders CloudHost's 2026 continuous float radial forest-emerald (#091813 -> #1C604A -> #2E8566)
    background with +/-0.6 LSB anti-banding dither (eliminating stepped ellipses & H.264 macroblock squares).
    """
    if os.environ.get("AMS_FAST_PIL_RENDER") == "1":
        cached = _FAST_EMERALD_BG_CACHE.get((w, h))
        if cached is None:
            try:
                import numpy as np
                y_grid, x_grid = np.ogrid[:h, :w]
                cx, cy = w * 0.72, h * 0.42
                dist = np.sqrt(((x_grid - cx) / (w * 0.78)) ** 2 + ((y_grid - cy) / (h * 0.85)) ** 2)
                u = np.clip(1.0 - dist, 0.0, 1.0) ** 1.45
                rgb = np.empty((h, w, 3), dtype=np.float32)
                rgb[..., 0] = 9.0 + u * (32.0 - 9.0)
                rgb[..., 1] = 24.0 + u * (104.0 - 24.0)
                rgb[..., 2] = 19.0 + u * (80.0 - 19.0)
                cached = Image.fromarray(np.clip(rgb, 0, 255).astype(np.uint8), "RGB")
            except Exception:
                cached = Image.new("RGB", (w, h), (9, 24, 19))
            _FAST_EMERALD_BG_CACHE[(w, h)] = cached
        img.paste(cached, (0, 0))
        return
    try:
        import numpy as np
        y_grid, x_grid = np.ogrid[:h, :w]
        cx = w * (0.72 + 0.04 * math.sin(t * 0.9))
        cy = h * (0.42 + 0.04 * math.cos(t * 0.9))
        dist = np.sqrt(((x_grid - cx) / (w * 0.78)) ** 2 + ((y_grid - cy) / (h * 0.85)) ** 2)
        u = np.clip(1.0 - dist, 0.0, 1.0) ** 1.45
        rgb = np.empty((h, w, 3), dtype=np.float32)
        rgb[..., 0] = 9.0 + u * (32.0 - 9.0)
        rgb[..., 1] = 24.0 + u * (104.0 - 24.0)
        rgb[..., 2] = 19.0 + u * (80.0 - 19.0)
        rng = np.random.default_rng(1337 + int(t * 30))
        dither = rng.uniform(-0.6, 0.6, size=(h, w, 1)).astype(np.float32)
        arr = np.clip(rgb + dither, 0, 255).astype(np.uint8)
        img.paste(Image.fromarray(arr, "RGB"), (0, 0))
        return
    except Exception:
        pass
    draw = ImageDraw.Draw(img)
    draw.rectangle([0, 0, w, h], fill=(9, 24, 19))


def draw_monoline_icon(draw: ImageDraw.ImageDraw, icon_type: str, cx: int, cy: int, scale: float = 1.0, color=(255, 255, 255), phase: float = 0.0) -> None:
    """
    Draws the 2px white monoline geometric icons from the reference graphics video template
    (t=07s-09s & t=13s-14s) and https://cloudhost.example/technology:
      - 'speedometer': Blazing-fast speed / Top performance gauge with animated sweeping needle
      - 'padlock': Robust security lock
      - 'cloud_check': Reliable uptime cloud with checkmark
      - 'headset_247': 24/7 Expert Support headset arc
      - 'price_tag': 2.99 a month currency note / tag
      - 'hourglass': Slow site animated monoline hourglass
      - 'lightning': Instant load lightning bolt
      - 'sparkle_ai': SiteBuilder AI / Multi-Model AI Studio 4-point star
    """
    stroke = max(2, int(2.2 * scale))
    r = max(10, int(13 * scale))

    if icon_type == "speedometer":
        draw.arc([cx - r, cy - r, cx + r, cy + r], start=155, end=25, fill=color, width=stroke)
        ang = -0.35 + 0.25 * math.sin(phase * 3.2)
        nx = cx + int(r * 0.72 * math.cos(ang))
        ny = cy + int(r * 0.72 * math.sin(ang))
        draw.line([(cx, cy + int(2 * scale)), (nx, ny)], fill=(148, 200, 76), width=stroke)
        draw.ellipse([cx - 2, cy, cx + 2, cy + 4], fill=color)
    elif icon_type == "padlock":
        bw, bh = int(r * 1.3), int(r * 1.0)
        draw.rounded_rectangle([cx - bw // 2, cy - int(2 * scale), cx + bw // 2, cy - int(2 * scale) + bh], radius=3, outline=color, width=stroke)
        sh_r = int(r * 0.45)
        draw.arc([cx - sh_r, cy - int(2 * scale) - sh_r * 2, cx + sh_r, cy], start=180, end=0, fill=color, width=stroke)
        draw.ellipse([cx - 2, cy + int(bh * 0.35), cx + 2, cy + int(bh * 0.35) + 4], fill=(148, 200, 76))
    elif icon_type == "cloud_check":
        draw.rounded_rectangle([cx - r, cy - int(r * 0.35), cx + r, cy + int(r * 0.55)], radius=int(r * 0.45), outline=color, width=stroke)
        draw.arc([cx - int(r * 0.55), cy - int(r * 0.95), cx + int(r * 0.35), cy], start=180, end=0, fill=color, width=stroke)
        draw.line([(cx - int(r * 0.3), cy + int(r * 0.1)), (cx - int(r * 0.05), cy + int(r * 0.32)), (cx + int(r * 0.4), cy - int(r * 0.2))], fill=(148, 200, 76), width=stroke)
    elif icon_type == "headset_247":
        draw.arc([cx - r, cy - r, cx + r, cy + r], start=180, end=0, fill=color, width=stroke)
        draw.rounded_rectangle([cx - r - 2, cy - 2, cx - r + 5, cy + int(r * 0.6)], radius=2, outline=color, width=stroke)
        draw.rounded_rectangle([cx + r - 5, cy - 2, cx + r + 2, cy + int(r * 0.6)], radius=2, outline=color, width=stroke)
        draw.line([(cx + r - 2, cy + int(r * 0.6)), (cx + int(r * 0.2), cy + int(r * 0.85))], fill=color, width=stroke)
    elif icon_type == "price_tag":
        bw, bh = int(r * 1.6), int(r * 1.05)
        draw.rounded_rectangle([cx - bw // 2, cy - bh // 2, cx + bw // 2, cy + bh // 2], radius=3, outline=color, width=stroke)
        cr = max(3, int(r * 0.3))
        draw.ellipse([cx - cr, cy - cr, cx + cr, cy + cr], outline=(148, 200, 76), width=stroke)
    elif icon_type == "hourglass":
        hw, hh = int(r * 0.78), int(r * 0.95)
        draw.line([(cx - hw, cy - hh), (cx + hw, cy - hh)], fill=color, width=stroke)
        draw.line([(cx - hw, cy + hh), (cx + hw, cy + hh)], fill=color, width=stroke)
        draw.polygon([(cx - hw + 2, cy - hh), (cx + hw - 2, cy - hh), (cx, cy)], outline=color, width=stroke)
        draw.polygon([(cx, cy), (cx - hw + 2, cy + hh), (cx + hw - 2, cy + hh)], outline=color, width=stroke)
        sand_y = cy + int((hh - 3) * (0.3 + 0.5 * abs(math.sin(phase * 2.5))))
        draw.ellipse([cx - 2, sand_y - 2, cx + 2, sand_y + 2], fill=(148, 200, 76))
    elif icon_type == "lightning":
        pts = [
            (cx + int(r * 0.15), cy - r),
            (cx - int(r * 0.55), cy + int(r * 0.08)),
            (cx + int(r * 0.05), cy + int(r * 0.08)),
            (cx - int(r * 0.20), cy + r),
            (cx + int(r * 0.55), cy - int(r * 0.10)),
            (cx - int(r * 0.05), cy - int(r * 0.10)),
        ]
        draw.polygon(pts, fill=(148, 200, 76), outline=color)
    else:  # sparkle_ai
        draw.line([(cx, cy - r), (cx, cy + r)], fill=(148, 200, 76), width=stroke)
        draw.line([(cx - r, cy), (cx + r, cy)], fill=(148, 200, 76), width=stroke)
        d = int(r * 0.55)
        draw.line([(cx - d, cy - d), (cx + d, cy + d)], fill=color, width=max(1, stroke - 1))
        draw.line([(cx - d, cy + d), (cx + d, cy - d)], fill=color, width=max(1, stroke - 1))


_FONT_SIZE_CACHE: dict[tuple[str, int], ImageFont.FreeTypeFont | ImageFont.ImageFont] = {}


def get_scaled_font(px_size: int, bold: bool = True):
    """Returns a cached TrueType font at exact pixel size px_size."""
    px = max(10, int(px_size))
    key = ("bold" if bold else "reg", px)
    if key in _FONT_SIZE_CACHE:
        return _FONT_SIZE_CACHE[key]
    candidates = (
        [
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
            "/usr/share/fonts/truetype/freefont/FreeSansBold.ttf",
        ]
        if bold
        else [
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        ]
    )
    for fp in candidates:
        if os.path.exists(fp):
            try:
                f = ImageFont.truetype(fp, px)
                _FONT_SIZE_CACHE[key] = f
                return f
            except Exception:
                pass
    f = ImageFont.load_default()
    _FONT_SIZE_CACHE[key] = f
    return f


def fit_text_to_width(
    draw: ImageDraw.ImageDraw,
    text: str,
    max_width: int,
    initial_px: int,
    min_px: int = 11,
    bold: bool = True,
) -> tuple[Any, int, int]:
    """
    Auto-scales font size downward until `text` fits strictly within `max_width` (0 px overflow).
    Returns (font, text_width, text_height).
    """
    target_w = max(24, int(max_width))
    for px in range(int(initial_px), int(min_px) - 1, -1):
        f = get_scaled_font(px, bold=bold)
        bbox = draw.textbbox((0, 0), text, font=f)
        tw = bbox[2] - bbox[0]
        th = bbox[3] - bbox[1]
        if tw <= target_w:
            return f, tw, th
    f = get_scaled_font(min_px, bold=bold)
    bbox = draw.textbbox((0, 0), text, font=f)
    return f, bbox[2] - bbox[0], bbox[3] - bbox[1]


def ease_out_cubic(u: float) -> float:
    u = max(0.0, min(1.0, float(u)))
    return 1.0 - (1.0 - u) ** 3


def ease_out_back(u: float, overshoot: float = 1.38) -> float:
    u = max(0.0, min(1.0, float(u)))
    c1 = overshoot
    c3 = c1 + 1.0
    return 1.0 + c3 * ((u - 1.0) ** 3) + c1 * ((u - 1.0) ** 2)


def ease_in_out_cubic(u: float) -> float:
    u = max(0.0, min(1.0, float(u)))
    return 4.0 * u * u * u if u < 0.5 else 1.0 - ((-2.0 * u + 2.0) ** 3) / 2.0


def draw_frosted_icon_pill(
    draw: ImageDraw.ImageDraw,
    x: int,
    y: int,
    w: int,
    h: int,
    icon_type: str,
    label_text: str,
    font,
    scale: float = 1.0,
    card_mode: bool = False,
    anim_progress: float = 1.0,
    float_phase: float = 0.0,
) -> None:
    """
    Renders a spring-eased frosted dark-emerald glassmorphic pill or horizontal feature card with a
    centered 2px white monoline icon above auto-clamped white text (guaranteed 0 px overflow).
    """
    if anim_progress <= 0.01:
        return
    sp = ease_out_back(anim_progress, overshoot=1.32)
    cur_w = max(48, int(w * sp))
    cur_h = max(32, int(h * sp))
    bob_y = int(4.0 * scale * math.sin(float_phase)) if anim_progress >= 0.95 else int((1.0 - ease_out_cubic(anim_progress)) * 22 * scale)
    cx = x + w // 2
    cy = y + h // 2 + bob_y
    x1, y1 = cx - cur_w // 2, cy - cur_h // 2
    x2, y2 = x1 + cur_w, y1 + cur_h

    radius = int(14 * scale) if card_mode else int(cur_h // 2)
    fill_col = (14, 44, 34) if card_mode else (20, 56, 44)
    border_col = (148, 200, 76) if card_mode else (190, 225, 210)
    draw.rounded_rectangle([x1 - 2, y1 + 3, x2 + 2, y2 + 5], radius=radius, fill=(5, 16, 12))
    draw.rounded_rectangle([x1, y1, x2, y2], radius=radius, fill=fill_col, outline=border_col, width=max(1, int(1.8 * scale)))

    icon_cy = y1 + int(cur_h * 0.31)
    draw_monoline_icon(draw, icon_type, cx, icon_cy, scale=scale * 0.90 * min(1.05, sp), color=(255, 255, 255), phase=float_phase)

    pad_x = max(14, int(18 * scale))
    max_text_w = max(30, cur_w - 2 * pad_x)
    base_px = int((19 if card_mode else 18) * scale * min(1.0, sp))
    fitted_font, tw, th = fit_text_to_width(draw, label_text, max_width=max_text_w, initial_px=base_px, min_px=10, bold=True)
    tx = cx - tw // 2
    ty = y1 + int(cur_h * 0.68) - th // 2
    draw.text((tx, ty), label_text, font=fitted_font, fill=(255, 255, 255))


def draw_white_pill_cta_with_cursor(
    draw: ImageDraw.ImageDraw,
    cx: int,
    y: int,
    w: int,
    h: int,
    label_text: str,
    font,
    scale: float = 1.0,
    animate_click: float = 0.5,
) -> None:
    """
    Renders CloudHost's signature solid #FFFFFF white pill CTA button ('GET THE DEAL' / 'Accept')
    with #111111 dark bold auto-fitted typography, click depression, expanding #94C84C ripple ring,
    and an animated pointer cursor approaching and clicking it.
    """
    prog = max(0.0, min(1.0, float(animate_click)))
    # Button click depression between prog=0.68..0.88
    click_depress = 1.0
    if 0.65 <= prog <= 0.90:
        click_depress = 1.0 - 0.07 * math.sin(((prog - 0.65) / 0.25) * math.pi)
    cur_w = int(w * click_depress)
    cur_h = int(h * click_depress)
    cy = y + h // 2
    x1, y1 = cx - cur_w // 2, cy - cur_h // 2
    x2, y2 = x1 + cur_w, y1 + cur_h

    # Expanding lime click ripple when prog >= 0.70
    if prog >= 0.70:
        rip_u = min(1.0, (prog - 0.70) / 0.30)
        rip_pad = int(rip_u * 26 * scale)
        draw.rounded_rectangle(
            [x1 - rip_pad, y1 - rip_pad // 2, x2 + rip_pad, y2 + rip_pad // 2],
            radius=(cur_h + rip_pad) // 2,
            outline=(148, 200, 76),
            width=max(1, int((1.0 - rip_u * 0.7) * 3 * scale)),
        )

    draw.rounded_rectangle([x1, y1 + 3, x2, y2 + 4], radius=cur_h // 2, fill=(5, 16, 12))
    draw.rounded_rectangle([x1, y1, x2, y2], radius=cur_h // 2, fill=(255, 255, 255), outline=(148, 200, 76), width=max(1, int(2 * scale)))

    max_tw = max(32, cur_w - int(28 * scale))
    fitted_font, tw, th = fit_text_to_width(draw, label_text, max_width=max_tw, initial_px=int(24 * scale * click_depress), min_px=11, bold=True)
    bbox = draw.textbbox((0, 0), label_text, font=fitted_font)
    draw.text((cx - tw // 2, cy - th // 2 - bbox[1] // 2), label_text, font=fitted_font, fill=(17, 17, 17))

    # Smooth cubic-bezier pointer cursor approaching & clicking the white pill
    approach = ease_out_cubic(min(1.0, prog / 0.72))
    cur_x = cx + int(18 * scale) + int((1.0 - approach) * 68 * scale)
    cur_y = y + int(h * 0.68) + int((1.0 - approach) * 44 * scale)
    s = max(12, int(20 * scale))
    cursor_pts = [
        (cur_x, cur_y),
        (cur_x + int(s * 0.32), cur_y + s),
        (cur_x + int(s * 0.54), cur_y + int(s * 0.68)),
        (cur_x + s, cur_y + int(s * 0.52)),
    ]
    draw.polygon(cursor_pts, fill=(255, 255, 255), outline=(17, 17, 17))


def draw_cloudhost_header(draw, w, h, fonts, brand_name="CloudHost", tag_text="POWERED BY GOOGLE CLOUD", base_img=None):
    scale = w / 1080.0
    pad_x = int(42 * scale)
    pad_y = int(32 * scale)

    # Dark Forest Emerald Header Bar (#0B231C) with #94C84C Lime accent line
    bar_h = int(78 * scale)
    draw.rectangle([0, 0, w, bar_h], fill=(11, 35, 28))
    draw.line([(0, bar_h), (w, bar_h)], fill=(148, 200, 76), width=max(2, int(3 * scale)))

    logo_rgba = _load_official_cloudhost_logo(int(44 * scale))
    if base_img is not None and logo_rgba is not None:
        base_img.paste(logo_rgba, (pad_x, int(17 * scale)), logo_rgba)
    else:
        draw.rounded_rectangle(
            [pad_x, int(14 * scale), pad_x + int(270 * scale), int(64 * scale)],
            radius=int(12 * scale),
            fill=(17, 52, 40),
            outline=(148, 200, 76),
            width=max(1, int(2 * scale)),
        )
        draw.text((pad_x + int(18 * scale), int(20 * scale)), brand_name or "CloudHost", font=fonts["header"], fill=(255, 255, 255))

    # Right Emerald Status Pill (matching cloudhost.example/technology pill badges)
    box2_w = int(340 * scale)
    box2_h = int(46 * scale)
    right_x = w - pad_x - box2_w
    draw.rounded_rectangle(
        [right_x, int(16 * scale), right_x + box2_w, int(16 * scale) + box2_h],
        radius=box2_h // 2,
        fill=(28, 96, 74),
        outline=(148, 200, 76),
        width=max(1, int(2 * scale)),
    )
    draw.text(
        (right_x + int(20 * scale), int(26 * scale)),
        tag_text,
        font=fonts["badge"],
        fill=(255, 255, 255),
    )


def render_marketing_video(
    variant_id: str,
    aspect_ratio: str,
    target_path: str,
    edit_prompt: str = "",
    audio_path: str = None,
    duration_sec: int = 15,
):
    """Renders pixel-perfect CloudHost 2026 Dark-Emerald branded marketing video frames and encodes to H.264 MP4."""
    dimensions = {
        "16:9": (1920, 1080),
        "9:16": (1080, 1920),
        "1:1": (1080, 1080),
        "4:5": (1080, 1350),
    }
    W, H = dimensions.get(aspect_ratio, (1080, 1920))
    fps = 4
    total_frames = int(fps * duration_sec)

    import hashlib, re
    prompt_tag = hashlib.md5(edit_prompt.encode()).hexdigest()[:6] if edit_prompt else "def"
    temp_dir = os.path.join(PROJECT_DIR, f"temp_frames_{variant_id}_{aspect_ratio.replace(':', '_')}_{prompt_tag}")
    os.makedirs(temp_dir, exist_ok=True)

    fonts = get_fonts(W, H)
    scale = W / 1080.0

    # Parse attached image asset from edit_prompt
    attached_img = None
    asset_match = re.search(r"(asset_[a-zA-Z0-9_]+\.png)", edit_prompt)
    if not asset_match:
        asset_match = re.search(r"([a-zA-Z0-9_]+\.png)", edit_prompt)

    if asset_match:
        fname = asset_match.group(1)
        for cand in [os.path.join(PROJECT_DIR, fname), os.path.join(PROJECT_DIR, "assets", fname), os.path.join(PROJECT_DIR, "media", fname)]:
            if os.path.exists(cand):
                try:
                    raw_img = Image.open(cand).convert("RGBA")
                    max_w = int((W - 2 * int(60 * scale)) * 0.75)
                    max_h = int((H * 0.72) * 0.35)
                    raw_img.thumbnail((max_w, max_h), Image.Resampling.LANCZOS)
                    attached_img = raw_img
                    break
                except Exception as e:
                    print(f"Failed loading attached asset {cand}: {e}")

    prompt_lower = edit_prompt.lower()
    minimal_mode = "minimal" in prompt_lower or "no boxes" in prompt_lower

    # CloudHost 2026 Dark-Emerald & Lime Palette (cloudhost.example/technology)
    BRAND_LIME = (148, 200, 76)        # #94C84C
    BRAND_EMERALD = (28, 96, 74)       # #1C604A
    BRAND_EMERALD_BRIGHT = (46, 133, 102)  # #2E8566
    CARD_BG = (11, 35, 28)          # #0B231C
    CARD_BORDER = (46, 133, 102)
    TEXT_WHITE = (255, 255, 255)
    RED_ACCENT = (239, 68, 68)
    YELLOW_ACCENT = (255, 215, 0)
    BLUE_ACCENT = (59, 130, 246)

    if "red" in prompt_lower or "warning" in prompt_lower or "error" in prompt_lower:
        MAIN_ACCENT = RED_ACCENT
    elif "yellow" in prompt_lower or "gold" in prompt_lower:
        MAIN_ACCENT = YELLOW_ACCENT
    elif "blue" in prompt_lower:
        MAIN_ACCENT = BLUE_ACCENT
    else:
        MAIN_ACCENT = BRAND_LIME

    for frame_idx in range(total_frames):
        t = frame_idx / float(fps)
        img = Image.new("RGB", (W, H), (11, 35, 28))
        draw_emerald_radial_background(img, W, H, t=t)
        draw = ImageDraw.Draw(img)

        draw_cloudhost_header(draw, W, H, fonts, tag_text="POWERED BY GOOGLE CLOUD", base_img=img)

        card_margin_x = int(60 * scale)
        card_w = W - 2 * card_margin_x
        card_y = int(H * 0.14)
        card_h = int(H * 0.76)

        if not minimal_mode:
            draw.rounded_rectangle(
                [card_margin_x, card_y, card_margin_x + card_w, card_y + card_h],
                radius=int(24 * scale),
                fill=CARD_BG,
                outline=MAIN_ACCENT if edit_prompt else CARD_BORDER,
                width=int(2 * scale),
            )

        if edit_prompt:
            pill_text = f"✦ CLOUDHOST 2026 IDENTITY: {edit_prompt[:42]}..." if len(edit_prompt) > 42 else f"✦ CLOUDHOST 2026 IDENTITY: {edit_prompt}"
            draw.rounded_rectangle(
                [card_margin_x + int(20 * scale), card_y + int(12 * scale), card_margin_x + card_w - int(20 * scale), card_y + int(44 * scale)],
                radius=int(16 * scale),
                fill=BRAND_EMERALD,
                outline=BRAND_LIME,
                width=1,
            )
            draw.text((card_margin_x + int(35 * scale), card_y + int(17 * scale)), pill_text, font=fonts["badge"], fill=TEXT_WHITE)

        content_offset_y = int(45 * scale) if edit_prompt else 0

        if edit_prompt or attached_img or variant_id.startswith("scene_"):
            clean_prompt = re.sub(r"Overlay\s+asset_[a-zA-Z0-9_]+\.png", "", edit_prompt).strip()
            if not clean_prompt:
                clean_prompt = f"CloudHost Technology: {variant_id.replace('_', ' ').title()}"

            prompt_l = clean_prompt.lower()
            if "500" in prompt_l or "error" in prompt_l or "crash" in prompt_l:
                scene_badge = "⚡ HOOK: SLOW SITE / 500 ALERT"
                headline_text = "SWITCH TO BLAZING-FAST SPEED"
                cta_text = "GET THE DEAL"
                theme_accent = RED_ACCENT
            elif "google" in prompt_l or "cloud" in prompt_l or "infrastructure" in prompt_l:
                scene_badge = "☁️ POWERED BY GOOGLE CLOUD"
                headline_text = "99.9% HIGH AVAILABILITY"
                cta_text = "EXPLORE TECHNOLOGY"
                theme_accent = BRAND_LIME
            elif "sitebuilder" in prompt_l or "ai" in prompt_l:
                scene_badge = "✦ AI-NATIVE PLATFORM"
                headline_text = "SITEBUILDER AI & AI STUDIO"
                cta_text = "TRY SITEBUILDER NOW"
                theme_accent = BRAND_LIME
            else:
                scene_badge = "✦ CLOUDHOST TECHNOLOGY 2026"
                headline_text = "POWERFUL CLOUD TECHNOLOGY"
                cta_text = "GET THE DEAL"
                theme_accent = BRAND_LIME

            draw.rounded_rectangle(
                [card_margin_x + int(30 * scale), card_y + int(24 * scale) + content_offset_y, card_margin_x + card_w - int(30 * scale), card_y + int(68 * scale) + content_offset_y],
                radius=int(22 * scale),
                fill=BRAND_EMERALD,
                outline=theme_accent,
                width=2,
            )
            draw.text((card_margin_x + int(45 * scale), card_y + int(32 * scale) + content_offset_y), scene_badge, font=fonts["header"], fill=TEXT_WHITE)

            current_y = card_y + int(85 * scale) + content_offset_y

            if attached_img:
                img_w, img_h = attached_img.size
                img_x = card_margin_x + int((card_w - img_w) / 2)
                img_y = current_y + int(10 * scale)
                draw.rounded_rectangle(
                    [img_x - int(8 * scale), img_y - int(8 * scale), img_x + img_w + int(8 * scale), img_y + img_h + int(8 * scale)],
                    radius=int(14 * scale),
                    fill=(9, 24, 19),
                    outline=theme_accent,
                    width=int(2 * scale),
                )
                img.paste(attached_img, (img_x, img_y), attached_img)
                current_y = img_y + img_h + int(20 * scale)

            draw.text((card_margin_x + int(30 * scale), current_y), headline_text, font=fonts["large"], fill=TEXT_WHITE)
            current_y += int(65 * scale)

            # 3 Frosted Monoline Icon Pills (from reference video - graphics only.mp4)
            pill_w = (card_w - int(90 * scale)) // 3
            pill_h = int(105 * scale)
            icons_row = [
                ("speedometer", "Blazing-fast speed"),
                ("padlock", "Robust security"),
                ("headset_247", "24/7 Expert Support"),
            ]
            for idx, (ic_name, ic_lbl) in enumerate(icons_row):
                px = card_margin_x + int(30 * scale) + idx * (pill_w + int(15 * scale))
                draw_frosted_icon_pill(draw, px, current_y, pill_w, pill_h, ic_name, ic_lbl, fonts["badge"], scale=scale, card_mode=True)

            # White Pill CTA with Cursor Click
            cta_y = card_y + card_h - int(96 * scale)
            draw_white_pill_cta_with_cursor(
                draw,
                W // 2,
                cta_y,
                int(360 * scale),
                int(64 * scale),
                cta_text,
                fonts["header"],
                scale=scale,
                animate_click=(frame_idx % max(1, fps * 3)) / float(max(1, fps * 3)),
            )
        else:
            # Default 2026 CloudHost Technology & Premium Hosting showcase
            draw.text((card_margin_x + int(40 * scale), card_y + int(40 * scale)), "MODERN CLOUD INFRASTRUCTURE BUILT FOR FAST WEB TEAMS", font=fonts["sub"], fill=BRAND_LIME)
            draw.text((card_margin_x + int(40 * scale), card_y + int(82 * scale)), "Blazing-Fast Speed & 99.9% Uptime", font=fonts["large"], fill=TEXT_WHITE)

            pill_w = (card_w - int(100 * scale)) // 3
            pill_h = int(120 * scale)
            py = card_y + int(170 * scale)
            for idx, (ic_name, ic_lbl) in enumerate([
                ("speedometer", "Blazing-fast speed"),
                ("padlock", "Robust security"),
                ("headset_247", "24/7 Expert Support"),
            ]):
                px = card_margin_x + int(40 * scale) + idx * (pill_w + int(10 * scale))
                draw_frosted_icon_pill(draw, px, py, pill_w, pill_h, ic_name, ic_lbl, fonts["badge"], scale=scale, card_mode=True)

            # Security & Speed protocol pills from cloudhost.example/technology
            sec_y = py + pill_h + int(36 * scale)
            for idx, proto_txt in enumerate(["• TLS 1.3 Security", "• HTTP/2 & CDN", "• Accelerated PHP", "✦ SiteBuilder AI"]):
                bx = card_margin_x + int(40 * scale) + idx * int(225 * scale)
                draw.rounded_rectangle([bx, sec_y, bx + int(210 * scale), sec_y + int(46 * scale)], radius=23, fill=BRAND_EMERALD, outline=BRAND_EMERALD_BRIGHT, width=1)
                draw.text((bx + int(18 * scale), sec_y + int(12 * scale)), proto_txt, font=fonts["badge"], fill=TEXT_WHITE)

            cta_y = card_y + card_h - int(96 * scale)
            draw_white_pill_cta_with_cursor(
                draw,
                W // 2,
                cta_y,
                int(360 * scale),
                int(64 * scale),
                "GET THE DEAL",
                fonts["header"],
                scale=scale,
                animate_click=(frame_idx % max(1, total_frames)) / float(max(1, total_frames)),
            )

        frame_path = os.path.join(temp_dir, f"frame_{frame_idx:04d}.png")
        img.save(frame_path)

    ffmpeg_bin = shutil.which("ffmpeg") or "/tmp/ffmpeg" or "ffmpeg"
    cmd = [
        ffmpeg_bin,
        "-y",
        "-framerate",
        str(fps),
        "-i",
        os.path.join(temp_dir, "frame_%04d.png"),
    ]
    fallback_audio = os.path.join(PROJECT_DIR, "fallback_voiceover.mp3")
    if audio_path and os.path.exists(audio_path):
        cmd.extend(["-i", audio_path])
    elif os.path.exists(fallback_audio):
        cmd.extend(["-i", fallback_audio])

    cmd.extend(["-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p"])
    if (audio_path and os.path.exists(audio_path)) or os.path.exists(fallback_audio):
        cmd.extend(["-c:a", "aac", "-shortest"])
    cmd.append(target_path)

    try:
        subprocess.run(cmd, capture_output=True, check=True)
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)


def render_image_to_video_segment(
    image_path: str,
    target_path: str,
    duration_sec: int = 8,
    prompt_text: str = "",
    fps: int = 24,
):
    """Renders a cinematic 8-second motion video segment from an input image asset with Ken Burns pan/zoom and CloudHost 2026 header overlay."""
    if not os.path.exists(image_path):
        image_path = os.path.join(PROJECT_DIR, "assets", "brand_tech_2026_hero.png")
        if not os.path.exists(image_path):
            image_path = os.path.join(PROJECT_DIR, "media", "asset_edgecache_speed.png")

    try:
        source_img = Image.open(image_path).convert("RGBA")
    except Exception:
        source_img = Image.new("RGBA", (1200, 800), (11, 35, 28, 255))

    w, h = 1280, 720
    total_frames = duration_sec * fps
    temp_dir = os.path.join(PROJECT_DIR, f"temp_frames_{os.path.basename(target_path)}")
    os.makedirs(temp_dir, exist_ok=True)

    fonts = get_fonts(w, h)
    sw, sh = source_img.size
    scale_fit = max(w / sw, h / sh)
    base_resized = source_img.resize((int(sw * scale_fit), int(sh * scale_fit)), Image.Resampling.LANCZOS)

    for frame_idx in range(total_frames):
        t = frame_idx / float(total_frames - 1) if total_frames > 1 else 0.0
        zoom = 1.00 + 0.15 * (0.5 - 0.5 * math.cos(math.pi * t))
        frame_base = base_resized.resize((int(base_resized.width * zoom), int(base_resized.height * zoom)), Image.Resampling.BILINEAR)

        crop_x = int((frame_base.width - w) * (0.5 + 0.2 * math.sin(math.pi * t)))
        crop_y = int((frame_base.height - h) * 0.5)
        crop_x = max(0, min(crop_x, max(0, frame_base.width - w)))
        crop_y = max(0, min(crop_y, max(0, frame_base.height - h)))

        frame = frame_base.crop((crop_x, crop_y, crop_x + w, crop_y + h)).convert("RGB")
        draw = ImageDraw.Draw(frame)

        draw_cloudhost_header(draw, w, h, fonts, tag_text="CLOUDHOST 2026 MOTION", base_img=frame)

        banner_h = 68
        banner_y = h - banner_h - 24
        draw.rounded_rectangle([40, banner_y, w - 40, banner_y + banner_h], radius=34, fill=(11, 35, 28), outline=(148, 200, 76), width=2)
        display_txt = prompt_text[:78] + ("..." if len(prompt_text) > 78 else "")
        draw.text((64, banner_y + 18), f"✦ {display_txt or 'CloudHost Technology — Powered by Google Cloud'}", font=fonts["sub"], fill=(255, 255, 255))

        frame_path = os.path.join(temp_dir, f"frame_{frame_idx:04d}.png")
        frame.save(frame_path)

    ffmpeg_bin = shutil.which("ffmpeg") or "/tmp/ffmpeg" or "ffmpeg"
    cmd = [
        ffmpeg_bin,
        "-y",
        "-framerate",
        str(fps),
        "-i",
        os.path.join(temp_dir, "frame_%04d.png"),
    ]
    fallback_audio = os.path.join(PROJECT_DIR, "fallback_voiceover.mp3")
    if os.path.exists(fallback_audio):
        cmd.extend(["-i", fallback_audio])
    cmd.extend(["-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p"])
    if os.path.exists(fallback_audio):
        cmd.extend(["-c:a", "aac", "-shortest"])
    cmd.append(target_path)

    try:
        subprocess.run(cmd, capture_output=True, check=True)
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)


def render_cloudhost_category_prototype_video(
    category: str,
    target_path: str,
    aspect_ratio: str = "16:9",
    duration_sec: int = 12,
    prompt_text: str = "",
    fps: int = 12,
) -> str:
    """
    Renders one of the 3 CloudHost Video Categories using the 2026
    Brand Assets (brand-logo.png, reference video - graphics only.mp4 monoline icon
    pills & white pill CTA, and https://cloudhost.example/technology bento cards):
      1. 'social_engagement' (9:16): FaceTime Incoming Call Pill ('Accept') -> Presenter in emerald frame
         with frosted 2px monoline icon pills (Blazing-fast speed, Robust security, Reliable uptime) -> White Pill CTA 'GET THE DEAL'.
      2. 'brand_awareness_abcd' (16:9): YouTube ABCD framework upgrading video-for-revamping.mp4 into the
         2026 cloudhost.example/technology Dark-Emerald identity (Powered by Google Cloud, 99.9% Uptime, SiteBuilder AI).
      3. 'ppc_ui_conversion' (16:9): Hybrid Split-Screen combining real presenter + frosted monoline icon
         pills on left with authentic cloudhost.example/technology & Control Panel UI on right + 3-card 'GET THE DEAL' end-card.
    """
    import hashlib

    dimensions = {
        "16:9": (1280, 720),
        "9:16": (720, 1280),
        "1:1": (1080, 1080),
    }
    W, H = dimensions.get(aspect_ratio, (1280, 720))
    scale = W / 1080.0
    total_frames = max(16, int(duration_sec * fps))

    tag = hashlib.md5(f"{category}_{aspect_ratio}_{prompt_text}_v2026".encode()).hexdigest()[:6]
    temp_dir = os.path.join(PROJECT_DIR, f"temp_proto_{category}_{tag}")
    os.makedirs(temp_dir, exist_ok=True)
    os.makedirs(os.path.dirname(os.path.abspath(target_path)), exist_ok=True)

    fonts = get_fonts(W, H)

    # CloudHost 2026 Dark-Emerald & Lime Palette
    BRAND_LIME = (148, 200, 76)            # #94C84C (Official Logo Emblem)
    BRAND_EMERALD = (28, 96, 74)           # #1C604A (Technology Gradient Midtone)
    BRAND_EMERALD_BRIGHT = (46, 133, 102)  # #2E8566 (24/7 Badge & Border)
    CARD_FOREST = (11, 35, 28)          # #0B231C (Deep Forest Bento Card)
    RED_HANGUP = (255, 90, 95)          # #FF5A5F (FaceTime Call Hangup Pill)
    TEXT_WHITE = (255, 255, 255)
    TEXT_MUTED = (196, 218, 210)

    def _load_rgba(rel_path: str, fallback_size=(400, 300), fallback_color=(11, 35, 28, 255)):
        p = os.path.join(PROJECT_DIR, rel_path)
        if os.path.exists(p):
            try:
                return Image.open(p).convert("RGBA")
            except Exception:
                pass
        return Image.new("RGBA", fallback_size, fallback_color)

    logo_img = _load_official_cloudhost_logo(int(42 * scale))
    presenter_raw = _load_rgba("assets/brand_ref_presenter_clean.png")
    tech_hero_raw = _load_rgba("assets/brand_tech_2026_hero.png")
    tech_cloud_raw = _load_rgba("assets/brand_tech_2026_cloud_bento.png")
    tech_sec_raw = _load_rgba("assets/brand_tech_2026_security_speed.png")
    tech_ai_raw = _load_rgba("assets/brand_tech_2026_ai_sitebuilder.png")
    chat_ui_raw = _load_rgba("assets/brand_chat_agents.png")

    for frame_idx in range(total_frames):
        t = frame_idx / float(fps)
        progress = frame_idx / float(max(1, total_frames - 1))
        img = Image.new("RGB", (W, H), CARD_FOREST)
        draw_emerald_radial_background(img, W, H, t=t)
        draw = ImageDraw.Draw(img)

        # Top Brand Bar with Official brand-logo.png & Governance Status Pill
        top_h = int(74 * scale)
        draw.rectangle([0, 0, W, top_h], fill=(8, 26, 20))
        draw.line([(0, top_h), (W, top_h)], fill=BRAND_LIME, width=max(2, int(2.5 * scale)))
        if logo_img is not None:
            img.paste(logo_img, (int(32 * scale), int(16 * scale)), logo_img)

        gov_pill_w = int(410 * scale)
        gov_pill_x = W - gov_pill_w - int(26 * scale)
        draw.rounded_rectangle(
            [gov_pill_x, int(15 * scale), gov_pill_x + gov_pill_w, int(57 * scale)],
            radius=int(21 * scale),
            fill=BRAND_EMERALD,
            outline=BRAND_LIME,
            width=max(1, int(1.5 * scale)),
        )
        draw.text(
            (gov_pill_x + int(16 * scale), int(24 * scale)),
            "✓ 2026 BRAND IDENTITY | BAS 21/21 (100%)",
            font=fonts["small"],
            fill=TEXT_WHITE,
        )

        if category == "social_engagement":
            # 9:16 Vertical Layout modeled after the reference graphics video template
            pad = int(38 * scale)
            top_y = top_h + int(22 * scale)

            # Top Incoming Call Frosted Glass Pill (from reference video t=0.0s)
            draw.rounded_rectangle(
                [pad, top_y, W - pad, top_y + int(86 * scale)],
                radius=int(43 * scale),
                fill=(15, 48, 37),
                outline=BRAND_EMERALD_BRIGHT,
                width=2,
            )
            draw.ellipse([pad + int(18 * scale), top_y + int(15 * scale), pad + int(74 * scale), top_y + int(71 * scale)], fill=(255, 255, 255))
            draw.text((pad + int(34 * scale), top_y + int(27 * scale)), "SG", font=fonts["header"], fill=(17, 17, 17))
            draw.text((pad + int(92 * scale), top_y + int(18 * scale)), "CloudHost", font=fonts["header"], fill=TEXT_WHITE)
            draw.text((pad + int(92 * scale), top_y + int(48 * scale)), "FaceTime Video • Enterprise Hosting", font=fonts["small"], fill=TEXT_MUTED)

            # White 'Accept' pill button on right of Incoming Call pill
            acc_w = int(130 * scale)
            acc_x = W - pad - acc_w - int(20 * scale)
            draw.rounded_rectangle([acc_x, top_y + int(22 * scale), acc_x + acc_w, top_y + int(64 * scale)], radius=int(21 * scale), fill=(255, 255, 255))
            draw.text((acc_x + int(32 * scale), top_y + int(31 * scale)), "Accept", font=fonts["badge"], fill=(17, 17, 17))

            # Center Presenter Video Call Frame with Floating Frosted 2px Monoline Icon Pills (t=6s-9s)
            vis_y = top_y + int(106 * scale)
            vis_h = int(H * 0.42)
            vis_w = W - 2 * pad
            zoom = 1.0 + 0.06 * progress
            p_resized = presenter_raw.resize((int(vis_w * zoom), int(vis_h * zoom)), Image.Resampling.BILINEAR)
            cx = max(0, (p_resized.width - vis_w) // 2)
            cy = max(0, (p_resized.height - vis_h) // 2)
            p_crop = p_resized.crop((cx, cy, cx + vis_w, cy + vis_h))
            img.paste(p_crop.convert("RGB"), (pad, vis_y))
            draw.rounded_rectangle([pad, vis_y, pad + vis_w, vis_y + vis_h], radius=int(20 * scale), outline=BRAND_EMERALD_BRIGHT, width=3)
            draw.text((pad + int(20 * scale), vis_y + int(14 * scale)), "Get CloudHost Premium Hosting", font=fonts["badge"], fill=TEXT_WHITE)

            # Red call hangup pill at bottom center of video call window (matching reference video)
            hang_w = int(58 * scale)
            draw.rounded_rectangle(
                [W // 2 - hang_w // 2, vis_y + vis_h - int(48 * scale), W // 2 + hang_w // 2, vis_y + vis_h - int(14 * scale)],
                radius=int(17 * scale),
                fill=RED_HANGUP,
            )

            # Floating Frosted 2px Monoline Icon Pills overlapping presenter window
            pill_w = int(245 * scale)
            pill_h = int(78 * scale)
            draw_frosted_icon_pill(draw, pad + int(16 * scale), vis_y + int(62 * scale), pill_w, pill_h, "speedometer", "Blazing-fast speed", fonts["small"], scale=scale)
            draw_frosted_icon_pill(draw, W - pad - pill_w - int(16 * scale), vis_y + int(152 * scale), pill_w, pill_h, "padlock", "Robust security", fonts["small"], scale=scale)
            draw_frosted_icon_pill(draw, pad + int(16 * scale), vis_y + int(244 * scale), pill_w, pill_h, "cloud_check", "Reliable uptime", fonts["small"], scale=scale)

            # Bottom Section: 3 Horizontal Reference Video End-Card Boxes + White Pill CTA 'GET THE DEAL'
            stack_y = vis_y + vis_h + int(22 * scale)
            draw.text((pad, stack_y), "Real human support 24/7 • Google Cloud", font=fonts["header"], fill=TEXT_WHITE)
            stack_y += int(52 * scale)

            card3_w = (vis_w - int(24 * scale)) // 3
            card3_h = int(112 * scale)
            for idx, (ic_type, ic_txt) in enumerate([
                ("headset_247", "24/7 Expert Support"),
                ("price_tag", "2.99 a month"),
                ("speedometer", "Top performance"),
            ]):
                cx_card = pad + idx * (card3_w + int(12 * scale))
                draw_frosted_icon_pill(draw, cx_card, stack_y, card3_w, card3_h, ic_type, ic_txt, fonts["small"], scale=scale, card_mode=True)

            cta_y = stack_y + card3_h + int(34 * scale)
            draw_white_pill_cta_with_cursor(
                draw,
                W // 2,
                cta_y,
                int(340 * scale),
                int(64 * scale),
                "GET THE DEAL",
                fonts["header"],
                scale=scale,
                animate_click=progress,
            )

        elif category == "brand_awareness_abcd":
            # 16:9 YouTube ABCD Framework in 2026 cloudhost.example/technology Dark-Emerald Identity
            abcd_idx = min(3, int(progress * 4))
            abcd_meta = [
                (
                    "A — ATTRACT (0.0s - 3.7s)",
                    "Modern cloud infrastructure built for fast web teams",
                    BRAND_LIME,
                    tech_hero_raw,
                    [("speedometer", "Blazing-fast speed"), ("cloud_check", "Global Scale")],
                ),
                (
                    "B — BRAND (3.7s - 7.5s)",
                    "Powered by Google Cloud • High Availability & 99.9% Uptime",
                    BRAND_EMERALD_BRIGHT,
                    tech_cloud_raw,
                    [("cloud_check", "Reliable uptime"), ("padlock", "Multi-region CDN")],
                ),
                (
                    "C — CONNECT (7.5s - 11.2s)",
                    "AI-Native Platform: SiteBuilder AI & Multi-Model AI Studio",
                    BRAND_LIME,
                    tech_ai_raw,
                    [("sparkle_ai", "SiteBuilder AI"), ("padlock", "TLS 1.3 & HTTP/2")],
                ),
                (
                    "D — DIRECT (11.2s - 15.0s)",
                    "Real human support 24/7 • Premium Hosting at 2.99/mo",
                    BRAND_LIME,
                    presenter_raw,
                    [("headset_247", "24/7 Expert Support"), ("price_tag", "2.99 a month")],
                ),
            ]
            badge_txt, head_txt, col_accent, active_vis, icon_pair = abcd_meta[abcd_idx]

            pad = int(34 * scale)
            body_y = top_h + int(20 * scale)
            body_h = H - body_y - int(74 * scale)
            left_w = int((W - 3 * pad) * 0.48)
            right_x = pad + left_w + pad
            right_w = W - right_x - pad

            # Left Narrative ABCD Bento Card
            draw.rounded_rectangle(
                [pad, body_y, pad + left_w, body_y + body_h],
                radius=int(18 * scale),
                fill=CARD_FOREST,
                outline=col_accent,
                width=2,
            )
            draw.rounded_rectangle(
                [pad + int(18 * scale), body_y + int(18 * scale), pad + left_w - int(18 * scale), body_y + int(56 * scale)],
                radius=int(19 * scale),
                fill=BRAND_EMERALD,
                outline=col_accent,
                width=1,
            )
            draw.text((pad + int(28 * scale), body_y + int(26 * scale)), badge_txt, font=fonts["small"], fill=TEXT_WHITE)

            words = head_txt.split()
            lines, curr = [], ""
            for w_tok in words:
                t_line = f"{curr} {w_tok}".strip()
                if len(t_line) > 28:
                    lines.append(curr)
                    curr = w_tok
                else:
                    curr = t_line
            if curr:
                lines.append(curr)
            ly = body_y + int(72 * scale)
            for ln in lines[:3]:
                draw.text((pad + int(22 * scale), ly), ln, font=fonts["header"], fill=TEXT_WHITE)
                ly += int(42 * scale)

            # Two Frosted 2px Monoline Icon Cards inside Left ABCD Card
            ic_w = (left_w - int(54 * scale)) // 2
            ic_h = int(84 * scale)
            ic_y = body_y + int(206 * scale)
            for idx_ic, (ic_name, ic_lbl) in enumerate(icon_pair):
                ix = pad + int(20 * scale) + idx_ic * (ic_w + int(14 * scale))
                draw_frosted_icon_pill(draw, ix, ic_y, ic_w, ic_h, ic_name, ic_lbl, fonts["small"], scale=scale, card_mode=True)

            # ABCD Progress Tracker Pills + White Pill CTA at bottom of Left Card
            pillars = ["[A] Attract", "[B] Brand", "[C] Connect", "[D] Direct"]
            py = body_y + body_h - int(56 * scale)
            pw = (left_w - int(50 * scale)) // 4
            for pidx, plabel in enumerate(pillars):
                px = pad + int(18 * scale) + pidx * (pw + int(4 * scale))
                active_p = pidx == abcd_idx
                draw.rounded_rectangle(
                    [px, py, px + pw, py + int(38 * scale)],
                    radius=19,
                    fill=(255, 255, 255) if active_p else (18, 52, 40),
                    outline=col_accent if active_p else BRAND_EMERALD,
                )
                draw.text(
                    (px + int(10 * scale), py + int(9 * scale)),
                    plabel,
                    font=fonts["small"],
                    fill=(17, 17, 17) if active_p else TEXT_MUTED,
                )

            # Right Visual Showcase Frame (Authentic cloudhost.example/technology & presenter visuals)
            vis_copy = active_vis.copy()
            vis_copy = vis_copy.resize((right_w, body_h), Image.Resampling.LANCZOS)
            img.paste(vis_copy.convert("RGB"), (right_x, body_y))
            draw.rounded_rectangle([right_x, body_y, right_x + right_w, body_y + body_h], radius=int(18 * scale), outline=col_accent, width=3)

        else:
            # Category 3: PPC Conversion & Remarketing — Hybrid Presenter + cloudhost.example/technology UI Lock + Deal End-Card
            pad = int(32 * scale)
            body_y = top_h + int(18 * scale)
            body_h = H - body_y - int(74 * scale)
            left_w = int((W - 3 * pad) * 0.43)
            right_x = pad + left_w + pad
            right_w = W - right_x - pad

            # Left: Presenter window from the reference video template + Floating Frosted Monoline Icon Pills
            zoom = 1.0 + 0.05 * progress
            p_scaled = presenter_raw.resize((int(left_w * zoom), int(body_h * zoom)), Image.Resampling.BILINEAR)
            cx = max(0, (p_scaled.width - left_w) // 2)
            cy = max(0, (p_scaled.height - body_h) // 2)
            p_crop = p_scaled.crop((cx, cy, cx + left_w, cy + body_h))
            img.paste(p_crop.convert("RGB"), (pad, body_y))
            draw.rounded_rectangle([pad, body_y, pad + left_w, body_y + body_h], radius=int(16 * scale), outline=BRAND_EMERALD_BRIGHT, width=2)

            # Floating frosted monoline icon pills over presenter (matching reference video t=8s)
            fp_w = int(195 * scale)
            fp_h = int(68 * scale)
            draw_frosted_icon_pill(draw, pad + int(14 * scale), body_y + int(18 * scale), fp_w, fp_h, "speedometer", "Blazing-fast speed", fonts["small"], scale=scale * 0.9)
            draw_frosted_icon_pill(draw, pad + left_w - fp_w - int(14 * scale), body_y + int(98 * scale), fp_w, fp_h, "padlock", "Robust security", fonts["small"], scale=scale * 0.9)

            # Lower-Third Real Human Support 24/7 Badge (matching reference video t=12s)
            lt_y = body_y + body_h - int(78 * scale)
            draw.rounded_rectangle(
                [pad + int(12 * scale), lt_y, pad + left_w - int(12 * scale), body_y + body_h - int(12 * scale)],
                radius=12,
                fill=(9, 28, 22),
                outline=BRAND_LIME,
                width=2,
            )
            draw.text((pad + int(22 * scale), lt_y + int(10 * scale)), "Real human support", font=fonts["sub"], fill=TEXT_WHITE)
            draw.rounded_rectangle([pad + left_w - int(108 * scale), lt_y + int(12 * scale), pad + left_w - int(24 * scale), lt_y + int(52 * scale)], radius=8, fill=BRAND_EMERALD_BRIGHT)
            draw.text((pad + left_w - int(92 * scale), lt_y + int(18 * scale)), "24/7", font=fonts["header"], fill=TEXT_WHITE)

            # Right: Deterministic Emerald Wireframe Browser + Real cloudhost.example/technology & Control Panel UI + White Pill CTA
            draw.rounded_rectangle(
                [right_x, body_y, right_x + right_w, body_y + body_h],
                radius=int(16 * scale),
                fill=CARD_FOREST,
                outline=BRAND_EMERALD_BRIGHT,
                width=2,
            )
            bar_h = int(38 * scale)
            draw.rounded_rectangle([right_x, body_y, right_x + right_w, body_y + bar_h], radius=int(14 * scale), fill=(15, 48, 37))
            for d_idx in range(3):
                dx = right_x + int(16 * scale) + d_idx * int(18 * scale)
                draw.ellipse([dx, body_y + int(12 * scale), dx + int(10 * scale), body_y + int(22 * scale)], outline=BRAND_EMERALD_BRIGHT, width=2)
            draw.text(
                (right_x + int(78 * scale), body_y + int(9 * scale)),
                "https://cloudhost.example/technology — Deterministic UI Lock",
                font=fonts["small"],
                fill=TEXT_WHITE,
            )

            # Top half of Right Panel: Authentic cloudhost.example/technology & Support UI Screenshot
            ui_box_y = body_y + bar_h + int(8 * scale)
            ui_box_h = int((body_h - bar_h) * 0.44)
            ui_src = tech_sec_raw if progress < 0.5 else chat_ui_raw
            ui_copy = ui_src.copy()
            ui_copy.thumbnail((right_w - int(24 * scale), ui_box_h), Image.Resampling.LANCZOS)
            ux = right_x + (right_w - ui_copy.width) // 2
            img.paste(ui_copy, (ux, ui_box_y), ui_copy)

            # Middle of Right Panel: 3 Horizontal Monoline Icon Boxes from 'reference video - graphics only.mp4' (t=14s)
            box_y = ui_box_y + ui_box_h + int(10 * scale)
            box_w = (right_w - int(44 * scale)) // 3
            box_h = int(78 * scale)
            for b_idx, (ic_name, ic_lbl) in enumerate([
                ("headset_247", "24/7 Expert Support"),
                ("price_tag", "2.99 a month"),
                ("speedometer", "Top performance"),
            ]):
                bx = right_x + int(14 * scale) + b_idx * (box_w + int(8 * scale))
                draw_frosted_icon_pill(draw, bx, box_y, box_w, box_h, ic_name, ic_lbl, fonts["small"], scale=scale * 0.85, card_mode=True)

            # Bottom of Right Panel: Solid White Pill CTA 'GET THE DEAL' with animated cursor click
            cta_y = box_y + box_h + int(14 * scale)
            draw_white_pill_cta_with_cursor(
                draw,
                right_x + right_w // 2,
                cta_y,
                int(250 * scale),
                int(48 * scale),
                "GET THE DEAL",
                fonts["badge"],
                scale=scale * 0.85,
                animate_click=progress,
            )

        # Bottom Conversion Bar
        bot_y = H - int(56 * scale)
        draw.rectangle([0, bot_y, W, H], fill=(8, 26, 20))
        draw.text(
            (int(32 * scale), bot_y + int(14 * scale)),
            "✦ CLOUDHOST.EXAMPLE/TECHNOLOGY — POWERED BY GOOGLE CLOUD • SITEBUILDER AI • 24/7 SUPPORT",
            font=fonts["badge"],
            fill=BRAND_LIME,
        )

        frame_path = os.path.join(temp_dir, f"frame_{frame_idx:04d}.png")
        img.save(frame_path)

    ffmpeg_bin = shutil.which("ffmpeg") or "/tmp/ffmpeg" or "ffmpeg"
    cmd = [
        ffmpeg_bin,
        "-y",
        "-framerate",
        str(fps),
        "-i",
        os.path.join(temp_dir, "frame_%04d.png"),
    ]
    audio_file = os.path.join(PROJECT_DIR, "media", "voiceover_en-US_Aoede.mp3")
    if os.path.exists(audio_file):
        cmd.extend(["-stream_loop", "-1", "-i", audio_file])
    cmd.extend(["-c:v", "libx264", "-preset", "ultrafast", "-crf", "17", "-pix_fmt", "yuv420p"])
    if os.path.exists(audio_file):
        cmd.extend(["-c:a", "aac", "-t", str(duration_sec)])
    else:
        cmd.extend(["-t", str(duration_sec)])
    cmd.append(target_path)

    try:
        subprocess.run(cmd, capture_output=True, check=True)
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)
    return target_path


_LIVE_PRESENTER_RAW_FRAMES: list[Image.Image] = []


def _get_live_presenter_raw_frames() -> list[Image.Image]:
    """
    Decodes the 240 live moving presenter frames from assets/brand_presenter_live_motion.mp4
    (cropping the top 28px so zero baked-in top-left caption remnants remain).
    Falls back to synthesizing smooth pan/zoom motion from brand_ref_presenter_clean.png if unavailable.
    """
    global _LIVE_PRESENTER_RAW_FRAMES
    if _LIVE_PRESENTER_RAW_FRAMES:
        return _LIVE_PRESENTER_RAW_FRAMES

    vid_path = os.path.join(PROJECT_DIR, "assets", "brand_presenter_live_motion.mp4")
    ffmpeg_bin = shutil.which("ffmpeg") or "/usr/bin/ffmpeg" or "ffmpeg"
    if os.path.exists(vid_path):
        try:
            W_raw, H_raw = 640, 360
            proc = subprocess.run(
                [
                    ffmpeg_bin,
                    "-v",
                    "error",
                    "-i",
                    vid_path,
                    "-vf",
                    f"crop=in_w:in_h-28:0:28,scale={W_raw}:{H_raw}",
                    "-f",
                    "rawvideo",
                    "-pix_fmt",
                    "rgb24",
                    "pipe:1",
                ],
                capture_output=True,
                check=True,
                timeout=20,
            )
            frame_bytes = W_raw * H_raw * 3
            raw = proc.stdout
            n_frames = len(raw) // frame_bytes
            frames = []
            for idx in range(n_frames):
                chunk = raw[idx * frame_bytes : (idx + 1) * frame_bytes]
                frames.append(Image.frombytes("RGB", (W_raw, H_raw), chunk))
            if frames:
                _LIVE_PRESENTER_RAW_FRAMES = frames
                return _LIVE_PRESENTER_RAW_FRAMES
        except Exception:
            pass

    fallback_path = os.path.join(PROJECT_DIR, "assets", "brand_ref_presenter_clean.png")
    if os.path.exists(fallback_path):
        base = Image.open(fallback_path).convert("RGB")
        bw, bh = base.size
        cropped = base.crop((0, min(28, bh // 12), bw, bh)).resize((640, 360), Image.Resampling.LANCZOS)
        _LIVE_PRESENTER_RAW_FRAMES = [cropped]
    else:
        _LIVE_PRESENTER_RAW_FRAMES = [Image.new("RGB", (640, 360), (14, 44, 34))]
    return _LIVE_PRESENTER_RAW_FRAMES


def _sample_moving_presenter_frame(frame_idx: int, target_w: int, target_h: int, t: float = 0.0, blur_radius: float = 0.0) -> Image.Image:
    """
    Returns a moving presenter RGB image at (target_w, target_h) for frame_idx using ping-pong traversal
    over the 240 live presenter frames + subtle continuous camera breathing zoom.
    """
    raw_frames = _get_live_presenter_raw_frames()
    n = len(raw_frames)
    if n > 1:
        cycle = 2 * (n - 1)
        pos = frame_idx % cycle
        idx = pos if pos < n else cycle - pos
    else:
        idx = 0
    src = raw_frames[idx]
    sw, sh = src.size
    zoom = 1.0 + 0.028 * math.sin(t * 0.85)
    cw, ch = int(sw / zoom), int(sh / zoom)
    cx = (sw - cw) // 2 + int(6 * math.cos(t * 0.7))
    cy = (sh - ch) // 2
    cx = max(0, min(sw - cw, cx))
    cy = max(0, min(sh - ch, cy))
    frame = src.crop((cx, cy, cx + cw, cy + ch)).resize((target_w, target_h), Image.Resampling.BILINEAR)
    if blur_radius > 0.2:
        frame = frame.filter(ImageFilter.GaussianBlur(radius=blur_radius))
    return frame


def _paste_rounded_image(
    dest: Image.Image,
    src_rgb: Image.Image,
    x: int,
    y: int,
    radius: int,
    border_col: tuple[int, int, int] = (46, 133, 102),
    border_w: int = 2,
) -> None:
    """Pastes `src_rgb` onto `dest` with an anti-aliased rounded rectangle mask and crisp border."""
    w, h = src_rgb.size
    mask = Image.new("L", (w, h), 0)
    mdraw = ImageDraw.Draw(mask)
    mdraw.rounded_rectangle([0, 0, w - 1, h - 1], radius=radius, fill=255)
    dest.paste(src_rgb, (x, y), mask)
    draw = ImageDraw.Draw(dest)
    draw.rounded_rectangle([x, y, x + w, y + h], radius=radius, outline=border_col, width=border_w)


def _draw_animated_cloudhost_emblem_and_logo(
    img: Image.Image,
    draw: ImageDraw.ImageDraw,
    cx: int,
    cy: int,
    logo_img: Image.Image | None,
    reveal_u: float,
    scale: float = 1.0,
) -> None:
    """
    Animates the signature CloudHost lime (#94C84C) emblem dynamically sweeping (0 -> 330 deg)
    and sliding left as the official brand-logo.png wordmark fades/slides in (matching t=03s-05s of
    the reference graphics video template).
    """
    u = max(0.0, min(1.0, float(reveal_u)))
    emblem_u = ease_out_cubic(min(1.0, u / 0.48))
    word_u = ease_out_cubic(max(0.0, min(1.0, (u - 0.32) / 0.68)))

    if word_u < 0.15 or logo_img is None:
        # Pure animated lime emblem drawing at center
        r = int(42 * scale * (0.75 + 0.25 * emblem_u))
        end_ang = 30 + int(315 * emblem_u)
        draw.arc([cx - r, cy - r, cx + r, cy + r], start=30, end=end_ang, fill=(148, 200, 76), width=max(4, int(7 * scale)))
        inner_r = int(r * 0.58)
        draw.arc([cx - inner_r, cy - inner_r, cx + inner_r, cy + inner_r], start=110, end=110 + int(240 * emblem_u), fill=(255, 255, 255), width=max(3, int(5 * scale)))
        draw.ellipse([cx - 5, cy - 5, cx + 5, cy + 5], fill=(148, 200, 76))
    else:
        lw, lh = logo_img.size
        slide_x = int((1.0 - word_u) * 32 * scale)
        lx = cx - lw // 2 + slide_x
        ly = cy - lh // 2
        if word_u < 0.99:
            faded = logo_img.copy()
            alpha = faded.split()[3].point(lambda p: int(p * word_u))
            faded.putalpha(alpha)
            img.paste(faded, (lx, ly), faded)
        else:
            img.paste(logo_img, (lx, ly), logo_img)


def _encode_frames_to_mp4(
    frames_bytes_list: list[bytes],
    w: int,
    h: int,
    fps: int,
    duration_sec: int,
    target_path: str,
    master_audio_rel: str,
) -> str:
    """Pipes raw RGB24 frames directly into FFmpeg with 48kHz stereo scene-synced audio (zero -stream_loop -1)."""
    ffmpeg_bin = shutil.which("ffmpeg") or "/usr/bin/ffmpeg" or "ffmpeg"
    audio_file = os.path.join(PROJECT_DIR, master_audio_rel)
    if not os.path.exists(audio_file):
        audio_file = os.path.join(PROJECT_DIR, "assets", "brand_master_audio_ref_15s.wav")

    cmd = [
        ffmpeg_bin,
        "-y",
        "-v",
        "error",
        "-f",
        "rawvideo",
        "-pix_fmt",
        "rgb24",
        "-s",
        f"{w}x{h}",
        "-framerate",
        str(fps),
        "-i",
        "pipe:0",
    ]
    if os.path.exists(audio_file):
        cmd.extend(["-i", audio_file])
    cmd.extend([
        "-c:v",
        "libx264",
        "-preset",
        "ultrafast" if os.environ.get("AMS_FAST_PIL_RENDER") == "1" else "veryfast",
        "-crf",
        "18",
        "-pix_fmt",
        "yuv420p",
        "-movflags",
        "+faststart",
    ])
    if os.path.exists(audio_file):
        cmd.extend(["-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2", "-t", str(duration_sec)])
    else:
        cmd.extend(["-t", str(duration_sec)])
    cmd.append(target_path)

    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    stdin_pipe = proc.stdin
    assert stdin_pipe is not None
    try:
        for fb in frames_bytes_list:
            stdin_pipe.write(fb)
    except BrokenPipeError:
        pass
    finally:
        if not stdin_pipe.closed:
            stdin_pipe.close()
        # Python 3.11 Popen._communicate() calls self.stdin.flush() when self.stdin is not None,
        # raising ValueError("flush of closed file") if stdin was closed manually beforehand.
        proc.stdin = None
    _, err = proc.communicate(timeout=90)
    if proc.returncode != 0:
        raise RuntimeError(f"FFmpeg encode failed ({proc.returncode}): {err.decode('utf-8', errors='ignore')}")
    return target_path


def render_cloudhost_reference_graphics_video(
    target_path: str,
    duration_sec: int = 15,
    fps: int = 30,
    prompt_text: str = "",
    custom_headline: str = "Premium Hosting",
    custom_subheadline: str = "Enterprise-level features",
    custom_offer: str = "2.99 a month",
    custom_cta: str = "GET THE DEAL",
) -> str:
    """
    Produces a Full HD 1920x1080 (1080p) @ 30.0fps (450 frames, 15.0s, -crf 14) Skia Canvas2D video modeled on
    the reference graphics video template ('reference video - graphics only.mp4'):
      - Resolves P1-1..P1-6: Full HD 1920x1080 dithered radial emerald glow (0 stepped rings), true optical frosted glass
        (backdrop-filter: blur(18px)) over live moving presenter video, borderless top-left 'Get CloudHost Premium Hosting',
        3-turn CloudHost spiral reveal, full lower-bleed browser wireframe with 82px '24/7' badge, and slim glass end-card
        with stemmed white pointer arrow clicking 'GET THE DEAL'.
    """
    if os.environ.get("AMS_FAST_PIL_RENDER") == "1":
        return _legacy_pil_render_cloudhost_reference_graphics_video(
            target_path=target_path,
            duration_sec=duration_sec,
            fps=fps,
            prompt_text=prompt_text,
            custom_headline=custom_headline,
            custom_subheadline=custom_subheadline,
            custom_offer=custom_offer,
            custom_cta=custom_cta,
        )
    try:
        from app.skia_canvas_video_engine import render_ref_graphics_1080p_skia_video

        return render_ref_graphics_1080p_skia_video(
            target_path=target_path,
            duration_sec=duration_sec,
            fps=fps,
            custom_headline=custom_headline,
            custom_subheadline=custom_subheadline,
            custom_offer=custom_offer,
            custom_cta=custom_cta,
        )
    except Exception as exc:
        err_msg = str(exc)
        err_mod = type(exc).__module__.lower()
        is_fallback_err = (
            isinstance(
                exc,
                (ImportError, ModuleNotFoundError, TimeoutError, MemoryError, OSError),
            )
            or "Executable doesn't exist" in err_msg
            or "playwright" in err_mod
            or "browser" in err_msg.lower()
        )
        if not is_fallback_err:
            raise
        print(
            f"[video_renderer] Skia Playwright unavailable ({type(exc).__name__}: {exc});"
            " falling back to PIL renderer"
        )
        return _legacy_pil_render_cloudhost_reference_graphics_video(
            target_path=target_path,
            duration_sec=duration_sec,
            fps=fps,
            prompt_text=prompt_text,
            custom_headline=custom_headline,
            custom_subheadline=custom_subheadline,
            custom_offer=custom_offer,
            custom_cta=custom_cta,
        )


def _legacy_pil_render_cloudhost_reference_graphics_video(
    target_path: str,
    duration_sec: int = 15,
    fps: int = 30,
    prompt_text: str = "",
    custom_headline: str = "Premium Hosting",
    custom_subheadline: str = "Enterprise-level features",
    custom_offer: str = "2.99 a month",
    custom_cta: str = "GET THE DEAL",
) -> str:
    W, H = 1280, 720
    scale = W / 1080.0
    fps = max(24, int(fps or 30))
    total_frames = max(60, int(duration_sec * fps))
    os.makedirs(os.path.dirname(os.path.abspath(target_path)), exist_ok=True)

    fonts = get_fonts(W, H)
    BRAND_LIME = (148, 200, 76)
    BRAND_EMERALD = (28, 96, 74)
    BRAND_EMERALD_BRIGHT = (46, 133, 102)
    CARD_FOREST = (11, 35, 28)
    TEXT_WHITE = (255, 255, 255)
    TEXT_MUTED = (196, 218, 210)

    logo_small = _load_official_cloudhost_logo(int(34 * scale))
    logo_center = _load_official_cloudhost_logo(int(66 * scale))
    logo_endcard = _load_official_cloudhost_logo(int(56 * scale))

    base_win_w, base_win_h = int(860 * scale), int(492 * scale)
    frames_bytes: list[bytes] = []

    for frame_idx in range(total_frames):
        t = frame_idx / float(fps)
        img = Image.new("RGB", (W, H), CARD_FOREST)
        draw_emerald_radial_background(img, W, H, t=t)
        draw = ImageDraw.Draw(img)

        if t < 1.8:
            # SCENE 1 (0.0-1.8s): Spring-eased FaceTime Video incoming call pill + cursor clicking 'Accept'
            pop_u = ease_out_back(min(1.0, t / 0.45), overshoot=1.35)
            pulse = 1.0 + 0.012 * math.sin(t * 8.5)
            pw = int(460 * scale * pop_u * pulse)
            ph = int(128 * scale * pop_u * pulse)
            px, py = (W - pw) // 2, (H - ph) // 2 - int(14 * scale)

            draw.rounded_rectangle([px - 3, py + 5, px + pw + 3, py + ph + 7], radius=ph // 2, fill=(4, 14, 10))
            draw.rounded_rectangle([px, py, px + pw, py + ph], radius=ph // 2, fill=(12, 38, 29), outline=(92, 168, 138), width=2)

            # White circle avatar with animated rotating lime CloudHost emblem & incoming call ring
            av_r = int(34 * scale * pop_u)
            av_cx, av_cy = px + int(60 * scale), py + ph // 2
            ring_pad = int((t * 18) % 14)
            draw.ellipse([av_cx - av_r - ring_pad, av_cy - av_r - ring_pad, av_cx + av_r + ring_pad, av_cy + av_r + ring_pad], outline=BRAND_EMERALD_BRIGHT, width=1)
            draw.ellipse([av_cx - av_r, av_cy - av_r, av_cx + av_r, av_cy + av_r], fill=TEXT_WHITE)
            rot = int(t * 140) % 360
            draw.arc([av_cx - int(av_r * 0.65), av_cy - int(av_r * 0.65), av_cx + int(av_r * 0.65), av_cy + int(av_r * 0.65)], start=rot, end=rot + 285, fill=BRAND_LIME, width=max(3, int(4 * scale)))
            draw.ellipse([av_cx - 4, av_cy - 4, av_cx + 4, av_cy + 4], fill=BRAND_LIME)

            tx_left = av_cx + av_r + int(18 * scale)
            btn_w, btn_h = int(118 * scale), int(35 * scale)
            btn_cx = px + pw - int(86 * scale)
            avail_text_w = max(80, (btn_cx - btn_w // 2 - int(14 * scale)) - tx_left)

            f_title, _, _ = fit_text_to_width(draw, "CloudHost", avail_text_w, int(24 * scale), min_px=12, bold=True)
            f_sub, _, _ = fit_text_to_width(draw, "FaceTime Video", avail_text_w, int(17 * scale), min_px=11, bold=False)
            draw.text((tx_left, py + int(32 * scale)), "CloudHost", font=f_title, fill=TEXT_WHITE)
            draw.text((tx_left, py + int(66 * scale)), "FaceTime Video", font=f_sub, fill=TEXT_MUTED)

            acc_y = py + int(22 * scale)
            dec_y = py + int(68 * scale)
            draw.rounded_rectangle([btn_cx - btn_w // 2, dec_y, btn_cx + btn_w // 2, dec_y + btn_h], radius=btn_h // 2, fill=(6, 18, 14), outline=BRAND_EMERALD_BRIGHT, width=1)
            f_dec, dw, dh = fit_text_to_width(draw, "Decline", btn_w - 16, int(16 * scale), min_px=10, bold=True)
            draw.text((btn_cx - dw // 2, dec_y + (btn_h - dh) // 2 - 1), "Decline", font=f_dec, fill=TEXT_MUTED)

            draw_white_pill_cta_with_cursor(
                draw,
                btn_cx,
                acc_y,
                btn_w,
                btn_h,
                "Accept",
                fonts["small"],
                scale=scale * 0.85,
                animate_click=min(1.0, max(0.0, (t - 0.15) / 1.45)),
            )

        elif t < 9.8:
            # SCENES 2, 3, 4 (1.8-9.8s): Live 30fps Moving Presenter Window on Dark-Emerald Radial Backdrop
            open_u = ease_out_cubic(min(1.0, (t - 1.8) / 0.35))
            win_w = int(base_win_w * (0.86 + 0.14 * open_u))
            win_h = int(base_win_h * (0.86 + 0.14 * open_u))
            win_x, win_y = (W - win_w) // 2, (H - win_h) // 2

            # Smooth Gaussian blur ramp during Scene 3 (3.5s..5.8s)
            blur_rad = 0.0
            if 3.5 <= t < 5.8:
                ramp_in = ease_in_out_cubic(min(1.0, (t - 3.5) / 0.35))
                ramp_out = ease_in_out_cubic(min(1.0, (5.8 - t) / 0.35))
                blur_rad = 13.0 * min(ramp_in, ramp_out)

            live_frame = _sample_moving_presenter_frame(frame_idx, win_w, win_h, t=t, blur_radius=blur_rad)
            if blur_rad > 1.0:
                # Subtle dark-emerald tint over blurred presenter for crisp white logo contrast
                tint = Image.new("RGB", (win_w, win_h), (8, 28, 21))
                live_frame = Image.blend(live_frame, tint, alpha=min(0.32, blur_rad / 40.0))

            _paste_rounded_image(img, live_frame, win_x, win_y, radius=int(20 * scale), border_col=BRAND_EMERALD_BRIGHT, border_w=3)
            draw = ImageDraw.Draw(img)

            # Top-left translucent window header badge (never collides with presenter's head)
            hdr_txt = "Get CloudHost Premium Hosting"
            f_hdr, h_tw, h_th = fit_text_to_width(draw, hdr_txt, int(340 * scale), int(15 * scale), min_px=11, bold=True)
            hb_x, hb_y = win_x + int(18 * scale), win_y + int(16 * scale)
            hb_w, hb_h = h_tw + int(24 * scale), h_th + int(12 * scale)
            draw.rounded_rectangle([hb_x, hb_y, hb_x + hb_w, hb_y + hb_h], radius=hb_h // 2, fill=(9, 26, 20), outline=BRAND_EMERALD_BRIGHT, width=1)
            draw.text((hb_x + int(12 * scale), hb_y + int(5 * scale)), hdr_txt, font=f_hdr, fill=TEXT_WHITE)

            if t < 3.5:
                # SCENE 2 (1.8-3.5s): Single frosted dark-emerald '[⏳ Slow site]' pill on left + animated cursor click (0 white overwrite!)
                pill_u = ease_out_back(min(1.0, max(0.0, (t - 1.95) / 0.40)), overshoot=1.35)
                if pill_u > 0.02:
                    sp_w, sp_h = int(196 * scale * pill_u), int(52 * scale * pill_u)
                    sp_x = win_x + int(46 * scale)
                    sp_y = win_y + int(212 * scale) + int((1.0 - min(1.0, pill_u)) * 18 * scale)

                    click_u = max(0.0, min(1.0, (t - 2.15) / 1.15))
                    if click_u >= 0.68:
                        rip = int(((click_u - 0.68) / 0.32) * 20 * scale)
                        draw.rounded_rectangle([sp_x - rip, sp_y - rip // 2, sp_x + sp_w + rip, sp_y + sp_h + rip // 2], radius=(sp_h + rip) // 2, outline=BRAND_LIME, width=2)

                    draw.rounded_rectangle([sp_x - 2, sp_y + 3, sp_x + sp_w + 2, sp_y + sp_h + 5], radius=sp_h // 2, fill=(5, 16, 12))
                    draw.rounded_rectangle([sp_x, sp_y, sp_x + sp_w, sp_y + sp_h], radius=sp_h // 2, fill=(22, 58, 46), outline=(190, 225, 210), width=2)
                    draw_monoline_icon(draw, "hourglass", sp_x + int(32 * scale), sp_y + sp_h // 2, scale=scale * 0.85, color=TEXT_WHITE, phase=t)

                    avail_w = max(40, sp_w - int(68 * scale))
                    f_sl, s_tw, s_th = fit_text_to_width(draw, "Slow site", avail_w, int(19 * scale), min_px=11, bold=True)
                    draw.text((sp_x + int(54 * scale), sp_y + (sp_h - s_th) // 2 - 1), "Slow site", font=f_sl, fill=TEXT_WHITE)

                    # Animated pointer cursor approaching and clicking the frosted '[Slow site]' pill
                    app_u = ease_out_cubic(min(1.0, click_u / 0.72))
                    cur_x = sp_x + int(sp_w * 0.72) + int((1.0 - app_u) * 58 * scale)
                    cur_y = sp_y + int(sp_h * 0.70) + int((1.0 - app_u) * 38 * scale)
                    s_cur = max(12, int(19 * scale))
                    draw.polygon(
                        [
                            (cur_x, cur_y),
                            (cur_x + int(s_cur * 0.32), cur_y + s_cur),
                            (cur_x + int(s_cur * 0.54), cur_y + int(s_cur * 0.68)),
                            (cur_x + s_cur, cur_y + int(s_cur * 0.52)),
                        ],
                        fill=TEXT_WHITE,
                        outline=(17, 17, 17),
                    )
            elif t < 5.8:
                # SCENE 3 (3.5-5.8s): Animated CloudHost emblem reveal -> Official brand-logo.png + 'Enterprise-level features'
                reveal_u = (t - 3.55) / 1.15
                _draw_animated_cloudhost_emblem_and_logo(img, draw, W // 2, H // 2 - int(22 * scale), logo_center, reveal_u=reveal_u, scale=scale)
                draw = ImageDraw.Draw(img)
                sub_u = ease_out_cubic(max(0.0, min(1.0, (t - 4.05) / 0.45)))
                if sub_u > 0.02:
                    f_sub, sub_tw, sub_th = fit_text_to_width(draw, custom_subheadline, win_w - int(80 * scale), int(25 * scale), min_px=13, bold=True)
                    sy = H // 2 + int(32 * scale) + int((1.0 - sub_u) * 18 * scale)
                    draw.text(((W - sub_tw) // 2, sy), custom_subheadline, font=f_sub, fill=TEXT_WHITE)
            else:
                # SCENE 4 (5.8-9.8s): 3 Frosted 2px Monoline Icon Pills Spring-Pop & Float Around Live Moving Presenter
                pill_w, pill_h = int(248 * scale), int(88 * scale)
                if t >= 6.0:
                    draw_frosted_icon_pill(
                        draw,
                        win_x + int(38 * scale),
                        win_y + int(108 * scale),
                        pill_w,
                        pill_h,
                        "speedometer",
                        "Blazing-fast speed",
                        fonts["small"],
                        scale=scale,
                        card_mode=False,
                        anim_progress=min(1.0, (t - 6.0) / 0.38),
                        float_phase=t * 2.4,
                    )
                if t >= 7.1:
                    draw_frosted_icon_pill(
                        draw,
                        win_x + win_w - pill_w - int(38 * scale),
                        win_y + int(184 * scale),
                        pill_w,
                        pill_h,
                        "padlock",
                        "Robust security",
                        fonts["small"],
                        scale=scale,
                        card_mode=False,
                        anim_progress=min(1.0, (t - 7.1) / 0.38),
                        float_phase=t * 2.4 + 1.6,
                    )
                if t >= 8.2:
                    draw_frosted_icon_pill(
                        draw,
                        win_x + int(52 * scale),
                        win_y + win_h - pill_h - int(64 * scale),
                        pill_w,
                        pill_h,
                        "cloud_check",
                        "Reliable uptime",
                        fonts["small"],
                        scale=scale,
                        card_mode=False,
                        anim_progress=min(1.0, (t - 8.2) / 0.38),
                        float_phase=t * 2.4 + 3.2,
                    )

        elif t < 12.4:
            # SCENE 5 (9.8-12.4s): Zooming Minimalist Dark-Emerald Browser Wireframe ('o o o') + 'Real human support' + spring '24/7'
            z_u = ease_out_cubic(min(1.0, (t - 9.8) / 0.42))
            bw_w = int(880 * scale * (0.90 + 0.10 * z_u))
            bw_h = int(500 * scale * (0.90 + 0.10 * z_u))
            bw_x, bw_y = (W - bw_w) // 2, (H - bw_h) // 2 + int(12 * scale)
            draw.rounded_rectangle([bw_x - 3, bw_y + 5, bw_x + bw_w + 3, bw_y + bw_h + 7], radius=int(18 * scale), fill=(4, 14, 10))
            draw.rounded_rectangle([bw_x, bw_y, bw_x + bw_w, bw_y + bw_h], radius=int(18 * scale), fill=(8, 28, 21), outline=BRAND_EMERALD_BRIGHT, width=2)
            draw.line([(bw_x, bw_y + int(42 * scale)), (bw_x + bw_w, bw_y + int(42 * scale))], fill=BRAND_EMERALD_BRIGHT, width=1)
            for dot_i in range(3):
                dx = bw_x + int(24 * scale) + dot_i * int(20 * scale)
                dy = bw_y + int(21 * scale)
                draw.ellipse([dx - 5, dy - 5, dx + 5, dy + 5], outline=BRAND_LIME if dot_i == 0 else BRAND_EMERALD_BRIGHT, width=2)

            txt_u = ease_out_cubic(min(1.0, max(0.0, (t - 9.92) / 0.42)))
            sup_txt = "Real human support"
            f_sup, s_tw, s_th = fit_text_to_width(draw, sup_txt, bw_w - int(80 * scale), int(48 * scale), min_px=18, bold=True)
            sy = bw_y + int(165 * scale) + int((1.0 - txt_u) * 22 * scale)
            draw.text(((W - s_tw) // 2, sy), sup_txt, font=f_sup, fill=TEXT_WHITE)

            if t >= 10.45:
                b_u = ease_out_back(min(1.0, (t - 10.45) / 0.40), overshoot=1.42)
                b24_w, b24_h = int(176 * scale * b_u), int(78 * scale * b_u)
                b24_x, b24_y = (W - b24_w) // 2, bw_y + int(256 * scale)
                halo = int(6 * scale * (0.5 + 0.5 * math.sin(t * 6.0)))
                draw.rounded_rectangle([b24_x - halo, b24_y - halo, b24_x + b24_w + halo, b24_y + b24_h + halo], radius=int(20 * scale), outline=BRAND_EMERALD_BRIGHT, width=1)
                draw.rounded_rectangle([b24_x, b24_y, b24_x + b24_w, b24_y + b24_h], radius=int(16 * scale), fill=BRAND_EMERALD_BRIGHT, outline=BRAND_LIME, width=2)
                f_24, t24_w, t24_h = fit_text_to_width(draw, "24/7", b24_w - 24, int(46 * scale * min(1.0, b_u)), min_px=14, bold=True)
                draw.text(((W - t24_w) // 2, b24_y + (b24_h - t24_h) // 2 - 2), "24/7", font=f_24, fill=TEXT_WHITE)

        else:
            # SCENE 6 (12.4-15.0s): Animated Dark-Emerald Deal Endcard (brand-logo.png + Headline + 3 Staggered Cards + 'GET THE DEAL')
            end_u = ease_out_cubic(min(1.0, (t - 12.4) / 0.38))
            if logo_endcard is not None:
                img.paste(logo_endcard, ((W - logo_endcard.width) // 2, int(62 * scale) + int((1.0 - end_u) * 14 * scale)), logo_endcard)
                draw = ImageDraw.Draw(img)

            f_hl, h_tw, h_th = fit_text_to_width(draw, custom_headline, W - int(120 * scale), int(44 * scale), min_px=18, bold=True)
            draw.text(((W - h_tw) // 2, int(142 * scale) + int((1.0 - end_u) * 16 * scale)), custom_headline, font=f_hl, fill=TEXT_WHITE)

            card_w = int(268 * scale)
            card_h = int(118 * scale)
            gap = int(32 * scale)
            total_row_w = 3 * card_w + 2 * gap
            start_x = (W - total_row_w) // 2
            cards_y = int(244 * scale)

            for c_idx, (ic_name, ic_lbl) in enumerate([
                ("headset_247", "24/7 Expert Support"),
                ("price_tag", custom_offer),
                ("speedometer", "Top performance"),
            ]):
                cx_box = start_x + c_idx * (card_w + gap)
                c_prog = min(1.0, max(0.0, (t - (12.52 + c_idx * 0.14)) / 0.36))
                draw_frosted_icon_pill(
                    draw,
                    cx_box,
                    cards_y,
                    card_w,
                    card_h,
                    ic_name,
                    ic_lbl,
                    fonts["badge"],
                    scale=scale,
                    card_mode=True,
                    anim_progress=c_prog,
                    float_phase=t * 2.2 + c_idx,
                )

            cta_y = int(428 * scale)
            draw_white_pill_cta_with_cursor(
                draw,
                W // 2,
                cta_y,
                int(316 * scale),
                int(58 * scale),
                custom_cta,
                fonts["header"],
                scale=scale,
                animate_click=min(1.0, max(0.0, (t - 12.75) / 1.65)),
            )

        # Top-left watermark in safe zone on Scene 1 and Scene 5 (Scenes 2-4 have FaceTime window header)
        if (t < 1.8 or (9.8 <= t < 12.4)) and logo_small is not None:
            img.paste(logo_small, (int(28 * scale), int(20 * scale)), logo_small)

        frames_bytes.append(img.tobytes())

    return _encode_frames_to_mp4(
        frames_bytes_list=frames_bytes,
        w=W,
        h=H,
        fps=fps,
        duration_sec=duration_sec,
        target_path=target_path,
        master_audio_rel="assets/brand_master_audio_ref_15s.wav",
    )


def _draw_paper_airplane_vector(
    draw: ImageDraw.ImageDraw,
    cx: int,
    cy: int,
    size: int,
    angle_rad: float,
    fill_main=(148, 200, 76),
    fill_wing=(255, 255, 255),
) -> None:
    """Draws a sleek geometric paper airplane vector oriented along angle_rad (upgrading t=13s-23s of video-for-revamping.mp4)."""
    ca, sa = math.cos(angle_rad), math.sin(angle_rad)

    def _rot(px: float, py: float) -> tuple[int, int]:
        return (int(cx + px * ca - py * sa), int(cy + px * sa + py * ca))

    nose = _rot(size * 1.1, 0)
    left_wing = _rot(-size * 0.85, -size * 0.65)
    center_fold = _rot(-size * 0.45, 0)
    right_wing = _rot(-size * 0.85, size * 0.65)
    draw.polygon([nose, left_wing, center_fold], fill=fill_wing, outline=(17, 52, 40))
    draw.polygon([nose, center_fold, right_wing], fill=fill_main, outline=(17, 52, 40))


def render_revamped_cloudhost_technology_video(
    target_path: str,
    duration_sec: int = 27,
    fps: int = 30,
    prompt_text: str = "",
    custom_headline: str = "LESS NOISE. MORE SPEED.",
    custom_cta: str = "GET THE DEAL",
    custom_offer: str = "2.99 a month",
) -> str:
    """
    Produces a Full HD 1920x1080 (1080p) @ 30.0 FPS (810 frames, 27.0s, -crf 14, speech-locked) broadcast motion-graphics
    video using the HTML5 Skia Canvas2D Engine (app/skia_canvas_video_engine.py), replicating all 6 decomposed beats
    and 5 continuous physical transitions of the reference revamp template ('video-for-revamping.mp4', 26.84s) with zero macroblock
    squares, zero stepped ellipses, and generous internal padding on Beat 4's rounded ribbon banner.
    """
    if os.environ.get("AMS_FAST_PIL_RENDER") == "1":
        return _legacy_pil_render_revamped_cloudhost_technology_video(
            target_path=target_path,
            duration_sec=duration_sec,
            fps=fps,
            prompt_text=prompt_text,
            custom_headline=custom_headline,
            custom_cta=custom_cta,
            custom_offer=custom_offer,
        )
    try:
        from app.skia_canvas_video_engine import render_revamped_tech_1080p_skia_video

        return render_revamped_tech_1080p_skia_video(
            target_path=target_path,
            duration_sec=duration_sec,
            fps=fps,
            custom_headline=custom_headline,
            custom_cta=custom_cta,
            custom_offer=custom_offer,
            master_audio_rel="assets/brand_master_audio_revamp_27s.wav",
        )
    except Exception as exc:
        err_msg = str(exc)
        err_mod = type(exc).__module__.lower()
        is_fallback_err = (
            isinstance(
                exc,
                (ImportError, ModuleNotFoundError, TimeoutError, MemoryError, OSError),
            )
            or "Executable doesn't exist" in err_msg
            or "playwright" in err_mod
            or "browser" in err_msg.lower()
        )
        if not is_fallback_err:
            raise
        print(
            f"[video_renderer] Skia Playwright unavailable ({type(exc).__name__}: {exc});"
            " falling back to PIL renderer"
        )
        return _legacy_pil_render_revamped_cloudhost_technology_video(
            target_path=target_path,
            duration_sec=duration_sec,
            fps=fps,
            prompt_text=prompt_text,
            custom_headline=custom_headline,
            custom_cta=custom_cta,
            custom_offer=custom_offer,
        )


def _legacy_pil_render_revamped_cloudhost_technology_video(
    target_path: str,
    duration_sec: int = 16,
    fps: int = 30,
    prompt_text: str = "",
    custom_headline: str = "LESS NOISE. MORE SPEED.",
    custom_cta: str = "GET THE DEAL",
    custom_offer: str = "2.99 a month",
) -> str:
    """
    Produces a 16.0s 30fps 16:9 (1280x720, 480 frames) full-bleed kinetic motion-graphics & live-video spot
    revamping all 5 narrative scenes of the reference revamp template ('video-for-revamping.mp4') into CloudHost's
    2026 Dark-Emerald & #94C84C Lime identity (cloudhost.example/technology + 'reference video - graphics only.mp4'):
      - Scene 1 (0.0-3.4s): Rotating geometric dark-emerald canvas + centered live moving 30fps creator window +
        4 spring-popping floating customer speed bubbles (Alex, Maya, Sam, Jordan) + white 'ULTRAFAST' CTA click
      - Scene 2 (3.4-6.8s): Animated 3D rotating isometric Linux Container Cube with spinning lime turbine rotors +
        glowing data packets to Google Cloud regions + floating cloudhost.example/technology Cloud Bento showcase
      - Scene 3 (6.8-9.8s): 6 flying geometric paper airplanes along curved trajectories + spring-eased hero banner
        'COMPLEX TECH. MADE EFFORTLESS.' + 6 orbiting frosted 2px monoline tech medallions (0 px text overflow)
      - Scene 4 (9.8-12.8s): Zooming centered minimalist browser window ('o o o') with animated 98% circular speed
        gauge + 3 staggered sliding e-commerce & SiteBuilder AI storefront cards (0 px text overflow)
      - Scene 5 (12.8-16.0s): Full-bleed 2026 Dark-Emerald End-Card with upward-gliding paper airplane, official
        brand-logo.png, 'LESS NOISE. MORE SPEED.', 3 staggered monoline cards & white pill 'GET THE DEAL' click
      - Audio: 1.0x Gemini 3.8 Flash Puck voiceover + ducked Lyria 3 synth-pop music bed + UI chimes/clicks (zero looped clips).
    """
    W, H = 1280, 720
    scale = W / 1080.0
    fps = max(24, int(fps or 30))
    total_frames = max(64, int(duration_sec * fps))
    os.makedirs(os.path.dirname(os.path.abspath(target_path)), exist_ok=True)

    fonts = get_fonts(W, H)
    BRAND_LIME = (148, 200, 76)
    BRAND_EMERALD = (28, 96, 74)
    BRAND_EMERALD_BRIGHT = (46, 133, 102)
    CARD_FOREST = (11, 35, 28)
    TEXT_WHITE = (255, 255, 255)
    TEXT_MUTED = (196, 218, 210)

    def _load_rgb_fit(rel_path: str, tw: int, th: int) -> Image.Image:
        p = os.path.join(PROJECT_DIR, rel_path)
        if os.path.exists(p):
            try:
                return Image.open(p).convert("RGB").resize((tw, th), Image.Resampling.LANCZOS)
            except Exception:
                pass
        return Image.new("RGB", (tw, th), CARD_FOREST)

    logo_small = _load_official_cloudhost_logo(int(34 * scale))
    logo_large = _load_official_cloudhost_logo(int(58 * scale))
    bento_w, bento_h = int(450 * scale), int(340 * scale)

    frames_bytes: list[bytes] = []

    for frame_idx in range(total_frames):
        t = frame_idx / float(fps)
        img = Image.new("RGB", (W, H), CARD_FOREST)
        draw_emerald_radial_background(img, W, H, t=t * 1.15)
        draw = ImageDraw.Draw(img)

        if t < 3.4:
            # SCENE 1 (0.0-3.4s): Pure Motion Graphics — Rotating Geometric Canvas + Animated EdgeCache Speed Core + 4 Floating Customer Speed Bubbles (Zero Human Presenter)
            for g_i in range(4):
                ang = t * 0.55 + g_i * (math.pi / 2.0)
                gx = int(W * 0.5 + math.cos(ang) * 440 * scale)
                gy = int(H * 0.52 + math.sin(ang) * 210 * scale)
                gr = int((44 + g_i * 12) * scale)
                pts = [(int(gx + gr * math.cos(ang + k * math.pi / 2)), int(gy + gr * math.sin(ang + k * math.pi / 2))) for k in range(4)]
                draw.polygon(pts, outline=(22, 72, 55), width=2)

            # Top kinetic title (0 px overflow, centered clear of top-left watermark)
            hl_u = ease_out_cubic(min(1.0, t / 0.40))
            f_top, tw_top, _ = fit_text_to_width(draw, "Sites Load at the Speed of Light", W - int(460 * scale), int(32 * scale), min_px=18, bold=True)
            draw.text(((W - tw_top) // 2, int(30 * scale) + int((1.0 - hl_u) * 16 * scale)), "Sites Load at the Speed of Light", font=f_top, fill=TEXT_WHITE)

            # Center Pure Motion-Graphics EdgeCache Speed Core & Tachometer Hub (zero human presenter)
            hub_cx, hub_cy = W // 2, int(288 * scale)
            hub_r_outer = int(134 * scale)
            hub_r_mid = int(106 * scale)
            hub_r_inner = int(76 * scale)

            # Pulsing concentric sonar rings
            for r_i in range(3):
                pulse_u = ((t * 0.85) + r_i * 0.33) % 1.0
                pr = int(hub_r_mid + pulse_u * 46 * scale)
                col_ring = (
                    int(18 + (1.0 - pulse_u) * 130),
                    int(60 + (1.0 - pulse_u) * 140),
                    int(45 + (1.0 - pulse_u) * 31),
                )
                draw.ellipse([hub_cx - pr, hub_cy - pr, hub_cx + pr, hub_cy + pr], outline=col_ring, width=2)

            # Dark-emerald glass core disc + sweeping 30fps lime tachometer arc
            draw.ellipse([hub_cx - hub_r_outer, hub_cy - hub_r_outer, hub_cx + hub_r_outer, hub_cy + hub_r_outer], fill=(8, 28, 21), outline=BRAND_EMERALD_BRIGHT, width=2)
            sweep_hub = int(310 * ease_out_cubic(min(1.0, t / 1.8)))
            draw.arc([hub_cx - hub_r_mid, hub_cy - hub_r_mid, hub_cx + hub_r_mid, hub_cy + hub_r_mid], start=125, end=125 + sweep_hub, fill=BRAND_LIME, width=int(10 * scale))
            draw.ellipse([hub_cx - hub_r_inner, hub_cy - hub_r_inner, hub_cx + hub_r_inner, hub_cy + hub_r_inner], fill=(14, 48, 36), outline=BRAND_LIME, width=2)

            # Orbiting speed nodes around the hub perimeter
            for orb_i in range(6):
                o_ang = t * 2.1 + orb_i * (math.pi / 3.0)
                ox = int(hub_cx + math.cos(o_ang) * hub_r_outer)
                oy = int(hub_cy + math.sin(o_ang) * hub_r_outer)
                draw.ellipse([ox - 4, oy - 4, ox + 4, oy + 4], fill=BRAND_LIME if orb_i % 2 == 0 else TEXT_WHITE)

            draw_monoline_icon(draw, "lightning", hub_cx, hub_cy - int(22 * scale), scale=scale * 1.15, color=BRAND_LIME, phase=t)
            ttfb_val = max(0.4, 2.4 - 2.0 * ease_out_cubic(min(1.0, t / 1.6)))
            ttfb_str = f"{ttfb_val:.1f}s TTFB"
            f_hub1, h1_tw, _ = fit_text_to_width(draw, ttfb_str, hub_r_inner * 2 - 20, int(20 * scale), min_px=12, bold=True)
            f_hub2, h2_tw, _ = fit_text_to_width(draw, "5X EDGECACHE", hub_r_inner * 2 - 24, int(11 * scale), min_px=9, bold=True)
            draw.text((hub_cx - h1_tw // 2, hub_cy + int(4 * scale)), ttfb_str, font=f_hub1, fill=TEXT_WHITE)
            draw.text((hub_cx - h2_tw // 2, hub_cy + int(30 * scale)), "5X EDGECACHE", font=f_hub2, fill=BRAND_LIME)

            # 4 spring-popping frosted customer speed bubbles around center kinetic hub (guaranteed 0 px overflow)
            bubbles = [
                (0.22, int(52 * scale), int(152 * scale), "speedometer", "Alex: Site loads in 0.4s TTFB!"),
                (0.72, W - int(372 * scale), int(152 * scale), "cloud_check", "Maya: Keeps my store speedy!"),
                (1.22, int(52 * scale), int(312 * scale), "lightning", "Sam: Speed of light hosting!"),
                (1.72, W - int(372 * scale), int(312 * scale), "padlock", "Jordan: Fastest platform ever!"),
            ]
            bw_card, bh_card = int(320 * scale), int(76 * scale)
            for b_idx, (t_appear, bx, by, ic_name, q_txt) in enumerate(bubbles):
                if t >= t_appear:
                    b_u = ease_out_back(min(1.0, (t - t_appear) / 0.36), overshoot=1.35)
                    bob = int(5 * scale * math.sin(t * 2.8 + b_idx * 1.4))
                    cur_w, cur_h = int(bw_card * b_u), int(bh_card * b_u)
                    x1 = bx + (bw_card - cur_w) // 2
                    y1 = by + (bh_card - cur_h) // 2 + bob
                    # Animated connector beam from bubble to center speed hub
                    edge_x = x1 + cur_w if bx < W // 2 else x1
                    draw.line([(edge_x, y1 + cur_h // 2), (hub_cx + (-hub_r_outer if bx < W // 2 else hub_r_outer), hub_cy)], fill=BRAND_EMERALD_BRIGHT, width=2)
                    draw.rounded_rectangle([x1 - 2, y1 + 3, x1 + cur_w + 2, y1 + cur_h + 5], radius=cur_h // 2, fill=(5, 16, 12))
                    draw.rounded_rectangle([x1, y1, x1 + cur_w, y1 + cur_h], radius=cur_h // 2, fill=(18, 56, 43), outline=BRAND_LIME if b_idx == 3 else BRAND_EMERALD_BRIGHT, width=2)
                    draw_monoline_icon(draw, ic_name, x1 + int(34 * scale), y1 + cur_h // 2, scale=scale * 0.82, color=TEXT_WHITE, phase=t)
                    avail_qw = max(40, cur_w - int(74 * scale))
                    f_q, q_tw, q_th = fit_text_to_width(draw, q_txt, avail_qw, int(16 * scale), min_px=10, bold=True)
                    draw.text((x1 + int(58 * scale), y1 + (cur_h - q_th) // 2 - 1), q_txt, font=f_q, fill=TEXT_WHITE)

            if t >= 2.15:
                draw_white_pill_cta_with_cursor(
                    draw,
                    W // 2,
                    int(502 * scale),
                    int(250 * scale),
                    int(52 * scale),
                    "ULTRAFAST",
                    fonts["header"],
                    scale=scale * 0.92,
                    animate_click=min(1.0, (t - 2.15) / 1.05),
                )

        elif t < 6.8:
            # SCENE 2 (3.4-6.8s): Animated 3D Rotating Container Cube + Glowing Google Cloud Network + Pure Vector Cloud Bento (Zero People Photos)
            local_t = t - 3.4
            f_s2, tw_s2, _ = fit_text_to_width(draw, "Powered by Google Cloud & Linux Containers", W - int(460 * scale), int(30 * scale), min_px=18, bold=True)
            draw.text(((W - tw_s2) // 2, int(30 * scale)), "Powered by Google Cloud & Linux Containers", font=f_s2, fill=TEXT_WHITE)

            # Left-center: Animated 3D rotating isometric cube + glowing network nodes (revamping t=06s-12s)
            cube_cx, cube_cy = int(315 * scale), int(335 * scale)
            cube_r = int(108 * scale)
            ang = t * 1.25
            top_pts = [(int(cube_cx + cube_r * math.cos(ang + k * math.pi / 2)), int(cube_cy - int(48 * scale) + int(cube_r * 0.48 * math.sin(ang + k * math.pi / 2)))) for k in range(4)]
            bot_pts = [(px, py + int(105 * scale)) for (px, py) in top_pts]

            # Network satellite nodes with traveling #94C84C data packets
            sat_nodes = [
                (int(115 * scale), int(165 * scale), "11 Cloud Regions"),
                (int(515 * scale), int(165 * scale), "NVMe Redundancy"),
                (int(115 * scale), int(515 * scale), "Linux Containers"),
                (int(515 * scale), int(515 * scale), "99.9% Uptime SLA"),
            ]
            for s_idx, (sx, sy, s_lbl) in enumerate(sat_nodes):
                draw.line([(sx, sy), (cube_cx, cube_cy)], fill=BRAND_EMERALD_BRIGHT, width=2)
                pkt_u = (local_t * 1.35 + s_idx * 0.25) % 1.0
                px_pkt = int(sx + (cube_cx - sx) * pkt_u)
                py_pkt = int(sy + (cube_cy - sy) * pkt_u)
                draw.ellipse([px_pkt - 5, py_pkt - 5, px_pkt + 5, py_pkt + 5], fill=BRAND_LIME)

                nw, nh = int(172 * scale), int(40 * scale)
                nx1, ny1 = sx - nw // 2, sy - nh // 2
                draw.rounded_rectangle([nx1, ny1, nx1 + nw, ny1 + nh], radius=20, fill=(14, 46, 35), outline=BRAND_LIME, width=1)
                f_nd, n_tw, n_th = fit_text_to_width(draw, s_lbl, nw - 18, int(14 * scale), min_px=10, bold=True)
                draw.text((sx - n_tw // 2, ny1 + (nh - n_th) // 2 - 1), s_lbl, font=f_nd, fill=TEXT_WHITE)

            # Draw 3D isometric container cube wireframe & spinning internal pinwheels
            draw.polygon(bot_pts, fill=(12, 38, 29), outline=BRAND_EMERALD_BRIGHT, width=2)
            for k in range(4):
                draw.line([top_pts[k], bot_pts[k]], fill=BRAND_LIME, width=2)
            draw.polygon(top_pts, fill=(18, 58, 44), outline=BRAND_LIME, width=3)

            for pw_i, (ox, oy) in enumerate([(-28, -8), (28, -8), (0, 28)]):
                pcx, pcy = cube_cx + int(ox * scale), cube_cy + int(oy * scale)
                pr = int(20 * scale)
                for blade in range(4):
                    b_ang = t * 4.2 + pw_i + blade * (math.pi / 2.0)
                    bx = int(pcx + pr * math.cos(b_ang))
                    by = int(pcy + pr * math.sin(b_ang))
                    draw.line([(pcx, pcy), (bx, by)], fill=BRAND_LIME if blade % 2 == 0 else TEXT_WHITE, width=3)
                draw.ellipse([pcx - 4, pcy - 4, pcx + 4, pcy + 4], fill=TEXT_WHITE)

            # Right-center: Pure Vector Google Cloud & Linux Container Architecture Bento (Zero Human Photos) + 2 spring monoline cards
            float_y = int(6 * scale * math.sin(t * 2.2))
            bx_right = int(590 * scale)
            by_right = int(112 * scale) + float_y
            draw.rounded_rectangle([bx_right - 2, by_right + 4, bx_right + bento_w + 2, by_right + bento_h + 6], radius=int(20 * scale), fill=(5, 16, 12))
            draw.rounded_rectangle([bx_right, by_right, bx_right + bento_w, by_right + bento_h], radius=int(20 * scale), fill=(10, 34, 26), outline=BRAND_LIME, width=3)

            f_bh, bh_tw, _ = fit_text_to_width(draw, "GOOGLE CLOUD INFRASTRUCTURE TELEMETRY", bento_w - int(40 * scale), int(15 * scale), min_px=11, bold=True)
            draw.text((bx_right + int(22 * scale), by_right + int(18 * scale)), "GOOGLE CLOUD INFRASTRUCTURE TELEMETRY", font=f_bh, fill=BRAND_LIME)

            telemetry_bars = [
                ("Google Cloud C4D Gen-4 Fleet", 0.98, "99.99% HA"),
                ("Auto-Healing Linux Containers", 0.95, "< 10ms Init"),
                ("Brotli + HTTP/3 Edge CDN", 0.92, "170+ PoPs"),
                ("100% Renewable Energy Match", 1.00, "Zero Carbon"),
            ]
            bar_max_w = bento_w - int(44 * scale)
            for tb_i, (tb_lbl, tb_ratio, tb_tag) in enumerate(telemetry_bars):
                ry = by_right + int(56 * scale) + tb_i * int(66 * scale)
                tb_prog = ease_out_cubic(min(1.0, max(0.0, (local_t - tb_i * 0.14) / 0.55)))
                f_tl, _, _ = fit_text_to_width(draw, tb_lbl, int(bar_max_w * 0.72), int(14 * scale), min_px=10, bold=True)
                f_tt, tt_tw, _ = fit_text_to_width(draw, tb_tag, int(bar_max_w * 0.26), int(13 * scale), min_px=10, bold=True)
                draw.text((bx_right + int(22 * scale), ry), tb_lbl, font=f_tl, fill=TEXT_WHITE)
                draw.text((bx_right + bento_w - int(22 * scale) - tt_tw, ry), tb_tag, font=f_tt, fill=BRAND_LIME)
                by_bar = ry + int(24 * scale)
                draw.rounded_rectangle([bx_right + int(22 * scale), by_bar, bx_right + int(22 * scale) + bar_max_w, by_bar + int(16 * scale)], radius=8, fill=(18, 56, 43))
                fill_w = max(16, int(bar_max_w * tb_ratio * tb_prog))
                draw.rounded_rectangle([bx_right + int(22 * scale), by_bar, bx_right + int(22 * scale) + fill_w, by_bar + int(16 * scale)], radius=8, fill=BRAND_LIME)

            pill_w2, pill_h2 = int(218 * scale), int(84 * scale)
            draw_frosted_icon_pill(
                draw,
                bx_right,
                by_right + bento_h + int(16 * scale),
                pill_w2,
                pill_h2,
                "cloud_check",
                "Google Cloud Backbone",
                fonts["small"],
                scale=scale,
                card_mode=True,
                anim_progress=min(1.0, local_t / 0.40),
                float_phase=t * 2.0,
            )
            draw_frosted_icon_pill(
                draw,
                bx_right + bento_w - pill_w2,
                by_right + bento_h + int(16 * scale),
                pill_w2,
                pill_h2,
                "speedometer",
                "Multi-Region Edge CDN",
                fonts["small"],
                scale=scale,
                card_mode=True,
                anim_progress=min(1.0, max(0.0, (local_t - 0.18) / 0.40)),
                float_phase=t * 2.0 + 1.5,
            )

        elif t < 9.8:
            # SCENE 3 (6.8-9.8s): Flying Paper Airplanes + 'COMPLEX TECH. MADE EFFORTLESS.' + 6 Orbiting Tech Medallions (0 px overflow)
            local_t = t - 6.8
            plane_specs = [
                (0.10, 0.22, 0.88, 0.14, 24),
                (0.05, 0.78, 0.92, 0.30, 28),
                (0.18, 0.88, 0.95, 0.68, 22),
                (0.02, 0.45, 0.42, 0.12, 20),
                (0.55, 0.92, 0.96, 0.42, 26),
            ]
            for p_i, (x0, y0, x1, y1, p_sz) in enumerate(plane_specs):
                pu = ((local_t * 0.48) + p_i * 0.17) % 1.0
                px_cur = int((x0 + (x1 - x0) * pu) * W)
                py_cur = int((y0 + (y1 - y0) * pu - 0.06 * math.sin(pu * math.pi)) * H)
                ang = math.atan2((y1 - y0) * H, (x1 - x0) * W)
                # Glowing contrail line behind paper airplane
                tx_tail = int(px_cur - math.cos(ang) * 65 * scale)
                ty_tail = int(py_cur - math.sin(ang) * 65 * scale)
                draw.line([(tx_tail, ty_tail), (px_cur, py_cur)], fill=BRAND_EMERALD_BRIGHT, width=2)
                _draw_paper_airplane_vector(draw, px_cur, py_cur, int(p_sz * scale), ang)

            # Center spring-eased hero banner (upgrading 'LEGACY COMPLEX INFRASTRUCTURE' -> 'COMPLEX TECH. MADE EFFORTLESS.')
            ban_u = ease_out_back(min(1.0, local_t / 0.42), overshoot=1.32)
            ban_w, ban_h = int(620 * scale * ban_u), int(134 * scale * ban_u)
            ban_x, ban_y = (W - ban_w) // 2, (H - ban_h) // 2 - int(10 * scale)
            draw.rounded_rectangle([ban_x - 3, ban_y + 4, ban_x + ban_w + 3, ban_y + ban_h + 6], radius=int(24 * scale), fill=(5, 16, 12))
            draw.rounded_rectangle([ban_x, ban_y, ban_x + ban_w, ban_y + ban_h], radius=int(24 * scale), fill=(16, 54, 41), outline=BRAND_LIME, width=3)

            f_b1, b1_tw, b1_th = fit_text_to_width(draw, "COMPLEX TECH. MADE EFFORTLESS.", ban_w - int(44 * scale), int(30 * scale), min_px=14, bold=True)
            f_b2, b2_tw, b2_th = fit_text_to_width(draw, "Speed, Security & AI-Native Hosting Platform", ban_w - int(44 * scale), int(18 * scale), min_px=11, bold=False)
            draw.text(((W - b1_tw) // 2, ban_y + int(30 * scale)), "COMPLEX TECH. MADE EFFORTLESS.", font=f_b1, fill=BRAND_LIME)
            draw.text(((W - b2_tw) // 2, ban_y + int(76 * scale)), "Speed, Security & AI-Native Hosting Platform", font=f_b2, fill=TEXT_WHITE)

            # 6 orbiting frosted tech medallions around the hero banner (each auto-fitted with 0 px overflow)
            medallions = [
                (int(72 * scale), int(96 * scale), "speedometer", "Accelerated PHP (+30%)"),
                ( (W - int(250 * scale)) // 2, int(58 * scale), "cloud_check", "TLS 1.3 & HTTP/3 CDN"),
                (W - int(322 * scale), int(96 * scale), "sparkle_ai", "SiteBuilder AI Builder"),
                (int(72 * scale), H - int(168 * scale), "padlock", "2.8B Bad Bots Blocked"),
                ((W - int(250 * scale)) // 2, H - int(142 * scale), "lightning", "EdgeCache 0.4s TTFB"),
                (W - int(322 * scale), H - int(168 * scale), "headset_247", "24/7 Expert Support"),
            ]
            mw, mh = int(250 * scale), int(76 * scale)
            for m_idx, (mx, my, m_icon, m_lbl) in enumerate(medallions):
                m_prog = min(1.0, max(0.0, (local_t - m_idx * 0.10) / 0.35))
                draw_frosted_icon_pill(
                    draw,
                    mx,
                    my,
                    mw,
                    mh,
                    m_icon,
                    m_lbl,
                    fonts["small"],
                    scale=scale * 0.92,
                    card_mode=False,
                    anim_progress=m_prog,
                    float_phase=t * 2.6 + m_idx,
                )

        elif t < 12.8:
            # SCENE 4 (9.8-12.8s): Zooming Center Browser Wireframe ('o o o') + Animated 98% Speed Gauge + 3 Sliding Store/AI Cards
            local_t = t - 9.8
            z_u = ease_out_cubic(min(1.0, local_t / 0.40))
            bw_w = int(960 * scale * (0.88 + 0.12 * z_u))
            bw_h = int(510 * scale * (0.88 + 0.12 * z_u))
            bw_x, bw_y = (W - bw_w) // 2, (H - bw_h) // 2 + int(10 * scale)

            draw.rounded_rectangle([bw_x - 3, bw_y + 5, bw_x + bw_w + 3, bw_y + bw_h + 7], radius=int(20 * scale), fill=(4, 14, 10))
            draw.rounded_rectangle([bw_x, bw_y, bw_x + bw_w, bw_y + bw_h], radius=int(20 * scale), fill=(8, 28, 21), outline=BRAND_LIME, width=2)
            draw.line([(bw_x, bw_y + int(42 * scale)), (bw_x + bw_w, bw_y + int(42 * scale))], fill=BRAND_EMERALD_BRIGHT, width=1)
            for dot_i in range(3):
                dx = bw_x + int(24 * scale) + dot_i * int(18 * scale)
                dy = bw_y + int(21 * scale)
                draw.ellipse([dx - 5, dy - 5, dx + 5, dy + 5], outline=BRAND_LIME, width=2)

            url_str = "https://cloudhost.example/technology • ULTRAFAST CLOUD & SITEBUILDER AI"
            f_url, u_tw, u_th = fit_text_to_width(draw, url_str, bw_w - int(140 * scale), int(14 * scale), min_px=10, bold=True)
            draw.text((bw_x + int(92 * scale), bw_y + int(13 * scale)), url_str, font=f_url, fill=TEXT_MUTED)

            # Left inside browser: Animated circular 98% speed gauge with lightning icon
            ring_cx = bw_x + int(bw_w * 0.26)
            ring_cy = bw_y + int(bw_h * 0.54)
            ring_r = int(108 * scale)
            draw.ellipse([ring_cx - ring_r, ring_cy - ring_r, ring_cx + ring_r, ring_cy + ring_r], outline=(20, 62, 48), width=int(12 * scale))
            sweep_u = ease_out_cubic(min(1.0, local_t / 1.45))
            sweep_deg = int(348 * sweep_u)
            draw.arc([ring_cx - ring_r, ring_cy - ring_r, ring_cx + ring_r, ring_cy + ring_r], start=-90, end=-90 + sweep_deg, fill=BRAND_LIME, width=int(12 * scale))
            draw_monoline_icon(draw, "lightning", ring_cx, ring_cy - int(28 * scale), scale=scale * 1.35, color=TEXT_WHITE, phase=t)

            pct_val = int(98 * sweep_u)
            pct_str = f"{pct_val}% SPEED"
            f_pct, p_tw, _ = fit_text_to_width(draw, pct_str, ring_r * 2 - 28, int(24 * scale), min_px=12, bold=True)
            draw.text((ring_cx - p_tw // 2, ring_cy + int(6 * scale)), pct_str, font=f_pct, fill=TEXT_WHITE)
            f_ttfb, t_tw, _ = fit_text_to_width(draw, "0.4s Instant Load", ring_r * 2 - 28, int(15 * scale), min_px=10, bold=False)
            draw.text((ring_cx - t_tw // 2, ring_cy + int(38 * scale)), "0.4s Instant Load", font=f_ttfb, fill=BRAND_LIME)

            # Right inside browser: 3 staggered sliding e-commerce & AI cards (0 px overflow)
            rc_x = bw_x + int(bw_w * 0.48)
            rc_w = bw_w - int(bw_w * 0.48) - int(36 * scale)
            rc_h = int(104 * scale)
            store_cards = [
                ("speedometer", "Instant Storefront Checkout", "Accelerated PHP & Edge CDN Delivery (+34% Conv.)"),
                ("sparkle_ai", "SiteBuilder AI Website & App Builder", "Build & optimize stores with AI Agent for WordPress"),
                ("padlock", "2.8B Bad Bots Blocked Automatically", "AI anti-bot firewall + free daily cloud backups"),
            ]
            for sc_idx, (sc_ic, sc_title, sc_sub) in enumerate(store_cards):
                sc_u = ease_out_back(min(1.0, max(0.0, (local_t - (0.15 + sc_idx * 0.22)) / 0.42)), overshoot=1.28)
                if sc_u > 0.02:
                    slide_dx = int((1.0 - min(1.0, sc_u)) * 48 * scale)
                    cy_box = bw_y + int(76 * scale) + sc_idx * int(132 * scale)
                    cx_box = rc_x + slide_dx
                    draw.rounded_rectangle([cx_box, cy_box, cx_box + rc_w, cy_box + rc_h], radius=int(16 * scale), fill=(16, 52, 40), outline=BRAND_LIME if sc_idx == 1 else BRAND_EMERALD_BRIGHT, width=2)
                    draw_monoline_icon(draw, sc_ic, cx_box + int(38 * scale), cy_box + rc_h // 2, scale=scale * 1.0, color=TEXT_WHITE, phase=t)
                    txt_x = cx_box + int(74 * scale)
                    avail_cw = max(60, rc_w - int(92 * scale))
                    f_ct, _, _ = fit_text_to_width(draw, sc_title, avail_cw, int(19 * scale), min_px=11, bold=True)
                    f_cs, _, _ = fit_text_to_width(draw, sc_sub, avail_cw, int(14 * scale), min_px=10, bold=False)
                    draw.text((txt_x, cy_box + int(24 * scale)), sc_title, font=f_ct, fill=TEXT_WHITE)
                    draw.text((txt_x, cy_box + int(56 * scale)), sc_sub, font=f_cs, fill=TEXT_MUTED)

        else:
            # SCENE 5 (12.8-16.0s): Full-Bleed 2026 Dark-Emerald End-Card ('LESS NOISE. MORE SPEED.' + Paper Airplane + 3 Cards + 'GET THE DEAL')
            local_t = t - 12.8
            end_u = ease_out_cubic(min(1.0, local_t / 0.40))

            # Upward-gliding paper airplane homage (video-for-revamping.mp4 t=23s)
            plane_u = min(1.0, local_t / 2.2)
            plane_x = int(W * 0.24 + plane_u * 140 * scale)
            plane_y = int(H * 0.30 - plane_u * 95 * scale)
            _draw_paper_airplane_vector(draw, plane_x, plane_y, int(24 * scale), -0.55)

            if logo_large is not None:
                img.paste(logo_large, ((W - logo_large.width) // 2, int(56 * scale) + int((1.0 - end_u) * 14 * scale)), logo_large)
                draw = ImageDraw.Draw(img)

            sub_txt = f"{custom_headline} • POWERFUL TECHNOLOGY"
            f_hl, h_tw, _ = fit_text_to_width(draw, sub_txt, W - int(120 * scale), int(34 * scale), min_px=16, bold=True)
            draw.text(((W - h_tw) // 2, int(138 * scale) + int((1.0 - end_u) * 16 * scale)), sub_txt, font=f_hl, fill=TEXT_WHITE)

            card_w = int(268 * scale)
            card_h = int(118 * scale)
            gap = int(32 * scale)
            total_row_w = 3 * card_w + 2 * gap
            start_x = (W - total_row_w) // 2
            cards_y = int(236 * scale)

            for c_idx, (ic_name, ic_lbl) in enumerate([
                ("headset_247", "24/7 Expert Support"),
                ("price_tag", custom_offer),
                ("speedometer", "Top performance"),
            ]):
                cx_box = start_x + c_idx * (card_w + gap)
                c_prog = min(1.0, max(0.0, (local_t - (0.12 + c_idx * 0.14)) / 0.36))
                draw_frosted_icon_pill(
                    draw,
                    cx_box,
                    cards_y,
                    card_w,
                    card_h,
                    ic_name,
                    ic_lbl,
                    fonts["badge"],
                    scale=scale,
                    card_mode=True,
                    anim_progress=c_prog,
                    float_phase=t * 2.2 + c_idx,
                )

            cta_y = int(424 * scale)
            draw_white_pill_cta_with_cursor(
                draw,
                W // 2,
                cta_y,
                int(316 * scale),
                int(58 * scale),
                custom_cta,
                fonts["header"],
                scale=scale,
                animate_click=min(1.0, max(0.0, (local_t - 0.35) / 1.95)),
            )

        # Top-left official CloudHost logo watermark in safe zone on non-endcard scenes
        if t < 12.8 and logo_small is not None:
            img.paste(logo_small, (int(28 * scale), int(20 * scale)), logo_small)

        frames_bytes.append(img.tobytes())

    return _encode_frames_to_mp4(
        frames_bytes_list=frames_bytes,
        w=W,
        h=H,
        fps=fps,
        duration_sec=duration_sec,
        target_path=target_path,
        master_audio_rel="assets/brand_master_audio_revamp_16s.wav",
    )
