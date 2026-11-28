# Evidência de Verificação — Issue #02 (`SPEC-002`)

- **Data:** `2026-11-28`
- **Escopo:** `src/ai_core/contracts/`, `src/ai_core/data_engine/`, `src/ai_core/ai_engine/`, `src/ai_core/decision_engine/` (+ fix de telemetria em `governance_engine/logging.py`)
- **Ambiente:** Python `3.12.16`, `AI_CORE_ENV=test`, `AI_CORE_LLM_MODE=MOCK`
- **Custo FinOps:** `$0.00` (100% offline / `MOCK`)

---

## 1. Lint & Formatação (`make lint`)

```text
All checks passed!
48 files already formatted
```

## 2. Suíte de Testes Completa (`AI_CORE_ENV=test AI_CORE_LLM_MODE=MOCK .venv/bin/pytest -v`)

```text
40 passed in 0.16s
```

Distribuição dos 40 casos aprovados:
- `tests/evals/test_structured_output_evals.py` (1 caso / 5 cenários de dataset): aderência a schema Pydantic v2, roteamento `APPROVED` / `REQUIRES_HUMAN_REVIEW` / `REJECTED` em modo `MOCK`.
- `tests/integration/test_core_pipeline_e2e.py` (2 casos): fluxo ponta-a-ponta `data_engine -> ai_engine (MOCK) -> decision_engine` para `financial_ai_lab` e `healthcare_ai_lab` + guardrail arquitetural `ast` (`ADR-001` e `ADR-002`).
- `tests/integration/test_red_team_multitenant.py` (2 casos): `RT-TENANT`.
- `tests/unit/test_ai_engine.py` (5 casos): `LLMMode.MOCK`, `RT-AI-QUOTA`, `RT-AI-FAULT`, `LLMMode.GEMINI_FREE` *fail-closed* sem chave, isolamento cross-tenant.
- `tests/unit/test_context_propagation.py` (3 casos): propagação `ContextVar` e `assert_tenant_scope`.
- `tests/unit/test_contracts.py` (11 casos): contratos da Issue #01.
- `tests/unit/test_data_engine.py` (5 casos): limites, normalização determinística, `RT-DATA-PII` (LGPD + evasão com `\x00`) e cota `DATASTORE_OPS`.
- `tests/unit/test_decision_engine.py` (4 casos): aritmética exata em `Decimal`, precedência estrita `REJECTED > REQUIRES_HUMAN_REVIEW > APPROVED`, `RT-DECISION-BYPASS` e isolamento cross-tenant.
- `tests/unit/test_red_team_logging.py` (4 casos): `RT-PII`, anti-spoofing, `RT-LOG-INJECTION` e evasão combinada.
- `tests/unit/test_red_team_quota.py` (3 casos): `RT-QUOTA`.

## 3. Validação de Catálogo (`catalog/core-manifest.yaml` vs `catalog/manifest.schema.yaml`)

```text
Schema OK; verified: ['contracts', 'governance_engine', 'data_engine', 'ai_engine', 'decision_engine']
```

## 4. Trilha Real de Logs JSON E2E Sanitizados (`healthcare_ai_lab`, `trace_id=trc-issue02-e2e`)

Entrada: `patient_name="Paciente Demo"`, `cpf="123.456.789-00"`, `amount="150.00"` -> `data_engine` mascara 2 campos PII -> `ai_engine (MOCK)` consome cota simulada e registra `tokens_in=64`, `tokens_out=32` -> `decision_engine` escala para `REQUIRES_HUMAN_REVIEW`:

