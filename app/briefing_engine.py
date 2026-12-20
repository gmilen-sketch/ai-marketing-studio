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

"""Briefing Engine for AI Marketing Studio: Stage 2 - Strategic-to-Creative Briefing.

Implements:
- Master Creative Brief with Single-Minded Proposition (SMP) & Reasons to Believe (RTB)
- Live BigQuery Hook Integration (`pmax_creative_telemetry`)
- Customizable Tone-of-Voice Guardrails & Mandatories
- Deliverable Specification Matrix across formats and channels
- RACI Governance Milestone Gate (Responsible, Accountable, Consulted, Informed)
- Executive Brief PDF/Markdown Formatter
"""

import json
import os
from typing import Any, Dict, List, Optional

from app.model_router import (
    build_generate_content_config,
    create_genai_client,
    get_agent_model,
    get_fallback_model,
    get_gcp_project,
    with_genai_retry,
)

DATASET_ID = "cloudhost_marketing_analytics"


def _get_bq_project() -> str:
    return (
        os.environ.get("AMS_BQ_PROJECT")
        or get_gcp_project()
        or "demo-marketing-studio"
    )


def query_bigquery_top_hooks(category: str = "managed_wordpress") -> List[Dict[str, Any]]:
    """Pulls top performing hooks and conversion rates from BigQuery."""
    try:
        from google.cloud import bigquery
        project_id = _get_bq_project()
        client = bigquery.Client(project=project_id)
        sql = f"""
            SELECT hook_text, avg_ctr, conversion_rate, category
            FROM `{project_id}.{DATASET_ID}.pmax_creative_telemetry`
            ORDER BY conversion_rate DESC LIMIT 3
        """
        return [dict(r) for r in client.query(sql).result()]
    except Exception as e:
        print(f"BigQuery hooks fallback: {e}")
        return [
            {"hook_text": "Is your slow website killing your sales? 1-second delay = 7% conversion loss.", "avg_ctr": 0.0884, "conversion_rate": 0.1420},
            {"hook_text": "Stop paying $200/mo for sluggish cloud hosting. Switch to CloudHost Ultra NVMe.", "avg_ctr": 0.0842, "conversion_rate": 0.1280},
            {"hook_text": "It's 2 AM and your site is DOWN. CloudHost 24/7 technical experts reply in 2 seconds.", "avg_ctr": 0.0805, "conversion_rate": 0.1190}
        ]


