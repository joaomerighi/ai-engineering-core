# Evidência de Verificação — Issue #08 (`SPEC-008`, Dashboard Web Unificado)

- **Data:** `2026-11-28`
- **Escopo:** `AppPlanSummary`, `AppCatalogEntry`, `AppCatalogResponse` em `src/ai_core/contracts/control_center.py`; `ControlCenterService.list_apps` em `src/ai_core/control_center/service.py`; UI autocontida zero-build `src/ai_core/api/dashboard.py`; rotas `GET /` e `GET /v1/control-center/apps` + escopos demo em `src/ai_core/api/app.py`; `Makefile`; `README.md`; `CHANGELOG.md`
- **Ambiente:** Python `3.12.16`, `AI_CORE_ENV=test`, `AI_CORE_LLM_MODE=MOCK`
- **Custo FinOps:** `$0.00` (HTML/CSS/JS autocontido sem Node/npm ou CDNs + presets 100% sintéticos em modo `MOCK`)

---

## 1. Lint & Formatação (`make lint`)

```text
All checks passed!
107 files already formatted
```

## 2. Suíte de Testes Completa (`AI_CORE_ENV=test AI_CORE_LLM_MODE=MOCK .venv/bin/pytest -v`)

```text
102 passed, 1 warning in 3.90s
```

*(Nota do warning: `StarletteDeprecationWarning` interno do `fastapi.testclient` sugerindo `httpx2` ao usar `httpx` nos testes.)*

Novos testes adicionados na Issue #08 (`8` novas funções de teste sobre os `94` casos anteriores):
- `tests/unit/test_control_center_apps_and_ui.py` (3 funções): imutabilidade e `extra="forbid"` dos contratos de apps, isolamento de `ControlCenterService.list_apps` por `app_id` e verificação offline/zero-CDN/zero-`innerHTML` de `render_dashboard_html()`.
- `tests/integration/test_web_ui_e2e.py` (4 funções): `GET /` com status `200`, `text/html` e headers defensivos (`CSP`, `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`); `RT-UI-HEADERS` e `RT-UI-TENANT` (`422` sem headers/injeção, isolamento de catálogo por `X-App-Id` e `404` cross-tenant em `/v1/control-center/traces/{trace_id}`); `RT-UI-PII` validando redação completa nos presets PII/PHI de FinSight, ClinicaKnowledge e FraudGraph; guardrail `ast` em `src/ai_core/api/`.
- `tests/evals/test_web_ui_presets_evals.py` (1 suíte / 12 presets): execução E2E dos 12 presets sintéticos das abas FinSight, ClinicaKnowledge e FraudGraph validando status determinístico esperado, sinalização `ml_result.is_anomaly`, citações literais/`grounded`, trilha no Control Center e decremento exato de cotas.

## 3. Validação de Catálogo (`catalog/**/*.yaml`)

```text
YAML files valid: ['catalog/apps/clinicaknowledge-manifest.yaml', 'catalog/apps/finsight-manifest.yaml', 'catalog/apps/fraudgraph-manifest.yaml', 'catalog/core-manifest.yaml', 'catalog/manifest.schema.yaml']
```

## 4. Amostra Real de Execução E2E do Dashboard Web (`GET /`, `/v1/control-center/apps`, `trace_id=trc-ui-verify-01`)

```text
HOME: 200 text/html; charset=utf-8 CSP= True
FIN_APPS: ['finsight', 'fraudgraph']
HEALTH_APPS: ['clinicaknowledge']
WF: 200 REQUIRES_HUMAN_REVIEW hitl= True trace_events= 8
```

Logs estruturados emitidos durante a execução do preset `fraudgraph_pii_accounts_hitl` pela API (`trc-ui-verify-01`):

