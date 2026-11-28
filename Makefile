PYTHON ?= python3.12
VENV := .venv
VENV_BIN := $(VENV)/bin

.PHONY: setup lint test run

setup:
	@command -v $(PYTHON) >/dev/null 2>&1 || { echo "Aviso: $(PYTHON) não encontrado, usando python3"; }
	@PY_EXEC=$$(command -v $(PYTHON) || command -v python3); \
	$$PY_EXEC -m venv $(VENV) && \
	$(VENV_BIN)/pip install --upgrade pip && \
	$(VENV_BIN)/pip install -e ".[dev]"

lint:
	@RUFF=$$(command -v $(VENV_BIN)/ruff || command -v ruff); \
	$$RUFF check . && $$RUFF format --check .

test:
	@PYTEST=$$(command -v $(VENV_BIN)/pytest || command -v pytest); \
	AI_CORE_ENV=test AI_CORE_LLM_MODE=MOCK $$PYTEST

run:
	@UVICORN=$$(command -v $(VENV_BIN)/uvicorn || command -v uvicorn); \
	echo "Iniciando API em modo MOCK (implementação de ai_core.api.app prevista após Issue #01)..."; \
	AI_CORE_ENV=local AI_CORE_LLM_MODE=MOCK $$UVICORN ai_core.api.app:app --reload --host 0.0.0.0 --port 8000
