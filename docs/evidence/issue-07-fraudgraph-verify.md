# Evidência de Verificação — Issue #07 (`SPEC-007`, Piloto `FraudGraph`)

- **Data:** `2026-11-28`
- **Escopo:** hardening LGPD/PII (`conta_origem`, `conta_destino`, `conta_bancaria`, `chave_pix`) em `data_engine/masking.py` e `governance_engine/logging.py`; camada fina `apps/fraudgraph/`; manifesto `catalog/apps/fraudgraph-manifest.yaml`; blueprint `docs/blueprint/fraudgraph-pilot-v1.md`
- **Ambiente:** Python `3.12.16`, `AI_CORE_ENV=test`, `AI_CORE_LLM_MODE=MOCK`
- **Custo FinOps:** `$0.00` (dados 100% sintéticos + modo `MOCK`)

---

## 1. Lint & Formatação (`make lint`)

```text
All checks passed!
102 files already formatted
```

## 2. Suíte de Testes Completa (`AI_CORE_ENV=test AI_CORE_LLM_MODE=MOCK .venv/bin/pytest -v`)

```text
94 passed, 1 warning in 1.79s
```

*(Nota do warning: `StarletteDeprecationWarning` interno do `fastapi.testclient` sugerindo `httpx2` ao usar `httpx` nos testes.)*

Novos testes adicionados na Issue #07 (`7` novas funções de teste sobre os `87` casos anteriores):
- `tests/unit/test_fraudgraph_domain.py` (4 funções): planos `free_tier`/`pro_tier`, políticas em `Decimal` (`R$ 2.500,00`/`R$ 15.000,00` e `R$ 10.000,00`/`R$ 100.000,00`), mapeamento para `financial_triage_v1` e validação direta de redação de `conta_origem`, `conta_destino`, `conta_bancaria` e `chave_pix` no `mask_records`, `redact_pii` e `get_logger`.
- `tests/integration/test_fraudgraph_e2e.py` (2 funções): fluxo HTTP completo via `TestClient` (`RT-FRAUD-PII` com zero vazamento de `cpf`/`chave_pix`/`conta_origem`/`conta_destino`/`email`, `RT-FRAUD-TENANT` com isolamento HTTP `404`, `RT-FRAUD-QUOTA` com bloqueio HTTP `429` após 25 requisições no `free_tier`) + guardrail `ast` em `apps/fraudgraph/`.
- `tests/evals/test_fraudgraph_evals.py` (1 suíte / 6 cenários golden + idempotência): `clean_p2p_approved`, `velocity_anomaly_hitl`, `pii_accounts_masked_hitl`, `high_amount_hitl`, `max_amount_rejected_overrides_anomaly` (validando `REJECTED > REQUIRES_HUMAN_REVIEW`), `sanctioned_entity_rejected` e `idempotent_replay`, todos auditados no Control Center.

## 3. Validação de Catálogo (`catalog/**/*.yaml`)

```text
YAML files valid: ['catalog/apps/clinicaknowledge-manifest.yaml', 'catalog/apps/finsight-manifest.yaml', 'catalog/apps/fraudgraph-manifest.yaml', 'catalog/core-manifest.yaml', 'catalog/manifest.schema.yaml']
```

## 4. Amostra Real de Execução E2E do FraudGraph (`trace_id=trc-fraudgraph-verify-01`)

`POST /v1/workflows/run` (`free_tier`, transação PIX sintética com `cpf`, `chave_pix`, `conta_origem`, `conta_destino` e `velocity_24h=15.0`) -> `HTTP 200`, `status=REQUIRES_HUMAN_REVIEW`, `ml_anomaly=True`, `ml_score=1.0`, `8` eventos registrados no Control Center (`GET /v1/control-center/traces/trc-fraudgraph-verify-01`):

