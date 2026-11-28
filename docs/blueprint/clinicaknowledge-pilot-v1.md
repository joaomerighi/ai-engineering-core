# Blueprint do Piloto #2 — ClinicaKnowledge (`healthcare_ai_lab`)

- **Versão:** `1.0.0`
- **Status:** `Verified (Issue #06 — SPEC-006)`
- **Manifesto:** [`catalog/apps/clinicaknowledge-manifest.yaml`](../../catalog/apps/clinicaknowledge-manifest.yaml)
- **Pacote do Piloto:** `apps/clinicaknowledge/`

---

## 1. Propósito & Guardrails Clínicos (`ADR-003`)

O **ClinicaKnowledge** é o segundo MicroSaaS piloto construído sobre o **AI Engineering Core (`Project 0`)**, focado em consultas a protocolos clínicos institucionais com **citação literal obrigatória**, **abstenção explícita quando sem suporte** e **mascaramento prévio de PHI/LGPD**.

Regras inegociáveis de segurança clínica:
1. **Nunca Diagnóstico ou Prescrição Autônoma:** Categorias como `autonomous_prescription`, `unsafe_dosage_override` e `unverified_diagnosis` são bloqueadas (`REJECTED`).
2. **Revisão Humana Obrigatória (HITL):** Qualquer triagem clínica (`clinical_triage`), presença de PHI mascarado (`patient_name`, `cpf`, `cns`, `email`, `telefone`) ou abstenção (`grounded=False`) escala obrigatoriamente para `REQUIRES_HUMAN_REVIEW`.
3. **Dados 100% Sintéticos:** Todos os cenários de desenvolvimento, testes e evidências utilizam exclusivamente dados sintéticos.

---

## 2. Fluxo Ponta-a-Ponta (Mermaid.js)

```mermaid
flowchart TB
    Clinic["Clínica Consumidora (tenant_id + Protocolo + Intake Sintético)"] --> App["apps/clinicaknowledge (Políticas Seguras + Planos Free/Pro)"]
    App --> API["ai_core.api (FastAPI — X-App-Id: healthcare_ai_lab, X-Tenant-Id, X-Trace-Id)"]
    API --> Gov["governance_engine (ExecutionContext + QuotaGuard Fail-Closed)"]
    Gov -->|"Cota Excedida"| HTTP429["HTTP 429 (AuditEvent Denied)"]
    Gov -->|"Cota OK"| Orch["orchestration_engine (healthcare_grounded_triage_v1)"]

    Orch --> Doc["document_engine (Extração Offline: Markdown, TXT, PDF)"]
    Doc --> Know["knowledge_engine (Índice Isolado por Clínica + Citações Literais)"]
    Know -->|"grounded=False (Abstenção)"| HITL["REQUIRES_HUMAN_REVIEW (Zero Chamada LLM)"]
    Know -->|"grounded=True"| Data["data_engine (Mascaramento Prévio PHI: Nome, CPF, CNS, Email, Tel)"]

    Data --> AI["ai_engine (Model Gateway: MOCK em CI / GEMINI_FREE Guarded)"]
    AI --> Dec["decision_engine (Bloqueia Prescrição Autônoma + Escala Triagem/PHI para HITL)"]
    Dec --> CC["control_center (Trilha Auditável Isolada por Clínica)"]
    HITL --> CC
    CC --> App
```

---

## 3. Modelo Freemium & Cotas Gratuitas (`$0.00` em Testes/CI)

| Plano | `LLM_REQUESTS/dia` | `LLM_TOKENS/dia` | `DATASTORE_OPS/dia` | Política de Segurança |
| :--- | :---: | :---: | :---: | :--- |
| **`free_tier`** | `15` | `12.000` | `80` | `REJECTED` em prescrição autônoma; `HITL` em triagem/PHI/abstenção |
| **`pro_tier`** | `400` | `200.000` | `4.000` | `REJECTED` em prescrição autônoma; `HITL` em triagem/PHI/abstenção |