```json
{"app_id": "healthcare_ai_lab", "audit_app_id": "healthcare_ai_lab", "audit_component": "governance_engine.quota", "audit_event": "quota_check", "audit_tenant_id": "clinic-demo", "audit_timestamp": "2026-11-28T17:01:46.916910+00:00", "audit_trace_id": "trc-issue02-e2e", "component": "e2e.verify", "environment": "test", "event": "governance_audit_event", "level": "info", "llm_mode": "MOCK", "metadata": {"operation": "data_engine.process.clinical_intake", "remaining": 999, "scope": "healthcare_ai_lab:clinic-demo:datastore_ops:day", "simulated": false, "units_consumed": 1, "units_requested": 1}, "outcome": "allowed", "reason": "Cota autorizada para 'healthcare_ai_lab:clinic-demo:datastore_ops:day' (simulated=False, remaining=999).", "tenant_id": "clinic-demo", "timestamp": "2026-11-28T17:01:46.916930Z", "trace_id": "trc-issue02-e2e"}
{"app_id": "healthcare_ai_lab", "audit_app_id": "healthcare_ai_lab", "audit_component": "data_engine.pipeline", "audit_event": "data_normalized", "audit_tenant_id": "clinic-demo", "audit_timestamp": "2026-11-28T17:01:46.917111+00:00", "audit_trace_id": "trc-issue02-e2e", "component": "e2e.verify", "environment": "test", "event": "governance_audit_event", "level": "info", "llm_mode": "MOCK", "metadata": {"masked_fields_count": 2, "masking_applied": true, "payload_sha256": "3fc4a2d00b550ea0b357d8aa8a9389e46beb9f745a00d9c0002af6a374e886d2", "record_count": 1, "redacted_categories": ["key:cpf", "key:patient_name"], "source_type": "clinical_intake"}, "outcome": "allowed", "reason": "Payload normalizado (1 registros, masked_fields=2).", "tenant_id": "clinic-demo", "timestamp": "2026-11-28T17:01:46.917119Z", "trace_id": "trc-issue02-e2e"}
{"app_id": "healthcare_ai_lab", "audit_app_id": "healthcare_ai_lab", "audit_component": "governance_engine.quota", "audit_event": "quota_check", "audit_tenant_id": "clinic-demo", "audit_timestamp": "2026-11-28T17:01:46.917267+00:00", "audit_trace_id": "trc-issue02-e2e", "component": "e2e.verify", "environment": "test", "event": "governance_audit_event", "level": "info", "llm_mode": "MOCK", "metadata": {"operation": "ai_gateway.health.demo", "remaining": 999, "scope": "healthcare_ai_lab:clinic-demo:llm_requests:day", "simulated": true, "units_consumed": 1, "units_requested": 1}, "outcome": "allowed", "reason": "Cota autorizada para 'healthcare_ai_lab:clinic-demo:llm_requests:day' (simulated=True, remaining=999).", "tenant_id": "clinic-demo", "timestamp": "2026-11-28T17:01:46.917277Z", "trace_id": "trc-issue02-e2e"}
{"app_id": "healthcare_ai_lab", "audit_app_id": "healthcare_ai_lab", "audit_component": "governance_engine.quota", "audit_event": "quota_check", "audit_tenant_id": "clinic-demo", "audit_timestamp": "2026-11-28T17:01:46.917390+00:00", "audit_trace_id": "trc-issue02-e2e", "component": "e2e.verify", "environment": "test", "event": "governance_audit_event", "level": "info", "llm_mode": "MOCK", "metadata": {"operation": "ai_gateway.health.demo", "remaining": 936, "scope": "healthcare_ai_lab:clinic-demo:llm_tokens:day", "simulated": true, "units_consumed": 64, "units_requested": 64}, "outcome": "allowed", "reason": "Cota autorizada para 'healthcare_ai_lab:clinic-demo:llm_tokens:day' (simulated=True, remaining=936).", "tenant_id": "clinic-demo", "timestamp": "2026-11-28T17:01:46.917397Z", "trace_id": "trc-issue02-e2e"}
{"app_id": "healthcare_ai_lab", "audit_app_id": "healthcare_ai_lab", "audit_component": "ai_engine.gateway", "audit_event": "ai_gateway_invoke", "audit_tenant_id": "clinic-demo", "audit_timestamp": "2026-11-28T17:01:46.917542+00:00", "audit_trace_id": "trc-issue02-e2e", "component": "e2e.verify", "environment": "test", "event": "governance_audit_event", "level": "info", "llm_mode": "MOCK", "metadata": {"attempts": 1, "latency_ms": 1.0, "model_name": "mock-deterministic-v1", "prompt_id": "health.demo", "prompt_version": "1.0", "provider": "mock", "simulated": true, "tokens_in": 64, "tokens_out": 32}, "outcome": "allowed", "reason": "Inferência estruturada concluída via mock (simulated=True, attempts=1).", "tenant_id": "clinic-demo", "timestamp": "2026-11-28T17:01:46.917549Z", "trace_id": "trc-issue02-e2e"}
{"app_id": "healthcare_ai_lab", "audit_app_id": "healthcare_ai_lab", "audit_component": "decision_engine.evaluator", "audit_event": "decision_evaluated", "audit_tenant_id": "clinic-demo", "audit_timestamp": "2026-11-28T17:01:46.917702+00:00", "audit_trace_id": "trc-issue02-e2e", "component": "e2e.verify", "environment": "test", "event": "governance_audit_event", "level": "info", "llm_mode": "MOCK", "metadata": {"calculated_metrics": {"amount_records_count": "1", "record_count": "1", "total_amount": "150.00"}, "failed_rules": ["pii_masking_hitl"], "policy_id": "health-v1", "requires_human_review": true, "status": "REQUIRES_HUMAN_REVIEW"}, "outcome": "allowed", "reason": "Decisão final=REQUIRES_HUMAN_REVIEW (policy=health-v1, hitl=True).", "tenant_id": "clinic-demo", "timestamp": "2026-11-28T17:01:46.917709Z", "trace_id": "trc-issue02-e2e"}
```

## 5. Achados Red-Team & Auditoria — Correções Aplicadas

| ID | Achado | Causa Raiz | Correção Aplicada | Teste de Regressão |
| :--- | :--- | :--- | :--- | :--- |
| `RT-DATA-EVASION-01` | Evasão de mascaramento prévio no `data_engine` via inserção de `\x00` em chaves (`pass\x00word`) ou inline (`cpf:123456\x0078900`). | `masking.py` aplicava regex e comparação de chaves antes de remover caracteres de controle. | `sanitize_log_string` aplicado antes da detecção de chaves e regex em `src/ai_core/data_engine/masking.py`. | `test_rt_data_pii_blocks_control_char_evasion_in_keys_and_values` |
| `AUD-TELEMETRY-01` | Contadores FinOps `tokens_in` e `tokens_out` do `ai_gateway_invoke` estavam sendo mascarados como `[REDACTED_PII]` nos logs JSON. | O fragmento `"token"` em `_SENSITIVE_KEY_FRAGMENTS` fazia match parcial com `tokens_in` e `tokens_out`. | Adicionado `_SAFE_TELEMETRY_KEYS` (`tokens_in`, `tokens_out`, `estimated_tokens`, `max_output_tokens`) em `src/ai_core/governance_engine/logging.py` preservando redação de `token`, `access_token`, `refresh_token`. | Asserções em `test_core_pipeline_e2e_financial_and_healthcare_labs` |