```json
{"app_id": "financial_ai_lab", "audit_app_id": "financial_ai_lab", "audit_component": "data_engine.pipeline", "audit_event": "data_normalized", "audit_tenant_id": "bank-demo", "audit_timestamp": "2026-11-28T17:56:28.474603+00:00", "audit_trace_id": "trc-fraudgraph-verify-01", "component": "orchestration_engine", "environment": "test", "event": "governance_audit_event", "level": "info", "llm_mode": "MOCK", "metadata": {"masked_fields_count": 4, "masking_applied": true, "payload_sha256": "402f6e8c4822b2dcb08ad3f0d93559394d5323f418fe2f6a3fa53eab1e99b404", "record_count": 1, "redacted_categories": ["key:chave_pix", "key:conta_destino", "key:conta_origem", "key:cpf"], "source_type": "financial_record"}, "outcome": "allowed", "reason": "Payload normalizado (1 registros, masked_fields=4).", "tenant_id": "bank-demo", "timestamp": "2026-11-28T17:56:28.474697Z", "trace_id": "trc-fraudgraph-verify-01"}
{"app_id": "financial_ai_lab", "audit_app_id": "financial_ai_lab", "audit_component": "ml_engine.engine", "audit_event": "ml_predicted", "audit_tenant_id": "bank-demo", "audit_timestamp": "2026-11-28T17:56:28.475946+00:00", "audit_trace_id": "trc-fraudgraph-verify-01", "component": "orchestration_engine", "environment": "test", "event": "governance_audit_event", "level": "info", "llm_mode": "MOCK", "metadata": {"artifact_sha256": "e46f05f2f46e2cc6bbfe15c9cc9f90f65e1b4fafd4c399958e48339d0f8911d5", "is_anomaly": true, "label": "anomaly", "model_id": "financial_anomaly_detector_v1", "model_version": "1.0.0", "score": 1.0, "task_type": "anomaly_detection"}, "outcome": "allowed", "reason": "Predição 'financial_anomaly_detector_v1'=anomaly (score=1.0, anomaly=True).", "tenant_id": "bank-demo", "timestamp": "2026-11-28T17:56:28.476029Z", "trace_id": "trc-fraudgraph-verify-01"}
{"app_id": "financial_ai_lab", "audit_app_id": "financial_ai_lab", "audit_component": "ai_engine.gateway", "audit_event": "ai_gateway_invoke", "audit_tenant_id": "bank-demo", "audit_timestamp": "2026-11-28T17:56:28.477860+00:00", "audit_trace_id": "trc-fraudgraph-verify-01", "component": "orchestration_engine", "environment": "test", "event": "governance_audit_event", "level": "info", "llm_mode": "MOCK", "metadata": {"attempts": 1, "latency_ms": 1.0, "model_name": "mock-workflow-v1", "prompt_id": "workflow.financial_triage", "prompt_version": "1.0.0", "provider": "mock", "simulated": true, "tokens_in": 30, "tokens_out": 20}, "outcome": "allowed", "reason": "Inferência estruturada concluída via mock (simulated=True, attempts=1).", "tenant_id": "bank-demo", "timestamp": "2026-11-28T17:56:28.477940Z", "trace_id": "trc-fraudgraph-verify-01"}
{"app_id": "financial_ai_lab", "audit_app_id": "financial_ai_lab", "audit_component": "decision_engine.evaluator", "audit_event": "decision_evaluated", "audit_tenant_id": "bank-demo", "audit_timestamp": "2026-11-28T17:56:28.479100+00:00", "audit_trace_id": "trc-fraudgraph-verify-01", "component": "orchestration_engine", "environment": "test", "event": "governance_audit_event", "level": "info", "llm_mode": "MOCK", "metadata": {"calculated_metrics": {"amount_records_count": "1", "record_count": "1", "total_amount": "150.00"}, "failed_rules": ["pii_masking_hitl"], "policy_id": "fraudgraph-free-v1", "requires_human_review": true, "status": "REQUIRES_HUMAN_REVIEW"}, "outcome": "allowed", "reason": "Decisão final=REQUIRES_HUMAN_REVIEW (policy=fraudgraph-free-v1, hitl=True).", "tenant_id": "bank-demo", "timestamp": "2026-11-28T17:56:28.479154Z", "trace_id": "trc-fraudgraph-verify-01"}
{"app_id": "financial_ai_lab", "audit_app_id": "financial_ai_lab", "audit_component": "orchestration_engine.runner", "audit_event": "workflow_executed", "audit_tenant_id": "bank-demo", "audit_timestamp": "2026-11-28T17:56:28.480112+00:00", "audit_trace_id": "trc-fraudgraph-verify-01", "component": "orchestration_engine", "environment": "test", "event": "governance_audit_event", "level": "info", "llm_mode": "MOCK", "metadata": {"requires_human_review": true, "status": "REQUIRES_HUMAN_REVIEW", "steps_count": 5, "total_duration_ms": 6.32, "workflow_id": "financial_triage_v1"}, "outcome": "allowed", "reason": "Workflow 'financial_triage_v1' finalizado com status=REQUIRES_HUMAN_REVIEW (hitl=True).", "tenant_id": "bank-demo", "timestamp": "2026-11-28T17:56:28.480161Z", "trace_id": "trc-fraudgraph-verify-01"}
```

## 5. Resultado da Auditoria Red-Team (`Verify`)

- **Hardening preventivo aplicado (`Agente 2` + verificado pelo `Agente 3`):** inclusão de `conta_origem` e `conta_destino` em `_LGPD_SENSITIVE_KEYS` (`src/ai_core/data_engine/masking.py`), e de `chave_pix`, `conta_bancaria`, `conta_destino` e `conta_origem` em `_SENSITIVE_KEYS` (`src/ai_core/governance_engine/logging.py`).
- `RT-FRAUD-PII`: `cpf`, `chave_pix`, `conta_origem`, `conta_destino` e `email` sintéticos são integralmente mascarados como `[REDACTED_PII]` antes da camada de IA, sem vazamento em respostas HTTP, `audit_sink` ou logs JSON estruturados.
- `RT-FRAUD-TENANT`: consulta de `trace_id` de um tenant por outro tenant retorna HTTP `404` no Control Center.
- `RT-FRAUD-QUOTA`: plano `free_tier` (25 `LLM_REQUESTS/dia`) bloqueia *fail-closed* com HTTP `429` na 26ª requisição sem afetar tenants no plano `pro_tier`.
- `ADR-001` / `ADR-002` AST Guardrail: 0 imports de motores internos ou SDKs LLM em `apps/fraudgraph/`.
- Correção durante `Verify`: ajustado comentário acima de 100 colunas (`E501`) em `tests/integration/test_fraudgraph_e2e.py`; nenhuma falha funcional de lógica ou segurança foi detectada.
