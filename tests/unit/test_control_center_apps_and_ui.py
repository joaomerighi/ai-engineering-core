"""Testes unitários dos contratos de apps, ControlCenterService.list_apps e Dashboard UI."""

import pytest
from pydantic import ValidationError

from ai_core.api import DASHBOARD_PRESETS, render_dashboard_html
from ai_core.contracts import (
    AppCatalogEntry,
    AppCatalogResponse,
    AppPlanSummary,
    Environment,
    ExecutionContext,
    LLMMode,
)
from ai_core.control_center import ControlCenterService


def test_app_catalog_contracts_are_immutable_and_forbid_extra() -> None:
    plan = AppPlanSummary(
        plan_name="free_tier",
        llm_requests_per_day=25,
        llm_tokens_per_day=20_000,
        datastore_ops_per_day=150,
    )
    entry = AppCatalogEntry(
        id="fraudgraph",
        name="FraudGraph",
        app_id="financial_ai_lab",
        status="verified",
        version="0.1.0",
        blueprint="docs/blueprint/fraudgraph-pilot-v1.md",
        monthly_budget_usd=0.0,
        plans=[plan],
    )
    resp = AppCatalogResponse(
        app_id="financial_ai_lab",
        tenant_id="fraudgraph-free",
        apps=[entry],
    )
    assert resp.apps[0].id == "fraudgraph"

    with pytest.raises(ValidationError):
        AppPlanSummary(
            plan_name="free_tier",
            llm_requests_per_day=10,
            llm_tokens_per_day=100,
            datastore_ops_per_day=10,
            unexpected_field="bad",  # type: ignore[call-arg]
        )

    with pytest.raises(ValidationError):
        entry.name = "mutated"  # type: ignore[misc]


def test_control_center_list_apps_isolates_by_app_id() -> None:
    service = ControlCenterService()

    fin_ctx = ExecutionContext(
        app_id="financial_ai_lab",
        tenant_id="finsight-free",
        trace_id="trc-cc-apps-fin-01",
        environment=Environment.TEST,
        llm_mode=LLMMode.MOCK,
    )
    fin_apps = service.list_apps(context=fin_ctx)
    assert fin_apps.app_id == "financial_ai_lab"
    assert sorted(a.id for a in fin_apps.apps) == ["finsight", "fraudgraph"]

    health_ctx = ExecutionContext(
        app_id="healthcare_ai_lab",
        tenant_id="clinica-free",
        trace_id="trc-cc-apps-health-01",
        environment=Environment.TEST,
        llm_mode=LLMMode.MOCK,
    )
    health_apps = service.list_apps(context=health_ctx)
    assert [a.id for a in health_apps.apps] == ["clinicaknowledge"]

    empty_ctx = ExecutionContext(
        app_id="unassigned_lab",
        tenant_id="tenant-01",
        trace_id="trc-cc-apps-empty-01",
        environment=Environment.TEST,
        llm_mode=LLMMode.MOCK,
    )
    assert service.list_apps(context=empty_ctx).apps == []


def test_render_dashboard_html_is_offline_zero_build_and_xss_safe() -> None:
    html = render_dashboard_html()

    for tab_label in (
        "Control Center",
        "FinSight Lab",
        "ClinicaKnowledge Lab",
        "FraudGraph Lab",
    ):
        assert tab_label in html

    lowered = html.lower()
    assert "http://" not in lowered
    assert "https://" not in lowered
    assert "innerhtml" not in lowered
    assert "outerhtml" not in lowered
    assert "document.write" not in lowered
    assert "eval(" not in lowered

    assert sorted(DASHBOARD_PRESETS.keys()) == ["clinicaknowledge", "finsight", "fraudgraph"]
    assert sum(len(items) for items in DASHBOARD_PRESETS.values()) == 12
