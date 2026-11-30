# Procesador PDF — Analista IA de Brío

Aplicación de IA para que un analista haga preguntas en lenguaje natural sobre el desempeño de la marca **Brío** y reciba respuestas fundamentadas. La app integra una base de ventas (CSV) con documentos en PDF, Word y Markdown, y usa un LLM generativo real. Cada respuesta separa **hechos comprobados**, **hipótesis**, **información insuficiente** y **contradicciones**, y enlaza el cálculo o fragmento de documento que la respalda.

[![CI](https://github.com/juank115/procesador-pdf/actions/workflows/ci.yml/badge.svg)](https://github.com/juank115/procesador-pdf/actions/workflows/ci.yml)

- **Demostración:** URL pública en Streamlit Community Cloud (ver *Despliegue*). También se puede ejecutar localmente con `make dev`.
- **Descripción técnica:** [docs/ARQUITECTURA.md](docs/ARQUITECTURA.md)
- **Evidencia de pruebas:** [docs/evidencia_pruebas.txt](docs/evidencia_pruebas.txt) y el badge de CI
- **Comparación de modelos LLM gratuitos:** [docs/benchmark_modelos.md](docs/benchmark_modelos.md)

> **Datos mockup.** Los insumos reales de la prueba aún no estaban disponibles. `data/` contiene 5 archivos **sintéticos** generados por [`scripts/generate_sample_data.py`](scripts/generate_sample_data.py) con semilla fija: un CSV de 3.960 registros y 4 documentos (2 PDF, 1 Word y 1 Markdown). Se plantaron inconsistencias de datos y contradicciones entre fuentes a propósito. Para usar los datos reales basta con reemplazar los archivos de `data/` y, si cambian los nombres de columna, ajustar [`backend/app/ingestion/schema.py`](backend/app/ingestion/schema.py).

## Cómo funciona (resumen)

```
Pregunta ─▶ Agente LLM (OpenRouter, modelos :free, tool-calling)
              ├─ comparar_periodos / agregar / tendencia / asociacion_promociones_competencia  → pandas (cálculo exacto)
              ├─ buscar_documentos                                                              → BM25 sobre PDF/DOCX/MD
              └─ reporte_calidad_datos                                                          → limpieza documentada
           ◀─ JSON validado {hechos, hipótesis, insuficiente, contradicciones}
              └─ Verificador: toda cifra de la respuesta debe existir en la evidencia
```

**El LLM no calcula.** Todas las cifras salen de funciones deterministas sobre pandas. Un verificador automático revisa que cada número escrito por el modelo aparezca en algún resultado de herramienta. Si encuentra una cifra inventada, le pide una corrección al modelo; si la cifra persiste, la marca en la interfaz.

La interfaz (Streamlit, pensada para usuarios no técnicos y con un código de colores: verde comprobado, rojo contradicción, ámbar hipótesis, gris sin evidencia) muestra el **progreso real** del agente: qué cálculo hace y qué busca en los documentos. Las fuentes aparecen con nombre legible ("Reporte comercial", "Cálculo 3") y, al pasar el cursor, muestran la cita o el cálculo. Cada respuesta incluye su evidencia completa, con fórmula, filtros y tabla.

## Requisitos

- Python 3.12 (recomendado [uv](https://docs.astral.sh/uv/))
- Una API key **gratuita** de [OpenRouter](https://openrouter.ai/keys). Por defecto solo se usan modelos `:free` y hay un candado que bloquea los modelos pagos (`ALLOW_PAID_MODELS=false`).

## Ejecutar localmente

```bash
git clone https://github.com/juank115/procesador-pdf.git && cd procesador-pdf
cp .env.example .env            # y pega tu OPENROUTER_API_KEY en .env
make install                    # crea .venv (Python 3.12) e instala dependencias
make dev                        # abre http://localhost:8501
```

Sin `make` ni `uv`:

```bash
python3.12 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
.venv/bin/streamlit run streamlit_app.py
```

Otros comandos: `make data` regenera los insumos mockup y `make bench` compara modelos gratuitos sobre las consultas de referencia.

## Pruebas

```bash
make test        # o: .venv/bin/python -m pytest -v
```

Son 46 pruebas que **no requieren credenciales ni red**: el LLM se sustituye por un doble con respuestas guionadas. Cubren:

| Área | Qué se prueba |
|---|---|
| Ingesta | Duplicados, texto sucio, fechas en formato mixto, ventas netas vacías o negativas, outliers y columnas faltantes |
| Métricas | Variaciones % contra valores calculados a mano, parseo de períodos y errores accionables ante parámetros inválidos |
| Documentos | Parsers de PDF, DOCX y MD con ubicación citable; un archivo dañado no detiene la carga; ranking BM25 |
| Verificador | Formatos numéricos en español, detección de cifras inventadas y de fuentes inexistentes |
| Agente | Flujo de herramientas, reparación ante cifras inventadas, insistencia cuando no usa herramientas, errores de herramienta, JSON inválido y eventos de progreso |
| Configuración | Candado de modelos pagos, key faltante y ausencia de modelos gratuitos |
| Interfaz | `streamlit.testing.AppTest`: portada, flujo completo con respuesta verificada, tarjeta de error con reintento y escape de HTML |

GitHub Actions ejecuta las pruebas en cada push.

## Despliegue (Streamlit Community Cloud, gratis)

1. Entra a [share.streamlit.io](https://share.streamlit.io) con tu cuenta de GitHub y elige **Create app**.
2. Selecciona el repo `juank115/procesador-pdf`, la rama `main` y el archivo `streamlit_app.py`.
3. En **Advanced settings**, elige Python 3.12 y en **Secrets** pega:
   ```toml
   OPENROUTER_API_KEY = "tu-key"
   # Opcional: modelo más rápido para la demo (pago, ~USD 0,003 por consulta) con respaldo gratuito
   OPENROUTER_MODEL = "openai/gpt-5.6-luna"
   OPENROUTER_FALLBACK_MODELS = "nvidia/nemotron-3.5-super-vl:free"
   ALLOW_PAID_MODELS = "true"
   ```
   Sin las tres líneas opcionales, la app usa solo modelos gratuitos.
4. Pulsa **Deploy**. Streamlit expone los secrets de primer nivel como variables de entorno, así que la configuración no cambia.

La key **solo** vive en Secrets o en `.env` local, que está ignorado por git. Nunca se envía al navegador.

## Estructura

```
streamlit_app.py              interfaz (entrada de Streamlit)
ui/                           estilos (CSS propio) y renderizado HTML escapado
.streamlit/config.toml        tema (blanco/negro, sin bordes redondeados)
backend/app/
  config.py                   configuración por variables de entorno (pydantic-settings)
  service.py                  fachada que usa la interfaz: ask(pregunta, on_event)
  ingestion/                  CSV (limpieza + reporte de calidad), PDF/DOCX/MD → fragmentos citables
  analytics/                  métricas pandas + catálogo de herramientas para el LLM
  retrieval/bm25.py           búsqueda léxica sobre fragmentos
  llm/                        cliente OpenRouter, agente, prompts, esquema y verificador
backend/tests/                pytest
scripts/                      generador de datos mockup y benchmark de modelos
data/                         insumos (mockup)
docs/                         arquitectura, benchmark y evidencia de pruebas
```
