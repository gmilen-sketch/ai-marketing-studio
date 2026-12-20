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

"""MarTech Engine for AI Marketing Studio: Stage 4 - Technical Infrastructure & Privacy Configuration.

Implements:
- Google Consent Mode v2 DataLayer Scripts (Basic vs. Advanced Mode)
- Server-Side GTM (sGTM) Container JSON Exporter (Meta CAPI + Google Enhanced Conversions)
- UTM Parameter Taxonomy & Master Conversion Specification Matrix
"""

import json
import os
from typing import Any, Dict, List

from app.model_router import get_gcp_project

def generate_consent_mode_v2_snippet(mode: str = "advanced") -> Dict[str, Any]:
    """Generates production-grade Google Consent Mode v2 scripts with DataLayer defaults."""
    if mode == "basic":
        script_code = """<!-- Google Consent Mode v2 (Basic Implementation) -->
<script>
  window.dataLayer = window.dataLayer || [];
  function gtag(){dataLayer.push(arguments);}

  // 1. Block tracking tags completely until explicit consent is granted
  gtag('consent', 'default', {
    'ad_storage': 'denied',
    'analytics_storage': 'denied',
    'ad_user_data': 'denied',
    'ad_personalization': 'denied',
    'wait_for_update': 500
  });
  gtag('set', 'ads_data_redaction', true);
</script>
"""
    else:  # advanced mode
        script_code = """<!-- Google Consent Mode v2 (Advanced Implementation - Cookieless Pings) -->
<script>
  window.dataLayer = window.dataLayer || [];
  function gtag(){dataLayer.push(arguments);}

  // 1. Initialize consent states before any GTM/Analytics container loads
  gtag('consent', 'default', {
    'ad_storage': 'denied',
    'analytics_storage': 'denied',
    'ad_user_data': 'denied',
    'ad_personalization': 'denied',
    'wait_for_update': 500
  });
  
  // 2. Enable Advanced Cookieless Modeling for behavioral modeling & conversion recovery
  gtag('set', 'ads_data_redaction', true);
  gtag('set', 'url_passthrough', true);

  // 3. Simulated User Consent Trigger Function (Called by CMP: Cookiebot / OneTrust)
  function onUserConsentGranted() {
    gtag('consent', 'update', {
      'ad_storage': 'granted',
      'analytics_storage': 'granted',
      'ad_user_data': 'granted',
      'ad_personalization': 'granted'
    });
    dataLayer.push({'event': 'consent_updated_user_granted'});
  }
</script>
"""

    return {
        "mode": mode,
        "framework": "Google Consent Mode v2",
        "parameters": [
            {"key": "ad_storage", "purpose": "Stores ad cookies", "default": "denied"},
            {"key": "analytics_storage", "purpose": "Stores analytics cookies (GA4)", "default": "denied"},
            {"key": "ad_user_data", "purpose": "Transmits user data to Google for advertising", "default": "denied"},
            {"key": "ad_personalization", "purpose": "Enables remarketing & audience lists", "default": "denied"}
        ],
        "script_snippet": script_code.strip(),
        "benefits": "Recovers 65%+ of unconsented conversion signals via aggregate Google AI modeling while maintaining strict GDPR/ePrivacy compliance."
    }


def generate_sgtm_container_json(
    account_id: str = "BRAND-6894002",
    container_id: str = "GTM-BRAND_STUDIO_S2S",
    primary_domain: str = "sgtm.cloudhost.example"
) -> Dict[str, Any]:
    """Generates a downloadable Server-Side Google Tag Manager (sGTM) JSON container configuration."""
    container_payload = {
        "exportFormatVersion": 2,
        "exportTime": "2026-08-25 07:00:00",
        "containerVersion": {
            "path": f"accounts/{account_id}/containers/{container_id}/versions/1",
            "accountId": account_id,
            "containerId": container_id,
            "name": "CloudHost Marketing Studio Server-Side Container",
            "tag": [
                {
                    "name": "Google Ads Enhanced Conversions (Server-Side Direct)",
                    "type": "google_ads_conversion_server",
                    "parameter": [
                        {"type": "TEMPLATE", "key": "conversionId", "value": "AW-948102941"},
                        {"type": "TEMPLATE", "key": "conversionLabel", "value": "aB_xCL38104"},
                        {"type": "BOOLEAN", "key": "enableEnhancedConversions", "value": "true"}
                    ]
                },
                {
                    "name": "Meta Conversions API (CAPI Server-to-Server)",
                    "type": "meta_capi_server",
                    "parameter": [
                        {"type": "TEMPLATE", "key": "pixelId", "value": "719302849102"},
                        {"type": "TEMPLATE", "key": "apiAccessToken", "value": os.environ.get("META_CAPI_ACCESS_TOKEN", "<META_CAPI_ACCESS_TOKEN>")},
                        {"type": "BOOLEAN", "key": "sendUserDataHash", "value": "true"}
                    ]
                },
                {
                    "name": "BigQuery Raw Streaming Telemetry",
                    "type": "bigquery_stream",
                    "parameter": [
                        {"type": "TEMPLATE", "key": "projectId", "value": os.environ.get("AMS_BQ_PROJECT") or get_gcp_project() or "demo-marketing-studio"},
                        {"type": "TEMPLATE", "key": "datasetId", "value": "cloudhost_marketing_analytics"},
                        {"type": "TEMPLATE", "key": "tableId", "value": "pmax_creative_telemetry"}
                    ]
                }
            ],
            "client": [
                {
                    "name": "GA4 Web Client (sGTM Receiver)",
                    "type": "ga4_client",
                    "parameter": [
                        {"type": "TEMPLATE", "key": "cookieDomain", "value": primary_domain},
                        {"type": "BOOLEAN", "key": "serverSideRouting", "value": "true"}
                    ]
                }
            ]
        }
    }
    return container_payload


def generate_utm_taxonomy_sheet(
    campaign_name: str = "speed_blitz_2026",
    base_url: str = "https://cloudhost.example/special-wp-speed"
) -> Dict[str, Any]:
    """Generates standardized UTM naming conventions and conversion tracking tags."""
    channels = [
        {"source": "google", "medium": "pmax", "content": "banner_3x_nvme_green", "term": "fast_wordpress_hosting"},
        {"source": "youtube", "medium": "shorts", "content": "video_15s_ttfb_shock", "term": "core_web_vitals_fix"},
        {"source": "instagram", "medium": "reels", "content": "motion_clip_9_16", "term": "woo_slow_checkout"},
        {"source": "crm_email", "medium": "lifecycle_nurture", "content": "step3_objection_breakdown", "term": "cart_abandon"}
    ]

    tagged_urls = []
    for c in channels:
        url = f"{base_url}?utm_source={c['source']}&utm_medium={c['medium']}&utm_campaign={campaign_name}&utm_content={c['content']}&utm_term={c['term']}"
        tagged_urls.append({
            "channel": f"{c['source'].upper()} / {c['medium'].upper()}",
            "utm_source": c['source'],
            "utm_medium": c['medium'],
            "utm_campaign": campaign_name,
            "utm_content": c['content'],
            "tagged_destination_url": url
        })

    return {
        "campaign_slug": campaign_name,
        "base_url": base_url,
        "tagged_channel_links": tagged_urls,
        "naming_rules": [
            "All lowercase with underscores (no camelCase or spaces)",
            "Mandatory utm_content to correlate creative variant with BigQuery RAG telemetry",
            "Server-side stripping of PII before upstream forward"
        ]
    }
