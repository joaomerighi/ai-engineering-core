# ADR-001: Adoção de Monólito Modular em Python 3.12 + Pydantic v2 + FastAPI

- **Status:** `Accepted`
- **Data:** `2026-11-28`
- **Autores:** Agente 1 (Arquiteto & Especificador)
- **Motores Impactados:** Todos (`src/ai_core/*`, `contracts/`, `api/`, `control_center/`)

---

## 1. Contexto

O **AI Engineering Core (`Project 0`)** precisa sustentar múltiplos futuros MicroSaaS (`Financial AI Lab`, `Healthcare AI Lab`) mantendo:
- Custo operacional mensal estritamente igual a `$0.00` (cotas gratuitas);
- Alta velocidade de iteração para um time enxuto assistido por multiagentes;
- Fronteiras arquiteturais rígidas que impeçam acoplamento espaguete ("Big Ball of Mud");
- Possibilidade futura de extrair motores específicos (ex.: `document_engine` ou `ai_engine`) para serviços independentes caso haja demanda real de escala.

## 2. Decisão

Adotaremos uma arquitetura de **Monólito Modular** em **Python 3.12**, utilizando **Pydantic v2** para contratos de fronteira e **FastAPI** como camada HTTP única (`src/ai_core/api/`).

As regras estruturais obrigatórias são:
1. **Separação em 8 Motores + Shared Kernel:** Cada motor reside em seu próprio subpacote sob `src/ai_core/<motor>/`.
2. **Comunicação Exclusiva via Contratos (`contracts/`):** Um motor nunca importa módulos internos privados de outro motor. A troca de dados entre motores ocorre exclusivamente através de DTOs Pydantic v2 definidos em `src/ai_core/contracts/` e interfaces públicas catalogadas em `catalog/core-manifest.yaml`.
3. **Governança Transversal Única:** `governance_engine/` é o único componente transversal autorizado a ser injetado nos demais motores para contexto (`app_id`, `tenant_id`, `trace_id`), logging estruturado e checagem de cota.
4. **Sem Chamadas de Rede Internas:** Comunicação intra-Core ocorre em memória (chamadas Python tipadas), com custo de latência e serialização de rede igual a zero.

## 3. Alternativas Consideradas

| Alternativa | Prós | Contras | Motivo da Rejeição |
| :--- | :--- | :--- | :--- |
| **Microsserviços distribuídos desde o início** | Isolamento físico de deploy e linguagens | Overhead operacional, múltiplos containers/secrets, latência de rede, risco de estourar cotas gratuitas de hosting/CI | Complexidade prematura e violação pragmática do orçamento `$0.00` |
| **Scripts/Notebooks isolados por Product Lab** | Rapidez inicial aparente | Duplicação de código, ausência de tipagem/contratos, impossibilidade de auditoria única | Gera "vibe coding" e dívida técnica imediata entre Financial e Healthcare Labs |

## 4. Consequências

### Positivas
- **Zero Overhead de Rede e Infraestrutura:** Um único processo FastAPI e uma única suíte de CI dentro do free tier do GitHub Actions.
- **Refatoração Segura e Rastreável:** Contratos Pydantic v2 garantem validação em tempo de execução e tipagem estática clara.
- **Extração Futura Facilitada:** Como não há estado global compartilhado entre motores (exceto contexto via `governance_engine`) e toda fronteira usa DTOs em `contracts/`, qualquer motor pode virar um serviço separado no futuro trocando apenas o adaptador de chamada.

### Negativas / Riscos e Mitigações
- **Risco:** Desenvolvedores ou agentes importarem atalhos internos entre motores (ex.: `ai_engine` lendo internals do `data_engine`).
  - **Mitigação:** Regras explícitas de dependência em `catalog/core-manifest.yaml`, revisão pelo Agente 3 (Auditor) e futuros testes arquiteturais automatizados de imports.

## 5. Caminho de Migração Futura

Caso um Product Lab atinja escala paga que exija escalar um motor isoladamente (ex.: processamento pesado de PDFs no `document_engine`), basta criar um adaptador HTTP/fila atrás da interface de contrato já definida em `contracts/`, mantendo o restante do monólito intacto.
