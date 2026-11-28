# Master Blueprint v1 — Project 0: AI Engineering Core

- **Versão:** `1.0.0`
- **Status:** `Draft — Sprint 1 (Fundação & Governança)`
- **Responsável:** Agente 1 (Arquiteto & Especificador)
- **ADRs Associados:** `ADR-001`, `ADR-002`, `ADR-003`, `ADR-004`

---

## 1. Visão & Topologia Multi-Produto

O **AI Engineering Core (`Project 0`)** é a fundação tecnológica compartilhada que sustenta múltiplos **Product Labs** (MicroSaaS verticais), começando por:
1. **Financial AI Lab:** análise documental financeira, conciliação, scoring determinístico de risco, assistentes auditáveis para relatórios e compliance.
2. **Healthcare AI Lab:** triagem documental clínica, extração estruturada de prontuários/laudos com proteção estrita de PII/PHI, apoio à decisão com escalonamento humano obrigatório.

Ao centralizar infraestrutura, contratos, governança de modelos, observabilidade e guardrails de custo zero em um **monólito modular** (`ADR-001`), cada Product Lab acopla apenas regras de domínio, prompts versionados, bases de conhecimento isoladas e interfaces de produto, sem duplicar código de plataforma.

---

## 2. Propagação Universal de Contexto

Toda requisição que entra no Core — seja via HTTP (`api/`), worker assíncrono (`orchestration_engine/`) ou suíte de avaliação (`tests/evals/`) — deve carregar um `ExecutionContext` imutável contendo:

| Campo | Descrição | Finalidade |
| :--- | :--- | :--- |
| `app_id` | Identificador do Product Lab consumidor (ex.: `financial_ai_lab`, `healthcare_ai_lab`) | Isolamento lógico de políticas, prompts, quotas e métricas |
| `tenant_id` | Identificador da organização/cliente final dentro do `app_id` | Prevenção de vazamento cross-tenant em dados, RAG e cache |
| `trace_id` | Identificador único ponta-a-ponta da execução (UUIDv7 / W3C Trace) | Correlação de logs JSON, auditoria de decisões e replay |

**Regra de Ouro:** Nenhum motor executa operação sem `ExecutionContext` válido emitido na borda de entrada (`api/` ou runner).

---

## 3. Anatomia dos 8 Motores + Camadas de Suporte

