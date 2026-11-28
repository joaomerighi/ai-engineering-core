# Changelog

Todas as mudanças notáveis neste projeto serão documentadas neste arquivo.

O formato é baseado em [Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/),
e este projeto adere ao [Semantic Versioning](https://semver.org/lang/pt-BR/).

## [Unreleased]

### Added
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
