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

"""Unit tests for AI Marketing Studio modular backend engines."""

import pytest
from app.strategy_engine import generate_dunford_positioning, generate_tows_matrix, generate_5s_objectives
from app.briefing_engine import generate_master_creative_brief, generate_deliverable_spec_matrix, generate_raci_matrix, format_executive_brief_markdown
from app.martech_engine import generate_consent_mode_v2_snippet, generate_sgtm_container_json, generate_utm_taxonomy_sheet
from app.execution_engine import generate_race_flighting_schedule, generate_crm_lifecycle_emails, generate_dco_catalog_feed
from app.measurement_engine import calculate_incremental_lift, generate_triangulated_dashboard, predict_creative_fatigue, generate_post_mortem_report

def test_strategy_engine():
    dunford = generate_dunford_positioning(
        product_name="CloudHost Cloud",
        feature_focus="3X EdgeCache",
        target_audience="WooCommerce Stores"
    )
    assert "market_category" in dunford
    assert "positioning_statement" in dunford
    assert "competitive_alternatives" in dunford or "alternatives" in dunford
    assert len(dunford.get("unique_attributes", [])) > 0 or len(dunford.get("differentiated_value", [])) > 0

    tows = generate_tows_matrix()
    assert "so_strategies" in tows or "internal_strengths" in tows

    objs = generate_5s_objectives()
    assert "sell" in objs
    assert "serve" in objs
    assert "speak" in objs
    assert "save" in objs
    assert "sizzle" in objs


def test_briefing_engine():
    brief = generate_master_creative_brief(campaign_name="Test Speed Blitz")
    assert "single_minded_proposition" in brief
    assert len(brief.get("reasons_to_believe", [])) > 0

    specs = generate_deliverable_spec_matrix()
    assert len(specs) >= 4
    assert any("Google Ads" in s["channel"] for s in specs)

    raci = generate_raci_matrix()
    assert len(raci.get("milestones", [])) == 6

    md = format_executive_brief_markdown(
        campaign_name="Test Speed Blitz",
        dunford_pos={"market_category": "Cloud Hosting", "positioning_statement": "Test Pos"},
        brief=brief,
        tows={},
        raci=raci
    )
    assert "# 📑 Executive Strategic Campaign Brief" in md


def test_martech_engine():
    consent_adv = generate_consent_mode_v2_snippet(mode="advanced")
    assert consent_adv["mode"] == "advanced"
    assert "gtag('consent', 'default'" in consent_adv["script_snippet"]

    consent_basic = generate_consent_mode_v2_snippet(mode="basic")
    assert consent_basic["mode"] == "basic"

    sgtm = generate_sgtm_container_json()
    assert "containerVersion" in sgtm
    tags = sgtm["containerVersion"]["tag"]
    assert any("Enhanced Conversions" in t["name"] for t in tags)
    assert any("Meta Conversions API" in t["name"] for t in tags)

    utm = generate_utm_taxonomy_sheet(campaign_name="speed_blitz_2026")
    assert len(utm["tagged_channel_links"]) >= 4
    assert any("utm_source=google" in link["tagged_destination_url"] for link in utm["tagged_channel_links"])


def test_execution_engine():
    flight = generate_race_flighting_schedule(total_budget_usd=30000.0, flight_duration_weeks=6)
    assert flight["total_campaign_budget_usd"] == 30000.0
    assert len(flight["phases"]) == 4
    assert flight["phases"][0]["phase"].startswith("1. Reach")

    emails = generate_crm_lifecycle_emails()
    assert emails["sequence_count"] == 5
    assert len(emails["steps"]) == 5
    assert "<!DOCTYPE html>" in emails["html_template_sample"]

    dco = generate_dco_catalog_feed()
    assert dco["row_count"] >= 3
    assert "title,headline,description" in dco["csv_export"]


def test_measurement_engine():
    lift = calculate_incremental_lift(
        test_market_revenue=150000.0,
        control_market_revenue=100000.0,
        campaign_media_spend=20000.0
    )
    assert lift["net_incremental_revenue_usd"] == 50000.0
    assert lift["percentage_lift"] == "+50.00%"
    assert lift["incremental_roas"] == "2.50x"

    triangulation = generate_triangulated_dashboard()
    assert "blended_net_roas" in triangulation
    assert len(triangulation["channel_reconciliation"]) >= 3

    fatigue = predict_creative_fatigue(initial_ctr=0.088, daily_impressions=40000, audience_pool_size=400000)
    assert "estimated_half_life_days" in fatigue
    assert len(fatigue["decay_projection"]) > 0

    post_mortem = generate_post_mortem_report(campaign_name="Speed Blitz 2026")
    assert "executive_summary" in post_mortem
    assert "closed_loop_feedback_to_stage_1" in post_mortem
