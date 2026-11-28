# ADR-004: Política FinOps e Operação Estrita em Cotas Gratuitas (Zero-Cost Guardrails)

- **Status:** `Accepted`
- **Data:** `2026-11-28`
- **Autores:** Agente 1 (Arquiteto & Especificador)
- **Motores Impactados:** `governance_engine/`, `ai_engine/`, `data_engine/`, `.github/workflows/ci.yml`

---

## 1. Contexto

O **AI Engineering Core (`Project 0`)** e os primeiros protótipos dos Product Labs devem operar com **custo financeiro estritamente igual a `$0.00/mês`**, usando exclusivamente camadas gratuitas de infraestrutura e provedores:
- **GitHub Actions Free Tier** (2.000 minutos/mês em repositórios privados ou ilimitados em públicos, com limites de concorrência);
- **Firebase Spark Plan** (Auth, Firestore com limites diários gratuitos de leitura/escrita/armazenamento, sem cartão de crédito/Blaze);
- **Google AI Studio Free Tier** (limites rígidos de RPM, TPM e RPD, sujeito a HTTP 429);
- **Ambiente Local / `MOCK` Mode** (custo zero absoluto e zero dependência de rede).

Um único bug de loop infinito em testes, retry agressivo ou uso descuidado de LLM em CI pode esgotar cotas diárias em minutos ou gerar bloqueios.

## 2. Decisão

Instituímos a política **Zero-Cost by Design** com guardrails técnicos obrigatórios e comportamento **fail-closed** no `governance_engine`:

| Recurso / Serviço | Limite da Cota Gratuita (Referência) | Teto Hard configurado no Core (Margem de Segurança) | Guardrail / Kill-Switch | Fallback em Caso de Bloqueio |
| :--- | :--- | :--- | :--- | :--- |
| **LLM em Testes & CI** | 0 orçamento permitido | **0 chamadas externas** | `AI_CORE_LLM_MODE=MOCK` obrigatório em `ci.yml` e `Makefile` | Execução determinística via adapter `MOCK` |
| **Google AI Studio Free Tier** | Limites de RPM / TPM / RPD do plano gratuito | Envelopes por `app_id` + teto global conservador (ex.: <= 70% da cota nominal) | `QuotaGuard` no `governance_engine` bloqueia antes da chamada (*fail-closed*) | Retorna `QuotaExceededError` estruturado ou degrada para `MOCK`/fila HITL |
| **GitHub Actions** | Free Tier mensal | Timeout máximo de `5 min` por job + `concurrency.cancel-in-progress: true` | Workflows leves sem matrizes redundantes ou builds pesados | Execução local via `make lint && make test` |
| **Firebase Spark (Firestore/Auth)** | Leituras/escritas diárias limitadas do plano Spark | Cache local em memória + paginação obrigatória + limites por `tenant_id` | Contadores preventivos e bloqueio de queries sem `limit()` | Persistência/adaptador local em disco ou memória para dev/testes |

### Regras Operacionais Inegociáveis
1. **Fail-Closed por Padrão:** Se o `QuotaGuard` no `governance_engine` não conseguir verificar o saldo de cota ou identificar que o consumo atingiu o teto configurado, a operação é **negada imediatamente** com log estruturado (`quota_denied`) e erro tipado.
2. **Proibição de Chaves em CI:** Workflows de CI padrão não recebem segredos de APIs pagas nem chaves do Google AI Studio; todo o pipeline valida o código em modo `MOCK`.
3. **Contabilidade Granular:** Todo consumo de cota (mesmo simulado em `MOCK`) registra `app_id`, `tenant_id`, `trace_id`, `units_requested` e `remaining_budget` para auditoria contínua de FinOps.
4. **Revisão Obrigatória em Todo PR:** O `.github/PULL_REQUEST_TEMPLATE.md` exige declaração explícita de impacto em cota/FinOps antes do merge.

## 3. Alternativas Consideradas

| Alternativa | Prós | Contras | Motivo da Rejeição |
| :--- | :--- | :--- | :--- |
| **Confiar apenas nos limites do provedor (esperar HTTP 429)** | Menos código no Core | Desperdiça latência, não protege cota entre múltiplos Product Labs nem gera telemetria por tenant | Sem visibilidade de consumo por `app_id`/`tenant_id` e risco de indisponibilidade global |
| **Usar plano pago desde o início** | Menos restrições de RPM/RPD | Custo fixo/variável precoce antes de validação de produto | Viola a restrição explícita do projeto (`$0.00/mês`) |

## 4. Consequências

### Positivas
- **Previsibilidade Financeira Absoluta:** Risco próximo de zero de cobranças inesperadas ou bloqueios acidentais por uso em massa no CI.
- **Prontidão Multi-Tenant:** A contabilidade de cota por `(app_id, tenant_id)` já nasce pronta para futura monetização/planos dos MicroSaaS.

### Negativas / Riscos e Mitigações
- **Risco:** Falsos positivos do `QuotaGuard` em picos legítimos de desenvolvimento local.
  - **Mitigação:** Em ambiente local (`AI_CORE_ENV=local`), desenvolvedores operam por padrão em `AI_CORE_LLM_MODE=MOCK`, reservando a cota real apenas para testes manuais pontuais de integração.