### 3.1 Camadas Transversais e de Borda
- **`contracts/` (Shared Kernel):** Modelos Pydantic v2 imutáveis, enums, erros tipados e DTOs de entrada/saída compartilhados. Não possui dependências de outros motores.
- **`api/` (Interface Layer):** Aplicação FastAPI responsável por autenticação/validação de entrada, injeção do `ExecutionContext` e exposição de endpoints versionados (`/v1/...`).
- **`governance_engine/` (Motor Transversal #8):** Atua como *cross-cutting concern* sobre todos os demais motores. Responsável por:
  - Propagação de `app_id`, `tenant_id`, `trace_id`;
  - Logs estruturados em JSON (`structlog`) com redação automática de PII;
  - Enforcement de cotas e kill-switches FinOps (*fail-closed*, `ADR-004`);
  - Trilha de auditoria e políticas de segurança.
- **`control_center/` (Observabilidade & Catálogo Runtime):** Agrega snapshots do `catalog/core-manifest.yaml`, status de saúde dos motores, consumo de cotas em tempo real e metadados de execução para inspeção operacional.

### 3.2 Os 7 Motores de Fluxo + Orquestração
1. **`data_engine/`:** Ingestão, normalização, validação de schema tabular/estruturado, particionamento lógico por `(app_id, tenant_id)` e adaptadores de persistência (local/Firebase Spark).
2. **`document_engine/`:** Parsing, OCR/extração determinística de PDFs/textos, chunking determinístico com preservação de página/posição e geração de hashes de integridade de documentos.
3. **`ai_engine/`:** Único ponto de saída para provedores de LLM via **Model Gateway** (`ADR-002`). Implementa modo `MOCK` (padrão em dev/CI), adaptador `GEMINI_FREE`, versionamento de prompts, *structured outputs* validados em Pydantic v2, retries e contabilidade de tokens.
4. **`knowledge_engine/`:** Indexação e recuperação contextual (RAG) estritamente isolada por `(app_id, tenant_id)`, com proveniência obrigatória (ID do documento, chunk e score) para toda evidência recuperada.
5. **`ml_engine/`:** Modelos estatísticos e de Machine Learning clássicos (scoring, regressão, classificação determinística/reprodutível) com versionamento de features e explicabilidade básica, separados de LLMs (`ADR-003`).
6. **`decision_engine/`:** Motor de regras de negócio, cálculos determinísticos, thresholds regulatórios/financeiros/clínicos e políticas de **Human-in-the-Loop (HITL)**. Nenhuma saída probabilística do `ai_engine` é aprovada sem passar por um gate determinístico aqui (`ADR-003`).
7. **`orchestration_engine/`:** Coordenação de pipelines multi-etapas (DAGs/workflows síncronos ou assíncronos), máquinas de estado, idempotência por `trace_id`, compensação de falhas e timeouts por etapa.

---

## 4. Ciclo de Vida de Uma Execução (Diagrama Mermaid)

```mermaid
flowchart LR
    Client["Product Lab Client"] --> API["api (FastAPI + ExecutionContext)"]
    API --> GovIn["governance_engine (Context + Quota Check)"]
    GovIn -->|"Quota OK"| Orch["orchestration_engine (Workflow DAG)"]
    GovIn -->|"Quota Exceeded (Fail-Closed)"| Reject["429 / Audit Log"]

    Orch --> Data["data_engine"]
    Orch --> Doc["document_engine"]
    Doc --> Know["knowledge_engine (Scoped RAG)"]
    Orch --> AI["ai_engine (Model Gateway: MOCK / Free Tier)"]
    Orch --> ML["ml_engine (Classical Scoring)"]

    AI --> Dec["decision_engine (Deterministic Guardrails + HITL)"]
    ML --> Dec
    Know --> Dec
    Data --> Dec

    Dec --> GovOut["governance_engine (PII Redaction + Audit Event)"]
    GovOut --> CC["control_center (Metrics & Catalog Sync)"]
    GovOut --> API
```

---

## 5. Modelo de Isolamento, Segurança e FinOps

- **Isolamento Multi-Tenant:** Toda consulta em `data_engine` e `knowledge_engine` exige chave composta `(app_id, tenant_id)`. Testes Red-Team (Agente 3) validam ausência de vazamento entre tenants e apps.
- **Proteção de PII:** Dados sensíveis (CPF, e-mail, telefone, tokens Bearer, chaves) são mascarados antes da persistência de logs no `governance_engine` e antes de sair para o `ai_engine`.
- **Envelope Custo Zero (`ADR-004`):**
  - `AI_CORE_LLM_MODE=MOCK` é obrigatório em testes locais e no GitHub Actions.
  - Chamadas reais ao Google AI Studio Free Tier são protegidas por limites rígidos de RPM/TPM/RPD no `governance_engine`, bloqueando *fail-closed* antes de qualquer cobrança ou estouro silencioso.
  - Firebase Spark opera sob tetos diários locais de leitura/escrita antes da borda externa.

---

## 6. Roadmap de Sprints (Visão Inicial)

| Sprint | Foco Principal | Motores / Entregas | Gate de Saída |
| :--- | :--- | :--- | :--- |
| **Sprint 1** | Fundação & Governança | `.antigravity/RULES.md`, CI, ADRs, Blueprint, Catálogo, Scaffold | Checkpoint aprovado pelo Maintainer |
| **Sprint 2** | Núcleo de Contratos & Governança | **Issue #01:** `contracts/` + `governance_engine/` (contexto, logs JSON, trava de cota) | Testes Red-Team (PII/Cota/Tenant) verdes |
| **Sprint 3** | Gateway de IA & Entrada HTTP | `ai_engine/` (Model Gateway `MOCK` + `GEMINI_FREE`) + `api/` (`/health`, `/v1/...`) | Eval determinístico de schema + CI verde |
| **Sprint 4** | Dados, Documentos & Conhecimento | `data_engine/`, `document_engine/`, `knowledge_engine/` | Testes de isolamento multi-tenant verdes |
| **Sprint 5** | Decisão, ML, Orquestração & Control Center | `ml_engine/`, `decision_engine/`, `orchestration_engine/`, `control_center/` | Fluxo E2E auditável para o 1º Product Lab |