def generate_master_creative_brief(
    campaign_name: str = "CloudHost Speed Blitz 2026",
    product_focus: str = "3X EdgeCache & NVMe Storage",
    target_audience: str = "US High-Traffic WooCommerce Stores",
    positioning_input: Optional[Dict[str, Any]] = None,
    custom_prompt: str = ""
) -> Dict[str, Any]:
    """Generates a high-converting Master Creative Brief with live BigQuery hook telemetry."""
    top_hooks = query_bigquery_top_hooks()
    pos_stmt = (positioning_input or {}).get("positioning_statement", "CloudHost delivers 190ms TTFB at 1/3 the cost of premium competitors.")
    diff_val = (positioning_input or {}).get("differentiated_value", ["Zero checkout downtime during traffic spikes"])

    prompt = f"""You are an award-winning Executive Creative Director.
Translate the strategic positioning into an inspiring, high-converting Master Creative Brief.

Campaign Name: {campaign_name}
Product Focus: {product_focus}
Target Audience: {target_audience}
Strategic Positioning: {pos_stmt}
Differentiated Value: {diff_val}
Custom Direction Prompt: {custom_prompt or 'Focus on urgency, concrete speed benchmarks, and risk-free migration.'}

Empirical Top Converting Hooks (from BigQuery):
{top_hooks}

Output valid JSON ONLY with the following structure:
{{
  "campaign_title": "{campaign_name}",
  "single_minded_proposition": "The one unambiguous core takeaway the audience must remember",
  "reasons_to_believe": [
    "Empirical RTB 1 with numbers/proof",
    "Empirical RTB 2",
    "Empirical RTB 3"
  ],
  "tone_of_voice": {{
    "primary_archetype": "Expert Innovator & High-Speed Challenger",
    "do_say": ["Concrete speed benchmarks (e.g. 190ms TTFB)", "Direct cost comparisons ($14.50 vs $300)"],
    "dont_say": ["Vague buzzwords ('revolutionary hosting')", "Unverified 100% claims without caveats"]
  }},
  "mandatories_and_compliance": [
    "Display official CloudHost logo within first 3 seconds (ABCD rule)",
    "Include 'Google Cloud Premium Partner' badge",
    "Feature 30-day money-back guarantee disclaimer in footer"
  ],
  "target_emotional_shift": {{
    "from_feeling": "Anxious and frustrated by server crashes and slow page loads",
    "to_feeling": "Confident and empowered with ultra-fast, bulletproof hosting"
  }}
}}
"""
    try:
        client = create_genai_client()
        model_name = get_agent_model()
        try:
            response = with_genai_retry(
                lambda: client.models.generate_content(
                    model=model_name,
                    contents=[prompt],
                    config=build_generate_content_config(
                        model_name, response_mime_type="application/json"
                    ),
                )
            )
        except Exception:
            fallback_model = get_fallback_model()
            response = with_genai_retry(
                lambda: client.models.generate_content(
                    model=fallback_model,
                    contents=[prompt],
                    config=build_generate_content_config(
                        fallback_model, response_mime_type="application/json"
                    ),
                )
            )
        res = json.loads(response.text)
        res["bigquery_top_hooks"] = top_hooks
        return res
    except Exception as e:
        print(f"Master Brief Gemini fallback: {e}")
        return {
            "campaign_title": campaign_name,
            "single_minded_proposition": "Stop losing store sales to slow hosting: Switch to CloudHost for 3X faster Google Cloud speeds.",
            "reasons_to_believe": [
                "190ms TTFB verified on Google Cloud C2 compute instances (vs. 1280ms legacy hosts)",
                "Proprietary 3-tier EdgeCache dynamic caching increases page speed by up to 500%",
                "Rated 4.9/5 on Trustpilot with 24/7 technical chat response under 2 seconds"
            ],
            "tone_of_voice": {
                "primary_archetype": "High-Tech Challenger & Trusted Engineering Partner",
                "do_say": [
                    "Direct speed benchmarks ('190ms TTFB', '3X faster')",
                    "Clear monetary loss calculations ('1s delay = 7% conversion loss')",
                    "Empirical proof points ('Google Cloud Partner', '4.9 Trustpilot')"
                ],
                "dont_say": [
                    "Generic marketing fluff ('best host in the world')",
                    "Technical jargon that confuses non-developer store owners"
                ]
            },
            "mandatories_and_compliance": [
                "Official CloudHost logo visible within first 3 seconds",
                "Google Cloud Partner badge & ABCD quality compliance",
                "Include risk-free 30-day money back guarantee banner"
            ],
            "target_emotional_shift": {
                "from_feeling": "Stressed about 2 AM website crashes and lost customer orders",
                "to_feeling": "Secure with autonomous enterprise speed and instant 24/7 technical backup"
            },
            "bigquery_top_hooks": top_hooks
        }


def generate_deliverable_spec_matrix(custom_channels: Optional[List[Dict[str, Any]]] = None) -> List[Dict[str, Any]]:
    """Generates the master deliverable specification matrix with support for custom platforms."""
    if custom_channels and len(custom_channels) > 0:
        return custom_channels

    return [
        {
            "channel": "Google Ads Performance Max (PMax)",
            "format": "Landscape & Square Banners",
            "dimensions": "1200x628 (1.91:1) & 1080x1080 (1:1)",
            "max_file_size": "512 KB",
            "file_types": "PNG, JPG, WebP",
            "safe_zone": "Keep text & logo within central 80% boundary",
            "status": "Ready (Generated)"
        },
        {
            "channel": "YouTube Shorts / TikTok",
            "format": "Vertical Motion Video (9:16)",
            "dimensions": "1080x1920 (9:16)",
            "max_file_size": "15 MB (15s duration)",
            "file_types": "MP4 (H.264 / AAC 44.1kHz)",
            "safe_zone": "Top 15% and bottom 20% clear for UI captions and buttons",
            "status": "Ready (Rendered via Veo 3.1)"
        },
        {
            "channel": "Instagram / Facebook Feed & Reels",
            "format": "Vertical & Carousel (4:5 / 1:1)",
            "dimensions": "1080x1350 (4:5) & 1080x1080 (1:1)",
            "max_file_size": "4 MB image / 30 MB video",
            "file_types": "PNG, MP4",
            "safe_zone": "Center-aligned key text overlays; no borders exceeding 5px",
            "status": "Ready (Batch Matrix)"
        },
        {
            "channel": "High-Converting Landing Pages",
            "format": "Responsive Hero & Lead Capture",
            "dimensions": "1920x1080 desktop / 390x844 mobile",
            "max_file_size": "< 1.5s LCP payload",
            "file_types": "HTML5, JSON-LD schema, Next-gen WebP",
            "safe_zone": "Above-the-fold CTA and Trustpilot badge within 600px viewport",
            "status": "Ready (Copy & Wireframe)"
        }
    ]


