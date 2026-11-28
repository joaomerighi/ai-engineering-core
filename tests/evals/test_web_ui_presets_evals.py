"""Evals determinísticos dos 12 presets do Dashboard Web em modo MOCK ($0.00)."""

from fastapi.testclient import TestClient

from ai_core.api import DASHBOARD_PRESETS, create_app


def test_eval_all_dashboard_lab_presets_deterministic_outcomes_and_traces() -> None:
    client = TestClient(create_app())

    for lab_key, presets in DASHBOARD_PRESETS.items():
        for idx, preset in enumerate(presets):
            trace_id = f"trc-eval-ui-{lab_key}-{idx:02d}"
            headers = {
                "X-App-Id": preset["app_id"],
                "X-Tenant-Id": preset["default_tenant"],
                "X-Trace-Id": trace_id,
            }

            before_snap = client.get("/v1/control-center/snapshot", headers=headers)
            assert before_snap.status_code == 200
            before_reqs = next(
                q["remaining"]
                for q in before_snap.json()["quotas"]
                if q["resource"] == "llm_requests"
            )

            run_resp = client.post(
                "/v1/workflows/run",
                headers=headers,
                json=preset["workflow_request"],
            )
            assert run_resp.status_code == 200, f"Preset {preset['id']} falhou: {run_resp.text}"
            body = run_resp.json()
            assert body["status"] == preset["expected_status"], (
                f"Status divergente em {preset['id']}"
            )

            if "expected_anomaly" in preset and preset["expected_anomaly"] is not None:
                assert body["ml_result"]["is_anomaly"] is preset["expected_anomaly"]

            if "expected_grounded" in preset and preset["expected_grounded"] is not None:
                assert body["knowledge_answer"]["grounded"] is preset["expected_grounded"]
                if preset["expected_grounded"] is True:
                    assert len(body["knowledge_answer"]["citations"]) >= 1

            trace_resp = client.get(f"/v1/control-center/traces/{trace_id}", headers=headers)
            assert trace_resp.status_code == 200
            assert len(trace_resp.json()["events"]) >= 3

            after_snap = client.get("/v1/control-center/snapshot", headers=headers)
            assert after_snap.status_code == 200
            after_reqs = next(
                q["remaining"]
                for q in after_snap.json()["quotas"]
                if q["resource"] == "llm_requests"
            )
            expected_decrement = 0 if preset.get("expected_grounded") is False else 1
            assert after_reqs == before_reqs - expected_decrement
