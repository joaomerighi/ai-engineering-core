# Project 0: AI Engineering Core (`ai-eng-core`)

> **Fundação tecnológica compartilhada (Python 3.12 + Pydantic v2 + FastAPI) — Engenharia rigorosa, 100% auditável, zero vibe coding e operação estrita em cotas gratuitas (`$0.00/mês`).**

---

## 1. Visão do Projeto & Alimentação dos Product Labs

O **AI Engineering Core (`Project 0`)** é um **monólito modular** (`ADR-001`) projetado para ser a espinha dorsal de engenharia de múltiplos futuros MicroSaaS verticais (**Product Labs**):

- **Financial AI Lab:** análise documental financeira, conciliação, scoring determinístico de risco e fluxos auditáveis para compliance.
- **Healthcare AI Lab:** extração estruturada e triagem documental clínica com proteção rigorosa de PII/PHI e escalonamento Human-in-the-Loop (HITL).

Em vez de replicar infraestrutura de IA, controle de cotas, logging e isolamento multi-tenant em cada produto, os Product Labs consomem uma única base versionada onde:
1. Toda execução carrega obrigatoriamente `app_id`, `tenant_id` e `trace_id`.
2. Todo acesso a LLM passa por um **Model Gateway** único (`ADR-002`) com modo `MOCK` de primeira classe.
3. Inferência probabilística (`ai_engine`) nunca toma decisão final sem passar por validações e regras determinísticas (`ADR-003`).
4. Todos os custos são travados em `$0.00` via guardrails *fail-closed* (`ADR-004`).

---

## 2. Arquitetura do Sistema (Mermaid.js)

```mermaid
flowchart TB
    subgraph Labs["Product Labs (Consumidores Multi-App / Multi-Tenant)"]
        FinLab["Financial AI Lab (app_id: financial_ai_lab)"]
        HealthLab["Healthcare AI Lab (app_id: healthcare_ai_lab)"]
    end

    subgraph Edge["Camada de Borda e Contratos"]
        API["api (FastAPI — Injeta app_id, tenant_id, trace_id)"]
        Contracts["contracts (Shared Kernel Pydantic v2 Imutável)"]
    end

    subgraph Core["8 Motores do AI Engineering Core"]
        Orch["orchestration_engine (Workflows & Idempotência)"]
        Data["data_engine (Ingestão & Persistência por Tenant)"]
        Doc["document_engine (Parsing, Hash & Chunking)"]
        Know["knowledge_engine (RAG Isolado + Proveniência)"]
        AI["ai_engine (Model Gateway Único)"]
        ML["ml_engine (Scoring & ML Clássico Reprodutível)"]
        Dec["decision_engine (Regras Determinísticas & HITL)"]
    end

    subgraph Transversal["Governança Transversal & Plano de Controle"]
        Gov["governance_engine (Contexto, Logs JSON + Redação PII, QuotaGuard Fail-Closed)"]
        CC["control_center (Catálogo Vivo, Saúde dos Motores & FinOps)"]
    end

    subgraph Providers["Provedores & Camadas Gratuitas ($0.00)"]
        Mock["MOCK Adapter (Padrão Dev & CI)"]
        Gemini["Google AI Studio Free Tier (Guarded)"]
        Firebase["Firebase Spark / Local Store (Guarded)"]
    end

    FinLab -->|"HTTPS + app_id + tenant_id"| API
    HealthLab -->|"HTTPS + app_id + tenant_id"| API

    API --> Contracts
    API --> Gov
    API --> Orch

    Orch --> Data
    Orch --> Doc
    Orch --> Know
    Orch --> AI
    Orch --> ML
    Orch --> Dec

    Doc --> Know
    Data --> ML
    AI --> Dec
    ML --> Dec
    Know --> Dec

    Gov -.->|"Auditoria, Trace & Quota Check"| Orch
    Gov -.->|"Redação PII & Telemetria"| AI
    Gov -.->|"Isolamento (app_id, tenant_id)"| Data
    Gov -.->|"Isolamento (app_id, tenant_id)"| Know
    Gov -.->|"Trilha de Decisão"| Dec

    Gov --> CC
    CC -.->|"Lê catalog/core-manifest.yaml"| API

    AI -->|"AI_CORE_LLM_MODE=MOCK"| Mock
    AI -->|"QuotaGuard OK"| Gemini
    Data -->|"Spark Guarded"| Firebase
```

