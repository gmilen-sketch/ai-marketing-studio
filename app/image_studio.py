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

import os
import json
import hashlib
import time
import re
import math
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageEnhance

PROJECT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ASSETS_DIR = os.path.join(PROJECT_DIR, "assets")

# Official CloudHost Brand Colors
BRAND_LOGO_GREEN = (150, 203, 76)      # Hex #96CB4C
BRAND_LOGO_BLACK = (51, 50, 48)        # Hex #333230
BRAND_GOLD_STARS = (255, 215, 0)       # Trustpilot Gold


def get_safe_font(size: int):
    """Safely resolves system truetype fonts across Linux/Cloud Run environments with graceful fallback."""
    font_paths = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        "/usr/share/fonts/truetype/freefont/FreeSansBold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ]
    for font_path in font_paths:
        if os.path.exists(font_path):
            try:
                return ImageFont.truetype(font_path, size)
            except Exception:
                pass
    return ImageFont.load_default()


def overlay_official_logo(img, x=60, y=45, logo_type="white", brand_name="CloudHost"):
    """Overlays official cloud hosting transparent PNG logo from brand-assets or dynamic brand typography."""
    logo_filename = "brand_logo_white.png" if logo_type == "white" else "brand_logo_black.png"
    logo_path = os.path.join(ASSETS_DIR, logo_filename)

    if os.path.exists(logo_path):
        try:
            logo_img = Image.open(logo_path).convert("RGBA")
            logo_img = logo_img.resize((230, 46), Image.Resampling.LANCZOS)
            img.paste(logo_img, (x, y), logo_img)
            return
        except Exception as e:
            print(f"Error pasting logo: {e}")

    draw = ImageDraw.Draw(img)
    f_logo = get_safe_font(38)
    draw.text((x, y), brand_name or "CloudHost", font=f_logo, fill=BRAND_LOGO_BLACK if logo_type == "black" else BRAND_LOGO_GREEN)


def draw_abcd_badge(draw, w, abcd_type="[A] ATTENTION & [B] BRANDING", is_white_bg=False):
    """Overlay badge signifying Google ABCD Framework alignment."""
    f_badge = get_safe_font(16)
    badge_w = 380
    rect_fill = (240, 244, 248) if is_white_bg else (30, 38, 52)
    draw.rounded_rectangle([w - badge_w - 60, 40, w - 60, 85], radius=10, fill=rect_fill, outline=BRAND_LOGO_GREEN, width=2)
    draw.text((w - badge_w - 40, 52), f"📐 GOOGLE ABCD: {abcd_type}", font=f_badge, fill=BRAND_LOGO_GREEN if not is_white_bg else BRAND_LOGO_BLACK)


def draw_wrapped_text(draw, text, font, x, y, max_width, fill, max_lines=2, line_spacing=6):
    """Draws text wrapped within max_width pixels. Truncates gracefully with ellipsis if max_lines exceeded."""
    if not text:
        return y
    words = str(text).split()
    lines = []
    current_line = ""

    for word in words:
        test_line = f"{current_line} {word}".strip()
        bbox = font.getbbox(test_line)
        line_width = bbox[2] - bbox[0]
        if line_width <= max_width:
            current_line = test_line
        else:
            if current_line:
                lines.append(current_line)
            current_line = word

    if current_line:
        lines.append(current_line)

    if len(lines) > max_lines:
        lines = lines[:max_lines]
        while lines[-1] and (font.getbbox(lines[-1] + "...")[2] - font.getbbox(lines[-1] + "...")[0]) > max_width:
            lines[-1] = lines[-1][:-1].strip()
        if not lines[-1].endswith("..."):
            lines[-1] = lines[-1] + "..."

    curr_y = y
    font_h = font.size if hasattr(font, 'size') else (font.getbbox("Ay")[3] - font.getbbox("Ay")[1])
    line_height = max(16, font_h) + line_spacing
    for line in lines:
        draw.text((x, curr_y), line, font=font, fill=fill)
        curr_y += line_height

    return curr_y


def draw_fitted_pill(draw, text, font, x, y, fill, outline, text_fill, radius=16, pad_x=16, pad_y=8, is_brutalist=False, stroke_width=1):
    """Measures text bounding box and draws a surrounding pill/badge with mathematically centered text."""
    if not text:
        return (x, y, x, y, 0, 0)
    bbox = font.getbbox(str(text))
    tw = bbox[2] - bbox[0]
    th = bbox[3] - bbox[1]
    box_w = tw + (pad_x * 2)
    box_h = th + (pad_y * 2)

    if is_brutalist:
        draw.rectangle([x + 4, y + 4, x + box_w + 4, y + box_h + 4], fill=(0, 0, 0))
        draw.rectangle([x, y, x + box_w, y + box_h], fill=fill, outline=(0, 0, 0), width=stroke_width or 2)
    else:
        draw.rounded_rectangle([x, y, x + box_w, y + box_h], radius=radius, fill=fill, outline=outline, width=stroke_width)

    # Precision centering: subtract glyph offset bbox[0] and bbox[1]
    tx = x + pad_x - bbox[0]
    ty = y + pad_y - bbox[1]
    draw.text((tx, ty), str(text), font=font, fill=text_fill)
    return (x, y, x + box_w, y + box_h, box_w, box_h)


def draw_fitted_cta_button(draw, text, x0, y0, x1, y1, fill, outline, text_fill, radius=30, is_brutalist=False):
    """Draws an interactive Call To Action button with guaranteed text adherence and dynamic font fitting."""
    btn_w = x1 - x0
    btn_h = y1 - y0

    # Auto-scale font down if text is too long for the button
    f_size = 18
    font = get_safe_font(f_size)
    bbox = font.getbbox(str(text))
    tw = bbox[2] - bbox[0]
    while tw > (btn_w - 44) and f_size > 11:
        f_size -= 1
        font = get_safe_font(f_size)
        bbox = font.getbbox(str(text))
        tw = bbox[2] - bbox[0]

    th = bbox[3] - bbox[1]

    if is_brutalist:
        draw.rectangle([x0 + 4, y0 + 4, x1 + 4, y1 + 4], fill=(0, 0, 0))
        draw.rectangle([x0, y0, x1, y1], fill=fill, outline=(0, 0, 0), width=3)
    else:
        draw.rounded_rectangle([x0, y0, x1, y1], radius=radius, fill=fill, outline=outline, width=2)

    # Mathematical Center
    tx = x0 + (btn_w - tw) // 2 - bbox[0]
    ty = y0 + (btn_h - th) // 2 - bbox[1]
    draw.text((tx, ty), str(text), font=font, fill=text_fill)