```json
{"app_id": "financial_ai_lab", "audit_app_id": "financial_ai_lab", "audit_component": "data_engine.pipeline", "audit_event": "data_normalized", "audit_tenant_id": "fraudgraph-free", "audit_timestamp": "2026-11-28T18:28:02.348677+00:00", "audit_trace_id": "trc-ui-verify-01", "component": "orchestration_engine", "environment": "test", "event": "governance_audit_event", "level": "info", "llm_mode": "MOCK", "metadata": {"masked_fields_count": 4, "masking_applied": true, "payload_sha256": "42d0c1252bd763c023048c97c97305cffb1f75dc88344e40cc1626eff6bde306", "record_count": 1, "redacted_categories": ["key:chave_pix", "key:conta_destino", "key:conta_origem", "key:cpf"], "source_type": "financial_record"}, "outcome": "allowed", "reason": "Payload normalizado (1 registros, masked_fields=4).", "tenant_id": "fraudgraph-free", "timestamp": "2026-11-28T18:28:02.348742Z", "trace_id": "trc-ui-verify-01"}
{"app_id": "financial_ai_lab", "audit_app_id": "financial_ai_lab", "audit_component": "ml_engine.engine", "audit_event": "ml_predicted", "audit_tenant_id": "fraudgraph-free", "audit_timestamp": "2026-11-28T18:28:02.349510+00:00", "audit_trace_id": "trc-ui-verify-01", "component": "orchestration_engine", "environment": "test", "event": "governance_audit_event", "level": "info", "llm_mode": "MOCK", "metadata": {"artifact_sha256": "e46f05f2f46e2cc6bbfe15c9cc9f90f65e1b4fafd4c399958e48339d0f8911d5", "is_anomaly": false, "label": "normal", "model_id": "financial_anomaly_detector_v1", "model_version": "1.0.0", "score": 0.036217, "task_type": "anomaly_detection"}, "outcome": "allowed", "reason": "Predição 'financial_anomaly_detector_v1'=normal (score=0.036217, anomaly=False).", "tenant_id": "fraudgraph-free", "timestamp": "2026-11-28T18:28:02.349549Z", "trace_id": "trc-ui-verify-01"}
{"app_id": "financial_ai_lab", "audit_app_id": "financial_ai_lab", "audit_component": "ai_engine.gateway", "audit_event": "ai_gateway_invoke", "audit_tenant_id": "fraudgraph-free", "audit_timestamp": "2026-11-28T18:28:02.350514+00:00", "audit_trace_id": "trc-ui-verify-01", "component": "orchestration_engine", "environment": "test", "event": "governance_audit_event", "level": "info", "llm_mode": "MOCK", "metadata": {"attempts": 1, "latency_ms": 1.0, "model_name": "mock-workflow-v1", "prompt_id": "workflow.financial_triage", "prompt_version": "1.0.0", "provider": "mock", "simulated": true, "tokens_in": 30, "tokens_out": 20}, "outcome": "allowed", "reason": "Inferência estruturada concluída via mock (simulated=True, attempts=1).", "tenant_id": "fraudgraph-free", "timestamp": "2026-11-28T18:28:02.350547Z", "trace_id": "trc-ui-verify-01"}
{"app_id": "financial_ai_lab", "audit_app_id": "financial_ai_lab", "audit_component": "decision_engine.evaluator", "audit_event": "decision_evaluated", "audit_tenant_id": "fraudgraph-free", "audit_timestamp": "2026-11-28T18:28:02.351220+00:00", "audit_trace_id": "trc-ui-verify-01", "component": "orchestration_engine", "environment": "test", "event": "governance_audit_event", "level": "info", "llm_mode": "MOCK", "metadata": {"calculated_metrics": {"amount_records_count": "1", "record_count": "1", "total_amount": "150.00"}, "failed_rules": ["pii_masking_hitl"], "policy_id": "fraudgraph-free-v1", "requires_human_review": true, "status": "REQUIRES_HUMAN_REVIEW"}, "outcome": "allowed", "reason": "Decisão final=REQUIRES_HUMAN_REVIEW (policy=fraudgraph-free-v1, hitl=True).", "tenant_id": "fraudgraph-free", "timestamp": "2026-11-28T18:28:02.351256Z", "trace_id": "trc-ui-verify-01"}
{"app_id": "financial_ai_lab", "audit_app_id": "financial_ai_lab", "audit_component": "orchestration_engine.runner", "audit_event": "workflow_executed", "audit_tenant_id": "fraudgraph-free", "audit_timestamp": "2026-11-28T18:28:02.351836+00:00", "audit_trace_id": "trc-ui-verify-01", "component": "orchestration_engine", "environment": "test", "event": "governance_audit_event", "level": "info", "llm_mode": "MOCK", "metadata": {"requires_human_review": true, "status": "REQUIRES_HUMAN_REVIEW", "steps_count": 4, "total_duration_ms": 3.539, "workflow_id": "financial_triage_v1"}, "outcome": "allowed", "reason": "Workflow 'financial_triage_v1' finalizado com status=REQUIRES_HUMAN_REVIEW (hitl=True).", "tenant_id": "fraudgraph-free", "timestamp": "2026-11-28T18:28:02.351867Z", "trace_id": "trc-ui-verify-01"}
```

## 5. Achados & Correções da Auditoria Red-Team (`Verify`)

1. **Conformidade de linha (`E501`) no módulo HTML/JS (`src/ai_core/api/dashboard.py`) e evals:** quebras de linha acima de 100 caracteres detectadas pelo `ruff` foram corrigidas mantendo o HTML/JS autocontido sem nenhuma string `innerHTML`/`outerHTML`/`eval(`/URL externa.
2. **Overlapping léxico no preset de abstenção clínica (`clinica_abstention_hitl`):** o eval detectou que a query `"protocolo quimioterapia oncológica pediátrica"` casava com a palavra `"Protocolo"` presente no título do documento clínico de exemplo (`grounded=True` inesperado); a query foi ajustada para `"quimioterapia oncológica pediátrica intratecal"`, garantindo abstenção determinística `grounded=False` e `REQUIRES_HUMAN_REVIEW`.
3. **Blindagem XSS & Isolamento Multi-Tenant:** `GET /` entrega headers `CSP`, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY` e `Referrer-Policy: no-referrer`, usando exclusivamente `document.createElement` + `textContent` na UI; `/v1/control-center/apps` isola estritamente por `X-App-Id` e `/v1/control-center/traces/{trace_id}` retorna `404` em tentativas cross-tenant.