---

## 3. Arquitetura de Custos & Cotas (Zero-Cost Guardrails)

Referência normativa: [`ADR-004`](docs/adr/ADR-004-finops-e-cotas-gratuitas.md).

| Serviço / Camada | Cota Gratuita Alvo | Teto Hard no Core | Guardrail / Kill-Switch | Fallback Automático |
| :--- | :--- | :--- | :--- | :--- |
| **Testes & CI (LLM)** | `$0.00` | `0` chamadas externas | `AI_CORE_LLM_MODE=MOCK` obrigatório em `.github/workflows/ci.yml` e `Makefile` | Adapter `MOCK` determinístico |
| **Google AI Studio** | Free Tier (RPM / TPM / RPD) | <= 70% da cota nominal por janela | `QuotaGuard` *fail-closed* no `governance_engine` antes do egress | `QuotaExceededError` tipado / fila HITL |
| **GitHub Actions** | Free Tier mensal | Timeout `5 min` + `cancel-in-progress` | Job único enxuto (`ruff` + YAML + `pytest` MOCK) | Execução local (`make lint && make test`) |
| **Firebase Spark** | Leituras/escritas diárias Spark | Tetos diários por `(app_id, tenant_id)` + paginação obrigatória | Contadores preventivos + cache em memória | Store local em memória/disco para dev/test |

---

## 4. Índice Vivo de ADRs

| ADR | Título | Status | Resumo da Decisão |
| :--- | :--- | :--- | :--- |
| [`ADR-001`](docs/adr/ADR-001-monolito-modular.md) | Monólito Modular (Python 3.12 + Pydantic v2 + FastAPI) | `Accepted` | Separação em 8 motores isolados que se comunicam apenas via `contracts/` |
| [`ADR-002`](docs/adr/ADR-002-model-gateway.md) | Model Gateway Centralizado no `ai_engine` | `Accepted` | Egress único para LLMs, modo `MOCK` de 1ª classe, structured outputs e telemetria |
| [`ADR-003`](docs/adr/ADR-003-deterministico-vs-probabilistico.md) | Determinístico vs. Probabilístico | `Accepted` | LLMs emitem candidatos não confiáveis; regras, cálculos e HITL ficam no `decision_engine` |
| [`ADR-004`](docs/adr/ADR-004-finops-e-cotas-gratuitas.md) | FinOps e Operação em Cotas Gratuitas | `Accepted` | Orçamento `$0.00/mês`, modo `MOCK` em CI e travas *fail-closed* no `governance_engine` |

---

## 5. Catálogo Vivo dos Motores & Camadas

Fonte canônica de metadados: [`catalog/core-manifest.yaml`](catalog/core-manifest.yaml) (validado contra [`catalog/manifest.schema.yaml`](catalog/manifest.schema.yaml)).

| ID | Camada | Pacote | Perfil | Status |
| :--- | :--- | :--- | :--- | :--- |
| `contracts` | Kernel | `src/ai_core/contracts` | Determinístico | `verified` |
| `governance_engine` | Transversal | `src/ai_core/governance_engine` | Determinístico | `verified` |
| `data_engine` | Core Engine | `src/ai_core/data_engine` | Determinístico | `verified` |
| `document_engine` | Core Engine | `src/ai_core/document_engine` | Determinístico | `verified` |
| `ai_engine` | Core Engine | `src/ai_core/ai_engine` | Probabilístico (Guarded) | `verified` |
| `knowledge_engine` | Core Engine | `src/ai_core/knowledge_engine` | Híbrido Reprodutível | `verified` |
| `ml_engine` | Core Engine | `src/ai_core/ml_engine` | Híbrido Reprodutível | `verified` |
| `decision_engine` | Core Engine | `src/ai_core/decision_engine` | Determinístico | `verified` |
| `orchestration_engine` | Core Engine | `src/ai_core/orchestration_engine` | Determinístico | `verified` |
| `api` | Interface | `src/ai_core/api` | Determinístico | `verified` |
| `control_center` | Control Plane | `src/ai_core/control_center` | Determinístico | `verified` |

