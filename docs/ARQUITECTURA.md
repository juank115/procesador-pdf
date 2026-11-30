# Descripción técnica

## Objetivo

Que un analista pregunte en lenguaje natural por el desempeño de Brío y obtenga respuestas **exactas, trazables y honestas sobre sus límites**. Debe integrar datos de ventas y documentos, y usar un LLM real sin delegarle los cálculos.

## Arquitectura

```
┌──────────────────────────┐      POST /api/ask       ┌──────────────────────────────────────────────┐
│ Frontend (React + Vite)  │ ───────────────────────▶ │ FastAPI (Vercel Python Function)             │
│ diseño estilo Apple      │ ◀─────────────────────── │                                              │
│ respuesta + evidencia    │   JSON estructurado      │  AnalystAgent (bucle de tool-calling)        │
└──────────────────────────┘                          │   │                                          │
                                                      │   ├─▶ OpenRouter (LLM :free con fallback)    │
                                                      │   ├─▶ ToolContext                            │
                                                      │   │     ├─ metrics.py   (pandas)   → C1, C2… │
                                                      │   │     ├─ bm25.py      (documentos) → D1… │
                                                      │   │     └─ calidad de datos         → Q1    │
                                                      │   └─▶ guardrails.py (verificación)          │
                                                      │                                              │
                                                      │  KnowledgeBase (se carga 1 vez por proceso)  │
                                                      │   ├─ csv_loader.py → DataFrame limpio        │
                                                      │   └─ documents.py  → fragmentos citables     │
                                                      └──────────────────────────────────────────────┘
```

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
| **Modelo por defecto `nvidia/nemotron-3.5-super-vl:free`** | Nemotron Ultra, Gemma 4 | Medido con `scripts/benchmark_models.py`: 11/11 en la rúbrica de las consultas de referencia, entre 7 y 37 s. Nemotron Ultra fue igual de preciso pero hasta 6 veces más lento, y Gemma estaba saturado. Ver `docs/benchmark_modelos.md`. |
| **Candado de modelos pagos** | — | Si se configura un modelo sin `:free`, el cliente lo descarta salvo que `ALLOW_PAID_MODELS=true`. Evita gastos accidentales. |
| **Verificador numérico posterior** | Confiar en el prompt | El prompt reduce las alucinaciones pero no las elimina. El verificador las detecta. |
| **FastAPI + React en un proyecto Vercel** | Streamlit | Permite una interfaz cuidada (hoja de evidencia arrastrable, chips de fuentes, verificación visible) y separa API e interfaz para poder probarlas. Streamlit no funciona en serverless. |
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

Sigue la skill *apple-design* (destilada de WWDC *Designing Fluid Interfaces*):

- Fuente del sistema, con tracking negativo en titulares e interlineado ajustado según el tamaño.
- Barra superior y barra de pregunta con material translúcido (`backdrop-filter`). Bajo el header hay un *scroll edge* en lugar de un borde.
- Feedback inmediato al presionar (`scale(0.97)` en 100 ms).
- Springs críticamente amortiguados (`bounce: 0`) por defecto.
- Hoja de evidencia arrastrable 1:1 desde el asa, con proyección de momentum (`project(v, 0.998)`) para decidir si se cierra, y *rubber-band* hacia arriba.
- La hoja se abre anclada a la fuente citada: un clic en `C1` lleva a ese cálculo.
- Modo claro y oscuro automático. Respeta `prefers-reduced-motion`, `prefers-reduced-transparency` y `prefers-contrast`.

## Seguridad y confiabilidad

- La API key solo se lee de variables de entorno o de `.env`, que está ignorado por git y Vercel. Nunca llega al frontend.
- Validación de entrada (longitud máxima), rate limit por IP, timeouts y reintentos ante respuestas vacías del proveedor.
- Los errores del LLM se traducen a códigos HTTP con mensajes claros: 429 por límite, 503 por key inválida o faltante, 504 por timeout. La interfaz ofrece "Reintentar".
- Un documento dañado no detiene la carga: se registra y se informa.

## Limitaciones conocidas

- **Latencia:** con modelos gratuitos una consulta compleja tarda entre 10 y 60 s, y a veces más si el proveedor está saturado. No hay *streaming* de pasos intermedios.
- **Disponibilidad:** los modelos `:free` tienen límites de uso compartidos y pueden devolver 429 en horas pico. El fallback lo mitiga, pero no lo elimina.
- **Verificador numérico:** comprueba que una cifra *exista* en la evidencia, no que esté usada en el contexto correcto. Por ejemplo, no detecta si el modelo atribuye a Sur un valor que en realidad es de Centro. Las fuentes enlazadas permiten revisarlo a mano.
- **BM25 es léxico:** sinónimos lejanos ("desabastecimiento" frente a "quiebre de stock") pueden no recuperarse. El modelo hace varias búsquedas para compensar.
- **Rate limit en memoria:** en serverless es por instancia, así que sirve como protección básica, no como control estricto.
- **Causalidad:** la app solo ofrece análisis de asociación. Declarar causalidad requeriría diseño experimental o cuasi-experimental, que no se implementó.
- **Datos:** son mockup. Con los insumos reales podría cambiar el esquema (solo hay que ajustar `schema.py`) y algunas reglas de limpieza, como el umbral de outliers.
