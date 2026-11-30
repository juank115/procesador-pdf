# Descripción técnica

## Objetivo

Que un analista pregunte en lenguaje natural por el desempeño de Brío y obtenga respuestas **exactas, trazables y honestas sobre sus límites**. Debe integrar datos de ventas y documentos, y usar un LLM real sin delegarle los cálculos.

## Arquitectura

```
┌───────────────────────────────────┐   ask(pregunta, on_event)   ┌──────────────────────────────────────────┐
│ Streamlit (streamlit_app.py)      │ ──────────────────────────▶ │ backend/app/service.py                   │
│  · estilo editorial (styles.css)  │ ◀── eventos de progreso ─── │  AnalystAgent (bucle de tool-calling)    │
│  · tarjeta de respuesta + chips   │ ◀── respuesta + evidencia ─ │   ├─▶ OpenRouter (LLM :free + fallback)  │
│  · evidencia (fórmula + tablas)   │                             │   ├─▶ ToolContext                        │
│  · sidebar: calidad de datos      │                             │   │     ├─ metrics.py (pandas)  → C1…   │
└───────────────────────────────────┘                             │   │     ├─ bm25.py (documentos) → D1…   │
                                                                  │   │     └─ calidad de datos     → Q1    │
                                                                  │   └─▶ guardrails.py (verificación)      │
                                                                  │  KnowledgeBase (cacheada por proceso)    │
                                                                  │   ├─ csv_loader.py → DataFrame limpio    │
                                                                  │   └─ documents.py  → fragmentos citables │
                                                                  └──────────────────────────────────────────┘
```

Todo corre en un solo proceso Python. La interfaz solo conoce `service.ask()`, que también es el punto que las pruebas sustituyen.

### Flujo de una pregunta

1. **Contexto.** El agente recibe la pregunta y un *system prompt* con el resumen de los datos: períodos, regiones, canales, métricas y documentos disponibles. Así el modelo usa valores válidos sin adivinar.
2. **Herramientas.** El LLM decide qué herramientas llamar:
   - `comparar_periodos`, `agregar`, `tendencia`: métricas exactas en pandas. Devuelven valores, **fórmula**, filtros y registros usados.
   - `asociacion_promociones_competencia`: relación por región entre la frecuencia de promociones y la variación de ventas, más una comparación de semanas con y sin promo dentro de cada región. La herramienta **declara explícitamente sus limitaciones**: es observacional, n=5 regiones y tiene variables de confusión.
   - `buscar_documentos`: BM25 sobre fragmentos con archivo y página o sección.
   - `reporte_calidad_datos`: inconsistencias encontradas y cómo se trataron.

   Cada resultado recibe un id citable (`C1`, `D7`, `Q1`). Si los parámetros son inválidos, la herramienta devuelve un error accionable (por ejemplo, la lista de valores válidos) y el modelo se corrige.
3. **Respuesta estructurada.** El modelo responde con un JSON validado por Pydantic: `resumen`, `hechos[]`, `hipotesis[]` (con evidencia a favor y en contra), `informacion_insuficiente[]`, `contradicciones[]` y `nivel_confianza`.
4. **Verificación automática:**
   - Se extraen todas las cifras del texto, en formatos como `265.311.750`, `-23,1%` o `265,3 millones`, y se comprueba que existan en la evidencia generada, con tolerancia de redondeo.
   - Si hay cifras no verificadas, se le pide **una** corrección al modelo. Si persisten, la respuesta se devuelve **marcada** como "cifras sin verificar"; no se ocultan.
   - Las fuentes citadas que no existen se eliminan y se reportan.
5. **Salvaguardas del bucle.** Si el modelo responde sin usar herramientas, se le insiste una vez. Si no devuelve JSON válido, se le pide una vez más. Hay un número máximo de pasos y al final se fuerza la respuesta.

## Decisiones principales

| Decisión | Alternativas consideradas | Por qué |
|---|---|---|
| **Tool-calling con funciones pandas** | Text-to-SQL/pandas generado por el LLM | Los cálculos son deterministas, testeables y auditables. El LLM no puede escribir código arbitrario ni equivocarse en aritmética (criterio B). |
| **BM25 para documentos** | Embeddings + base vectorial | El corpus es pequeño. BM25 es determinista y explicable, no descarga modelos, no tiene costo y cabe en el límite de tamaño de una función serverless. Con un corpus grande se cambiaría por búsqueda híbrida. |
| **OpenRouter con modelos `:free` y fallback** | Gemini free, Ollama local | Una sola API compatible con OpenAI da acceso a varios modelos gratuitos. Si uno se satura (429), OpenRouter pasa al siguiente. El modelo es configurable por variable de entorno. |
| **Modelo: gratis por defecto, GPT-5.6 Luna en la demo** | Nemotron Ultra, Gemma 4, GPT-6 Luna | Medido con `scripts/benchmark_models.py` (ver `docs/benchmark_modelos.md`). Con los valores por defecto del código la app funciona 100% gratis con `nvidia/nemotron-3.5-super-vl:free`, que obtuvo 11/11 en la rúbrica con 7 a 46 s por consulta. En la demo publicada se activa `openai/gpt-5.6-luna` mediante variables de entorno: también 11/11, pero 5 a 25 s por consulta, a unos USD 0,003 cada una. Si falla, se usa el modelo gratuito como respaldo. |
| **Candado de modelos pagos** | — | Si se configura un modelo sin `:free`, el cliente lo descarta salvo que `ALLOW_PAID_MODELS=true`. Evita gastos accidentales. |
| **Verificador numérico posterior** | Confiar en el prompt | El prompt reduce las alucinaciones pero no las elimina. El verificador las detecta. |
| **Streamlit con CSS propio (estilo editorial)** | FastAPI + React (se construyó una primera versión) | Un solo lenguaje y un solo proceso. Hay menos piezas que mantener y es más fácil de explicar y reproducir, que es lo que pide la prueba ("sencilla, reproducible y confiable"). El estilo se logra con CSS sobre los componentes de Streamlit y HTML propio, siempre escapado. Se pierden las interacciones con física real (springs, arrastre con momentum), que requieren JavaScript. |
| **Datos mockup reproducibles** | PDFs públicos de internet | Ningún documento público trata de Brío. Los datos generados con semilla fija permiten plantar inconsistencias y contradicciones conocidas, y así **probar** que la app las detecta. |

