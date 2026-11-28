# Blueprint do Piloto #3 — FraudGraph (`financial_ai_lab`)

- **Versão:** `1.0.0`
- **Status:** `Verified (Issue #07 — SPEC-007)`
- **Manifesto:** [`catalog/apps/fraudgraph-manifest.yaml`](../../catalog/apps/fraudgraph-manifest.yaml)
- **Pacote do Piloto:** `apps/fraudgraph/`

---

## 1. Propósito & Arquitetura Zero-Duplicação

O **FraudGraph** é o terceiro MicroSaaS piloto construído sobre o **AI Engineering Core (`Project 0`)**, utilizando dados **100% sintéticos** para triagem antifraude, detecção determinística de anomalias (`ml_engine`), pré-mascaramento LGPD/PII (incluindo `conta_origem` e `conta_destino`) e decisão em `Decimal` com precedência estrita (**HITL / REJECTED / APPROVED**), **sem duplicar nenhum motor do Core**.

A camada `apps/fraudgraph/` contém apenas:
- `schemas.py`: contratos de entrada/saída do produto (`TransactionRecord`, `FraudGraphAnalysisRequest`, `FraudGraphAnalysisResponse`);
- `policies.py`: planos freemium (`free_tier`, `pro_tier`) traduzidos em `QuotaBudget` e `DecisionPolicy` com limites em `Decimal`;
- `service.py`: adaptação para `WorkflowRunRequest` (`financial_triage_v1`), criação da API (`create_fraudgraph_app`) e consulta ao `ControlCenterService`.

---

## 2. Fluxo Ponta-a-Ponta (Mermaid.js)

```mermaid
flowchart TB
    Client["Cliente Antifraude (tenant_id + TransactionRecord[])"] --> App["apps/fraudgraph (Policies Decimal + Planos Free/Pro)"]
    App --> API["ai_core.api (FastAPI — X-App-Id: financial_ai_lab, X-Tenant-Id, X-Trace-Id)"]
    API --> Gov["governance_engine (ExecutionContext + QuotaGuard Fail-Closed)"]
    Gov -->|"Cota Excedida"| HTTP429["HTTP 429 (AuditEvent Denied)"]
    Gov -->|"Cota OK"| Orch["orchestration_engine (financial_triage_v1 + Idempotência)"]

    Orch --> Data["data_engine (LGPD: CPF, PIX, conta_origem, conta_destino, email)"]
    Orch --> Doc["document_engine + knowledge_engine (Rulebook Antifraude Opcional)"]
    Orch --> ML["ml_engine (DeterministicAnomalyDetector: amount_norm & velocity_24h)"]
    Data --> AI["ai_engine (Model Gateway: MOCK em CI / GEMINI_FREE Guarded)"]

    ML -->|"is_anomaly=True"| HITL["REQUIRES_HUMAN_REVIEW"]
    ML --> Dec["decision_engine (Regras Decimal + Precedência: REJECTED > REQUIRES_HUMAN_REVIEW > APPROVED)"]
    AI --> Dec
    Doc -->|"Abstenção grounded=False"| HITL

    Dec -->|"APPROVED / REJECTED / HITL"| CC["control_center (Trilha por trace_id isolada por tenant)"]
    HITL --> CC
    CC --> App
```

---

## 3. Modelo Freemium & Regras Determinísticas

| Plano | `LLM_REQUESTS/dia` | `LLM_TOKENS/dia` | `DATASTORE_OPS/dia` | Limiar HITL (`Decimal`) | Teto Máximo (`REJECTED`) |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **`free_tier`** | `25` | `20.000` | `150` | `R$ 2.500,00` | `R$ 15.000,00` |
| **`pro_tier`** | `600` | `300.000` | `6.000` | `R$ 10.000,00` | `R$ 100.000,00` |

Qualquer execução de testes locais e de CI opera estritamente em `AI_CORE_LLM_MODE=MOCK` com custo mensal igual a `$0.00`.
