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

"""Unit tests for BigQuery RAG telemetry queries and interactive AI creative customization."""

import pytest
from app.strategy_engine import (
    query_bigquery_strategic_telemetry,
    generate_dunford_positioning,
    generate_tows_matrix
)
from app.briefing_engine import (
    query_bigquery_top_hooks,
    generate_master_creative_brief
)
from app.execution_engine import (
    optimize_race_flighting_from_bigquery,
    generate_single_email_step_ai
)

def test_bigquery_strategic_telemetry():
    telemetry = query_bigquery_strategic_telemetry()
    assert "competitors" in telemetry
    assert "cohorts" in telemetry
    assert len(telemetry["competitors"]) > 0
    assert len(telemetry["cohorts"]) > 0
    assert "source" in telemetry


def test_dunford_with_custom_prompt_and_bigquery():
    pos = generate_dunford_positioning(
        custom_prompt="Focus heavily on WooCommerce checkout speed vs LegacyHost and CloudHost"
    )
    assert "market_category" in pos
    assert "positioning_statement" in pos
    assert "bigquery_grounding" in pos
    assert len(pos["competitive_alternatives"]) > 0


def test_bigquery_top_hooks_query():
    hooks = query_bigquery_top_hooks()
    assert len(hooks) >= 1
    assert "hook_text" in hooks[0]
    assert "avg_ctr" in hooks[0]


def test_master_brief_with_custom_prompt_and_bigquery_hooks():
    brief = generate_master_creative_brief(
        campaign_name="Agency Black Friday Blitz",
        custom_prompt="Aggressive challenger tone against high agency pricing"
    )
    assert "single_minded_proposition" in brief
    assert "reasons_to_believe" in brief
    assert "bigquery_top_hooks" in brief


def test_optimize_race_flighting_from_bigquery():
    flight = optimize_race_flighting_from_bigquery(total_budget_usd=50000.0, flight_duration_weeks=6)
    assert flight["total_campaign_budget_usd"] == 50000.0
    assert "bigquery_cohorts" in flight
    assert len(flight["phases"]) == 4
    assert flight["phases"][0]["budget_usd"] == 17500.0  # 35% of 50k


def test_single_email_step_customization_and_html():
    step = generate_single_email_step_ai(
        step_number=2,
        prompt_instruction="Add customer proof quote from 5-star Trustpilot review",
        product_focus="3X EdgeCache Speed"
    )
    assert step["step"] == 2
    assert "subject_line" in step
    assert "body_markdown" in step
    assert "html_preview" in step
    assert "<!DOCTYPE html>" in step["html_preview"]
