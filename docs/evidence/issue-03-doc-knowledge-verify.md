# Evidência de Verificação — Issue #03 (`SPEC-003`)

- **Data:** `2026-11-28`
- **Escopo:** `src/ai_core/contracts/`, `src/ai_core/document_engine/`, `src/ai_core/knowledge_engine/`
- **Ambiente:** Python `3.12.16`, `AI_CORE_ENV=test`, `AI_CORE_LLM_MODE=MOCK`
- **Custo FinOps:** `$0.00` (extração offline + recuperação lexical offline + síntese `MOCK`)

---

## 1. Lint & Formatação (`make lint`)

```text
All checks passed!
60 files already formatted
```

## 2. Suíte de Testes Completa (`AI_CORE_ENV=test AI_CORE_LLM_MODE=MOCK .venv/bin/pytest -v`)

```text
60 passed in 0.23s
```

Novos testes adicionados na Issue #03 (`20` novos casos sobre os `40` anteriores):
- `tests/unit/test_document_engine.py` (13 casos): contexto obrigatório, extração determinística de TXT/Markdown (com seções e `empty_section`), CSV/JSON (`inconsistent_columns` e `missing_field`), PDF offline (sem compressão e `FlateDecode`) e `RT-DOC-MALFORMED` (9 casos falhando *fail-closed*).
- `tests/unit/test_knowledge_engine.py` (4 casos): chunking determinístico com offsets/seções, recuperação com citação literal + abstenção `grounded=False`, `RT-KNOW-TENANT` (isolamento cross-tenant e cross-app) e `RT-KNOW-HALLUCINATED-CITATION` (rejeição *fail-closed* de `chunk_id` inventado).
- `tests/integration/test_document_knowledge_e2e.py` (2 casos): E2E `document_engine -> knowledge_engine` (com síntese `MOCK` e isolamento entre `financial_ai_lab` e `healthcare_ai_lab`) + guardrail `ast` validando `allowed_dependencies` e `forbidden_dependencies` de `catalog/core-manifest.yaml` + `ADR-002`.
- `tests/evals/test_citation_and_isolation_evals.py` (1 suíte): 100% fidelidade literal de `CitationSource.excerpt` ao chunk, 100% abstenção fora do corpus e 0% de vazamento cross-tenant.

## 3. Validação de Catálogo (`catalog/core-manifest.yaml` vs `catalog/manifest.schema.yaml`)

```text
Schema OK; verified: ['contracts', 'governance_engine', 'data_engine', 'document_engine', 'ai_engine', 'knowledge_engine', 'decision_engine']
```

## 4. Trilha Real de Logs JSON E2E Sanitizados (`financial_ai_lab`, `trace_id=trc-issue03-e2e`)

