# Blueprint do Piloto #1 — FinSight (`financial_ai_lab`)

- **Versão:** `1.0.0`
- **Status:** `Verified (Issue #05 — SPEC-005)`
- **Manifesto:** [`catalog/apps/finsight-manifest.yaml`](../../catalog/apps/finsight-manifest.yaml)
- **Pacote do Piloto:** `apps/finsight/`

---

## 1. Propósito & Arquitetura Zero-Duplicação

O **FinSight** é o primeiro MicroSaaS piloto construído sobre o **AI Engineering Core (`Project 0`)**. Ele resolve a auditoria e triagem de despesas corporativas com políticas em `Decimal`, mascaramento prévio LGPD/PII, detecção estatística de anomalias e revisão humana obrigatória (**HITL**), **sem duplicar nenhum motor do Core**.

A camada `apps/finsight/` contém apenas:
- `schemas.py`: contratos de entrada/saída do produto (`ExpenseItem`, `FinSightExpenseRequest`, `FinSightAuditResponse`);
- `policies.py`: planos freemium (`free_tier`, `pro_tier`) traduzidos em `QuotaBudget` e `DecisionPolicy`;
- `service.py`: adaptação para `WorkflowRunRequest` (`financial_triage_v1`), criação da API (`create_finsight_app`) e consulta ao `ControlCenterService`.

---

## 2. Fluxo Ponta-a-Ponta (Mermaid.js)

```mermaid
flowchart TB
    Client["Cliente Empresa (tenant_id + FinSightExpenseRequest)"] --> App["apps/finsight (Policies Decimal + Planos Free/Pro)"]
    App --> API["ai_core.api (FastAPI — X-App-Id: financial_ai_lab, X-Tenant-Id, X-Trace-Id)"]
    API --> Gov["governance_engine (ExecutionContext + QuotaGuard Fail-Closed)"]
    Gov -->|"Cota Excedida"| HTTP429["HTTP 429 (AuditEvent Denied)"]
    Gov -->|"Cota OK"| Orch["orchestration_engine (financial_triage_v1 + Idempotência)"]

    Orch --> Data["data_engine (Mascaramento LGPD: CPF, PIX, Email, Conta)"]
    Orch --> Doc["document_engine + knowledge_engine (Política Corporativa + Citações)"]
    Orch --> ML["ml_engine (DeterministicAnomalyDetector seed=42)"]
    Data --> AI["ai_engine (Model Gateway: MOCK em CI / GEMINI_FREE Guarded)"]

    ML --> Dec["decision_engine (Regras Decimal + Anti-Bypass + Precedência)"]
    AI --> Dec
    Doc -->|"Abstenção grounded=False"| HITL["REQUIRES_HUMAN_REVIEW"]

    Dec -->|"APPROVED / REJECTED / HITL"| CC["control_center (Trilha por trace_id isolada por tenant)"]
    HITL --> CC
    CC --> App
```

---

## 3. Modelo Freemium & Regras Determinísticas

| Plano | `LLM_REQUESTS/dia` | `LLM_TOKENS/dia` | `DATASTORE_OPS/dia` | Limiar HITL (`Decimal`) | Teto Máximo (`REJECTED`) |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **`free_tier`** | `20` | `15.000` | `100` | `R$ 1.500,00` | `R$ 10.000,00` |
| **`pro_tier`** | `500` | `250.000` | `5.000` | `R$ 5.000,00` | `R$ 50.000,00` |

Qualquer execução de testes locais e de CI opera estritamente em `AI_CORE_LLM_MODE=MOCK` com custo mensal igual a `$0.00`.