def get_gemini_campaign_copy(prompt_text: str) -> dict:
    """Uses Gemini via model_router to synthesize dynamic ad copy tailored specifically to the given prompt."""
    if not prompt_text or len(prompt_text.strip()) == 0 or os.environ.get("PYTEST_CURRENT_TEST"):
        return None

    try:
        from app.model_router import (
            build_generate_content_config,
            create_genai_client,
            get_agent_model,
            get_fallback_model,
            with_genai_retry,
        )

        client = create_genai_client()
        system_instruction = (
            "You are an expert Google Ads marketing copywriter for CloudHost Managed WordPress Hosting. "
            "Given a campaign narrative hook or prompt, return a JSON object with: "
            "\"badge\": (short uppercase badge 3-5 words), "
            "\"headline\": (catchy main headline 2-5 words), "
            "\"subtitle\": (engaging sub-headline 4-8 words), "
            "\"bullets\": (array of 3 benefit bullet points), "
            "\"cta\": (uppercase call to action button text 4-7 words), "
            "\"category\": ('staging', 'green', 'cdn', 'discount', 'speed', or 'clean_white')"
        )
        user_prompt = (
            f"Generate marketing ad banner copy for this prompt: '{prompt_text}'. "
            "Respect any color rules specified (such as 'no red' or 'white background')."
        )
        primary_model = get_agent_model()
        try:
            response = with_genai_retry(
                lambda: client.models.generate_content(
                    model=primary_model,
                    contents=user_prompt,
                    config=build_generate_content_config(
                        primary_model,
                        system_instruction=system_instruction,
                        response_mime_type="application/json",
                    ),
                )
            )
        except Exception:
            fallback_model = get_fallback_model()
            response = with_genai_retry(
                lambda: client.models.generate_content(
                    model=fallback_model,
                    contents=user_prompt,
                    config=build_generate_content_config(
                        fallback_model,
                        system_instruction=system_instruction,
                        response_mime_type="application/json",
                    ),
                )
            )
        data = json.loads(response.text)
        return data
    except Exception as e:
        print(f"Gemini copy synthesis fallback: {e}")
        return None


def _apply_brand_overlay_pass(image_path: str, cta_text: str = "BOOST YOUR SPEED NOW →") -> None:
    """Composites clean deterministic brand badge & CTA pill onto a generated visual."""
    try:
        with Image.open(image_path) as raw_im:
            base = raw_im.convert("RGBA")
        w, h = base.size
        overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        draw = ImageDraw.Draw(overlay)
        pill_w = min(int(w * 0.34), 380)
        pill_h = 46
        x0, y0 = 28, h - pill_h - 24
        draw.rounded_rectangle(
            [x0, y0, x0 + pill_w, y0 + pill_h],
            radius=22,
            fill=(15, 23, 42, 220),
            outline=BRAND_LOGO_GREEN,
            width=2,
        )
        draw.text((x0 + 18, y0 + 13), (cta_text or "LAUNCH FASTER →")[:34], font=get_safe_font(15), fill=(255, 255, 255))
        composited = Image.alpha_composite(base, overlay)
        composited.convert("RGB").save(image_path)
    except Exception:
        pass