## Tratamiento de inconsistencias de datos

Lo implementa `backend/app/ingestion/csv_loader.py`. Cada tratamiento se informa en `/api/sources` y en la herramienta `reporte_calidad_datos`:

| Problema (mockup) | Filas | Tratamiento |
|---|---|---|
| Duplicados exactos | 60 | Se conserva una copia |
| Región o marca con mayúsculas, tildes o espacios distintos | 137 | Normalización al valor canónico |
| Fechas `dd/mm/aaaa` | 60 | Parseo explícito |
| Ventas netas vacías | 25 | Se recalculan: `brutas × (1 − descuento)` |
| Ventas netas negativas | 8 | Se excluyen (no hay campo de devoluciones) |
| Unidades más de 10 veces la mediana del SKU y canal | 3 | Se excluyen por probable error de digitación |

## Diseño de la interfaz

El lenguaje visual es editorial y está inspirado en dirtyhands.space. Todo el CSS es propio; las tipografías comerciales del sitio (CoFo) se reemplazaron por equivalentes libres de Google Fonts (*Instrument Serif* e *Inter Tight*).

- **Blanco y negro puros** con reglas grises de 1 px (`#d9d9d9`) a modo de papel rayado, numeración `01/02` en gris, cajas con borde negro y sin sombras ni esquinas redondeadas. El rosa `#ff0050` se reserva para contradicciones y alertas.
- **Wordmark gigante** "ANALISTA BRÍO" en serif condensada, dimensionado con unidades de contenedor (`cqw`) para llenar el ancho. Se revela letra por letra.
- **Mosaicos gris cálido** con los 4 indicadores clave, calculados con las mismas funciones pandas que usa el agente. Entran desplegándose en 3D, se curvan al pasar el cursor y se doblan como papel al salir de la pantalla con scroll (`animation-timeline: view()`, CSS puro).
- **Líneas en escalera** que se dibujan con el scroll; las sugerencias son filas numeradas con "↗" que se desplazan al pasar el cursor.
- Preguntas en serif grande y respuestas en secciones numeradas (hechos, contradicciones, hipótesis, información insuficiente) con ítems `01, 02…`.
- Fuentes como enlaces subrayados con "↗" que abren un popover anclado, con la cita o el cálculo.
- **Progreso real** del agente con `st.status`.
- Logo de Quala como marca de agua de fondo, grande y translúcida (7% de opacidad), sin interferir con la lectura.
- Respeta `prefers-reduced-motion` (desactiva animaciones) y `prefers-reduced-transparency`. Las animaciones de scroll son mejora progresiva: en navegadores sin soporte, el contenido se ve estático.

## Seguridad y confiabilidad

- La API key solo se lee de variables de entorno (Secrets de Streamlit Cloud) o de `.env`, que está ignorado por git. Nunca se envía al navegador.
- Validación de entrada (longitud mínima y máxima), timeouts y reintentos ante respuestas vacías del proveedor.
- Los errores del LLM (límite de uso, key inválida o faltante, timeout) se muestran con mensajes claros y un botón "Reintentar".
- Todo el texto que produce el LLM o que viene de los documentos se escapa antes de insertarlo como HTML (hay una prueba específica).
- Un documento dañado no detiene la carga: se registra y se informa.

## Limitaciones conocidas

- **Latencia:** con modelos gratuitos una consulta compleja tarda entre 10 y 60 s, y a veces más si el proveedor está saturado. Se muestran los pasos en vivo, pero el texto de la respuesta no llega por *streaming*.
- **Disponibilidad:** los modelos `:free` tienen límites de uso compartidos y pueden devolver 429 en horas pico. El fallback lo mitiga, pero no lo elimina.
- **Verificador numérico:** comprueba que una cifra *exista* en la evidencia, no que esté usada en el contexto correcto. Por ejemplo, no detecta si el modelo atribuye a Sur un valor que en realidad es de Centro. Las fuentes enlazadas permiten revisarlo a mano.
- **BM25 es léxico:** sinónimos lejanos ("desabastecimiento" frente a "quiebre de stock") pueden no recuperarse. El modelo hace varias búsquedas para compensar.
- **Sin límite de uso por usuario:** en una URL pública cualquiera puede consumir la cuota gratuita de la key. Para producción habría que agregar autenticación o rate limiting.
- **Interacciones de Streamlit:** cada interacción vuelve a ejecutar el script y el historial vive en la sesión del navegador; se pierde al recargar.
- **Causalidad:** la app solo ofrece análisis de asociación. Declarar causalidad requeriría diseño experimental o cuasi-experimental, que no se implementó.
- **Datos:** son mockup. Con los insumos reales podría cambiar el esquema (solo hay que ajustar `schema.py`) y algunas reglas de limpieza, como el umbral de outliers.
