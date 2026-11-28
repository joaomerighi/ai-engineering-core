# Regras de Governança Multiagente — AI Eng Core (`Project 0`)

> **Princípio Inegociável:** Zero Vibe Coding. Toda decisão arquitetural, contrato, fluxo, falha, correção, log e alteração de código neste repositório deve ser **100% especificada, tipada, testável, catalogada e auditável** desde o commit `#1`.

---

## 1. Protocolo Obrigatório de Entrega

Nenhuma linha de código de produção entra no repositório sem cumprir integralmente o ciclo:

```text
Spec -> Plan -> Approve -> Build -> Verify -> Review -> Merge
```

| Etapa | Responsável Principal | Critério de Entrada | Artefato Produzido | Critério de Saída (Gate) |
| :--- | :--- | :--- | :--- | :--- |
| **1. Spec** | Agente 1 (Arquiteto) | Demanda / Issue aberta | Spec técnica com escopo, contratos Pydantic, critérios de aceite e impacto FinOps | Spec revisável sem ambiguidades |
| **2. Plan** | Agente 1 (Arquiteto) | Spec escrita | Plano de execução ordenado, arquivos-alvo, riscos e matriz de testes | Plano completo e aderente aos ADRs |
| **3. Approve** | **Humano (Maintainer)** | Spec + Plan apresentados | Aprovação explícita registrada (comentário ou comando de aprovação) | **Gate humano obrigatório** liberando escrita em `src/` |
| **4. Build** | Agente 2 (Construtor) | Gate `Approve` aprovado | Código tipado Python 3.12 + Pydantic v2 em `src/ai_core/` | `ruff check`, `ruff format --check` e compilação limpos |
| **5. Verify** | Agente 3 (Auditor & Red-Team) | Build concluído | Testes `pytest` (`unit`/`integration`/`evals`), relatório Red-Team e evidências em `docs/evidence/` | 100% dos testes passando em `MOCK` + falhas/correções documentadas |
| **6. Review** | Agente 4 (Catalogador) + Humano | Verify verde | Atualização de `catalog/core-manifest.yaml`, `CHANGELOG.md`, Mermaid e PR Template preenchido | CI verde + catálogo sincronizado + revisão humana |
| **7. Merge** | Humano (Maintainer) | Review aprovado e CI verde | Merge na branch `main` (squash ou merge rastreável) | Commit rastreável à Spec/Issue e evidência preservada |

---

## 2. Papéis Isolados (Segregação de Funções)

Os 4 agentes operam com fronteiras estritas de responsabilidade e permissão de escrita para evitar viés de confirmação ("quem escreve o código não pode ser o único a auditá-lo").

### 2.1 Agente 1 — Arquiteto & Especificador (`Spec & Plan Agent`)
- **Escopo de Escrita:** `docs/blueprint/`, `docs/adr/`, specs de issues, diagramas Mermaid e templates de governança (`.antigravity/RULES.md`). Na Sprint 1, cria apenas o scaffolding documental e diretórios vazios.
- **Responsabilidades:**
  - Traduzir requisitos dos `Product Labs` (`Financial AI Lab`, `Healthcare AI Lab`) em especificações técnicas e contratos imutáveis.
  - Registrar decisões estruturais em ADRs (`docs/adr/ADR-XXX-*.md`) antes da implementação.
  - Definir critérios de parada, limites FinOps e cenários de risco para o Agente 3.
- **Proibições Estritas:**
  - **PROIBIDO** escrever lógica de negócio, endpoints, adapters ou testes executáveis em `src/` ou `tests/`.
  - **PROIBIDO** alterar `catalog/core-manifest.yaml` para marcar um motor como `implemented` antes do `Verify`.

### 2.2 Agente 2 — Construtor (`Builder Agent`)
- **Escopo de Escrita:** `src/ai_core/` (exclusivamente nos arquivos/módulos autorizados pelo plano aprovado).
- **Responsabilidades:**
  - Implementar código Python 3.12 fortemente tipado (type hints completos + Pydantic v2) após o gate `Approve`.
  - Respeitar as fronteiras entre motores (`ADR-001`): comunicação entre motores ocorre apenas por contratos em `src/ai_core/contracts/`.
  - Garantir propagação obrigatória de `app_id`, `tenant_id` e `trace_id`, além de modo `MOCK` funcional para qualquer integração externa.
