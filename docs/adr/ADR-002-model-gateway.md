# ADR-002: Model Gateway Centralizado no `ai_engine`

- **Status:** `Accepted`
- **Data:** `2026-11-28`
- **Autores:** Agente 1 (Arquiteto & Especificador)
- **Motores Impactados:** `ai_engine/`, `governance_engine/`, `contracts/`

---

## 1. Contexto

Os Product Labs dependerão de capacidades de IA generativa (extração semântica, síntese, classificação textual). Sem um ponto único de controle:
- Chamadas diretas a SDKs de provedores (ex.: `google-genai`) espalhadas pelo código impossibilitam controle centralizado de cotas gratuitas (`ADR-004`);
- Testes automatizados acabam dependendo de rede externa ou consomem tokens reais;
- Mudanças de modelo ou provedor quebram múltiplos módulos;
- Prompts ficam hardcoded sem versionamento ou validação estruturada de saída.

## 2. Decisão

Todo acesso a LLMs e modelos de embeddings externos no **AI Engineering Core** deve passar obrigatoriamente por um **Model Gateway** centralizado dentro de `src/ai_core/ai_engine/`.

Regras obrigatórias do Model Gateway:
1. **Egress Único:** É **proibido** importar ou instanciar SDKs de provedores de LLM fora de `src/ai_core/ai_engine/`.
2. **Modo `MOCK` de Primeira Classe:** O Gateway suporta nativamente o provedor `MOCK` (selecionado via `AI_CORE_LLM_MODE=MOCK`), retornando respostas determinísticas, rápidas e aderentes ao schema esperado para desenvolvimento local, CI e testes unitários/Red-Team.
3. **Adaptador `GEMINI_FREE`:** O provedor externo inicial será o Google AI Studio Free Tier, acionado somente quando explicitamente habilitado e após pré-autorização de cota pelo `governance_engine`.
4. **Saída Estruturada Obrigatória:** O Gateway aceita um schema Pydantic v2 alvo e valida a resposta do modelo antes de devolvê-la ao chamador, convertendo falhas de parsing em erros tipados (`contracts/`).
5. **Versionamento e Telemetria:** Toda invocação registra `prompt_id`, `prompt_version`, `provider`, `model_name`, `tokens_in`, `tokens_out`, `latency_ms` e `trace_id` via `governance_engine`.
6. **Resiliência Controlada:** Retries com backoff limitado e timeout estrito para não travar workers nem multiplicar consumo de cota em loops.

## 3. Alternativas Consideradas

| Alternativa | Prós | Contras | Motivo da Rejeição |
| :--- | :--- | :--- | :--- |
| **Chamadas diretas ao SDK em cada motor/app** | Menos código inicial | Sem trava global de cota, difícil mockar no CI, acoplamento alto ao fornecedor | Viola auditabilidade, FinOps (`ADR-004`) e testabilidade |
| **Proxy externo dedicado (ex.: LiteLLM container separado)** | Recursos prontos de roteamento | Exige servidor/container extra, memória e deploy adicional | Adiciona custo e complexidade operacional desnecessária no estágio atual |

## 4. Consequências

### Positivas
- **Testabilidade Totalmente Offline:** 100% da suíte `pytest` roda em milissegundos usando `MOCK`, sem chave de API nem consumo de cota.
- **Proteção de Cota Garantida:** Um único ponto de interceptação garante que nenhuma chamada escape sem `QuotaGuard`.
- **Portabilidade de Provedor:** Trocar ou adicionar um provedor (ex.: modelos locais via Ollama ou outro provedor free tier) exige apenas um novo adapter interno no `ai_engine`.

### Negativas / Riscos e Mitigações
- **Risco:** O `MOCK` divergir do comportamento real do `GEMINI_FREE` (ex.: formatos ou falhas de JSON).
  - **Mitigação:** Manter contratos de erro idênticos entre adapters e executar suítes em `tests/evals/` com fixtures realistas baseadas em respostas reais capturadas e sanitizadas.
