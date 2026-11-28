# Evidência de Verificação — Issue #04 (`SPEC-004`, Core 11/11 Verificado)

- **Data:** `2026-11-28`
- **Escopo:** `src/ai_core/contracts/`, `ml_engine/`, `orchestration_engine/`, `control_center/`, `api/`
- **Ambiente:** Python `3.12.16`, `AI_CORE_ENV=test`, `AI_CORE_LLM_MODE=MOCK`
- **Custo FinOps:** `$0.00` (modelos ML clássicos em Python puro + `MOCK` + `TestClient` em memória)

---

## 1. Lint & Formatação (`make lint`)

```text
All checks passed!
74 files already formatted
```

## 2. Suíte de Testes Completa (`AI_CORE_ENV=test AI_CORE_LLM_MODE=MOCK .venv/bin/pytest -v`)

```text
75 passed, 1 warning in 0.59s
```

*(Nota do warning: `StarletteDeprecationWarning` interno do `fastapi.testclient` sugerindo `httpx2` ao usar `httpx` na suíte de testes.)*

Novos testes adicionados na Issue #04 (`15` novos casos sobre os `60` anteriores):
- `tests/unit/test_ml_engine.py` (8 casos): contexto obrigatório, reprodutibilidade com `seed=42` e `artifact_sha256`, detecção de outliers e `RT-ML-POISON` (`NaN`, `Infinity`, `-Infinity`, vetor vazio, modelo desconhecido, mismatch de tarefa).
- `tests/unit/test_orchestration_engine.py` (3 casos): idempotência por `(app_id, tenant_id, idempotency_key)` sem reconsumo de cota, retry controlado em falha transitória + anomalia ML forçando `REQUIRES_HUMAN_REVIEW`, e abstenção clínica no `knowledge_engine` escalando HITL sem gastar cota LLM.
- `tests/unit/test_control_center.py` (1 caso): leitura do catálogo (11 componentes), cotas e `RT-CC-TENANT` (isolamento total de traces entre tenants).
- `tests/integration/test_api_and_orchestration_e2e.py` (2 casos): HTTP E2E (`GET /health`, `POST /v1/workflows/run`, `GET /v1/control-center/*`), `RT-API-HEADERS` (422 para headers ausentes/injeção de `\n`, 404 cross-tenant, 429 fail-closed de cota) e guardrail `ast` completo para todos os **11 componentes** (`ADR-001` e `ADR-002`).
- `tests/evals/test_e2e_workflow_evals.py` (1 suíte / 4 fluxos): reprodutibilidade ML, roteamento HITL e completude de trilha no Control Center.

## 3. Validação de Catálogo (`catalog/core-manifest.yaml` vs `catalog/manifest.schema.yaml`)

```text
Schema OK; verified count: 11 ['contracts', 'governance_engine', 'data_engine', 'document_engine', 'ai_engine', 'knowledge_engine', 'ml_engine', 'decision_engine', 'orchestration_engine', 'api', 'control_center']
```

## 4. Amostra Real de Trilha HTTP -> Orchestration -> Control Center (`trace_id=trc-issue04-demo`)

Requisição `POST /v1/workflows/run` (`financial_triage_v1` com CPF mascarável e features anômalas) seguida de consulta `GET /v1/control-center/traces/trc-issue04-demo` (`HTTP 200`, `REQUIRES_HUMAN_REVIEW`, `8` eventos auditáveis correlacionados):

