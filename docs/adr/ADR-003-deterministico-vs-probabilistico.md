# ADR-003: Fronteira Estrita entre Determinístico e Probabilístico

- **Status:** `Accepted`
- **Data:** `2026-11-28`
- **Autores:** Agente 1 (Arquiteto & Especificador)
- **Motores Impactados:** `ai_engine/`, `ml_engine/`, `decision_engine/`, `governance_engine/`

---

## 1. Contexto

O Core alimentará domínios de alto risco regulatório e financeiro (**Financial AI Lab** e **Healthcare AI Lab**). Modelos de linguagem (LLMs) são intrinsecamente **probabilísticos** e sujeitos a alucinações, variações entre execuções e vulnerabilidade a *prompt injection*. Confiar diretamente em um LLM para aprovar crédito, calcular juros, definir condutas clínicas ou aplicar regras de acesso viola o princípio de engenharia auditável.

## 2. Decisão

Estabelecemos uma separação arquitetural inegociável entre **camadas determinísticas** e **camadas probabilísticas**:

| Classificação | Motores / Camadas | Natureza | Responsabilidade Permitida |
| :--- | :--- | :--- | :--- |
| **100% Determinístico** | `contracts/`, `governance_engine/`, `decision_engine/`, `data_engine/`, `document_engine/` (parsing/hash) | Mesma entrada = mesma saída auditável | Validação de schemas, cálculos financeiros, regras regulatórias/clínicas, controle de acesso multi-tenant, bloqueio de cota, redação de PII e aprovação/rejeição final |
| **Determinístico / Reprodutível** | `ml_engine/`, `knowledge_engine/` (busca estruturada/lexical) | Paramétrico com seed/versão fixa | Scores estatísticos clássicos, classificação tabular reproduzível, recuperação com score e proveniência |
| **Probabilístico** | `ai_engine/` | Estocástico (LLM) | Extração de linguagem natural para DTO candidato, sumarização com citações, classificação semântica auxiliar |

### Regras de Fronteira (Gates)
1. **LLM Nunca Decide Sozinho:** Toda saída do `ai_engine` é tratada como **proposta não confiável** (*untrusted candidate*) até ser validada por schemas Pydantic v2 e avaliada pelo `decision_engine`.
2. **Proveniência Obrigatória:** Sínteses ou extrações baseadas em documentos devem referenciar `doc_id` e `chunk_id` fornecidos pelo `knowledge_engine` / `document_engine`.
3. **Escalonamento Human-in-the-Loop (HITL):** Quando confiança do `ml_engine`/`ai_engine` ficar abaixo do limiar determinístico configurado pelo Product Lab, ou houver conflito entre regras do `decision_engine`, o resultado deve ser emitido com status `REQUIRES_HUMAN_REVIEW` — nunca aprovado automaticamente.
4. **Cálculos Fora do Prompt:** Operações aritméticas, métricas financeiras, dosagens ou contagens jamais são delegadas ao LLM; o LLM extrai parâmetros estruturados e o `decision_engine` executa o cálculo em Python puro (`Decimal` quando financeiro).

## 3. Alternativas Consideradas

| Alternativa | Prós | Contras | Motivo da Rejeição |
| :--- | :--- | :--- | :--- |
| **Arquitetura "Agentic-only" onde o LLM decide o fluxo e a resposta final** | Menos código de regras explícitas | Imprevisível, não auditável, vulnerável a prompt injection, falha silenciosa em matemática | Inaceitável para FinTech e HealthTech e contrário ao princípio zero vibe coding |

## 4. Consequências

### Positivas
- **Auditabilidade Completa:** Cada decisão final possui trilha determinística explicando qual regra aprovou, rejeitou ou escalou para revisão humana (`trace_id`).
- **Segurança contra Alucinações e Injection:** Mesmo que um texto de usuário tente manipular o LLM, o `decision_engine` aplica invariantes rígidos fora do alcance do prompt.

### Negativas / Riscos e Mitigações
- **Risco:** Aumento inicial na modelagem de regras e contratos explícitos antes de lançar novas features.
  - **Mitigação:** Padronizar contratos base em `contracts/` e revisar cada novo fluxo via Spec do Agente 1 antes do Build.
