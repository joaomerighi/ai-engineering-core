# Evidência de Verificação — Issue #01 (`SPEC-001`)

- **Data:** `2026-11-28`
- **Escopo:** `src/ai_core/contracts/` + `src/ai_core/governance_engine/` + `.github/workflows/ci.yml`
- **Ambiente:** Python `3.12.16`, `AI_CORE_ENV=test`, `AI_CORE_LLM_MODE=MOCK`
- **Custo FinOps:** `$0.00` (execução 100% local / `MOCK`)

---

## 1. Lint & Formatação (`make lint`)

```text
All checks passed!
33 files already formatted
```

## 2. Suíte de Testes & Red-Team (`AI_CORE_ENV=test AI_CORE_LLM_MODE=MOCK .venv/bin/pytest -v`)

```text
23 passed in 0.09s
```

Cobertura executada:
- `tests/unit/test_contracts.py` (11 casos): imutabilidade, rejeição de campos extras, validação de `app_id`/`tenant_id`/`trace_id`/`actor_id`, restrições de orçamento e eventos de auditoria.
- `tests/unit/test_context_propagation.py` (3 casos): erro determinístico em contexto ausente, reset seguro via `execution_context_scope` mesmo sob exceções, e bloqueio cross-app/cross-tenant via `assert_tenant_scope`.
- `tests/unit/test_red_team_logging.py` (4 casos): `RT-PII` (chaves sensíveis aninhadas e padrões inline), bloqueio de spoofing de `app_id`/`tenant_id`/`trace_id`, `RT-LOG-INJECTION` (quebras de linha `\n`/`\r`/`\r\n`/`\u2028`/`\u2029`, ANSI e chars de controle em mensagens, chaves e `AuditEvent`) e evasão combinada `\x00` + PII.
- `tests/unit/test_red_team_quota.py` (3 casos): `RT-QUOTA` (consumo no teto exato, bloqueio em `+1`, marcação `simulated=True` em `MOCK`, comportamento *fail-closed* para orçamento ausente, contexto ausente, falha/corrupção no `QuotaStore` e rollover determinístico de janela).
- `tests/integration/test_red_team_multitenant.py` (2 casos): `RT-TENANT` (isolamento estrito de cota entre `(app_id, tenant_id)` distintos e concorrência `asyncio.gather` sem vazamento de `ContextVar`).

## 3. Validação de Catálogo (`catalog/core-manifest.yaml` vs `catalog/manifest.schema.yaml`)

```text
Schema OK; verified: ['contracts', 'governance_engine']
```

## 4. Amostra Real de Logs JSON Sanitizados (`RT-PII` + `RT-LOG-INJECTION` + `QuotaGuard`)

Entrada simulada contendo quebra de linha `\n{"forged":true}`, `cpf:12345678900` inline e chave `email="demo@example.com"`, seguida de consumo de `50` tokens em modo `MOCK`:

```json
{"app_id": "healthcare_ai_lab", "component": "governance_engine.verify", "email": "[REDACTED_PII]", "environment": "test", "event": "RT-PII & RT-LOG-INJECTION check {\"forged\":true} [REDACTED_PII]", "level": "info", "llm_mode": "MOCK", "tenant_id": "clinic-demo", "timestamp": "2026-11-28T16:53:08.596474Z", "trace_id": "trc-evidence-01"}
{"app_id": "healthcare_ai_lab", "audit_app_id": "healthcare_ai_lab", "audit_component": "governance_engine.quota", "audit_event": "quota_check", "audit_tenant_id": "clinic-demo", "audit_timestamp": "2026-11-28T16:53:08.597117+00:00", "audit_trace_id": "trc-evidence-01", "component": "governance_engine.verify", "environment": "test", "event": "governance_audit_event", "level": "info", "llm_mode": "MOCK", "metadata": {"operation": "demo_op", "remaining": 50, "scope": "healthcare_ai_lab:clinic-demo:llm_tokens:day", "simulated": true, "units_consumed": 50, "units_requested": 50}, "outcome": "allowed", "reason": "Cota autorizada para 'healthcare_ai_lab:clinic-demo:llm_tokens:day' (simulated=True, remaining=50).", "tenant_id": "clinic-demo", "timestamp": "2026-11-28T16:53:08.597213Z", "trace_id": "trc-evidence-01"}
```

## 5. Achados Red-Team & Correções Aplicadas

| ID | Achado na Auditoria | Causa Raiz | Correção Aplicada |
| :--- | :--- | :--- | :--- |
| `RT-EVASION-01` | Injeção de `\x00` dentro de chave (`pass\x00word`) ou padrão inline (`123.456.\x00789-00`) poderia evadir a redação de PII se a sanitização ocorresse depois do redator. | Na primeira versão do pipeline em `logging.py`, `_redact_pii_processor` executava antes de `_sanitize_log_injection_processor`. | Ordem invertida em `logging.py` (`_sanitize_log_injection_processor` antes de `_redact_pii_processor`) + teste de regressão `test_rt_combined_control_char_evasion_still_redacts_pii`. |
