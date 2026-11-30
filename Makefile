.PHONY: install data dev backend frontend test build bench

install:  ## Instala dependencias (Python 3.12 con uv + Node)
	uv venv -p 3.12 .venv && uv pip install -p .venv -r requirements-dev.txt
	cd frontend && npm ci

data:  ## Regenera los insumos mockup en data/
	.venv/bin/python scripts/generate_sample_data.py

backend:
	.venv/bin/uvicorn backend.app.main:app --reload --port 8000

frontend:
	cd frontend && npm run dev

dev:  ## Backend (:8000) + frontend (:5173)
	$(MAKE) -j2 backend frontend

test:  ## Pruebas automatizadas (no llaman al LLM real)
	.venv/bin/python -m pytest -v

build:
	cd frontend && npm run build

bench:  ## Compara modelos gratuitos sobre las consultas de referencia
	.venv/bin/python scripts/benchmark_models.py
