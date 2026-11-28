# Evidência de Verificação — Issue #05 (`SPEC-005`, Piloto `FinSight`)

- **Data:** `2026-11-28`
- **Escopo:** `apps/finsight/`, `catalog/apps/finsight-manifest.yaml`, `docs/blueprint/finsight-pilot-v1.md`, extensão compatível em `orchestration_engine/runner.py`
- **Ambiente:** Python `3.12.16`, `AI_CORE_ENV=test`, `AI_CORE_LLM_MODE=MOCK`
- **Custo FinOps:** `$0.00` (execução 100% em modo `MOCK`)

---

## 1. Lint & Formatação (`make lint`)

```text
All checks passed!
84 files already formatted
```

## 2. Suíte de Testes Completa (`AI_CORE_ENV=test AI_CORE_LLM_MODE=MOCK .venv/bin/pytest -v`)

```text
81 passed, 1 warning in 1.10s
```

*(Nota do warning: `StarletteDeprecationWarning` interno do `fastapi.testclient` sugerindo `httpx2` ao usar `httpx` nos testes.)*

Novos testes adicionados na Issue #05 (`6` novos casos cobrindo o piloto `FinSight` sobre os `75` testes do Core):
- `tests/unit/test_finsight_domain.py` (3 casos): planos `free_tier`/`pro_tier`, políticas em `Decimal` (`1500.00`/`10000.00` vs `5000.00`/`50000.00`), categorias bloqueadas e validação de entrada.
- `tests/integration/test_finsight_e2e.py` (2 casos): fluxo HTTP completo via `TestClient` (`RT-FINSIGHT-PII`, `RT-FINSIGHT-QUOTA` com bloqueio HTTP `429` no plano `free_tier`, `RT-FINSIGHT-TENANT` com isolamento HTTP `404`) + guardrail `ast` garantindo zero duplicação de motores ou SDK LLM em `apps/finsight/`.
- `tests/evals/test_finsight_evals.py` (1 suíte / 6 cenários golden): `clean_approved`, `high_amount_hitl`, `ml_anomaly_hitl`, `pii_masked_hitl`, `policy_abstention_hitl` e `blocked_category_rejected`, validando trilha completa no Control Center.

## 3. Validação de Catálogo (`catalog/**/*.yaml`)

```text
YAML files valid: ['catalog/apps/finsight-manifest.yaml', 'catalog/core-manifest.yaml', 'catalog/manifest.schema.yaml']
```

## 4. Amostra Real de Execução E2E do FinSight (`trace_id=trc-finsight-verify-01`)

`POST /v1/workflows/run` (`free_tier`, despesa com `cpf` + `chave_pix` + política Markdown indexável) -> `HTTP 200`, `status=REQUIRES_HUMAN_REVIEW`, `grounded=True`, `11` eventos registrados no Control Center (`GET /v1/control-center/traces/trc-finsight-verify-01`):

