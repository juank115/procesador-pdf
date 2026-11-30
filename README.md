# Procesador PDF — Analista IA de Brío

Aplicación de IA para que un analista haga preguntas en lenguaje natural sobre el desempeño de la marca **Brío** y reciba respuestas fundamentadas. La app integra una base de ventas (CSV) con documentos en PDF, Word y Markdown, y usa un LLM generativo real. Cada respuesta separa **hechos comprobados**, **hipótesis**, **información insuficiente** y **contradicciones**, y enlaza el cálculo o fragmento de documento que la respalda.

[![CI](https://github.com/juank115/procesador-pdf/actions/workflows/ci.yml/badge.svg)](https://github.com/juank115/procesador-pdf/actions/workflows/ci.yml)

- **Demostración:** URL pública en Vercel (ver la sección *Despliegue*). También se puede ejecutar localmente con `make dev`.
- **Descripción técnica:** [docs/ARQUITECTURA.md](docs/ARQUITECTURA.md)
- **Evidencia de pruebas:** [docs/evidencia_pruebas.txt](docs/evidencia_pruebas.txt) y el badge de CI
- **Comparación de modelos LLM:** [docs/benchmark_modelos.md](docs/benchmark_modelos.md)

> **Datos mockup.** Los insumos reales de la prueba aún no estaban disponibles. `data/` contiene 5 archivos **sintéticos** generados por [`scripts/generate_sample_data.py`](scripts/generate_sample_data.py) con semilla fija: un CSV de 3.960 registros y 4 documentos (2 PDF, 1 Word y 1 Markdown). Se plantaron inconsistencias de datos y contradicciones entre fuentes a propósito. Para usar los datos reales basta con reemplazar los archivos de `data/` y, si cambian los nombres de columna, ajustar [`backend/app/ingestion/schema.py`](backend/app/ingestion/schema.py).

## Cómo funciona (resumen)

```
Pregunta ─▶ Agente LLM (OpenRouter, tool-calling)
              ├─ comparar_periodos / agregar / tendencia / asociacion_promociones_competencia  → pandas (cálculo exacto)
              ├─ buscar_documentos                                                              → BM25 sobre PDF/DOCX/MD
              └─ reporte_calidad_datos                                                          → limpieza documentada
           ◀─ JSON validado {hechos, hipótesis, insuficiente, contradicciones}
              └─ Verificador: toda cifra de la respuesta debe existir en la evidencia
```

**El LLM no calcula.** Todas las cifras salen de funciones deterministas sobre pandas. Un verificador automático revisa que cada número escrito por el modelo aparezca en algún resultado de herramienta. Si encuentra una cifra inventada, le pide una corrección al modelo; si la cifra persiste, la marca en la interfaz.

## Requisitos

- Python 3.12 (recomendado [uv](https://docs.astral.sh/uv/))
- Node.js 20 o superior
- Una API key **gratuita** de [OpenRouter](https://openrouter.ai/keys). Por defecto solo se usan modelos `:free` y hay un candado que bloquea los modelos pagos (`ALLOW_PAID_MODELS=false`).

## Ejecutar localmente

```bash
git clone https://github.com/juank115/procesador-pdf.git && cd procesador-pdf
cp .env.example .env            # y pega tu OPENROUTER_API_KEY en .env
make install                    # crea .venv (Python 3.12) e instala dependencias Python y Node
make dev                        # backend en :8000 + frontend en http://localhost:5173
```

Sin `make`:

```bash
uv venv -p 3.12 .venv && uv pip install -p .venv -r requirements-dev.txt
.venv/bin/uvicorn backend.app.main:app --port 8000          # terminal 1
cd frontend && npm ci && npm run dev                         # terminal 2
```

Otros comandos: `make data` regenera los insumos mockup y `make bench` compara modelos gratuitos sobre las consultas de referencia.

## Pruebas

```bash
make test        # o: .venv/bin/python -m pytest -v
```

Son 45 pruebas que **no requieren credenciales ni red**: el LLM se sustituye por un doble con respuestas guionadas. Cubren:

| Área | Qué se prueba |
|---|---|
| Ingesta | Duplicados, texto sucio, fechas en formato mixto, ventas netas vacías o negativas, outliers y columnas faltantes |
| Métricas | Variaciones % contra valores calculados a mano, parseo de períodos y errores accionables ante parámetros inválidos |
| Documentos | Parsers de PDF, DOCX y MD con ubicación citable; un archivo dañado no detiene la carga; ranking BM25 |
| Verificador | Formatos numéricos en español, detección de cifras inventadas y de fuentes inexistentes |
| Agente | Flujo de herramientas, reparación ante cifras inventadas, insistencia cuando no usa herramientas, errores de herramienta y JSON inválido |
| API | Health, sources, ask de punta a punta, validación, key faltante (503), límite de uso (429), rate limit y candado de modelos pagos |

GitHub Actions ejecuta las pruebas y el build del frontend en cada push.

## Despliegue (Vercel, plan gratuito)

Todo vive en un solo proyecto. El frontend estático (Vite) se sirve desde `frontend/dist` y la API FastAPI corre como Python Function en `api/index.py` (ver [`vercel.json`](vercel.json)).

```bash
npx vercel login
npx vercel link
npx vercel env add OPENROUTER_API_KEY production   # pega la key cuando la pida
npx vercel deploy --prod
```

La key **solo** vive en las variables de entorno de Vercel o en `.env` local, que está ignorado por git y por `.vercelignore`. Nunca llega al navegador.

## Estructura

```
api/index.py                  entrypoint de Vercel → FastAPI
backend/app/
  config.py                   configuración por variables de entorno (pydantic-settings)
  ingestion/                  CSV (limpieza + reporte de calidad), PDF/DOCX/MD → fragmentos citables
  analytics/                  métricas pandas + catálogo de herramientas para el LLM
  retrieval/bm25.py           búsqueda léxica sobre fragmentos
  llm/                        cliente OpenRouter, agente, prompts, esquema y verificador
  api/routes.py               /api/health, /api/sources, /api/ask
backend/tests/                pytest
frontend/                     React + Vite + TypeScript + Motion (diseño estilo Apple)
scripts/                      generador de datos mockup y benchmark de modelos
data/                         insumos (mockup)
docs/                         arquitectura, benchmark y evidencia de pruebas
```
