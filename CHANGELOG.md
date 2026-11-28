# Changelog

Todas as mudanças notáveis neste projeto serão documentadas neste arquivo.

O formato é baseado em [Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/),
e este projeto adere ao [Semantic Versioning](https://semver.org/lang/pt-BR/).

## [Unreleased]

### Added
- **Issue #08 (`SPEC-008`) — Dashboard Web Unificado (Control Center & Product Labs UI):**
  - Novos contratos imutáveis em `src/ai_core/contracts/control_center.py` (`AppPlanSummary`, `AppCatalogEntry`, `AppCatalogResponse`) e método somente leitura `ControlCenterService.list_apps` em `src/ai_core/control_center/service.py` isolado por `app_id`.
  - Interface web zero-build autocontida em `src/ai_core/api/dashboard.py` servida em `GET /` com headers defensivos (`CSP`, `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`), 4 abas interativas (`Control Center`, `FinSight Lab`, `ClinicaKnowledge Lab`, `FraudGraph Lab`) e 12 presets 100% sintéticos.
  - Novo endpoint `GET /v1/control-center/apps` e escopos demo alinhados aos planos `free_tier`/`pro_tier` em `src/ai_core/api/app.py`.
  - Suítes `unit`, `integration` (`RT-UI-HEADERS`, `RT-UI-TENANT`, `RT-UI-PII` e guardrail `ast`) e `evals` (`test_web_ui_presets_evals.py`), com evidências em `docs/evidence/issue-08-web-ui-verify.md`.

### Added (Issue #07 — SPEC-007)
- **Issue #07 (`SPEC-007`) — Terceiro Piloto Consumidor (`FraudGraph` / `financial_ai_lab`):**
  - Hardening preventivo LGPD/PII no Core incluindo `conta_origem` e `conta_destino` em `src/ai_core/data_engine/masking.py`, e `chave_pix`, `conta_bancaria`, `conta_origem` e `conta_destino` em `src/ai_core/governance_engine/logging.py`.
  - Camada fina de produto em `apps/fraudgraph/` (`schemas.py`, `policies.py`, `service.py`, `__init__.py`) consumindo apenas interfaces públicas do Core com dados 100% sintéticos.
  - Integração determinística com `ml_engine` (`DeterministicAnomalyDetector`), `ai_engine` (`MOCK`), regras em `Decimal` (`REJECTED > REQUIRES_HUMAN_REVIEW > APPROVED`) e planos `free_tier`/`pro_tier`.
  - Manifesto em `catalog/apps/fraudgraph-manifest.yaml` e blueprint com diagrama Mermaid em `docs/blueprint/fraudgraph-pilot-v1.md`.
  - Suítes `unit`, `integration` (`RT-FRAUD-PII`, `RT-FRAUD-TENANT`, `RT-FRAUD-QUOTA` + guardrail `ast` em `apps/fraudgraph/`) e `evals` (`test_fraudgraph_evals.py`), com evidências em `docs/evidence/issue-07-fraudgraph-verify.md`.

### Added (Issue #06 — SPEC-006)
- **Issue #06 (`SPEC-006`) — Segundo Piloto Consumidor (`ClinicaKnowledge` / `healthcare_ai_lab`):**
  - Camada fina de produto em `apps/clinicaknowledge/` (`schemas.py`, `policies.py`, `service.py`, `__init__.py`) consumindo apenas interfaces públicas do Core com dados 100% sintéticos.
  - Política clínica determinística bloqueando diagnóstico/prescrição autônoma (`REJECTED`) e exigindo `REQUIRES_HUMAN_REVIEW` em triagem clínica, PHI mascarado e abstenção (`grounded=False`).
  - Ajuste compatível no `_health_handler` em `src/ai_core/orchestration_engine/runner.py` para eco determinístico de categoria em modo `MOCK`.
  - Manifesto em `catalog/apps/clinicaknowledge-manifest.yaml` e blueprint com diagrama Mermaid em `docs/blueprint/clinicaknowledge-pilot-v1.md`.
  - Suítes `unit`, `integration` (`RT-CLINICA-PHI`, `RT-CLINICA-TENANT`, `RT-CLINICA-QUOTA` + guardrail `ast` em `apps/clinicaknowledge/`) e `evals` (`test_clinicaknowledge_evals.py`), com evidências em `docs/evidence/issue-06-clinicaknowledge-verify.md`.

### Added (Issue #05 — SPEC-005)
- **Issue #05 (`SPEC-005`) — Primeiro Piloto Consumidor (`FinSight` / `financial_ai_lab`):**
  - Camada fina de produto em `apps/finsight/` (`schemas.py`, `policies.py`, `service.py`, `__init__.py`) consumindo exclusivamente interfaces públicas do Core sem duplicação de motores.
  - Suporte opcional de grounding de política (`document_engine` + `knowledge_engine`) e eco determinístico de categoria no `financial_triage_v1` em `src/ai_core/orchestration_engine/runner.py`.
  - Manifesto do piloto em `catalog/apps/finsight-manifest.yaml`, blueprint com diagrama Mermaid em `docs/blueprint/finsight-pilot-v1.md` e validação recursiva de `catalog/**/*.yaml` em `.github/workflows/ci.yml`.
  - Suítes `unit`, `integration` (`RT-FINSIGHT-PII`, `RT-FINSIGHT-QUOTA`, `RT-FINSIGHT-TENANT` + guardrail `ast` em `apps/finsight/`) e `evals` (`test_finsight_evals.py`), com evidências em `docs/evidence/issue-05-finsight-verify.md`.

### Added (Issue #04 — SPEC-004)
- **Issue #04 (`SPEC-004`) — ML Engine, Orchestration Engine, Control Center & API (`11/11` verificados):**
  - Novos contratos Pydantic v2 em `src/ai_core/contracts/` (`ml.py`, `orchestration.py`, `control_center.py` e `MLInferenceError`/`WorkflowExecutionError`/`ControlCenterError` em `errors.py`).
  - `src/ai_core/ml_engine/`: modelos reprodutíveis em Python puro (`DeterministicLinearScorer`, `DeterministicAnomalyDetector`) com `artifact_sha256`, seed fixa, contribuições por feature e bloqueio *fail-closed* de `NaN`/`Infinity`.
  - `src/ai_core/orchestration_engine/`: `OrchestrationEngine` multi-motor com idempotência por `(app_id, tenant_id, idempotency_key)`, retries limitados, `WorkflowStepTrace` e workflows `financial_triage_v1` e `healthcare_grounded_triage_v1`.
  - `src/ai_core/control_center/`: `ControlCenterService` somente leitura para catálogo vivo, cotas e traces isolados por `(app_id, tenant_id)`.
  - `src/ai_core/api/`: FastAPI `create_app`/`app` com `GET /health`, `POST /v1/workflows/run`, `GET /v1/control-center/snapshot` e `GET /v1/control-center/traces/{trace_id}`, validação estrita de headers e mapeamento HTTP determinístico (`403`/`404`/`422`/`429`).
  - Suítes `unit`, `integration` (HTTP + guardrail `ast` 11/11) e `evals`, com evidências em `docs/evidence/issue-04-full-core-verify.md`.

### Changed (Issue #04)
- Promoção de `ml_engine`, `orchestration_engine`, `api` e `control_center` para `status: verified` em `catalog/core-manifest.yaml` e `README.md` (`11/11` componentes verificados).

### Added (Issue #03 — SPEC-003)
- **Issue #03 (`SPEC-003`) — Document Engine & Knowledge Engine:**
  - Novos contratos Pydantic v2 em `src/ai_core/contracts/` (`document.py`, `knowledge.py` e `DocumentExtractionError`/`KnowledgeRetrievalError` em `errors.py`).
  - `src/ai_core/document_engine/`: extração determinística offline para TXT, Markdown, CSV, JSON e PDF (`SafeOfflinePdfExtractor`), cálculo de `content_sha256` e detecção de inconsistências (`DocumentQualityIssue`).
  - `src/ai_core/knowledge_engine/`: chunking determinístico com offsets e seções (`chunker.py`), armazenamento isolado por `(app_id, tenant_id)` (`store.py`), recuperação com citações literais obrigatórias, abstenção explícita (`grounded=False`) e síntese opcional validada via `ModelGateway` em modo `MOCK` (`retriever.py`).
  - Suítes `unit`, `integration` (incluindo guardrail `ast` estrito contra `catalog/core-manifest.yaml`) e `evals` (`RT-DOC-MALFORMED`, `RT-KNOW-TENANT`, fidelidade de citação e abstenção).
  - Evidências de verificação registradas em `docs/evidence/issue-03-doc-knowledge-verify.md`.

### Changed (Issue #03)
- Promoção de `document_engine` e `knowledge_engine` para `status: verified` em `catalog/core-manifest.yaml` e `README.md`.

### Added (Issue #02 — SPEC-002)
- **Issue #02 (`SPEC-002`) — Núcleo Funcional Mínimo (`data_engine` + `ai_engine` + `decision_engine`):**
  - Novos contratos Pydantic v2 em `src/ai_core/contracts/` (`data.py`, `ai.py`, `decision.py` e novos códigos/exceções em `errors.py`).
  - `src/ai_core/data_engine/`: validação de limites, normalização determinística com `payload_sha256` e mascaramento prévio LGPD/PII (`mask_records`) antes da IA.
  - `src/ai_core/ai_engine/`: Model Gateway único (`ModelGateway`) com `MockModelProvider` (`LLMMode.MOCK`), `GeminiFreeModelProvider` *fail-closed* (`LLMMode.GEMINI_FREE`), validação estruturada Pydantic v2, retries limitados com rechecagem de cota via `QuotaGuard` e `AuditEvent`.
  - `src/ai_core/decision_engine/`: avaliação determinística de regras (`Decimal` para finanças, precedência estrita `REJECTED > REQUIRES_HUMAN_REVIEW > APPROVED` e detecção anti-bypass).
  - Suítes `unit`, `integration` (incluindo guardrail `ast` do `ADR-001`/`ADR-002`) e `evals` (`RT-DATA-PII`, `RT-AI-QUOTA`, `RT-AI-FAULT`, `RT-DECISION-BYPASS`).
  - Evidências de verificação registradas em `docs/evidence/issue-02-core-engines-verify.md`.

### Changed (Issue #02)
- Promoção de `data_engine`, `ai_engine` e `decision_engine` para `status: verified` em `catalog/core-manifest.yaml` e `README.md`.

### Added (Issue #01 — SPEC-001)
- **Issue #01 (`SPEC-001`) — Núcleo de Contratos & Governance Engine:**
  - Contratos Pydantic v2 imutáveis em `src/ai_core/contracts/` (`ExecutionContext`, `Environment`, `LLMMode`, `QuotaScope`, `QuotaBudget`, `QuotaCheckRequest`, `QuotaCheckResult`, `AuditEvent`, `AuditOutcome` e erros tipados em `errors.py`).
  - Motor transversal `src/ai_core/governance_engine/` com propagação isolada via `contextvars` (`context.py`), logger JSON estruturado com redação de PII e proteção contra Log Injection (`logging.py`), e `QuotaGuard` *fail-closed* com `InMemoryQuotaStore` (`quota.py`).
  - Suítes de testes unitários e Red-Team em `tests/unit/` e `tests/integration/` cobrindo contratos, `ContextVar`, `RT-PII`, `RT-QUOTA`, `RT-TENANT` e `RT-LOG-INJECTION`.
  - Evidências de verificação registradas em `docs/evidence/issue-01-governance-verify.md`.

### Changed
- Atualização de `.github/workflows/ci.yml` removendo a tolerância temporária ao exit code `5` no `pytest` (passando a exigir coleta e aprovação de testes).
- Promoção de `contracts` e `governance_engine` para `status: verified` em `catalog/core-manifest.yaml` e `README.md`.

### Added (Sprint 1 — Fundação & Governança)
- **Sprint 1 — Fundação & Governança (`Project 0: AI Engineering Core`)**:
  - Protocolo multiagente e papéis isolados em `.antigravity/RULES.md` (`Spec -> Plan -> Approve -> Build -> Verify -> Review -> Merge`).
  - Pipeline de CI gratuita em `.github/workflows/ci.yml` (`ruff`, checagem de catálogo YAML e `pytest` em Python 3.12 com `AI_CORE_LLM_MODE=MOCK`).
  - Template obrigatório de Pull Request em `.github/PULL_REQUEST_TEMPLATE.md` exigindo evidências, falhas encontradas/correções e impacto em cota/FinOps.
  - Blueprint mestre em `docs/blueprint/master-blueprint-v1.md` e diretório `docs/evidence/`.
  - Quatro ADRs fundacionais: `ADR-001` (Monólito Modular), `ADR-002` (Model Gateway), `ADR-003` (Determinístico vs. Probabilístico) e `ADR-004` (FinOps e Cotas Gratuitas).
  - Schema e catálogo vivo dos motores em `catalog/manifest.schema.yaml` e `catalog/core-manifest.yaml`.
  - Scaffolding inicial de pacotes em `src/ai_core/` (8 motores + `contracts/`, `api/`, `control_center/`), diretórios de testes (`tests/unit/`, `tests/integration/`, `tests/evals/`), `pyproject.toml` e `Makefile`.
  - Vitrine técnica em `README.md` com diagrama Mermaid, guardrails de custo zero e índices vivos.