```json
{"app_id": "financial_ai_lab", "audit_app_id": "financial_ai_lab", "audit_component": "document_engine.extractor", "audit_event": "document_extracted", "audit_tenant_id": "bank-demo", "audit_timestamp": "2026-11-28T17:10:17.015431+00:00", "audit_trace_id": "trc-issue03-e2e", "component": "doc_know.verify", "environment": "test", "event": "governance_audit_event", "level": "info", "llm_mode": "MOCK", "metadata": {"char_count": 57, "content_sha256": "fc9b7d1a69fe5df1d9a00f27e2a7b5056aed5077d148734a9aab54f107c93c56", "doc_id": "doc-demo-01", "format": "markdown", "page_count": 1, "quality_issues_count": 0}, "outcome": "allowed", "reason": "Documento 'politica.md' extraído (markdown, issues=0).", "tenant_id": "bank-demo", "timestamp": "2026-11-28T17:10:17.015450Z", "trace_id": "trc-issue03-e2e"}
{"app_id": "financial_ai_lab", "audit_app_id": "financial_ai_lab", "audit_component": "knowledge_engine.indexer", "audit_event": "knowledge_indexed", "audit_tenant_id": "bank-demo", "audit_timestamp": "2026-11-28T17:10:17.015615+00:00", "audit_trace_id": "trc-issue03-e2e", "component": "doc_know.verify", "environment": "test", "event": "governance_audit_event", "level": "info", "llm_mode": "MOCK", "metadata": {"chunk_count": 1, "content_sha256": "fc9b7d1a69fe5df1d9a00f27e2a7b5056aed5077d148734a9aab54f107c93c56", "doc_id": "doc-demo-01"}, "outcome": "allowed", "reason": "Documento 'doc-demo-01' indexado (1 chunks).", "tenant_id": "bank-demo", "timestamp": "2026-11-28T17:10:17.015626Z", "trace_id": "trc-issue03-e2e"}
{"app_id": "financial_ai_lab", "audit_app_id": "financial_ai_lab", "audit_component": "governance_engine.quota", "audit_event": "quota_check", "audit_tenant_id": "bank-demo", "audit_timestamp": "2026-11-28T17:10:17.015809+00:00", "audit_trace_id": "trc-issue03-e2e", "component": "doc_know.verify", "environment": "test", "event": "governance_audit_event", "level": "info", "llm_mode": "MOCK", "metadata": {"operation": "ai_gateway.knowledge.grounded_synthesis", "remaining": 499, "scope": "financial_ai_lab:bank-demo:llm_requests:day", "simulated": true, "units_consumed": 1, "units_requested": 1}, "outcome": "allowed", "reason": "Cota autorizada para 'financial_ai_lab:bank-demo:llm_requests:day' (simulated=True, remaining=499).", "tenant_id": "bank-demo", "timestamp": "2026-11-28T17:10:17.015828Z", "trace_id": "trc-issue03-e2e"}
{"app_id": "financial_ai_lab", "audit_app_id": "financial_ai_lab", "audit_component": "governance_engine.quota", "audit_event": "quota_check", "audit_tenant_id": "bank-demo", "audit_timestamp": "2026-11-28T17:10:17.015968+00:00", "audit_trace_id": "trc-issue03-e2e", "component": "doc_know.verify", "environment": "test", "event": "governance_audit_event", "level": "info", "llm_mode": "MOCK", "metadata": {"operation": "ai_gateway.knowledge.grounded_synthesis", "remaining": 372, "scope": "financial_ai_lab:bank-demo:llm_tokens:day", "simulated": true, "units_consumed": 128, "units_requested": 128}, "outcome": "allowed", "reason": "Cota autorizada para 'financial_ai_lab:bank-demo:llm_tokens:day' (simulated=True, remaining=372).", "tenant_id": "bank-demo", "timestamp": "2026-11-28T17:10:17.015977Z", "trace_id": "trc-issue03-e2e"}
{"app_id": "financial_ai_lab", "audit_app_id": "financial_ai_lab", "audit_component": "ai_engine.gateway", "audit_event": "ai_gateway_invoke", "audit_tenant_id": "bank-demo", "audit_timestamp": "2026-11-28T17:10:17.016129+00:00", "audit_trace_id": "trc-issue03-e2e", "component": "doc_know.verify", "environment": "test", "event": "governance_audit_event", "level": "info", "llm_mode": "MOCK", "metadata": {"attempts": 1, "latency_ms": 1.0, "model_name": "mock-v1", "prompt_id": "knowledge.grounded_synthesis", "prompt_version": "1.0.0", "provider": "mock", "simulated": true, "tokens_in": 24, "tokens_out": 18}, "outcome": "allowed", "reason": "Inferência estruturada concluída via mock (simulated=True, attempts=1).", "tenant_id": "bank-demo", "timestamp": "2026-11-28T17:10:17.016136Z", "trace_id": "trc-issue03-e2e"}
{"app_id": "financial_ai_lab", "audit_app_id": "financial_ai_lab", "audit_component": "knowledge_engine.retriever", "audit_event": "knowledge_query", "audit_tenant_id": "bank-demo", "audit_timestamp": "2026-11-28T17:10:17.016245+00:00", "audit_trace_id": "trc-issue03-e2e", "component": "doc_know.verify", "environment": "test", "event": "governance_audit_event", "level": "info", "llm_mode": "MOCK", "metadata": {"citations_count": 1, "grounded": true, "simulated": true, "synthesized_with_ai": true}, "outcome": "allowed", "reason": "Síntese grounded concluída (1 citações).", "tenant_id": "bank-demo", "timestamp": "2026-11-28T17:10:17.016251Z", "trace_id": "trc-issue03-e2e"}
```

## 5. Achados & Correções Durante o `Verify`

| ID | Achado | Causa Raiz | Correção Aplicada |
| :--- | :--- | :--- | :--- |
| `BUG-CHUNKER-01` | Chunk inicial iniciado em cabeçalho Markdown (`# Politica de Credito`) recebia `section_title="root"` em vez do título da seção. | `_active_section_for_offset` analisava `text[:cursor]`, deixando fora o cabeçalho na própria linha de `cursor=0`. | Atualizado `_active_section_for_offset` em `src/ai_core/knowledge_engine/chunker.py` para incluir a linha atual de `cursor`, validado por `test_knowledge_chunking_is_deterministic_with_offsets_and_sections`. |
| `RT-KNOW-AUDIT-01` | Citação alucinada pelo LLM (`chk-inventado-999`) levantava `KnowledgeRetrievalError` mas sem `AuditEvent(outcome=ERROR)` dedicado. | Validação de `cited_chunk_ids` em `retriever.py` não emitia `AuditEvent` antes de falhar. | Adicionada emissão de `AuditEvent(outcome=AuditOutcome.ERROR)` em `src/ai_core/knowledge_engine/retriever.py` antes da exceção, verificada por `test_rt_knowledge_synthesis_validates_citations_and_rejects_hallucinated_chunk_id`. |
