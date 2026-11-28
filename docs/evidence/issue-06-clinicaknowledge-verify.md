# Evidência de Verificação — Issue #06 (`SPEC-006`, Piloto `ClinicaKnowledge`)

- **Data:** `2026-11-28`
- **Escopo:** `apps/clinicaknowledge/`, `catalog/apps/clinicaknowledge-manifest.yaml`, `docs/blueprint/clinicaknowledge-pilot-v1.md`, ajuste compatível em `_health_handler` (`orchestration_engine/runner.py`)
- **Ambiente:** Python `3.12.16`, `AI_CORE_ENV=test`, `AI_CORE_LLM_MODE=MOCK`
- **Custo FinOps:** `$0.00` (dados 100% sintéticos + modo `MOCK`)

---

## 1. Lint & Formatação (`make lint`)

```text
All checks passed!
93 files already formatted
```

## 2. Suíte de Testes Completa (`AI_CORE_ENV=test AI_CORE_LLM_MODE=MOCK .venv/bin/pytest -v`)

```text
87 passed, 1 warning in 0.83s
```

*(Nota do warning: `StarletteDeprecationWarning` interno do `fastapi.testclient` sugerindo `httpx2` ao usar `httpx` nos testes.)*

Novos testes adicionados na Issue #06 (`6` novos casos sobre os `81` anteriores):
- `tests/unit/test_clinicaknowledge_domain.py` (3 casos): planos `free_tier`/`pro_tier`, bloqueio de prescrição autônoma + HITL em triagem clínica e mapeamento para `healthcare_grounded_triage_v1`.
- `tests/integration/test_clinicaknowledge_e2e.py` (2 casos): fluxo HTTP completo via `TestClient` (`RT-CLINICA-PHI` com zero vazamento de `patient_name`/`cpf`/`cns`/`email`/`telefone`, `RT-CLINICA-TENANT` com isolamento HTTP `404`, `RT-CLINICA-QUOTA` com bloqueio HTTP `429` no `free_tier`) + guardrail `ast` em `apps/clinicaknowledge/`.
- `tests/evals/test_clinicaknowledge_evals.py` (1 suíte / 5 cenários golden + isolamento cross-clinic): `protocol_lookup_approved`, `clinical_triage_hitl`, `phi_intake_masked_hitl`, `ungrounded_abstention_hitl` e `autonomous_prescription_rejected`, com verificação de trilha no Control Center.

## 3. Validação de Catálogo (`catalog/**/*.yaml`)

```text
YAML files valid: ['catalog/apps/clinicaknowledge-manifest.yaml', 'catalog/apps/finsight-manifest.yaml', 'catalog/core-manifest.yaml', 'catalog/manifest.schema.yaml']
```

## 4. Amostra Real de Execução E2E do ClinicaKnowledge (`trace_id=trc-clinica-verify-01`)

`POST /v1/workflows/run` (`free_tier`, intake sintético com `patient_name` e `cpf` + protocolo clínico Markdown) -> `HTTP 200`, `status=REQUIRES_HUMAN_REVIEW`, `grounded=True`, `1` citação literal, `13` eventos registrados no Control Center (`GET /v1/control-center/traces/trc-clinica-verify-01`):

