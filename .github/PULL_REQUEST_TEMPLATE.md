## 1. Resumo
- **Issue / Spec Vinculada:** `#...` (link ou referência da Spec aprovada)
- **ADR(s) Relacionado(s):** `ADR-...`
- **Motores / Pacotes Afetados:** (ex.: `contracts/`, `governance_engine/`)
- **Descrição Objetiva:**
  <!-- Explique o que foi especificado, construído e por quê. -->

---

## 2. Evidência Visual / Log
<!-- Obrigatório: anexe trechos sanitizados de logs JSON, saída de testes/CI ou links para artefatos em docs/evidence/. -->
- **Artefatos em `docs/evidence/`:**
  - `docs/evidence/...`
- **Saída de Verificação (`make lint && make test`):**
```text
# Cole aqui o resumo da execução em modo MOCK
```
- **Diagramas / Documentação Atualizados:**
  - [ ] Mermaid em `README.md` / `docs/blueprint/` revisado (se aplicável)

---

## 3. Falhas Encontradas & Correções
<!-- Obrigatório (Agente 3 — Auditor & Red-Team): registre bugs, edge cases, simulações de PII/cota ou falhas descobertas durante o Verify e como foram corrigidas. Se nenhuma falha foi encontrada em PR puramente documental, justifique explicitamente. -->
| ID / Cenário | Tipo (Bug / PII / Cota / Multi-Tenant / Edge Case) | Causa Raiz | Correção Aplicada | Teste de Regressão |
| :--- | :--- | :--- | :--- | :--- |
| `RT-01` | | | | |

---

## 4. Impacto em Cota / FinOps
<!-- Obrigatório (ADR-004): confirme que o PR mantém custo mensal = $0.00. -->
- **Modo de Execução nos Testes:** `AI_CORE_LLM_MODE=MOCK` (`[ ] Sim` / `[ ] N/A`)
- **Custo Mensal Estimado Adicional:** `$0.00`
- **Impacto em Cotas Gratuitas:**
  - GitHub Actions (minutos/run): `< 2 min`
  - Firebase Spark (leituras/escritas): `sem alteração` / `descrever`
  - Google AI Studio Free Tier (RPM/TPM/RPD): `0 chamadas em CI` / `descrever guardrails`

---

## 5. Checklist do Protocolo Multiagente
- [ ] **Spec & Plan (Agente 1):** Spec e plano documentados antes do código.
- [ ] **Approve (Humano):** Aprovação explícita obtida antes de editar `src/ai_core/`.
- [ ] **Build (Agente 2):** Código Python 3.12 + Pydantic v2 tipado e restrito ao escopo aprovado.
- [ ] **Verify (Agente 3):** Testes `pytest` + validação Red-Team executados sem bypass de guardrails.
- [ ] **Catalog & Docs (Agente 4):** `catalog/core-manifest.yaml` e `CHANGELOG.md` atualizados.
- [ ] **Segurança:** Nenhum segredo, chave de API ou PII real presente no diff ou nos logs.