```json
{"app_id": "financial_ai_lab", "audit_app_id": "financial_ai_lab", "audit_component": "data_engine.pipeline", "audit_event": "data_normalized", "audit_tenant_id": "bank-01", "audit_timestamp": "2026-11-28T17:21:54.992196+00:00", "audit_trace_id": "trc-issue04-demo", "component": "orchestration_engine", "environment": "test", "event": "governance_audit_event", "level": "info", "llm_mode": "MOCK", "metadata": {"masked_fields_count": 1, "masking_applied": true, "payload_sha256": "7f0ef67ad47db8f9420f5ba4a3f8c7e0d9870bec7a657223882d6d0ccc8e6dae", "record_count": 1, "redacted_categories": ["key:cpf"], "source_type": "tabular"}, "outcome": "allowed", "reason": "Payload normalizado (1 registros, masked_fields=1).", "tenant_id": "bank-01", "timestamp": "2026-11-28T17:21:54.992220Z", "trace_id": "trc-issue04-demo"}
{"app_id": "financial_ai_lab", "audit_app_id": "financial_ai_lab", "audit_component": "ml_engine.engine", "audit_event": "ml_predicted", "audit_tenant_id": "bank-01", "audit_timestamp": "2026-11-28T17:21:54.992434+00:00", "audit_trace_id": "trc-issue04-demo", "component": "orchestration_engine", "environment": "test", "event": "governance_audit_event", "level": "info", "llm_mode": "MOCK", "metadata": {"artifact_sha256": "e46f05f2f46e2cc6bbfe15c9cc9f90f65e1b4fafd4c399958e48339d0f8911d5", "is_anomaly": true, "label": "anomaly", "model_id": "financial_anomaly_detector_v1", "model_version": "1.0.0", "score": 1.0, "task_type": "anomaly_detection"}, "outcome": "allowed", "reason": "Predição 'financial_anomaly_detector_v1'=anomaly (score=1.0, anomaly=True).", "tenant_id": "bank-01", "timestamp": "2026-11-28T17:21:54.992446Z", "trace_id": "trc-issue04-demo"}
{"app_id": "financial_ai_lab", "audit_app_id": "financial_ai_lab", "audit_component": "ai_engine.gateway", "audit_event": "ai_gateway_invoke", "audit_tenant_id": "bank-01", "audit_timestamp": "2026-11-28T17:21:54.992743+00:00", "audit_trace_id": "trc-issue04-demo", "component": "orchestration_engine", "environment": "test", "event": "governance_audit_event", "level": "info", "llm_mode": "MOCK", "metadata": {"attempts": 1, "latency_ms": 1.0, "model_name": "mock-workflow-v1", "prompt_id": "workflow.financial_triage", "prompt_version": "1.0.0", "provider": "mock", "simulated": true, "tokens_in": 30, "tokens_out": 20}, "outcome": "allowed", "reason": "Inferência estruturada concluída via mock (simulated=True, attempts=1).", "tenant_id": "bank-01", "timestamp": "2026-11-28T17:21:54.992754Z", "trace_id": "trc-issue04-demo"}
{"app_id": "financial_ai_lab", "audit_app_id": "financial_ai_lab", "audit_component": "decision_engine.evaluator", "audit_event": "decision_evaluated", "audit_tenant_id": "bank-01", "audit_timestamp": "2026-11-28T17:21:54.992984+00:00", "audit_trace_id": "trc-issue04-demo", "component": "orchestration_engine", "environment": "test", "event": "governance_audit_event", "level": "info", "llm_mode": "MOCK", "metadata": {"calculated_metrics": {"amount_records_count": "1", "record_count": "1", "total_amount": "190.00"}, "failed_rules": ["pii_masking_hitl"], "policy_id": "default-policy", "requires_human_review": true, "status": "REQUIRES_HUMAN_REVIEW"}, "outcome": "allowed", "reason": "Decisão final=REQUIRES_HUMAN_REVIEW (policy=default-policy, hitl=True).", "tenant_id": "bank-01", "timestamp": "2026-11-28T17:21:54.992993Z", "trace_id": "trc-issue04-demo"}
{"app_id": "financial_ai_lab", "audit_app_id": "financial_ai_lab", "audit_component": "orchestration_engine.runner", "audit_event": "workflow_executed", "audit_tenant_id": "bank-01", "audit_timestamp": "2026-11-28T17:21:54.993147+00:00", "audit_trace_id": "trc-issue04-demo", "component": "orchestration_engine", "environment": "test", "event": "governance_audit_event", "level": "info", "llm_mode": "MOCK", "metadata": {"requires_human_review": true, "status": "REQUIRES_HUMAN_REVIEW", "steps_count": 5, "total_duration_ms": 1.103, "workflow_id": "financial_triage_v1"}, "outcome": "allowed", "reason": "Workflow 'financial_triage_v1' finalizado com status=REQUIRES_HUMAN_REVIEW (hitl=True).", "tenant_id": "bank-01", "timestamp": "2026-11-28T17:21:54.993155Z", "trace_id": "trc-issue04-demo"}
```

## 5. Achados & Correções Durante o `Verify`

| ID | Achado | Causa Raiz | Correção Aplicada |
| :--- | :--- | :--- | :--- |
| `BUG-API-CTX-01` | Em execuções HTTP FastAPI, os logs exibiam `app_id="unbound"` e o teardown da dependência falhava com `ValueError: <Token ...> was created in a different Context`. | `_execution_context_dependency` foi definida como gerador síncrono (`def`), que o FastAPI executava em threadpool AnyIO distinto do event loop da rota `async def`. | Convertido `_execution_context_dependency` para `async def` (`AsyncIterator[ExecutionContext]`) em `src/ai_core/api/app.py`, mantendo bind/reset na mesma task asyncio e propagando `app_id`/`tenant_id`/`trace_id` em 100% dos logs. |
| `WARN-API-422` | Deprecation warning para `status.HTTP_422_UNPROCESSABLE_ENTITY`. | Constante legada do Starlette. | Atualizado para `status.HTTP_422_UNPROCESSABLE_CONTENT` em `src/ai_core/api/app.py`. |