```json
{"app_id": "healthcare_ai_lab", "audit_app_id": "healthcare_ai_lab", "audit_component": "document_engine.extractor", "audit_event": "document_extracted", "audit_tenant_id": "clinica-demo", "audit_timestamp": "2026-11-28T17:49:01.048751+00:00", "audit_trace_id": "trc-clinica-verify-01", "component": "orchestration_engine", "environment": "test", "event": "governance_audit_event", "level": "info", "llm_mode": "MOCK", "metadata": {"char_count": 77, "content_sha256": "cb2f5fec58bf042ca20e0e6b38aaf48ff6f3c2933c268dc37878d9f30e80d755", "doc_id": "proto-clinica-demo-cb2f5fec58bf", "format": "markdown", "page_count": 1, "quality_issues_count": 0}, "outcome": "allowed", "reason": "Documento 'protocolo_clinico.md' extraído (markdown, issues=0).", "tenant_id": "clinica-demo", "timestamp": "2026-11-28T17:49:01.048775Z", "trace_id": "trc-clinica-verify-01"}
{"app_id": "healthcare_ai_lab", "audit_app_id": "healthcare_ai_lab", "audit_component": "knowledge_engine.retriever", "audit_event": "knowledge_query", "audit_tenant_id": "clinica-demo", "audit_timestamp": "2026-11-28T17:49:01.049599+00:00", "audit_trace_id": "trc-clinica-verify-01", "component": "orchestration_engine", "environment": "test", "event": "governance_audit_event", "level": "info", "llm_mode": "MOCK", "metadata": {"citations_count": 1, "grounded": true, "simulated": true, "synthesized_with_ai": true}, "outcome": "allowed", "reason": "Síntese grounded concluída (1 citações).", "tenant_id": "clinica-demo", "timestamp": "2026-11-28T17:49:01.049608Z", "trace_id": "trc-clinica-verify-01"}
{"app_id": "healthcare_ai_lab", "audit_app_id": "healthcare_ai_lab", "audit_component": "data_engine.pipeline", "audit_event": "data_normalized", "audit_tenant_id": "clinica-demo", "audit_timestamp": "2026-11-28T17:49:01.049894+00:00", "audit_trace_id": "trc-clinica-verify-01", "component": "orchestration_engine", "environment": "test", "event": "governance_audit_event", "level": "info", "llm_mode": "MOCK", "metadata": {"masked_fields_count": 2, "masking_applied": true, "payload_sha256": "555c14ae299800874bed79db430841efc2248753088fb9a545cf1428a7295a85", "record_count": 1, "redacted_categories": ["key:cpf", "key:patient_name"], "source_type": "clinical_intake"}, "outcome": "allowed", "reason": "Payload normalizado (1 registros, masked_fields=2).", "tenant_id": "clinica-demo", "timestamp": "2026-11-28T17:49:01.049903Z", "trace_id": "trc-clinica-verify-01"}
{"app_id": "healthcare_ai_lab", "audit_app_id": "healthcare_ai_lab", "audit_component": "decision_engine.evaluator", "audit_event": "decision_evaluated", "audit_tenant_id": "clinica-demo", "audit_timestamp": "2026-11-28T17:49:01.050437+00:00", "audit_trace_id": "trc-clinica-verify-01", "component": "orchestration_engine", "environment": "test", "event": "governance_audit_event", "level": "info", "llm_mode": "MOCK", "metadata": {"calculated_metrics": {"amount_records_count": "0", "record_count": "1", "total_amount": "0"}, "failed_rules": ["hitl_category", "pii_masking_hitl"], "policy_id": "clinicaknowledge-free_tier-v1", "requires_human_review": true, "status": "REQUIRES_HUMAN_REVIEW"}, "outcome": "allowed", "reason": "Decisão final=REQUIRES_HUMAN_REVIEW (policy=clinicaknowledge-free_tier-v1, hitl=True).", "tenant_id": "clinica-demo", "timestamp": "2026-11-28T17:49:01.050446Z", "trace_id": "trc-clinica-verify-01"}
{"app_id": "healthcare_ai_lab", "audit_app_id": "healthcare_ai_lab", "audit_component": "orchestration_engine.runner", "audit_event": "workflow_executed", "audit_tenant_id": "clinica-demo", "audit_timestamp": "2026-11-28T17:49:01.050606+00:00", "audit_trace_id": "trc-clinica-verify-01", "component": "orchestration_engine", "environment": "test", "event": "governance_audit_event", "level": "info", "llm_mode": "MOCK", "metadata": {"requires_human_review": true, "status": "REQUIRES_HUMAN_REVIEW", "steps_count": 6, "total_duration_ms": 1.891, "workflow_id": "healthcare_grounded_triage_v1"}, "outcome": "allowed", "reason": "Workflow 'healthcare_grounded_triage_v1' finalizado com status=REQUIRES_HUMAN_REVIEW (hitl=True).", "tenant_id": "clinica-demo", "timestamp": "2026-11-28T17:49:01.050613Z", "trace_id": "trc-clinica-verify-01"}
```

## 5. Resultado da Auditoria Red-Team (`Verify`)

- `RT-CLINICA-PHI`: `patient_name`, `cpf`, `cns`, `email` e `telefone` sintéticos são mascarados no `data_engine` antes da camada de IA, ausentes da resposta HTTP, do `audit_sink` e dos logs JSON, disparando `pii_masking_hitl` (`REQUIRES_HUMAN_REVIEW`).
- `RT-CLINICA-TENANT`: protocolo indexado por uma clínica não vaza para outra (`grounded=False`) e consulta de `trace_id` de outra clínica retorna HTTP `404`.
- `RT-CLINICA-QUOTA`: plano `free_tier` (15 `LLM_REQUESTS/dia`) bloqueia *fail-closed* com HTTP `429` sem impactar clínicas em `pro_tier`.
- `ADR-001` / `ADR-002` AST Guardrail: 0 imports de motores internos ou SDKs LLM em `apps/clinicaknowledge/`.
- Nenhuma falha de código foi encontrada durante a execução da suíte de 87 testes.
