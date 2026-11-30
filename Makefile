.PHONY: install data dev test bench

install:  ## Crea .venv (Python 3.12) e instala dependencias
	uv venv -p 3.12 .venv && uv pip install -p .venv -r requirements-dev.txt

data:  ## Regenera los insumos mockup en data/
	.venv/bin/python scripts/generate_sample_data.py

dev:  ## Abre la app en http://localhost:8501
	.venv/bin/streamlit run streamlit_app.py

test:  ## Pruebas automatizadas (no llaman al LLM real)
	.venv/bin/python -m pytest -v

bench:  ## Compara modelos gratuitos sobre las consultas de referencia
	.venv/bin/python scripts/benchmark_models.py