```json
{"app_id": "financial_ai_lab", "audit_app_id": "financial_ai_lab", "audit_component": "data_engine.pipeline", "audit_event": "data_normalized", "audit_tenant_id": "acme-demo", "audit_timestamp": "2026-11-28T17:32:11.627625+00:00", "audit_trace_id": "trc-finsight-verify-01", "component": "orchestration_engine", "environment": "test", "event": "governance_audit_event", "level": "info", "llm_mode": "MOCK", "metadata": {"masked_fields_count": 2, "masking_applied": true, "payload_sha256": "b9a4e1013380248e24c2b4789badb3d31b6bae36753ed91581814fa3a238172d", "record_count": 1, "redacted_categories": ["key:chave_pix", "key:cpf"], "source_type": "financial_record"}, "outcome": "allowed", "reason": "Payload normalizado (1 registros, masked_fields=2).", "tenant_id": "acme-demo", "timestamp": "2026-11-28T17:32:11.627664Z", "trace_id": "trc-finsight-verify-01"}
{"app_id": "financial_ai_lab", "audit_app_id": "financial_ai_lab", "audit_component": "document_engine.extractor", "audit_event": "document_extracted", "audit_tenant_id": "acme-demo", "audit_timestamp": "2026-11-28T17:32:11.627874+00:00", "audit_trace_id": "trc-finsight-verify-01", "component": "orchestration_engine", "environment": "test", "event": "governance_audit_event", "level": "info", "llm_mode": "MOCK", "metadata": {"char_count": 42, "content_sha256": "6a27dfe4107ea4d8359e478689f95c4435d9e5610672427357440a157bfd7849", "doc_id": "policy-acme-demo", "format": "markdown", "page_count": 1, "quality_issues_count": 0}, "outcome": "allowed", "reason": "Documento 'expense_policy.md' extraído (markdown, issues=0).", "tenant_id": "acme-demo", "timestamp": "2026-11-28T17:32:11.627885Z", "trace_id": "trc-finsight-verify-01"}
{"app_id": "financial_ai_lab", "audit_app_id": "financial_ai_lab", "audit_component": "knowledge_engine.retriever", "audit_event": "knowledge_query", "audit_tenant_id": "acme-demo", "audit_timestamp": "2026-11-28T17:32:11.628222+00:00", "audit_trace_id": "trc-finsight-verify-01", "component": "orchestration_engine", "environment": "test", "event": "governance_audit_event", "level": "info", "llm_mode": "MOCK", "metadata": {"citations_count": 1, "grounded": true, "synthesized_with_ai": false}, "outcome": "allowed", "reason": "Recuperação extrativa concluída (1 citações).", "tenant_id": "acme-demo", "timestamp": "2026-11-28T17:32:11.628230Z", "trace_id": "trc-finsight-verify-01"}
{"app_id": "financial_ai_lab", "audit_app_id": "financial_ai_lab", "audit_component": "ml_engine.engine", "audit_event": "ml_predicted", "audit_tenant_id": "acme-demo", "audit_timestamp": "2026-11-28T17:32:11.628375+00:00", "audit_trace_id": "trc-finsight-verify-01", "component": "orchestration_engine", "environment": "test", "event": "governance_audit_event", "level": "info", "llm_mode": "MOCK", "metadata": {"artifact_sha256": "e46f05f2f46e2cc6bbfe15c9cc9f90f65e1b4fafd4c399958e48339d0f8911d5", "is_anomaly": false, "label": "normal", "model_id": "financial_anomaly_detector_v1", "model_version": "1.0.0", "score": 0.182164, "task_type": "anomaly_detection"}, "outcome": "allowed", "reason": "Predição 'financial_anomaly_detector_v1'=normal (score=0.182164, anomaly=False).", "tenant_id": "acme-demo", "timestamp": "2026-11-28T17:32:11.628383Z", "trace_id": "trc-finsight-verify-01"}
{"app_id": "financial_ai_lab", "audit_app_id": "financial_ai_lab", "audit_component": "decision_engine.evaluator", "audit_event": "decision_evaluated", "audit_tenant_id": "acme-demo", "audit_timestamp": "2026-11-28T17:32:11.629006+00:00", "audit_trace_id": "trc-finsight-verify-01", "component": "orchestration_engine", "environment": "test", "event": "governance_audit_event", "level": "info", "llm_mode": "MOCK", "metadata": {"calculated_metrics": {"amount_records_count": "1", "record_count": "1", "total_amount": "180.00"}, "failed_rules": ["pii_masking_hitl"], "policy_id": "finsight-free-v1", "requires_human_review": true, "status": "REQUIRES_HUMAN_REVIEW"}, "outcome": "allowed", "reason": "Decisão final=REQUIRES_HUMAN_REVIEW (policy=finsight-free-v1, hitl=True).", "tenant_id": "acme-demo", "timestamp": "2026-11-28T17:32:11.629015Z", "trace_id": "trc-finsight-verify-01"}
{"app_id": "financial_ai_lab", "audit_app_id": "financial_ai_lab", "audit_component": "orchestration_engine.runner", "audit_event": "workflow_executed", "audit_tenant_id": "acme-demo", "audit_timestamp": "2026-11-28T17:32:11.629197+00:00", "audit_trace_id": "trc-finsight-verify-01", "component": "orchestration_engine", "environment": "test", "event": "governance_audit_event", "level": "info", "llm_mode": "MOCK", "metadata": {"requires_human_review": true, "status": "REQUIRES_HUMAN_REVIEW", "steps_count": 7, "total_duration_ms": 1.715, "workflow_id": "financial_triage_v1"}, "outcome": "allowed", "reason": "Workflow 'financial_triage_v1' finalizado com status=REQUIRES_HUMAN_REVIEW (hitl=True).", "tenant_id": "acme-demo", "timestamp": "2026-11-28T17:32:11.629204Z", "trace_id": "trc-finsight-verify-01"}
```

## 5. Achados & Ajustes Durante o `Verify`

| ID | Achado | Causa Raiz | Ação Aplicada |
| :--- | :--- | :--- | :--- |
| `OBS-ML-ZSCORE` | Despesa de `R$ 50,00` enviada sem ajuste de baseline disparou `DeterministicAnomalyDetector` (`is_anomaly=True`, `score=0.66475`) porque o baseline sintético tem média `~150.0` e desvio `~35.0`. | Comportamento esperado do detector estatístico (desvio > 2.5 sigma abaixo da média). | Confirmado funcionamento determinístico do detector ML; caso de teste `acme-pro` ajustado para `amount=Decimal("140.00")` com `FinSightPlan.PRO_TIER` validando fluxo `APPROVED`. |