def generate_campaign_asset(
    asset_type: str,
    prompt_text: str = "",
    *,
    engine: str = "auto",
    apply_brand_overlay: bool = True,
    aspect_ratio: str = "16:9",
    image_size: str = "2K",
    fast: bool = False,
    compute_profile: str = "",
    update_slide: bool = False,
) -> str:
    """Generates campaign marketing visuals via Nano Banana 2.1 (when online) or deterministic Pillow."""
    engine_norm = (engine or "auto").strip().lower()
    profile_norm = (
        compute_profile or os.environ.get("AMS_COMPUTE_PROFILE") or ""
    ).strip()
    use_fast = bool(fast) or profile_norm.lower() == "live_demo_fast"
    effective_size = "1K" if (use_fast and image_size == "2K") else image_size
    has_creds = bool(
        os.environ.get("GEMINI_API_KEY")
        or os.environ.get("GOOGLE_API_KEY")
        or os.environ.get("GOOGLE_CLOUD_PROJECT")
    )
    use_nano = engine_norm == "nano_banana" or (
        engine_norm == "auto" and has_creds and not os.environ.get("PYTEST_CURRENT_TEST")
    )
    if use_nano:
        try:
            from app.genai_media_engines import generate_nano_banana_image

            h_tag = hashlib.md5(f"{asset_type}:{prompt_text}".encode()).hexdigest()[:8]
            out_name = f"asset_nb_{h_tag}.png"
            media_dir = os.path.join(PROJECT_DIR, "media")
            os.makedirs(media_dir, exist_ok=True)
            media_target = os.path.join(media_dir, out_name)
            rich_prompt = (
                prompt_text.strip()
                or f"Modern high-contrast cloud hosting marketing visual for {asset_type}"
            )
            res = generate_nano_banana_image(
                rich_prompt,
                aspect_ratio=aspect_ratio,
                image_size=effective_size,
                fast=use_fast,
                output_path=media_target,
            )
            if res.get("ok") and os.path.exists(media_target):
                if apply_brand_overlay:
                    _apply_brand_overlay_pass(media_target, "3X FASTER HOSTING →")
                if update_slide:
                    import shutil

                    shutil.copy2(media_target, os.path.join(PROJECT_DIR, "slide.png"))
                return out_name
        except Exception as nb_err:
            print(f"Nano Banana fallback to Pillow: {nb_err}")

    w, h = 1200, 800

    f_huge = get_safe_font(42)
    f_title = get_safe_font(26)
    f_sub = get_safe_font(20)
    f_badge = get_safe_font(16)

    prompt_clean = (prompt_text or "").strip()
    prompt_lower = prompt_clean.lower()

    # Detect explicit color & theme rules in prompt
    has_cloudhost_brand = any(k in prompt_lower for k in [
        "cloudhost", "branding", "official colours", "official colors", "brand colours", "brand colors"
    ])
    no_red = bool(re.search(r"\b(no|remove|without|avoid|strip|delete|zero|don't use|dont use|not|no)\b.*\bred", prompt_lower)) or has_cloudhost_brand

    # Detect generational and aesthetic personas in prompt
    explicit_genz_code = any(k in prompt_lower for k in ["genz", "gen z", "vibecoder", "vibe coder", "indie hacker", "cyberpunk", "terminal", "hacker", "3am", "syntax", "zero cold start", "cold start", "no cap"])
    explicit_creator = any(k in prompt_lower for k in ["creator", "tiktok", "dropship", "dropshipper", "viral", "reels", "streamer", "influencer", "bento", "shop drop"])
    explicit_brutalist = any(k in prompt_lower for k in ["brutalist", "neo brutalism", "neo-brutalism", "pop art", "gen alpha", "sticker", "y2k", "built different"])
    explicit_growth = any(k in prompt_lower for k in ["growth lead", "saas founder", "agency", "cac", "ltv", "metrics", "saas"])
    explicit_enterprise = any(k in prompt_lower for k in ["enterprise", "vp of infra", "cto", "soc2", "99.999%", "sla"])

    # Explicit color requests in prompt
    explicit_blue = any(k in prompt_lower for k in ["blue background", "dark blue", "cobalt", "cyan", "sky blue", "azure", "blue", "navy"])
    explicit_green = any(k in prompt_lower for k in ["green background", "dark green", "emerald", "mint", "lime", "renewable", "sustainable", "eco"])
    explicit_white = any(k in prompt_lower for k in ["white background", "light background", "clean white", "white", "clean"])
    explicit_purple = any(k in prompt_lower for k in ["purple background", "violet background", "purple", "violet", "magenta"])
    explicit_amber = any(k in prompt_lower for k in ["amber background", "gold background", "orange background", "amber", "orange"])

    p_hash = hashlib.md5(((prompt_clean or asset_type) + str(time.time())).encode()).hexdigest()[:8]
    filename = f"asset_custom_{p_hash}.png"

    # Gemini 2.5 Flash Copy Synthesis
    copy = get_gemini_campaign_copy(prompt_clean)

    # Initial Category Selection from Copy / Keywords
    if explicit_genz_code or asset_type == "genz_vibecoder":
        fallback_category = "genz_vibecoder"
    elif explicit_creator or asset_type == "genz_creator":
        fallback_category = "genz_creator"
    elif explicit_brutalist or asset_type == "neo_brutalist":
        fallback_category = "neo_brutalist"
    elif explicit_blue:
        fallback_category = "staging"
    elif explicit_white:
        fallback_category = "clean_white"
    elif explicit_purple:
        fallback_category = "cdn"
    elif explicit_green:
        fallback_category = "green"
    elif any(k in prompt_lower for k in ["save", "80%", "discount", "savings", "promo", "cheap", "blitz", "price"]):
        fallback_category = "discount"
    elif any(k in prompt_lower for k in ["cdn", "edge", "global", "worldwide", "latency", "blazing"]):
        fallback_category = "cdn"
    else:
        fallback_category = "speed"

    if copy and isinstance(copy, dict):
        badge_text = copy.get("badge", "").upper()
        headline_text = copy.get("headline", "")
        subtitle_text = copy.get("subtitle", "")
        raw_bullets = copy.get("bullets", [])
        cta_text = copy.get("cta", "").upper()
        category = copy.get("category", fallback_category).lower()
    else:
        category = fallback_category
        badge_text = ""
        headline_text = ""
        subtitle_text = ""
        raw_bullets = []
        cta_text = ""

    # ABSOLUTE EXPLICIT OVERRIDES
    if explicit_genz_code or asset_type == "genz_vibecoder":
        category = "genz_vibecoder"
    elif explicit_creator or asset_type == "genz_creator":
        category = "genz_creator"
    elif explicit_brutalist or asset_type == "neo_brutalist":
        category = "neo_brutalist"
    elif explicit_blue:
        category = "staging"
    elif explicit_white:
        category = "clean_white"
    elif explicit_purple:
        category = "cdn"
    elif explicit_green:
        category = "green"
    elif explicit_amber:
        category = "speed"
    elif no_red and category == "discount":
        category = "discount"

    # Generational Fallback Content
    if category == "genz_vibecoder":
        if not badge_text: badge_text = "⚡ VIBE CODER ZERO-LATENCY ENGINE"
        if not headline_text: headline_text = "Ship AI MVPs at 3AM"
        if not subtitle_text: subtitle_text = "190ms TTFB on Google Cloud. Zero cold starts, no cap."
        if not raw_bullets: raw_bullets = ["Zero Cold Starts on Node & Python", "190ms Ultra-Low Global TTFB", "1-Click Git & Auto Staging Deploy"]
        if not cta_text: cta_text = "DEPLOY IN 60 SECONDS →"
    elif category == "genz_creator":
        if not badge_text: badge_text = "🔥 TIKTOK VIRAL DROP INFRA"
        if not headline_text: headline_text = "Zero Checkout Lag on Drops"
        if not subtitle_text: subtitle_text = "3X EdgeCache keeps store instant for 50k buyers."
        if not raw_bullets: raw_bullets = ["10M+ Peak Traffic Surge Armor", "0.2s Checkout Speed During Drops", "Automated Free Store Migration"]
        if not cta_text: cta_text = "CLAIM CREATOR PASS NOW →"
    elif category == "neo_brutalist":
        if not badge_text: badge_text = "⚡ BUILT DIFFERENT: 0 ERRORS"
        if not headline_text: headline_text = "Never Crash at 2AM"
        if not subtitle_text: subtitle_text = "3X EdgeCache speed engine with Google Cloud power."
        if not raw_bullets: raw_bullets = ["3X EdgeCache Speed Engine", "99.99% Rock-Solid Uptime", "83% Promo Blitz Discount"]
        if not cta_text: cta_text = "UNLEASH MAX SPEED →"
    elif category == "clean_white" or explicit_white:
        if not badge_text: badge_text = "🌿 OFFICIAL CLOUDHOST MANAGED WORDPRESS"
        if not headline_text: headline_text = "Save 80% On Hosting"
        if not subtitle_text: subtitle_text = "Top-Rated Managed WordPress Hosting"
        if not raw_bullets: raw_bullets = ["3X Faster Page Loading Speeds", "Free 1-Click Site Migration", "30-Day Money-Back Guarantee"]
        if not cta_text: cta_text = "GET STARTED TODAY →"
    elif category == "staging":
        if not badge_text: badge_text = "🛠️ 1-CLICK STAGING & BACKUPS"
        if not headline_text: headline_text = "Deploy Updates Safely"
        if not subtitle_text: subtitle_text = "Google Cloud Staging Environment"
        if not raw_bullets: raw_bullets = ["Safe 1-Click Staging Environment", "Automated Daily Backups & Restore", "Zero Downtime WordPress Deployments"]
        if not cta_text: cta_text = "TEST STAGING FREE TODAY →"
    elif category == "green":
        if not badge_text: badge_text = "🌿 GOOGLE CLOUD GREEN POWER"
        if not headline_text: headline_text = "100% Green Energy Power"
        if not subtitle_text: subtitle_text = "Sustainable Google Cloud Infrastructure"
        if not raw_bullets: raw_bullets = ["100% Renewable Green Energy Servers", "Matches Brand Sustainability Goals", "Ultrafast NVMe Speed Engine"]
        if not cta_text: cta_text = "HOST GREEN TODAY →"
    elif category == "cdn":
        if not badge_text: badge_text = "⚡ BLAZING GLOBAL EDGE CDN"
        if not headline_text: headline_text = "Global Speed Acceleration"
        if not subtitle_text: subtitle_text = "Sub-Second Latency Across All Continents"
        if not raw_bullets: raw_bullets = ["Global Edge Network & Anycast DNS", "Sub-10ms Response Time Worldwide", "Automatic Dynamic Content Caching"]
        if not cta_text: cta_text = "ACCELERATE GLOBAL SPEED →"
    elif category == "discount":
        if not badge_text: badge_text = "⚡ LIMITED TIME 80% SAVINGS BLITZ"
        if not headline_text: headline_text = "Save 80% On Hosting"
        if not subtitle_text: subtitle_text = "Top-Rated Managed WordPress Hosting"
        if not raw_bullets: raw_bullets = ["80% Special Discount Promo Rate", "Free Site Migration & Daily Backups", "30-Day Money-Back Guarantee"]
        if not cta_text: cta_text = "CLAIM YOUR 80% DISCOUNT →"
    else:
        if not badge_text: badge_text = "⚡ 3X EDGECACHE SPEED ENGINE"
        if not headline_text: headline_text = "3X Speed Acceleration"
        if not subtitle_text: subtitle_text = "Edge CDN Delivery & Accelerated PHP"
        if not raw_bullets: raw_bullets = ["500% Faster Page Loading Times", "Powered by Google Cloud Tech", "200% Higher Conversion Rates"]
        if not cta_text: cta_text = "BOOST YOUR SPEED NOW →"

    bullets = []
    for b in raw_bullets[:3]:
        cb = str(b).strip()
        if not cb.startswith("✔") and not cb.startswith("•"):
            cb = f"✔ {cb}"
        bullets.append(cb)

    # --------------------------------------------------------------------------
    # COLOR TOKENS & CANVAS SETUP
    # --------------------------------------------------------------------------
    is_genz_code = (category == "genz_vibecoder")
    is_genz_creator = (category == "genz_creator")
    is_brutalist = (category == "neo_brutalist")
    is_white_canvas = (category == "clean_white" or explicit_white)

    if is_brutalist:
        base_bg = (254, 240, 138, 255) # Electric Pop Yellow
        glow_primary = (74, 222, 128, 90)
        glow_secondary = (244, 114, 182, 80)
        card_acrylic = (255, 255, 255, 255)
        card_border = (0, 0, 0, 255)
        text_main = (0, 0, 0)
        text_sub = (30, 41, 59)
        accent_color = (0, 0, 0)
    elif is_genz_code:
        base_bg = (10, 15, 28, 255) # Cyber Dark
        glow_primary = (56, 189, 248, 120) # Neon Cyan
        glow_secondary = (150, 203, 76, 110) # Neon SG Green
        card_acrylic = (15, 23, 42, 220)
        card_border = (56, 189, 248, 140)
        text_main = (255, 255, 255)
        text_sub = (148, 163, 184)
        accent_color = (56, 189, 248)
    elif is_genz_creator:
        base_bg = (15, 10, 30, 255) # Electric Night
        glow_primary = (168, 85, 247, 120) # Electric Violet
        glow_secondary = (163, 230, 53, 110) # Acid Lime
        card_acrylic = (26, 18, 50, 210)
        card_border = (163, 230, 53, 140)
        text_main = (255, 255, 255)
        text_sub = (216, 180, 254)
        accent_color = (163, 230, 53)
    elif is_white_canvas:
        base_bg = (250, 252, 255, 255)
        glow_primary = (150, 203, 76, 50)
        glow_secondary = (56, 189, 248, 40)
        card_acrylic = (255, 255, 255, 220)
        card_border = (150, 203, 76, 160)
        text_main = (15, 23, 42)
        text_sub = (71, 85, 105)
        accent_color = BRAND_LOGO_GREEN
    elif category == "staging" or explicit_blue:
        base_bg = (8, 16, 32, 255)
        glow_primary = (56, 189, 248, 100)
        glow_secondary = (30, 58, 138, 110)
        card_acrylic = (15, 28, 54, 180)
        card_border = (56, 189, 248, 120)
        text_main = (255, 255, 255)
        text_sub = (186, 230, 253)
        accent_color = (56, 189, 248)
    elif category == "cdn" or explicit_purple:
        base_bg = (14, 10, 28, 255)
        glow_primary = (168, 85, 247, 95)
        glow_secondary = (59, 130, 246, 90)
        card_acrylic = (26, 18, 50, 180)
        card_border = (168, 85, 247, 120)
        text_main = (255, 255, 255)
        text_sub = (233, 213, 255)
        accent_color = (168, 85, 247)
    else:
        # CloudHost Signature Obsidian & Emerald Glow
        base_bg = (8, 12, 22, 255)
        glow_primary = (150, 203, 76, 95)
        glow_secondary = (0, 168, 143, 90)
        card_acrylic = (15, 23, 42, 180)
        card_border = (150, 203, 76, 120)
        text_main = (255, 255, 255)
        text_sub = (203, 213, 225)
        accent_color = BRAND_LOGO_GREEN

    # 1. Base Layer + Ambient Mesh Lighting
    img = Image.new("RGBA", (w, h), base_bg)
    glow_layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    g_draw = ImageDraw.Draw(glow_layer)

    # Volumetric Radial Gaussian Glows
    g_draw.ellipse([640, 60, 1180, 600], fill=glow_primary)
    g_draw.ellipse([460, 360, 1020, 920], fill=glow_secondary)
    g_draw.ellipse([100, 80, 520, 500], fill=(56, 189, 248, 40))

    glow_blurred = glow_layer.filter(ImageFilter.GaussianBlur(85))
    img = Image.alpha_composite(img, glow_blurred)
    draw = ImageDraw.Draw(img)

    # Ambient Background Grid
    grid_opacity = 18 if (is_genz_code or is_genz_creator) else (6 if is_white_canvas else 12)
    grid_color = (0, 0, 0, 20) if is_brutalist else (255, 255, 255, grid_opacity)
    for gx in range(0, w, 50):
        draw.line([(gx, 0), (gx, h)], fill=grid_color)
    for gy in range(0, h, 50):
        draw.line([(0, gy), (w, gy)], fill=grid_color)

    # 2. BRANDING LOGO & PARTNER SEAL
    logo_style = "black" if (is_white_canvas or is_brutalist) else "white"
    overlay_official_logo(img, x=60, y=42, logo_type=logo_style)

    # Top Partner Pill
    pill_fill = (255, 255, 255) if is_brutalist else ((15, 23, 42, 190) if not is_white_canvas else (240, 244, 248, 220))
    pill_outline = (0, 0, 0) if is_brutalist else accent_color
    part_text = "☁️ GOOGLE CLOUD PARTNER"
    f_part = get_safe_font(14)
    p_bbox = f_part.getbbox(part_text)
    pw = (p_bbox[2] - p_bbox[0]) + 32
    draw_fitted_pill(
        draw, part_text, font=f_part,
        x=w - 60 - pw, y=40,
        fill=pill_fill, outline=pill_outline,
        text_fill=(0, 0, 0) if is_brutalist else accent_color,
        radius=10 if is_brutalist else 20, pad_x=16, pad_y=8,
        is_brutalist=is_brutalist, stroke_width=3 if is_brutalist else 1
    )

    # 3. HERO CENTERPIECE (GENERATIONAL SPECIALIZED GRAPHICS)
    if is_genz_code:
        # -------------------------------------------------------------
        # GEN Z VIBE CODER: GLASS IDE TERMINAL CODE WINDOW
        # -------------------------------------------------------------
        term_x, term_y, term_w, term_h = 620, 140, 520, 480
        draw.rounded_rectangle([term_x, term_y, term_x + term_w, term_y + term_h], radius=14, fill=(10, 16, 30, 240), outline=(56, 189, 248, 160), width=2)
        # Title bar
        draw.rounded_rectangle([term_x, term_y, term_x + term_w, term_y + 40], radius=14, fill=(15, 23, 42, 255))
        draw.ellipse([term_x + 16, term_y + 14, term_x + 28, term_y + 26], fill=(239, 68, 68)) # Red
        draw.ellipse([term_x + 36, term_y + 14, term_x + 48, term_y + 26], fill=(234, 179, 8)) # Yellow
        draw.ellipse([term_x + 56, term_y + 14, term_x + 68, term_y + 26], fill=(34, 197, 94))  # Green
        draw.text((term_x + 85, term_y + 12), "cloudhost-cloud: ~/deploy.ts", font=get_safe_font(13), fill=(148, 163, 184))

        # Syntax Highlighted Code Lines
        code_lines = [
            ("// 🚀 Instant Zero-Cold-Start Cloud Deploy", (100, 116, 139)),
            ("import { CloudHost } from '@cloud/engine';", (168, 85, 247)),
            ("", (0, 0, 0)),
            ("export default async function launch() {", (56, 189, 248)),
            ("  const app = await CloudHost.deploy({", (241, 245, 249)),
            ("    infra: 'Google Cloud NVMe Storage',", (150, 203, 76)),
            ("    ttfb: '190ms (3X Speed Boost)',", (250, 204, 21)),
            ("    uptime: '99.99% • No 3AM Crashes',", (150, 203, 76)),
            ("    status: '200 OK • 0ms Lag'", (56, 189, 248)),
            ("  });", (241, 245, 249)),
            ("  return app.scale({ traffic: '10M+' });", (244, 63, 94)),
            ("}", (56, 189, 248))
        ]
        f_code = get_safe_font(13)
        cy = term_y + 55
        for cl, ccolor in code_lines:
            if cl:
                draw.text((term_x + 22, cy), cl, font=f_code, fill=ccolor)
            cy += 28

        # Floating Cyber Badges with Dynamic Text Fitting
        draw_fitted_pill(
            draw, "⚡ 190ms TTFB • NO CAP", font=get_safe_font(13),
            x=term_x + 20, y=term_y + term_h - 56,
            fill=(56, 189, 248, 40), outline=(56, 189, 248, 200),
            text_fill=(56, 189, 248), radius=8, pad_x=14, pad_y=8
        )

        draw_fitted_pill(
            draw, "🚀 ZERO COLD STARTS", font=get_safe_font(13),
            x=term_x + 260, y=term_y + term_h - 56,
            fill=(150, 203, 76, 40), outline=(150, 203, 76, 200),
            text_fill=BRAND_LOGO_GREEN, radius=8, pad_x=14, pad_y=8
        )

    elif is_genz_creator:
        # -------------------------------------------------------------
        # GEN Z CREATOR / TIKTOK VIRAL: BENTO BOX METRIC SUITE
        # -------------------------------------------------------------
        b_x, b_y = 630, 140
        # Card 1: Main Metric Tile (10M+ Traffic)
        draw.rounded_rectangle([b_x, b_y, b_x + 500, b_y + 200], radius=16, fill=(26, 18, 50, 230), outline=(163, 230, 53, 160), width=2)
        draw.text((b_x + 25, b_y + 22), "🔥 VIRAL DROP TRAFFIC HANDLING", font=get_safe_font(13), fill=(163, 230, 53))
        draw.text((b_x + 25, b_y + 50), "10M+", font=get_safe_font(64), fill=(255, 255, 255))
        draw.text((b_x + 215, b_y + 70), "VIEWS HANDLED WITH 0s CHECKOUT LAG", font=get_safe_font(12), fill=(216, 180, 254))
        
        # Sub-chip inside Card 1
        draw_fitted_pill(
            draw, "⚡ 3X EdgeCache keeps payment gateway at 0.2s peak velocity", font=get_safe_font(12),
            x=b_x + 25, y=b_y + 144,
            fill=(163, 230, 53, 30), outline=(163, 230, 53, 120),
            text_fill=(163, 230, 53), radius=8, pad_x=12, pad_y=6
        )

        # Card 2: TikTok Shop Ready
        draw.rounded_rectangle([b_x, b_y + 220, b_x + 240, b_y + 470], radius=16, fill=(26, 18, 50, 230), outline=(168, 85, 247, 140), width=2)
        draw.text((b_x + 20, b_y + 238), "🛍️ TIKTOK & WOO READY", font=get_safe_font(12), fill=(168, 85, 247))
        draw.text((b_x + 20, b_y + 265), "0.2s", font=get_safe_font(44), fill=(255, 255, 255))
        draw.text((b_x + 20, b_y + 330), "Instant Cart Sync\n1-Click Staging\n0 Downtime Drops", font=get_safe_font(14), fill=(241, 245, 249))

        # Card 3: Trust Rating
        draw.rounded_rectangle([b_x + 260, b_y + 220, b_x + 500, b_y + 470], radius=16, fill=(26, 18, 50, 230), outline=(250, 204, 21, 140), width=2)
        draw.text((b_x + 280, b_y + 238), "★ ★ ★ ★ ★", font=get_safe_font(16), fill=BRAND_GOLD_STARS)
        draw.text((b_x + 280, b_y + 265), "4.9/5", font=get_safe_font(44), fill=(255, 255, 255))
        draw.text((b_x + 280, b_y + 330), "15,000+ Trustpilot\n24/7 Creator Help\nGoogle Cloud Tech", font=get_safe_font(14), fill=(241, 245, 249))

    elif is_brutalist:
        # -------------------------------------------------------------
        # NEO-BRUTALISM / POP ART: HARD OFFSET DROP SHADOWS & STICKERS
        # -------------------------------------------------------------
        nb_x, nb_y, nb_w, nb_h = 630, 140, 500, 480
        # Hard drop shadow
        draw.rectangle([nb_x + 8, nb_y + 8, nb_x + nb_w + 8, nb_y + nb_h + 8], fill=(0, 0, 0))
        # Main pop card
        draw.rectangle([nb_x, nb_y, nb_x + nb_w, nb_y + nb_h], fill=(255, 255, 255), outline=(0, 0, 0), width=3)
        
        # Header banner inside card
        draw.rectangle([nb_x, nb_y, nb_x + nb_w, nb_y + 65], fill=(74, 222, 128), outline=(0, 0, 0), width=3)
        draw.text((nb_x + 20, nb_y + 18), "⚡ BUILT DIFFERENT: ZERO LAG", font=get_safe_font(18), fill=(0, 0, 0))

        # Massive metric
        draw.text((nb_x + 30, nb_y + 85), "0.4s", font=get_safe_font(68), fill=(0, 0, 0))
        draw.text((nb_x + 225, nb_y + 105), "PAGE LOAD SPEED\nON GOOGLE CLOUD", font=get_safe_font(15), fill=(0, 0, 0))

        # Sticker pills inside with precision centering and hard black shadows
        stickers = [
            ("💯 NO 500 ERRORS", (244, 114, 182)),
            ("⚡ 3X EDGECACHE", (254, 240, 138)),
            ("🛡️ 99.99% UPTIME", (147, 197, 253))
        ]
        sy = nb_y + 195
        for st_text, st_col in stickers:
            f_st = get_safe_font(16)
            s_bbox = f_st.getbbox(st_text)
            sw = s_bbox[2] - s_bbox[0]
            sh = s_bbox[3] - s_bbox[1]
            box_w = nb_w - 40
            box_h = 46
            draw.rectangle([nb_x + 24, sy + 4, nb_x + 20 + box_w + 4, sy + box_h + 4], fill=(0, 0, 0))
            draw.rectangle([nb_x + 20, sy, nb_x + 20 + box_w, sy + box_h], fill=st_col, outline=(0, 0, 0), width=2)
            stx = nb_x + 20 + (box_w - sw) // 2 - s_bbox[0]
            sty = sy + (box_h - sh) // 2 - s_bbox[1]
            draw.text((stx, sty), st_text, font=f_st, fill=(0, 0, 0))
            sy += 60

    else:
        # -------------------------------------------------------------
        # CLASSIC / SPEED / CLEAN OBSIDIAN: 3D HOLOGRAPHIC SPEED ORB
        # -------------------------------------------------------------
        orb_cx, orb_cy = 870, 340
        orb_r = 145

        draw.ellipse([orb_cx - orb_r - 20, orb_cy - orb_r - 20, orb_cx + orb_r + 20, orb_cy + orb_r + 20], outline=accent_color, width=2)
        draw.ellipse([orb_cx - orb_r, orb_cy - orb_r, orb_cx + orb_r, orb_cy + orb_r], fill=card_acrylic, outline=card_border, width=2)

        for angle in range(0, 300, 30):
            rad = math.radians(angle - 150)
            x1 = orb_cx + (orb_r - 18) * math.cos(rad)
            y1 = orb_cy + (orb_r - 18) * math.sin(rad)
            x2 = orb_cx + (orb_r - 6) * math.cos(rad)
            y2 = orb_cy + (orb_r - 6) * math.sin(rad)
            draw.line([(x1, y1), (x2, y2)], fill=accent_color, width=2)

        metric_num = "0.4s" if "speed" in category or "speed" in prompt_lower else ("80%" if "discount" in category else "100%")
        metric_sub = "ULTRAFAST TTFB" if "speed" in category or "speed" in prompt_lower else ("SPECIAL PROMO" if "discount" in category else "PAGESPEED SCORE")
        
        f_num = get_safe_font(60)
        bbox_num = f_num.getbbox(metric_num)
        nw = bbox_num[2] - bbox_num[0]
        draw.text((orb_cx - (nw // 2), orb_cy - 45), metric_num, font=f_num, fill=(255, 255, 255))
        
        f_submetric = get_safe_font(14)
        bbox_sub = f_submetric.getbbox(metric_sub)
        sw = bbox_sub[2] - bbox_sub[0]
        draw.text((orb_cx - (sw // 2), orb_cy + 25), metric_sub, font=f_submetric, fill=accent_color)

        # Fitted Orbiting Chips
        chips_data = [
            ("🛡️ 99.99% Cloud Uptime", 620, 160, text_main),
            ("🌱 100% Renewable Match", 880, 140, BRAND_LOGO_GREEN),
            ("⚡ Edge CDN Delivery", 620, 480, accent_color),
            ("★ ★ ★ ★ ★ 4.9 Trustpilot", 880, 510, BRAND_GOLD_STARS)
        ]
        for c_text, cx, cy, c_col in chips_data:
            draw_fitted_pill(
                draw, c_text, font=get_safe_font(13),
                x=cx, y=cy,
                fill=card_acrylic, outline=card_border,
                text_fill=c_col,
                radius=12, pad_x=14, pad_y=8, stroke_width=1
            )

    # 4. EDITORIAL CONVERSION FUNNEL (LEFT HALF)
    # Category Badge Pill with Dynamic Bounding Box
    badge_fill = (255, 255, 255) if is_brutalist else ((15, 23, 42, 190) if not is_white_canvas else (240, 244, 248, 220))
    badge_outline = (0, 0, 0) if is_brutalist else accent_color
    badge_text_clean = f"✨ {badge_text or 'OFFICIAL MANAGED HOSTING'}"
    draw_fitted_pill(
        draw, badge_text_clean, font=get_safe_font(13),
        x=60, y=125,
        fill=badge_fill, outline=badge_outline,
        text_fill=(0, 0, 0) if is_brutalist else accent_color,
        radius=16, pad_x=14, pad_y=7, is_brutalist=is_brutalist
    )

    # Bold Punchy Headline
    f_head = get_safe_font(34)
    head_y = draw_wrapped_text(draw, headline_text or "Accelerate Your Site To 0.4s", font=f_head, x=60, y=170, max_width=520, fill=text_main, max_lines=2, line_spacing=6)

    # Subtitle
    f_subhead = get_safe_font(16)
    sub_y = draw_wrapped_text(draw, subtitle_text or "Experience 3X faster load speeds on Google Cloud infrastructure.", font=f_subhead, x=60, y=head_y + 10, max_width=520, fill=text_sub, max_lines=2, line_spacing=4)

    # Benefit Checklist with Dynamic Y-spacing
    chk_y = sub_y + 14
    for bullet in bullets[:3]:
        clean_bullet = bullet.replace("✔", "").replace("✓", "").strip()
        f_bullet = get_safe_font(14)
        bullet_bullet_color = (0, 0, 0) if is_brutalist else accent_color
        draw.ellipse([60, chk_y + 2, 78, chk_y + 20], fill=bullet_bullet_color)
        draw.text((65, chk_y + 3), "✓", font=get_safe_font(12), fill=(255, 255, 255) if is_brutalist else (10, 20, 30))
        next_y = draw_wrapped_text(draw, clean_bullet, font=f_bullet, x=88, y=chk_y + 2, max_width=470, fill=text_main, max_lines=2, line_spacing=4)
        chk_y = max(chk_y + 24, next_y + 6)

    # Promo Rate & Discount Badge
    draw.text((60, 478), "SPECIAL PROMO RATE:", font=get_safe_font(13), fill=text_sub)
    f_price = get_safe_font(42)
    p_bbox = f_price.getbbox("$2.99/mo")
    price_w = p_bbox[2] - p_bbox[0]
    draw.text((60, 498), "$2.99/mo", font=f_price, fill=(0, 0, 0) if is_brutalist else accent_color)
    
    # Save 83% Pill dynamically offset right from the price
    badge_x = 60 + price_w + 16
    draw_fitted_pill(
        draw, "SAVE 83%", font=get_safe_font(13),
        x=badge_x, y=508,
        fill=(244, 114, 182) if is_brutalist else (255, 96, 0),
        outline=(0, 0, 0) if is_brutalist else None,
        text_fill=(0, 0, 0) if is_brutalist else (255, 255, 255),
        radius=10, pad_x=12, pad_y=6, is_brutalist=is_brutalist
    )

    # CTA Button with Dynamic Mathematical Centering and Auto-Fit Font Scaling
    cta_display = (cta_text or "BOOST YOUR SPEED NOW →").upper()
    cta_btn_fill = (74, 222, 128) if is_brutalist else accent_color
    cta_text_fill = (0, 0, 0) if is_brutalist else ((10, 20, 30) if not is_white_canvas else (255, 255, 255))
    draw_fitted_cta_button(
        draw, cta_display,
        x0=60, y0=565, x1=480, y1=625,
        fill=cta_btn_fill,
        outline=(0, 0, 0) if is_brutalist else (255, 255, 255, 200),
        text_fill=cta_text_fill,
        radius=30, is_brutalist=is_brutalist
    )

    # 5. FOOTER SUBTLE FROSTED PROMPT METADATA BAR
    if prompt_clean:
        foot_h = 60
        foot_y = 680
        if is_brutalist:
            draw.rectangle([64, foot_y + 4, 1144, foot_y + foot_h + 4], fill=(0, 0, 0))
            draw.rectangle([60, foot_y, 1140, foot_y + foot_h], fill=(255, 255, 255), outline=(0, 0, 0), width=2)
        else:
            draw.rounded_rectangle([60, foot_y, 1140, foot_y + foot_h], radius=14, fill=(15, 23, 42, 180) if not is_white_canvas else (240, 244, 248, 220), outline=card_border, width=1)
        draw.text((80, foot_y + 10), "🤖 GEMINI OMNI HYPERPERSONALIZATION ENGINE:", font=get_safe_font(12), fill=(0, 0, 0) if is_brutalist else accent_color)
        draw_wrapped_text(draw, f"\"{prompt_clean}\"", font=get_safe_font(14), x=80, y=foot_y + 30, max_width=1000, fill=text_main, max_lines=1)

    # Save strictly into media/ so stray assets do not pollute repo root
    media_dir = os.path.join(PROJECT_DIR, "media")
    os.makedirs(media_dir, exist_ok=True)
    media_target = os.path.join(media_dir, filename)
    img.save(media_target)

    if update_slide:
        slide_path = os.path.join(PROJECT_DIR, "slide.png")
        img.save(slide_path)

    return filename


def _resolve_region_mask_bbox(width: int, height: int, mask_bbox: list | None, region: str = "") -> list[int]:
    """Resolves pixel bounding box [x0, y0, x1, y1] from explicit mask_bbox or UI region preset."""
    if mask_bbox and len(mask_bbox) == 4:
        x0, y0, x1, y1 = [int(round(float(v))) for v in mask_bbox]
        return [max(0, x0), max(0, y0), min(width, max(x0 + 8, x1)), min(height, max(y0 + 8, y1))]
    reg = (region or "").strip().lower()
    if reg == "headline_area":
        return [int(width * 0.05), int(height * 0.08), int(width * 0.72), int(height * 0.42)]
    if reg == "cta_bottom":
        return [int(width * 0.05), int(height * 0.68), int(width * 0.65), int(height * 0.94)]
    if reg == "full_background":
        return [0, 0, width, height]
    # Default: badge_top_right
    return [int(width * 0.55), int(height * 0.10), int(width * 0.96), int(height * 0.62)]


def inpaint_campaign_asset(
    base_image_name: str,
    mask_bbox: list | None,
    inpaint_prompt: str,
    *,
    region: str = "",
    engine: str = "auto",
    image_size: str = "2K",
) -> str:
    """Applies localized binary-mask editing via Nano Banana 3 when configured, with Pillow bbox fallback."""
    import hashlib, tempfile, time

    clean_name = os.path.basename(base_image_name.split("?")[0])
    src_path = os.path.join(PROJECT_DIR, "media", clean_name)
    if not os.path.exists(src_path):
        src_path = os.path.join(PROJECT_DIR, clean_name)
    if not os.path.exists(src_path):
        src_path = os.path.join(PROJECT_DIR, "media", "asset_edgecache_speed.png")

    engine_norm = (engine or "auto").strip().lower()
    has_creds = bool(
        os.environ.get("GEMINI_API_KEY")
        or os.environ.get("GOOGLE_API_KEY")
        or os.environ.get("GOOGLE_CLOUD_PROJECT")
    )
    use_nano = engine_norm in {"nano_banana", "nano_banana_3", "nb3"} or (
        engine_norm == "auto" and has_creds and not os.environ.get("PYTEST_CURRENT_TEST")
    )
    if use_nano and os.path.exists(src_path):
        try:
            from app.genai_media_engines import edit_nano_banana_image, inpaint_nb3_masked_image

            out_hash = hashlib.md5((inpaint_prompt + str(time.time())).encode()).hexdigest()[:8]
            out_filename = f"asset_inpaint_{out_hash}.png"
            media_dir = os.path.join(PROJECT_DIR, "media")
            os.makedirs(media_dir, exist_ok=True)
            media_target = os.path.join(media_dir, out_filename)

            with Image.open(src_path) as probe_im:
                pw, ph = probe_im.size
            bx0, by0, bx1, by1 = _resolve_region_mask_bbox(pw, ph, mask_bbox, region=region)
            with tempfile.NamedTemporaryFile(prefix="nb3_mask_", suffix=".png", delete=False) as mf:
                mask_path = mf.name
            try:
                mask_im = Image.new("L", (pw, ph), 0)
                ImageDraw.Draw(mask_im).rectangle([bx0, by0, bx1, by1], fill=255)
                mask_im.save(mask_path, format="PNG")
                masked_res = inpaint_nb3_masked_image(
                    src_path,
                    mask_path,
                    f"Edit ONLY inside the white masked region: {inpaint_prompt}. Keep every unmasked pixel 100% locked.",
                    output_path=media_target,
                )
                if masked_res.get("ok") and os.path.exists(media_target):
                    return out_filename
            finally:
                try:
                    os.unlink(mask_path)
                except OSError:
                    pass

            edit_res = edit_nano_banana_image(
                src_path,
                inpaint_prompt,
                image_size=image_size,
                output_path=media_target,
            )
            if edit_res.get("ok") and os.path.exists(media_target):
                return out_filename
        except Exception as edit_err:
            print(f"Nano Banana 3 edit fallback to Pillow: {edit_err}")

    try:
        base_img = Image.open(src_path).convert("RGBA")
    except Exception:
        base_img = Image.new("RGBA", (1200, 750), (15, 23, 42))

    w, h = base_img.size
    draw = ImageDraw.Draw(base_img)

    # Resolve bounding box [x0, y0, x1, y1] with sensible defaults
    if mask_bbox and len(mask_bbox) == 4:
        x0, y0, x1, y1 = mask_bbox
    else:
        # Default top-right badge area
        x0, y0, x1, y1 = int(w * 0.55), int(h * 0.18), int(w * 0.95), int(h * 0.78)

    # Inpainting style selection based on inpaint_prompt keywords
    prompt_lower = inpaint_prompt.lower()
    if "blue" in prompt_lower:
        box_bg = (30, 58, 138, 245)
        accent_col = (59, 130, 246)
    elif "gold" in prompt_lower or "yellow" in prompt_lower:
        box_bg = (202, 138, 4, 245)
        accent_col = (255, 215, 0)
    elif "orange" in prompt_lower or "discount" in prompt_lower:
        box_bg = (234, 88, 12, 245)
        accent_col = (255, 94, 19)
    else:
        box_bg = (16, 185, 129, 245)
        accent_col = BRAND_LOGO_GREEN

    # Draw refined inpainting patch
    draw.rounded_rectangle([x0, y0, x1, y1], radius=16, fill=box_bg, outline=accent_col, width=3)
    
    f_title = get_safe_font(28)
    f_sub = get_safe_font(20)
    f_badge = get_safe_font(15)

    draw.text((x0 + 20, y0 + 20), "✨ INPAINTED REGION", font=f_badge, fill=accent_col)
    draw_wrapped_text(draw, inpaint_prompt.upper(), font=f_title, x=x0 + 20, y=y0 + 55, max_width=(x1 - x0 - 40), fill=(255, 255, 255), max_lines=2)
    draw_wrapped_text(draw, "CloudHost Verified Brand Asset", font=f_sub, x=x0 + 20, y=y1 - 45, max_width=(x1 - x0 - 40), fill=accent_col, max_lines=1)

    # Save versioned inpaint result strictly in media/
    out_hash = hashlib.md5((inpaint_prompt + str(time.time())).encode()).hexdigest()[:8]
    out_filename = f"asset_inpaint_{out_hash}.png"

    media_dir = os.path.join(PROJECT_DIR, "media")
    os.makedirs(media_dir, exist_ok=True)
    media_target = os.path.join(media_dir, out_filename)
    base_img.save(media_target)

    return out_filename


def generate_multi_format_batch(asset_type: str, prompt_text: str) -> dict:
    """Synthesizes an asset and exports it formatted across all 5 standard marketing ratios."""
    base_filename = generate_campaign_asset(asset_type, prompt_text)
    src_path = os.path.join(PROJECT_DIR, "media", base_filename)
    if not os.path.exists(src_path):
        src_path = os.path.join(PROJECT_DIR, base_filename)

    base_img = Image.open(src_path).convert("RGBA")
    media_dir = os.path.join(PROJECT_DIR, "media")
    os.makedirs(media_dir, exist_ok=True)

    formats = {
        "blog_hero": {"size": (1920, 1080), "label": "Blog Hero (16:9)", "ratio": "16:9"},
        "og_meta": {"size": (1200, 628), "label": "OG Meta / Social Feed (1.91:1)", "ratio": "1.91:1"},
        "instagram_square": {"size": (1080, 1080), "label": "Instagram / LinkedIn Post (1:1)", "ratio": "1:1"},
        "linkedin_banner": {"size": (1584, 396), "label": "LinkedIn Profile Banner (4:1)", "ratio": "4:1"},
        "story_vertical": {"size": (1080, 1920), "label": "Story / Shorts / TikTok (9:16)", "ratio": "9:16"}
    }

    results = {}
    base_stem = os.path.splitext(base_filename)[0]

    for fmt_key, fmt_info in formats.items():
        tw, th = fmt_info["size"]
        # High quality fit and crop
        fitted = Image.new("RGBA", (tw, th), (8, 12, 22))
        
        # Scale preserving aspect ratio with crop
        scale = max(tw / base_img.width, th / base_img.height)
        new_w = int(base_img.width * scale)
        new_h = int(base_img.height * scale)
        resized_base = base_img.resize((new_w, new_h), Image.Resampling.LANCZOS)
        
        offset_x = (tw - new_w) // 2
        offset_y = (th - new_h) // 2
        fitted.paste(resized_base, (offset_x, offset_y), resized_base)

        fmt_filename = f"{base_stem}_{fmt_key}.png"
        fmt_target = os.path.join(media_dir, fmt_filename)
        fitted.save(fmt_target)

        results[fmt_key] = {
            "format": fmt_key,
            "label": fmt_info["label"],
            "ratio": fmt_info["ratio"],
            "dimensions": f"{tw}x{th}",
            "filename": fmt_filename,
            "url": f"/media/{fmt_filename}"
        }

    return {
        "status": "success",
        "base_filename": base_filename,
        "base_url": f"/media/{base_filename}",
        "prompt": prompt_text,
        "formats": results
    }


def upscale_campaign_asset(
    image_name: str,
    scale_factor: int = 2,
    *,
    engine: str = "auto",
) -> dict:
    """Upscales an image asset natively via Nano Banana 3 (`task=UPSCALE` 2K/4K), with Pillow LANCZOS fallback."""
    import hashlib, time
    from PIL import ImageEnhance

    clean_name = os.path.basename(image_name.split("?")[0])
    src_path = os.path.join(PROJECT_DIR, "media", clean_name)
    if not os.path.exists(src_path):
        src_path = os.path.join(PROJECT_DIR, clean_name)
    if not os.path.exists(src_path):
        src_path = os.path.join(PROJECT_DIR, "media", "asset_edgecache_speed.png")

    engine_norm = (engine or "auto").strip().lower()
    has_creds = bool(
        os.environ.get("GOOGLE_CLOUD_PROJECT")
        or (os.environ.get("GOOGLE_GENAI_USE_VERTEXAI") or "").strip().lower() in {"1", "true", "yes"}
    )
    use_nb3_upscale = engine_norm in {"nano_banana_3", "nb3", "upscale_nb3"} or (
        engine_norm == "auto" and has_creds and not os.environ.get("PYTEST_CURRENT_TEST")
    )
    if use_nb3_upscale and os.path.exists(src_path):
        try:
            from app.genai_media_engines import upscale_nb3_image

            target_sz = "4K" if int(scale_factor) >= 4 else "2K"
            out_hash = hashlib.md5((clean_name + target_sz + str(time.time())).encode()).hexdigest()[:8]
            out_filename = f"asset_upscaled_{scale_factor}x_{out_hash}.png"
            media_dir = os.path.join(PROJECT_DIR, "media")
            os.makedirs(media_dir, exist_ok=True)
            media_target = os.path.join(media_dir, out_filename)
            nb3_res = upscale_nb3_image(src_path, target_size=target_sz, output_path=media_target)
            if nb3_res.get("ok") and os.path.exists(media_target):
                return {
                    "status": "success",
                    "engine": "nano_banana_3_upscale",
                    "model_used": nb3_res.get("model_used"),
                    "target_size": target_sz,
                    "scale_factor": f"{scale_factor}X",
                    "resolution": nb3_res.get("resolution"),
                    "filename": out_filename,
                    "image_url": f"/media/{out_filename}",
                    "latency_sec": nb3_res.get("latency_sec"),
                }
        except Exception as up_err:
            print(f"Nano Banana 3 UPSCALE fallback to Pillow LANCZOS: {up_err}")

    try:
        base_img = Image.open(src_path).convert("RGBA")
    except Exception:
        base_img = Image.new("RGBA", (1200, 750), (15, 23, 42))

    orig_w, orig_h = base_img.size
    new_w = orig_w * scale_factor
    new_h = orig_h * scale_factor

    # High-quality Lanczos upscale + clarity/sharpness enhancement
    upscaled = base_img.resize((new_w, new_h), Image.Resampling.LANCZOS)
    enhancer = ImageEnhance.Sharpness(upscaled)
    upscaled = enhancer.enhance(1.35)
    
    contrast_enhancer = ImageEnhance.Contrast(upscaled)
    upscaled = contrast_enhancer.enhance(1.08)

    draw = ImageDraw.Draw(upscaled)
    f_badge = get_safe_font(int(18 * (new_w / 1200.0)))
    badge_txt = f"🔍 4K ULTRA-HD ({scale_factor}X UPSCALE)"
    draw.rounded_rectangle([new_w - 380, 25, new_w - 40, 75], radius=10, fill=(3, 7, 18, 220), outline=BRAND_LOGO_GREEN, width=2)
    draw.text((new_w - 360, 38), badge_txt, font=f_badge, fill=BRAND_LOGO_GREEN)

    out_hash = hashlib.md5((clean_name + str(time.time())).encode()).hexdigest()[:8]
    out_filename = f"asset_upscaled_{scale_factor}x_{out_hash}.png"

    media_dir = os.path.join(PROJECT_DIR, "media")
    os.makedirs(media_dir, exist_ok=True)
    media_target = os.path.join(media_dir, out_filename)
    upscaled.save(media_target)

    return {
        "status": "success",
        "engine": "pillow_lanczos_fallback",
        "scale_factor": f"{scale_factor}X",
        "resolution": f"{new_w}x{new_h}",
        "filename": out_filename,
        "image_url": f"/media/{out_filename}"
    }


# Project-scoped variations cache: { project_id: { prompt_key: variations_dict } }
PROJECT_VARIATIONS_CACHE = {}

def generate_image_variations(image_name: str, prompt_text: str = "", project_id: str = None) -> dict:
    """Generates 4 distinct thematic and stylistic variations of a campaign asset, scoped strictly to project_id."""
    clean_proj = project_id or "default_project"
    cache_key = hashlib.md5(f"{image_name}_{prompt_text}".encode()).hexdigest()

    # Rule: use cached items ONLY within the same project. New project has 0 caching!
    if clean_proj in PROJECT_VARIATIONS_CACHE and cache_key in PROJECT_VARIATIONS_CACHE[clean_proj]:
        print(f"Returning project-isolated cached variations for project: {clean_proj}")
        return PROJECT_VARIATIONS_CACHE[clean_proj][cache_key]

    palettes = [
        {"name": "Signature Brand Green", "key": "green", "prompt": f"{prompt_text}. CloudHost brand signature emerald green with gold stars"},
        {"name": "Deep Obsidian & Emerald", "key": "emerald", "prompt": f"{prompt_text}. Deep obsidian navy blue background with emerald glowing streaks"},
        {"name": "Clean Studio White", "key": "white", "prompt": f"{prompt_text}. Clean crisp studio white background with bold typography"},
        {"name": "High-Contrast Cyan", "key": "cyan", "prompt": f"{prompt_text}. Cyberpunk high-contrast cyan with speed benchmarks"}
    ]

    import concurrent.futures

    def _generate_single_variation(item):
        idx, p = item
        v_filename = generate_campaign_asset(
            "speed",
            p["prompt"],
            fast=True,
            image_size="1K",
        )
        return {
            "variant_id": f"var_{idx+1}",
            "palette": p["name"],
            "key": p["key"],
            "prompt": p["prompt"],
            "filename": v_filename,
            "image_url": f"/media/{v_filename}"
        }

    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as executor:
        variations = list(executor.map(_generate_single_variation, enumerate(palettes)))

    res_data = {
        "status": "success",
        "project_id": clean_proj,
        "count": len(variations),
        "variations": variations
    }

    if clean_proj not in PROJECT_VARIATIONS_CACHE:
        PROJECT_VARIATIONS_CACHE[clean_proj] = {}
    PROJECT_VARIATIONS_CACHE[clean_proj][cache_key] = res_data

    return res_data