def generate_raci_matrix() -> Dict[str, Any]:
    """Generates a project RACI milestone governance matrix."""
    return {
        "milestones": [
            {
                "stage": "1. Situational Positioning & Dunford Canvas",
                "responsible": "Lead Product Marketing Strategist",
                "accountable": "VP of Marketing",
                "consulted": "Commercial Sales & Technical Leads",
                "informed": "Creative Studio & Media Agency",
                "gate_status": "Approved ✅"
            },
            {
                "stage": "2. Master Creative Brief & Messaging Hierarchy",
                "responsible": "Senior Copywriter & Creative Director",
                "accountable": "Head of Brand",
                "consulted": "Product Marketing Lead",
                "informed": "Performance Media Buyers",
                "gate_status": "Approved ✅"
            },
            {
                "stage": "3. Modular Asset Production & Pre-Flight QA",
                "responsible": "AI Studio Production Engine & Motion Designer",
                "accountable": "Creative Director",
                "consulted": "Brand Compliance & Legal",
                "informed": "Paid Media Managers",
                "gate_status": "In Production ⏳"
            },
            {
                "stage": "4. MarTech, sGTM & Consent Mode v2 Setup",
                "responsible": "MarTech / Tracking Engineer",
                "accountable": "Data Privacy & Analytics Lead",
                "consulted": "Legal / GDPR DPO",
                "informed": "Media Operations",
                "gate_status": "Configured 🛡️"
            },
            {
                "stage": "5. Multichannel Media Flighting & RACE Activation",
                "responsible": "Performance Media Buyer & CRM Manager",
                "accountable": "Head of Growth",
                "consulted": "Creative Director",
                "informed": "Executive Leadership",
                "gate_status": "Queued 🚀"
            },
            {
                "stage": "6. Triangulated Lift Measurement & Post-Mortem",
                "responsible": "Marketing Data Scientist",
                "accountable": "VP of Marketing & CFO",
                "consulted": "Performance Leads",
                "informed": "Executive Board",
                "gate_status": "Calibrated 📈"
            }
        ]
    }


def format_executive_brief_markdown(
    campaign_name: str,
    dunford_pos: Dict[str, Any],
    brief: Dict[str, Any],
    tows: Dict[str, Any],
    raci: Dict[str, Any]
) -> str:
    """Renders a complete, downloadable Executive Strategic Brief in GitHub Flavored Markdown."""
    smp = brief.get("single_minded_proposition", "3X faster cloud hosting")
    rtbs = "\n".join([f"- **{r}**" for r in brief.get("reasons_to_believe", [])])
    mandatories = "\n".join([f"- {m}" for m in brief.get("mandatories_and_compliance", [])])
    
    raci_table_rows = "\n".join([
        f"| {m['stage']} | {m['responsible']} | {m['accountable']} | {m['consulted']} | {m['informed']} | {m['gate_status']} |"
        for m in (raci.get("milestones", []))
    ])

    return f"""# 📑 Executive Strategic Campaign Brief: {campaign_name}

> **Autonomous Marketing Studio Deliverable** • *Prepared for Leadership & Execution Teams*

---

## 1. 🎯 Strategic Positioning (April Dunford Framework)
* **Market Category**: {dunford_pos.get('market_category', 'Managed Cloud Hosting')}
* **Positioning Statement**: {dunford_pos.get('positioning_statement', '')}
* **Best-Fit Segment (ICP)**: {dunford_pos.get('best_fit_segment', {}).get('segment_name', '')}
* **Primary Buying Trigger**: {dunford_pos.get('best_fit_segment', {}).get('primary_trigger', '')}

---

## 2. 📋 Creative Direction & Core Messaging
### Single-Minded Proposition (SMP)
> **"{smp}"**

### Empirical Reasons to Believe (RTBs)
{rtbs}

### Target Emotional Shift
* **From**: {brief.get('target_emotional_shift', {}).get('from_feeling', '')}
* **To**: {brief.get('target_emotional_shift', {}).get('to_feeling', '')}

### Brand Voice & Mandatories
* **Tone**: {brief.get('tone_of_voice', {}).get('primary_archetype', '')}
{mandatories}

---

## 3. 👥 RACI Governance & Milestone Sign-Off Gates
| Stage & Milestone | Responsible (R) | Accountable (A) | Consulted (C) | Informed (I) | Gate Status |
| :--- | :--- | :--- | :--- | :--- | :--- |
{raci_table_rows}

---
*Generated autonomously via Google Antigravity AI Marketing Studio.*
"""