---

## 6. Governança Multiagente & Fluxo de Desenvolvimento

Este repositório opera sob protocolo estrito definido em [`.antigravity/RULES.md`](.antigravity/RULES.md):

```text
Spec (Agente 1) -> Plan (Agente 1) -> Approve (Humano) -> Build (Agente 2) -> Verify (Agente 3) -> Review (Agente 4 + Humano) -> Merge
```

### Comandos Locais (Sprint 1)

```bash
make setup   # Cria .venv e instala dependências + ferramentas dev (ruff, pytest)
make lint    # Executa ruff check e ruff format --check
make test    # Executa pytest com AI_CORE_LLM_MODE=MOCK
make run     # Sobe o Dashboard Web Unificado + API FastAPI em http://localhost:8000 (modo MOCK)
```

### Dashboard Web Unificado (`GET /`)
Ao rodar `make run` e abrir `http://localhost:8000` (custo `$0.00`, zero Node/npm), o servidor FastAPI expõe um console interativo autocontido com **4 abas**:
1. **Control Center:** saúde da API (`/health`), catálogo dos `11/11` componentes (`/v1/control-center/snapshot`), Product Labs autorizados no escopo ativo (`/v1/control-center/apps`), saldo de cotas em tempo real e inspetor visual de `trace_id` isolado por `(app_id, tenant_id)`.
2. **FinSight Lab:** presets sintéticos de auditoria de despesas (`Decimal`, anomalia ML, mascaramento LGPD).
3. **ClinicaKnowledge Lab:** presets sintéticos de protocolos clínicos (`CitationSource` literal, abstenção `grounded=False`, bloqueio anti-prescrição).
4. **FraudGraph Lab:** presets sintéticos antifraude com detecção de anomalia (`ml_engine`) e redação `[REDACTED_PII]` para contas origem/destino.

### Documentos de Referência
- Regras Multiagente: [`.antigravity/RULES.md`](.antigravity/RULES.md)
- Blueprint Mestre: [`docs/blueprint/master-blueprint-v1.md`](docs/blueprint/master-blueprint-v1.md)
- Template de PR: [`.github/PULL_REQUEST_TEMPLATE.md`](.github/PULL_REQUEST_TEMPLATE.md)
- Changelog: [`CHANGELOG.md`](CHANGELOG.md)

---

## 7. Product Labs Ativos (Pilotos Consumidores do Core)

| Piloto | `app_id` | Pacote | Manifesto | Blueprint | Status |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **FinSight** (Auditoria & Triagem de Despesas) | `financial_ai_lab` | `apps/finsight` | [`catalog/apps/finsight-manifest.yaml`](catalog/apps/finsight-manifest.yaml) | [`docs/blueprint/finsight-pilot-v1.md`](docs/blueprint/finsight-pilot-v1.md) | `verified` |
| **ClinicaKnowledge** (Protocolos Clínicos & HITL) | `healthcare_ai_lab` | `apps/clinicaknowledge` | [`catalog/apps/clinicaknowledge-manifest.yaml`](catalog/apps/clinicaknowledge-manifest.yaml) | [`docs/blueprint/clinicaknowledge-pilot-v1.md`](docs/blueprint/clinicaknowledge-pilot-v1.md) | `verified` |
| **FraudGraph** (Antifraude & Anomalias Transacionais) | `financial_ai_lab` | `apps/fraudgraph` | [`catalog/apps/fraudgraph-manifest.yaml`](catalog/apps/fraudgraph-manifest.yaml) | [`docs/blueprint/fraudgraph-pilot-v1.md`](docs/blueprint/fraudgraph-pilot-v1.md) | `verified` |
