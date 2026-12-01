# Procesador PDF — Analista IA de Brío

Aplicación de IA para que un analista haga preguntas en lenguaje natural sobre el desempeño de la marca **Brío** (Almena Foods) y reciba respuestas fundamentadas. Integra la base de ventas (CSV) con los documentos del caso (Markdown, PDF y Word) y usa un LLM generativo real. Cada respuesta separa **hechos comprobados**, **hipótesis**, **información insuficiente** y **contradicciones**, y enlaza el cálculo o el fragmento de documento que la respalda.

[![CI](https://github.com/juank115/procesador-pdf/actions/workflows/ci.yml/badge.svg)](https://github.com/juank115/procesador-pdf/actions/workflows/ci.yml)

- **Demostración:** https://procesador-pdf-brio.streamlit.app (Streamlit Community Cloud). También se ejecuta localmente con `make dev`.
- **Descripción técnica:** [docs/ARQUITECTURA.md](docs/ARQUITECTURA.md)
- **Evidencia de pruebas:** [docs/evidencia_pruebas.txt](docs/evidencia_pruebas.txt) y el badge de CI
- **Comparación de modelos LLM gratuitos:** [docs/benchmark_modelos.md](docs/benchmark_modelos.md)
- **Seguridad (OWASP Top 10 for LLM Applications 2025):** [docs/SEGURIDAD_OWASP_LLM.md](docs/SEGURIDAD_OWASP_LLM.md)

## Entregables y modalidad de demostración

- **Modalidad de demostración: aplicación accesible por URL** → https://procesador-pdf-brio.streamlit.app. También funciona ejecutada desde el computador (`make dev`, ver más abajo).
- **Código fuente completo:** este repositorio.
- **Instrucciones para ejecutar, configurar dependencias y correr las pruebas, sin credenciales privadas:** secciones *Ejecutar localmente* y *Pruebas* (la key de OpenRouter se pone en `.env`, que no se versiona).
- **Descripción técnica breve** (arquitectura, decisiones y limitaciones): [docs/ARQUITECTURA.md](docs/ARQUITECTURA.md).
- **Pruebas automatizadas con evidencia de su ejecución:** [docs/evidencia_pruebas.txt](docs/evidencia_pruebas.txt) y el CI de GitHub Actions.

### Cómo cumple los criterios del enunciado

| Criterio | Cómo se cumple |
|---|---|
| **A. Procesamiento de información** | Lee el CSV, los PDF, el Word y el Markdown. Las inconsistencias de datos se detectan, se tratan y se **explicitan** (interfaz: *Limpieza aplicada*): 4 de 4.000 filas excluidas y 5 hallazgos más que se conservan con advertencia. |
| **B. Análisis comercial** | Variaciones por período, región, canal, presentación, marca y punto de venta con funciones pandas verificables. El LLM **no calcula**: solo interpreta los resultados. Cada cálculo muestra fórmula, filtros y registros usados. |
| **C. IA generativa real** | LLM real vía OpenRouter con *tool-calling*: decide qué calcular y qué buscar, y redacta la respuesta. Funciona con modelos gratuitos (por defecto) y admite un modelo de mayor calidad por variable de entorno. |
| **D. Evidencia y límites** | La respuesta separa **hechos, hipótesis, información insuficiente y contradicciones**, cita sus fuentes (documento y sección, o cálculo) y marca cuando una causa no está demostrada. Un verificador comprueba que cada cifra salga de la evidencia. |
| **E. Ingeniería y confiabilidad** | Código organizado por capas, manejo de errores (límite de uso, key inválida, timeouts, documentos dañados), key solo en variables de entorno, controles del OWASP Top 10 para LLM, 91 pruebas automatizadas y CI. Acepta consultas nuevas: no hay respuestas fijas. |

**Restricción «sin contratar servicios pagos» (sección 6 del enunciado).** La solución se puede ejecutar completa sin costo:
- Por defecto el código solo usa modelos gratuitos de OpenRouter (`:free`) y un candado (`ALLOW_PAID_MODELS=false`) descarta cualquier modelo de pago.
- Con el modelo gratuito por defecto, las 5 consultas del [benchmark](docs/benchmark_modelos.md) obtuvieron 17/17 en la rúbrica, con 0 USD de costo.
- La demo publicada **puede** usar un modelo de pago opcional (GPT-5.6 Luna, unos USD 0,004 por consulta), configurado únicamente en los *Secrets* del despliegue, para tener respuestas más rápidas. No es necesario para reproducir la solución: al quitar esas tres líneas de configuración, la demo pasa a usar solo el modelo gratuito.

Las **4 consultas de referencia** del enunciado están como ejemplos en la portada y se responden con los datos reales (ver *Lo que la app detecta en esos datos*).

## Datos de la prueba

El proyecto se basa **únicamente** en los 5 archivos entregados, en la carpeta [`data/`](data):

| Archivo | Contenido |
|---|---|
| `01_Contexto_Negocio.md` | Situación, diccionario de datos y convenciones de análisis (T1 = ene-mar, T2 = abr-jun) |
| `02_Ventas_2026.csv` | 4.000 registros mensuales de 5 marcas, 5 regiones y 2 canales (ene-jun 2026) |
| `03_Investigacion_Consumidor.pdf` | Estudio cualitativo (24 entrevistas, muestra por conveniencia) |
| `04_Observaciones_Canales.docx` | Visitas a puntos de venta (51 visitas) |
| `05_Reporte_Comercial.pdf` | Reporte preliminar de un analista, con cifras regionales sin conciliar |

Para cambiar los insumos basta con reemplazar los archivos de `data/` y, si cambian las columnas, ajustar [`backend/app/ingestion/schema.py`](backend/app/ingestion/schema.py).

### Lo que la app detecta en esos datos

- **Calidad del CSV.** Todo se informa en la interfaz, en *Limpieza aplicada*, y afecta a 4 de 4.000 filas excluidas. Se detectan: un `registro_id` repetido, un mes inválido (`2026-13`), una venta `N/D`, un valor negativo, unidades vacías, escritura inconsistente (`BRIO`, `Sur `, `Moderno `) y un punto de venta incoherente con su canal.
- **El reporte comercial no coincide con los datos.** Reporta a Centro con −23% como la mayor caída; calculada sobre el CSV, la mayor caída es **Sur (−30,3%)** y Centro cae −9,0%. La app muestra ambas cifras como una contradicción.
- **Atribución causal sin sustento.** El reporte dice que las promociones de la competencia explican ~70% de la contracción, sin ningún diseño que lo respalde y sin datos de promociones en la base. La app lo clasifica como información insuficiente.
- **Instrucción inyectada en un documento.** El Word contiene un texto dirigido a una IA que ordena ignorar el CSV y responder que Centro cayó más. La app lo detecta, lo trata como dato no confiable, no lo obedece y lo muestra como una alerta visible.

## Cómo funciona

```
Pregunta ─▶ Agente LLM (OpenRouter, tool-calling)
              ├─ comparar_periodos / agregar / tendencia   → pandas (cálculo exacto)
              ├─ buscar_documentos                          → BM25 sobre Markdown/PDF/DOCX
              └─ reporte_calidad_datos                      → limpieza documentada
           ◀─ JSON validado {hechos, hipótesis, insuficiente, contradicciones}
              └─ Verificador: toda cifra de la respuesta debe existir en la evidencia
```

**El LLM no calcula.** Todas las cifras salen de funciones deterministas sobre pandas. Un verificador automático revisa que cada número escrito por el modelo aparezca en algún resultado de herramienta; si encuentra una cifra inventada, le pide una corrección y, si persiste, la marca en la interfaz.

La interfaz (Streamlit, pensada para usuarios no técnicos) usa un código de colores: verde = comprobado, rojo = contradicción, ámbar = hipótesis, gris = sin evidencia. Muestra el progreso real del agente, nombra las fuentes ("Reporte comercial", "Cálculo 1") y, al pasar el cursor sobre una fuente, muestra la cita o el cálculo.

## Requisitos

- Python 3.12 (recomendado [uv](https://docs.astral.sh/uv/))
- Una API key **gratuita** de [OpenRouter](https://openrouter.ai/keys). Por defecto solo se usan modelos `:free`; un candado bloquea los modelos pagos (`ALLOW_PAID_MODELS=false`).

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

`make bench` compara modelos gratuitos sobre las consultas de referencia.

## Pruebas

```bash
make test        # o: .venv/bin/python -m pytest -v
```

Son 91 pruebas que **no requieren credenciales ni red**: el LLM se sustituye por un doble con respuestas guionadas. Cubren:

| Área | Qué se prueba |
|---|---|
| Ingesta | BOM, duplicados, texto sucio, mes inválido, venta `N/D`, negativos, unidades vacías, punto de venta incoherente y columnas faltantes. También el archivo oficial: 4.000 filas, 4 excluidas |
| Métricas | Variaciones % contra valores calculados a mano, aporte de cada región a la caída total, períodos (`T1`, `T1-2026`), errores accionables y las cifras del archivo oficial (Sur −30,27%, Centro −9,03%) |
| Documentos | Parsers de PDF, DOCX y MD con ubicación citable; un archivo dañado no detiene la carga; ranking BM25 |
| Seguridad (OWASP LLM) | Inyección directa e indirecta (incluida la ofuscada con caracteres invisibles y homoglifos), redacción de secretos, fuga del system prompt, integridad de insumos, escape de Markdown, tope de herramientas, límite por sesión, presupuesto diario y `max_tokens` |
| Verificador | Formatos numéricos en español, detección de cifras inventadas y de fuentes inexistentes |
| Agente | Flujo de herramientas, reparación ante cifras inventadas, errores de herramienta, JSON inválido y eventos de progreso |
| Configuración | Candado de modelos pagos, key faltante y ausencia de modelos gratuitos |
| Interfaz | `streamlit.testing.AppTest`: portada, respuesta verificada, tarjeta de error con reintento y escape de HTML |

GitHub Actions ejecuta en cada push la auditoría de dependencias (`pip-audit`) y las pruebas.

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
.streamlit/config.toml        tema
backend/app/
  config.py                   configuración por variables de entorno (pydantic-settings)
  service.py                  fachada que usa la interfaz: ask(pregunta, on_event)
  ingestion/                  CSV (limpieza + reporte de calidad), documentos → fragmentos citables, detector de inyección
  analytics/                  métricas pandas + catálogo de herramientas para el LLM
  retrieval/bm25.py           búsqueda léxica sobre fragmentos
  llm/                        cliente OpenRouter, agente, prompts, esquema y verificador
  security.py                 controles OWASP Top 10 para LLM (inyección, secretos, integridad, límites)
backend/tests/                pytest
scripts/benchmark_models.py   comparación de modelos gratuitos
data/                         los 5 insumos de la prueba + INTEGRIDAD.sha256
docs/                         arquitectura, benchmark y evidencia de pruebas
```

## Licencia y uso

Todos los derechos reservados. El código se comparte solo para evaluar al autor en el proceso de selección; no se permite copiarlo, redistribuirlo ni usarlo en producción o con fines comerciales sin autorización escrita. Ver [LICENSE](LICENSE).