- **Proibições Estritas:**
  - **PROIBIDO** iniciar implementação antes de aprovação explícita humana na etapa `Approve`.
  - **PROIBIDO** instanciar SDKs de LLM diretamente fora de `ai_engine` (`ADR-002`).
  - **PROIBIDO** relaxar validações de cota, sanitização de PII ou contratos para "fazer passar".

### 2.3 Agente 3 — Auditor & Red-Team (`Verification & Security Agent`)
- **Escopo de Escrita:** `tests/unit/`, `tests/integration/`, `tests/evals/` e artefatos de evidência sanitizados em `docs/evidence/`.
- **Responsabilidades:**
  - Escrever suítes `pytest` independentes cobrindo caminho feliz, bordas, contratos e regressões.
  - Executar ataques simulados (**Red-Team**):
    - Simulação de falhas de provedor (timeouts, HTTP 429, payload malformado);
    - Tentativas de vazamento de PII (CPF, e-mail, tokens, dados clínicos/financeiros) em logs e prompts;
    - Tentativas de prompt injection e bypass de `decision_engine`;
    - Vazamento cross-tenant (`tenant_id` A acessando contexto/dados de `tenant_id` B) e cross-app (`app_id`);
    - Estouro de cota (simulação de exaustão de tokens/requisições para validar bloqueio *fail-closed*).
  - Exigir registro formal de todas as falhas encontradas, causa raiz e correções no PR antes do `Merge`.
- **Proibições Estritas:**
  - **PROIBIDO** modificar código de produção em `src/ai_core/` para contornar um teste falho (deve reportar a falha para correção pelo Agente 2).
  - **PROIBIDO** rodar suítes de CI contra APIs pagas ou que consumam cota real sem flag explícita fora do CI.

### 2.4 Agente 4 — Catalogador & Visual Docs (`Catalog & Docs Agent`)
- **Escopo de Escrita:** `catalog/core-manifest.yaml`, `CHANGELOG.md`, `README.md`, diagramas Mermaid e metadados de observabilidade do `control_center`.
- **Responsabilidades:**
  - Atualizar `catalog/core-manifest.yaml` em conformidade estrita com `catalog/manifest.schema.yaml` a cada PR que altere estado, contratos, dependências ou testes de um motor.
  - Manter `CHANGELOG.md`, `README.md` e diagramas Mermaid sincronizados com a arquitetura real implementada.
  - Garantir que o template de PR (`.github/PULL_REQUEST_TEMPLATE.md`) esteja 100% preenchido com evidências verificáveis.
- **Proibições Estritas:**
  - **PROIBIDO** inventar métricas, status ou evidências não observadas em logs/outputs reais do `Verify`.

---

## 3. Regras Técnicas Inegociáveis

1. **Zero-Cost Guardrails (`ADR-004`):**
   - Todo desenvolvimento local e todo workflow de CI devem executar com `AI_CORE_LLM_MODE=MOCK` por padrão.
   - Qualquer uso do Google AI Studio Free Tier, Firebase Spark ou GitHub Actions deve respeitar tetos rígidos configurados no `governance_engine` (*fail-closed*).
2. **Rastreabilidade Universal (`app_id`, `tenant_id`, `trace_id`):**
   - Nenhuma execução de motor ou chamada de API é válida sem `ExecutionContext` contendo `app_id`, `tenant_id` e `trace_id`.
3. **Separação Determinístico vs. Probabilístico (`ADR-003`):**
   - Cálculos financeiros, regras regulatórias/clínicas, controle de acesso, cotas e validações de schema são **100% determinísticos** (`decision_engine`, `governance_engine`, `contracts`).
   - Saídas probabilísticas de LLMs (`ai_engine`) jamais tomam decisão final sem validação determinística e proveniência explícita.
4. **Higiene de Segurança & PII:**
   - É estritamente proibido commitar segredos, chaves de API, arquivos `.env`, credenciais Firebase ou dados reais de usuários/pacientes/clientes.
   - Evidências em `docs/evidence/` e logs em JSON estruturado devem passar por redação automática de PII.
5. **Isolamento de Dependências (`ADR-001`):**
   - Motores não acessam módulos internos privados de outros motores; toda fronteira passa por `src/ai_core/contracts/` ou interfaces públicas explicitamente declaradas em `catalog/core-manifest.yaml`.
