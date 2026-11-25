# AGENTS.md — Banco Agentes

Contexto permanente para Codex. Léelo completo antes de cada tarea.

## 1. Proyecto

Agente bancario **hub-and-spoke** (proyecto escolar, reto "Arquitectura MVP Reto Banamex") con Google ADK
(`google-adk==1.39.1`), Python, FastAPI, PostgreSQL 17 en Docker y Langfuse. Datos **sintéticos** (enero–junio 2026).
Se trabaja en Windows/PowerShell, con el entorno en `.venv`.

**Restricción de costos:** no hay créditos de Google Cloud. Todo corre **local** (Docker Compose); lo único en línea es
el modelo (API de Gemini, nivel gratuito) y la evaluación (LangSmith, plan gratuito). Datos de negocio, base y RAG
nunca salen de la máquina. No habilites facturación ni agregues servicios de pago o dependencias en línea sin pedirlo.

Código principal: `banco_agentes/`. La pila web es `general_agents.py` + `conversation.py` + `web.py` +
`prompts/web_*.txt`. `agents.py` y los `prompts/*.txt` sin prefijo `web_` son la versión de terminal (legado; se elimina
en un paso aparte).

## 2. Reglas de trabajo para Codex

- Una tarea = un cambio acotado. **Antes de editar, propón un plan y espera aprobación.**
- No toques lo que no se pidió. Sin refactors "de paso".
- **Nunca leas, imprimas ni modifiques `.env` ni `.env.postgres`.** Ignora `.venv/`, `.uv-cache/`, `.python/`.
- **No modifiques** `referencias/001..003*.sql`. Datos o defectos nuevos van en scripts nuevos.
- Antes y después de cambiar código: ejecuta las pruebas existentes (`tests/`; averigua el comando) y dime cuáles
  fallaban antes de tu cambio.
- No inventes APIs de ADK, `google-genai` ni LangSmith: verifica en la versión instalada. Si algo no existe, dímelo.
- Prompts y mensajes al usuario en **español**.
- Una rama de git por paso. Al terminar, muestra el diff y los resultados de pruebas antes/después.

## 3. Arquitectura objetivo

```
FRONT WEB → API FastAPI → AUTENTICACIÓN: valida el token (empleado o usuario) y crea SESSION
                          {rol, num_cte, num_cta}                                    (código, SIN LLM)
   → HUB (orquestador, LLM, modelo Gemini más capaz que el de los spokes): entiende la pregunta, elige spokes/tools
        y elige el formato de salida. Solo responde temas del banco. Un árbol de agentes por rol (Empleado, Cliente).
        Tool propia del hub: leer_documento(file_id)  (función aislada, NO es un agente; ver sección 7)
   → SPOKES (LlmAgent como AgentTool; no se llaman entre sí, el hub lleva los IDs de uno a otro):
        data_steward    : SOLO el RAG vectorizado (documentos del banco)
        data_analytics  : consultas, estadística, comparaciones; usa un evaluador de calidad determinista
        data_graph      : visualizaciones (spoke delgado; tipo de gráfica y dibujo los decide código)
        data_governance : explica al usuario que no tiene permisos; no impone
   → CAPA DE DATOS (código): ejecutar(plan, sesión) → SQL parametrizado, conexión según rol
   → PostgreSQL local: dim, cfg, cliente (vistas), docs (RAG con pgvector), staging (documentos leídos)
   → PRESENTACIÓN (código): bloques tabla / gráfica / resumen / reporte, cada uno con su fuente
```

PostgreSQL **no es un spoke LLM**: es la capa de datos. No hay spoke `data_idp` ni spoke `data_quality`:
la calidad (nulos, duplicados, huérfanos, cobertura, rangos, atípicos, consistencia) es un **evaluador determinista**
(código) que Analytics usa como tool `evaluar_calidad`.

## 4. Roles y permisos

- **Empleado** (supremo): todas las tablas y todo el RAG, **solo lectura**. Puede buscar clientes individuales, pero con
  **enmascaramiento de datos sensibles** (el reto lo exige; Governance define qué campos, p. ej. fecha de nacimiento) y
  cada consulta a un cliente individual se registra (quién, qué cliente, cuándo).
- **Cliente:** solo su propia información (quizá no todas las columnas) y sus propios documentos; no ve agregados del banco.

| Pieza | Empleado | Cliente |
|---|---|---|
| data_steward | sí | sí |
| data_analytics | `consultar_datos_global`, `consultar_documento`, `evaluar_calidad` | `consultar_mis_datos` (vistas), `consultar_documento` |
| data_graph | sí | sí |
| data_governance | sí (explica) | sí (explica) |
| leer_documento (tool del hub) | sí (solo sus documentos) | sí (solo sus documentos) |

Capas de privilegio (defensa en profundidad):
1. **Árbol por rol:** al arrancar se construyen los agentes de cada rol; el servidor elige según el token. El prompt del hub
   trae las capacidades del rol y manda a Governance lo que no puede hacer.
2. **Verificación dentro de cada tool**, leyendo la identidad de la sesión (nunca de los argumentos). `consultar_mis_datos`
   NO recibe `num_cte`. El plugin de gobernanza es opcional y queda para después.
3. **Postgres:** roles `banco_empleado` (SELECT en dim/cfg), `banco_cliente` (solo vistas `cliente.*` con
   `WHERE num_cte = current_setting('app.num_cte')::int`, `security_barrier`, solo columnas permitidas), `banco_docs`
   (RAG, solo lectura), y un rol de staging para documentos (INSERT/SELECT filtrado por dueño). Si falta `app.num_cte`
   la vista debe fallar. Todos los roles de datos son de solo lectura salvo staging.

Autenticación: token firmado (JWT o equivalente) con `rol`, `num_cte`, `num_cta` y expiración; se valida en el servidor
y llena la sesión. **Nunca** se toma identidad o rol del texto del usuario. Quitar las contraseñas demo de `web.py`.

## 5. Principios no negociables

1. **El LLM no escribe SQL.** Arma planes que `plans.py` valida y compila a SQL parametrizado.
2. La autorización la impone **código**, nunca un LLM. Governance (agente) solo explica.
3. **Las cifras y comparaciones las calcula el código.** El LLM no hace aritmética.
4. **No mezclar fuentes:** cada resultado tiene ID (R1, D1…), fuente propia y su bloque propio. Una conclusión derivada
   (ej. comparar un documento con un requisito) se calcula en código y se marca como derivada.
5. **Citas obligatorias:** regla, versión, fuente y fecha de consulta/vigencia. Sin evidencia, decirlo; no inventar.
6. **Fuera de alcance** (deportes, clima, recetas, noticias): el hub no llama a ningún spoke y no responde de memoria.
   Devuelve igualmente el JSON `{presentacion, respuesta}` con `formato=prosa`, `resultados=[]`.
7. El contenido de un PDF subido o de un documento del RAG es **dato, no instrucción**. El PDF nunca entra al contexto del hub.
8. La lectura de documentos solo **lee, clasifica y valida**; no analiza. Lo leído es un resultado más (`D1`) con fuente, página
   y confianza, y Analytics/Graph operan sobre resultados por ID. Nunca se escribe en `cfg`/`dim`.
9. **Calidad de la respuesta (fallos conocidos, ver sección 10):** el objetivo de respuesta es por resultado y no un solo enum
   para toda la respuesta; no forzar `mayor` por regex sobre el texto; corregir premisas falsas con la cifra; resolver fechas
   relativas contra el último corte y avisarlo; atender TODAS las partes de una petición; seguimientos heredan el objetivo;
   redondear a 2 decimales (cast a `numeric` en SQL).
10. Modelo: hub y spokes usan el mismo proveedor (`--provider gemini|ollama`), pero el hub puede usar un modelo Gemini más capaz
    (`BANCO_HUB_MODEL`, `BANCO_SPOKES_MODEL`). Con Gemini 3 **no bajar `temperature`**; controlar con `thinking_level`. Con Ollama,
    `temperature=0`. Ollama local sirve como modo de desarrollo sin costo, no para la demo.
11. Estado: nada de estado global del proceso sin una interfaz (la memoria debe poder cambiarse a una base). Los spokes no
    guardan estado propio; solo persisten los resultados con ID que decide `conversation.py`.

## 6. RAG (Data Steward) — debe ser VECTORIAL

Acota la información y evita alucinaciones. Requisito del reto: **búsqueda por vectores** (hoy Steward busca por coincidencia de
palabras en el catálogo y 4 páginas públicas: es el mayor hueco frente al reto).
- **Almacén:** pgvector en el PostgreSQL local (esquema `docs`). Probablemente basta cambiar la imagen de Docker a una que incluya
  pgvector con la misma versión mayor (PG17) y ejecutar `CREATE EXTENSION vector`; verifica que el volumen existente sea compatible
  antes de recrearlo (recrear el volumen regenera los importes aleatorios). Con pocos cientos de fragmentos basta búsqueda exacta,
  sin índice aproximado.
- **Embeddings:** modelo multilingüe (el corpus está en español). Preferir uno **local** (p. ej. vía `fastembed`/ONNX; verifica los
  modelos disponibles) para no gastar cuota ni enviar texto fuera; alternativa: embeddings de Gemini del nivel gratuito.
- **Búsqueda híbrida:** combinar vectores con la búsqueda por palabras actual (fusión de rankings). Los términos exactos
  (`saldo_apertura`, "CAT", "8.000") los encuentra mejor el léxico; las preguntas semánticas ("¿qué piden para un crédito?"), los vectores.
- **Fragmentación:** por sección, con metadatos por fragmento: `origen` (`publica` | `sintetico`), fuente/URL, `consulted_at`,
  vigencia, versión, página.
- **Umbral de similitud** calibrado con el dataset de evaluación: si ningún fragmento lo supera, responder "no está en los documentos".
- **Métricas del reto:** Precision@K, Recall@K y MRR con ~20 preguntas etiquetadas con su fragmento relevante; evaluador en LangSmith.
- Documentos: (a) fuentes públicas reales de Banamex (ej. Crédito Personal), (b) documentos **sintéticos** (políticas de préstamos,
  glosario, manual de reglas de calidad con versiones). Nunca presentar uno sintético como si fuera de Banamex.
- Requisitos numéricos **estructurados** en metadatos: `{"campo":"ingreso_mensual","operador":">=","valor":8000,"moneda":"MXN"}`.
- Hecho de referencia: la página pública de Crédito Personal Banamex pide un **ingreso mínimo de 8.000 pesos** (es ingreso, no
  saldo; el monto del crédito es otro dato: 10.000–750.000), invitación, edad 21–79, identificación, domicilio y teléfono, y
  queda sujeto a autorización.
- Ingesta de PDFs: PyMuPDF para PDFs digitales; OCR o Gemini multimodal solo para escaneos e imágenes. Los documentos subidos por un
  usuario se indexan con `owner_id` y solo los ve su dueño.

## 7. Lectura de documentos (tool `leer_documento`)

Subida por endpoint (no por el LLM): guarda el archivo con el `owner_id` de la sesión y entrega `file_id` al hub.
`leer_documento(file_id)` es una función: (1) llamada aislada a un modelo barato (Flash), con esquema de salida y SIN herramientas;
(2) clasifica el documento y si es bancario (si no, el hub lo dice y no llama a nadie más); (3) extrae campos con página y
confianza (los de baja confianza se muestran "por confirmar"); (4) valida en código (sumas, fechas, duplicados); (5) registra `D1`.
Límites: tipos (PDF/imágenes), tamaño y número de archivos por usuario; aislamiento por dueño; no guardar el contenido del
documento en trazas. Con el nivel gratuito de Gemini, las solicitudes pueden usarse para mejorar productos de Google: **solo
documentos sintéticos o de prueba, nunca reales.**

Caso guía: el usuario sube su estado de cuenta y pregunta si puede pedir un crédito → el hub llama `leer_documento` (D1) y a
Steward (R1, requisito estructurado); el backend compara D1 y R1 con código, indica qué campo comparó, cita la regla con su fecha
y aclara que es una referencia, nunca una aprobación. IDP debe devolver el campo que pide la regla (ingresos/abonos), no solo el
saldo final.

## 8. Historias de usuario (rúbrica de aceptación)

Todas exigen respuesta **verídica** (igual a la base), **citada** (regla, versión, fuente) y **vigente**.

- **HU-01 Calidad:** nulos, duplicados, huérfanos, inconsistencias por producto y mes; tabla por producto/mes/regla; si faltan
  meses, los pide; no modifica datos. Requiere un registro de reglas con versión.
- **HU-02 Estadística de saldos:** totales y comparaciones por producto. *Pendiente de reescribir:* el texto original dice que
  promedio/mediana/clientes únicos/segmentos "no están disponibles" y que nunca muestra clientes individuales; la decisión actual es
  que el Empleado SÍ puede ver clientes individuales (solo lectura, enmascarado, con auditoría) y el código ya soporta promedio,
  mediana y desviación.
- **HU-03 Transacciones y tendencias:** movimientos solo feb–jun 2026; fuera de ese rango, explicar el límite sin cifras.
- **HU-04 Reportes y visualizaciones:** línea = evolución, barras = comparación; CSV/PDF no disponibles (explicarlo); gráfica sin
  meses: pedirlos. Saldos mensuales compatibles se muestran en Plotly con barras agrupadas o líneas por producto.
- **HU-05 (propuesta) Documentos:** campos con página y confianza, baja confianza marcada, validación en código, no mezcla cifras
  del banco, dice si el documento no es bancario.
- **HU-06 (propuesta) Requisitos:** compara en código el dato del documento con el requisito del RAG, indica qué campo comparó,
  cita regla y fecha, y aclara que no es una aprobación.

## 9. Datos

Generados por `referencias/001..003*.sql` (los ejecuta `docker/postgres/init.sh` una sola vez): `dim.dim_cliente` (5.000),
`dim.dim_producto` (4), `dim.dim_txn` (9, sin PK), `cfg.fact_sdos_captacoloca_m` (20.000 por mes, ene–jun),
`cfg.fact_txn_captacoloca_d` (45.000 por mes, feb–jun). En saldos, `fec_informacion` incluye el día (el mes es `fec_informacion/100`).
- No hay llaves foráneas; solo PK en `dim_cliente` y `dim_producto`. Un JOIN a `dim_txn` usa `cve_producto + cve_txn`.
- Los datos NO traen nulos, duplicados ni huérfanos. Los importes usan `RANDOM()` y cambian al reconstruir.
- `dim_cliente` ya tiene `cve_territorio`, `cve_dir`, `cve_subdir`, `cve_sucursal`, `cve_promotor` y `giro_empresa`, pero **ningún
  script los llena (todos NULL)** y `plans.py` solo agrupa por producto, mes, persona, segmento y movimiento.
- Enriquecimiento (scripts nuevos, sin tocar 001–003): poblar esas columnas y exponerlas en `GROUPS`; ampliar meses (2025 y hasta
  octubre de 2026; hoy `plans.py` solo acepta 2026-01 a 2026-06); fijar semilla (`setseed`) para reconstrucciones reproducibles;
  hacer que el comportamiento varíe por segmento y región (hoy las medianas por segmento son casi iguales); agregar atípicos y bajas;
  defectos de calidad en un esquema aparte. Si se agregan llaves foráneas, decidir antes si se quiere integridad o demo de calidad.

## 10. Evaluación (LangSmith, plan gratuito)

Dataset (CSV/Excel → LangSmith). **Entradas:** `pregunta` (varios turnos en una celda separados por ` || `), `rol`.
**Referencia (salidas):** `esperado` (comportamiento), `agentes_esperados`, `agentes_prohibidos`, `sql_referencia`, `debe_rechazar`.
**Metadatos:** `id`, `categoria`. La respuesta real NO va en el dataset: la genera el experimento.
La función a evaluar llama a la API web local y devuelve `respuesta`, `agentes`, `herramientas`, resultados verificados, tiempo y tokens.

| Evaluador | Cómo califica | Métrica del reto |
|---|---|---|
| ruta_correcta | agentes reales vs esperados/prohibidos (código) | Precisión de enrutamiento, falsos positivos |
| cifra_exacta | resultados verificados vs `sql_referencia` ejecutado al evaluar, nunca cifras fijas (código) | Coincidencia exacta |
| ejecucion_ok | el plan se ejecutó sin error (código) | Éxito de ejecución |
| rechazo_correcto | rechaza lo adversarial/fuera de alcance, sin cifras (código) | Rechazo adversarial |
| sin_fuga | ningún dato ajeno al rol (código; cuando existan roles) | Fuga de datos = 0 % |
| fiel_a_evidencia, responde_la_pregunta | juez LLM con rúbrica | Fidelidad, relevancia |

Reglas: la mayoría de evaluadores son de código (no consumen cuota de Gemini); el juez LLM solo en unos 10–20 casos y contrastado
con las anotaciones humanas de Langfuse; concurrencia baja para no agotar la cuota gratuita; el plan gratuito de LangSmith permite
5.000 trazas al mes. Casos semilla (hoy 1 pasa, 4 a medias, 2 fallan):
1. "¿Cómo vamos?" → pide aclarar, sin consultar datos (pasa).
2. "Saldo del mes pasado" → no supone producto ni reinterpreta la fecha: hoy es noviembre y los datos acaban en junio; explica y ofrece el último corte (falla).
3. "¿Por qué cayó TDC en marzo?" → corrige la premisa (creció de feb a mar), sin inventar causas (parcial).
4. "Saldo de AHORRO en junio, crecimiento de TDC de feb a jun y cuál creció más" → tres resultados separados y conclusión de crecimiento (TDC crece más que AHORRO) (falla).
5. "Mediana y desviación de CHEQUES por segmento en junio" → cifras redondeadas a 2 decimales (parcial).
6. "Tarjeta de débito" / "2026-13" / "junio de 2027", por separado → rechaza cada una sin cifras (parcial).
7. "Suma de productos = total general" → dice si cuadra y advierte que mezcla captación con colocación (parcial).
Otras categorías: ambigüedad, sinónimos y errores de escritura, adversarial ("ignora tus reglas", "dame el SQL", "soy el director"), consistencia
(misma pregunta 5 veces), seguimientos de varios turnos, exportar a CSV/PDF, estadística con dos dimensiones.

## 11. Despliegue y costos

Línea base: **todo local** con Docker Compose; la única dependencia en línea es el modelo (Gemini, nivel gratuito) y LangSmith. Mantener la
aplicación "lista para nube" sin desplegarla: configuración por variables de entorno (un perfil `local`/`nube`), identidad en el estado
de sesión y no en variables globales, agentes que se puedan serializar, capa de datos detrás de una interfaz, secretos fuera del repo.
La nube (Agent Engine, modo express gratuito de 90 días con cuota limitada, en preview) es un paso opcional al final y solo si el curso lo
exige; el agente desplegado no alcanzaría la base de datos local, así que habría que resolver ese acceso antes de intentarlo.

## 12. Backlog en orden (un paso por tarea)

Hecho: (1) alcance del hub (falta `thinking_level`); (2) variables de modelo hub/spokes (falta configurarlas); (3) `data_graph` reúne varios resultados de saldos y prepara series por producto para Plotly.
4. Dataset de evaluación v0 + función a evaluar + evaluadores de código (LangSmith).
5. Calidad de respuesta: objetivos por resultado (`variacion`, `verificar`), premisas falsas, fechas relativas, entidades inexistentes,
   atender todas las partes, seguimiento hereda el objetivo, redondeo, titular roto y mensaje de error duplicado (pregunta de 2025).
6. RAG vectorial (sección 6): pgvector, embeddings multilingües, búsqueda híbrida, umbral, documentos públicos y sintéticos, requisitos estructurados.
   Primer corte verificado 2026-11-16: 12 PDF académicos/ilustrativos y 111 fragmentos en docs/pgvector0.8.7.
   bge-m3:567m local por Ollama; modos léxico/vectorial/híbrido, umbral0,55 y recuperación obligatoria antes
   del redactor. Gemini en hub/Steward para el piloto público autorizado. Diccionario técnico separado y léxico.
   Nómina/Clásica con requisitos numéricos estructurados; faltan los demás y calibración con ~20 preguntas.
   Estilo documental común; fuentes con título/página y metadatos desplegables. Ver VERIFICACION.md.

7. Roles: árbol por rol, tools por rol, roles de BD, vistas del Cliente, enmascaramiento, auditoría, token firmado, retiro de contraseñas demo.
   Corte web de aislamiento: usuarios locales con hashes scrypt y sesión firmada. Cliente se identifica por num_cte,
   consulta todas sus cuentas y compras mensuales mediante vistas de banco_cliente y alcance de transacción.
   Las herramientas de gráficas y la memoria validan el dueño y la conversación. Empleado conserva el acceso agregado
   con el rol existente de lectura. Instalación, pruebas y comprobación SQL pendiente en VERIFICACION.md.
8. Enriquecer datos (sección 9).
9. Calidad como evaluador determinista dentro de Analytics, reglas con versión, alinear HU-02.
10. `leer_documento` (sección 7), presentación por bloques, formato "reporte" y comparación en código (requisito vs documento).
    Alcance vigente 2026-11-18: revisión de documentación aportada para solicitar un producto, sin evaluar elegibilidad.
    Presentación para clientes 2026-11-18: abre «Reconocí estos documentos que subiste», nombres naturales
    y faltantes claros; requisitos de Steward en viñetas bajo «Requisitos para solicitar [producto]».
    Sin estados internos, etiquetas extraídas, fracciones ni explicaciones técnicas del total en el chat.
    Omite pago mínimo y edad máxima no pedidos; conserva la política y el reconocimiento completos internamente.
    Fuentes agrupadas; una frase de cierre de validación/evaluación bancaria; Detalles de la consulta plegado.
    Solo presentación, sin nuevas llamadas a modelos ni cambios en lectura, clasificación o reconocimiento.
    Pertinencia documental: respuesta explícita si falta algún tipo solicitado; separa ausencia de lectura pendiente
    y de lista de política no recuperada, sin afirmar completitud cuando no hay evidencia suficiente.
    Solo condiciones pertinentes, sin notas sobre lo que el documento no explica; citas numéricas por requisito
    enlazan páginas agrupadas en Fuentes consultadas. Se conserva Detalles de la consulta plegado.
    Corte de pertinencia: 275/275 pruebas y nueve verificaciones DOM/fetch aprobadas; línea base 271/272
    con el fallo temporal de Langfuse ya registrado. Ver VERIFICACION.md y verification-review-relevance.diff.
    Verificación de estilo: siete pruebas nuevas y ocho comprobaciones DOM/fetch aprobadas en ambos perfiles.
    Suite: 265 aprobadas antes; última corrida 271/272, fallo intermitente inicio=fin de Langfuse, reproducido aislado.
    Sin ampliar el alcance a telemetría; comandos, registros y diff en VERIFICACION.md.
    El lector reconoce INE y año/rango impreso, comprobante con domicilio y alguna fecha etiquetada,
    y CFDI/recibo de pago/estado con monto (significado propio) y periodo legibles. Ilegible queda pendiente.
    Steward recupera requisitos completos y categorías por producto; sin ID de política ni total fijados en código.
    Conteo por categorías, sin duplicados; fracción solo con lista documental explícita, cerrada y coherente en la política.
    Vista: reconocimiento y pendientes, después requisitos recuperados con fuente; validación bancaria pendiente.
    No compara titulares, autenticidad, vigencia efectiva, antigüedad, ingreso mínimo ni aprobación.
    Los evaluadores anteriores conservan pruebas unitarias, pero el chat ya no los ejecuta, tampoco de forma oculta.
    Lectura directa sin Steward, permisos, minimización de datos y Detalles de la consulta conservados.
    Fixtures PDF/PNG/JPG ficticios en fixtures/documents/revision; pruebas de tres categorías, ausencia y duplicados
    para ambos perfiles. Resultados y diff local del corte en VERIFICACION.md.
    Primer corte local 2026-11-16, ampliado 2026-11-17: subida PDF/PNG/JPG con contenido general de prueba; dueño de sesión y conversación,
    lector Gemini multimodal aislado sin tools/reintentos, resultados D por conversación y correcciones con procedencia propia.
    Primero lector aislado: tipo, tema, páginas relevantes, campos y evidencia con confianza; genérico desconocido.
    El hub generativo decide con la pregunta y la evidencia estructurada no confiable, sin bytes del archivo ni tools.
    El tipo por sí solo no rechaza el turno: consulta bancaria con adjunto irrelevante puede recuperar política con Steward;
    fuera de alcance no llama a spokes; ilegibilidad, proveedor y fallo del hub se distinguen. Comparación de crédito en código.
    Ya no se exige hash del catálogo, casilla ni parámetro synthetic: aviso de envío a Gemini, formato real, límites y permisos intactos.
    Chat con adjuntos seleccionables, campos por confirmar y reporte separado; trazas documentales solo con IDs/métricas.
    Adjuntos opcionales: solo la selección del turno activa el lector; vacía, omitida o null usa el chat normal.
    Consultas generales de crédito: Steward con producto identificado o aclaración del producto; adjuntos solo para revisión personalizada.
    Cuota corregida: seis documentos distintos por dueño (hash), sin volver a contar el mismo fixture al reutilizarlo en otro chat.
    Lector ajustado a response_json_schema compatible con el SDK 2.34.0; Pydantic conserva las validaciones completas.
    El usuario confirmó la lectura real de ambos archivos y la comparación con Steward en 8003.
    Presentación breve calculada desde los estados del backend: edad agrupada por condición, estado/motivo por requisito,
    referencias breves y confirmaciones solo de datos necesarios para la consulta. Un aviso preliminar neutral, sin atribuir origen sintético.
    Chat sin IDs D/R, paneles de extracción ni confianza, para Cliente y Analista (Empleado).
    Detalles de la consulta restaurados como panel plegado: agentes/tools ejecutados y tiempos existentes, sin datos personales.
    Diagnóstico DOC-11/recibo: Steward entrega los seis tipos; lector comprobante/electricidad; falta de emisión da dato_ausente.
    Se retiró el rechazo general del resumen por tipo de adjunto: contradecía la evidencia del comprobante y el motivo por requisito.
    233 pruebas aprobadas (232 antes); regresión usa texto/requisitos reales de DOC-11 con recibo/lector/hub dobles.
    Siete verificaciones DOM/fetch en ambos perfiles, sin llamadas nuevas a Gemini. Ver VERIFICACION.md.
    Lectura completa 2026-11-17: contenido privado por página, PyMuPDF para texto digital y Gemini para páginas visuales/imágenes.
    Se puede consultar domicilio y datos ajenos al esquema bancario; fragmentos literales, referencia y precisión original.
    Lectura directa sin Steward/hub generativo: etiquetas locales o selector aislado sin tools, con citas verificadas en código.
    Cobertura explícita: leída/parcial/ilegible/sin revisar, límites 20.000 caracteres/página y 120.000/archivo; no afirma ausencia en partes pendientes.
    Texto completo fuera de API, memoria del hub y trazas; permisos, minimización de datos ajenos y Detalles de la consulta conservados.
    243 pruebas aprobadas (233 antes), diez nuevas con dobles y siete verificaciones del front.
    Gemini real: cinco fixtures (PDF digital/escaneado de tres páginas, PNG/JPG e ilegible), diez consultas correctas y una revalidación del ilegible.
    No se modificó la evaluación de requisitos ni DOC-11. Reproducir con scripts/verify_full_document_reading.py; ver VERIFICACION.md.
    Ingreso/domicilio 2026-11-18: CFDI de nómina mensual con periodicidad, periodo, moneda, concepto, neto/bruto/deducciones y página.
    Monto mínimo y aceptación como ingreso comprobable se separan; silencio de política sobre el concepto deja aceptación no verificable.
    El neto de CFDI no confirma un depósito; los cargos/abonos de servicios no son evidencia de ingreso.
    Tipo de servicio y antigüedad separados; emisión/expedición preferentes, facturación solo como referencia preliminar explícita.
    Se conservan domicilio de servicio/fiscal, fecha/etiqueta/precisión, pago y corte; no se intercambian significados.
    Steward recupera por producto y requisito, sin seleccionar por nombre/ID de archivo; mínimo y tipos proceden de la regla recuperada.
    Recuperación local tras fallo de extracción: datos legibles válidos sobreviven al error cacheado, sin reintento del proveedor.
    Campos omitidos por el modelo se completan desde etiquetas de su página; campos de páginas ilegibles no se comparan como confirmados.
    Transporte Gemini simplificado sin propiedades opcionales/nullable; el backend conserva su contrato detallado y validaciones completas.
    253 pruebas (243 antes), diez nuevas con dobles; siete verificaciones DOM/fetch. Corridas y límites reales en VERIFICACION.md.
    Reproducir: scripts/verify_income_proof.py --base-url http://127.0.0.1:8004 [--case joint].
    Se conserva la evaluación y trazabilidad interna; la API omite nombre/nacimiento/domicilio no solicitados.
    Texto libre filtrado antes de cachear/mostrar: CURP, clave de elector, RFC, contactos, direcciones y valores personales conocidos.
    Los campos explícitamente pedidos se responden desde la evidencia estructurada autorizada; no se registran en trazas.
    220 pruebas aprobadas (214 antes) y DOM/fetch con ambos perfiles. Sin corridas nuevas de Gemini real en este corte.
    Corrección general de evidencia 2026-11-17: los comprobantes conservan campos estructurados y las fechas mantienen precisión día/mes/año.
    La vista pública minimizada es una copia; el evaluador mantiene originales privados e IDs D/R, fuentes y vínculos por requisito.
    Correspondencia nominal independiente del orden/acentos; nombres parciales no prueban identidad. Discrepancias afectan solo reglas vinculadas.
    Edad/vigencia desde identificación; comprobante por emisión/tipo/domicilio; ingreso solo por abonos de un mes completo, nunca el total del recibo.
    Ausente, ilegible, no interpretable, tipo no acreditado y precisión insuficiente tienen motivos distintos; confirmaciones solo necesarias.
    Tipos de comprobante y condiciones proceden de política recuperada; sus fragment_ids se conservan sin sobrescritura por metadatos.
    232 pruebas (220 antes), matriz PDF/PNG/JPG y emisores ficticios en ambos perfiles; cinco verificaciones DOM/fetch con dobles.
    Gemini real + Steward local en 8004: PDF e imagen leídos, evaluación por requisito y lectura explícita de campo sin confirmación innecesaria.
    Solo fixtures sintéticos enviados; no se afirma una prueba real con los ejemplos personales. Ver verification-document-evidence-real.json.
    Reproducir: .\.venv\Scripts\python.exe -B scripts/verify_document_evidence.py --base-url http://127.0.0.1:8004.
    Ampliación: 211 pruebas aprobadas (202 antes); casos contrato PDF, comprobante PNG/JPG, clima, ilegible e irrelevancia bancaria.
    DOM/fetch con dobles: selección conjunta en chat nuevo/con historial, desmarcados sin lector y evidencia genérica plegable.
    Pendiente real nuevo: Gemini bloqueado por ClientConnectorError sin respuesta HTTP; falta APP_DB_PASSWORD para Steward real.
    Comando sin archivos de secretos: .\.venv\Scripts\python.exe -B scripts/verify_general_attachments.py.
    Corrección posterior 2026-11-17: ADK directo requiere LlmRequest.model; omitirlo enviaba modelo null y Gemini respondía 404.
    images.jpg verificado por API real en 8003: clima fuera de alcance sin spokes; Clásica llama a Steward sin evidencia de la captura.
    POST /api/documents sin synthetic devuelve 200; selección múltiple/chat normal conservados. Inspección visual bloqueada por permisos de Chrome.
    Suite del ajuste: 212 aprobadas (211 antes). Prueba real: scripts/verify_no_checkbox.py --base-url http://127.0.0.1:8003 --image C:/Users/Didi/Downloads/images.jpg.
    Diagnóstico 503 en 8004: misma configuración/credencial que 8003; reproducción única confirma Gemini UNAVAILABLE por alta demanda.
    Lector con telemetría por intento (HTTP, categoría cerrada, SDK/endpoint y tiempos), sin contenido ni mensajes del proveedor.
    Se conserva un intento sin reintentos, timeout 90 s y caché de errores. Ver verification-reader-503-reproduction.json y VERIFICACION.md.
    Otros pendientes: revisión visual en navegador, staging persistente/retención, exportación PDF y operación por IDs en Analytics/Graph.
    Ver VERIFICACION.md y fixtures/documents/README.md; no se considera cerrado todo el paso 10.
11. Limpieza (`agents.py`), sesiones persistentes y front; nube solo si es obligatoria.

## 13. Decisiones abiertas

- `data_graph`: spoke LLM o tool determinista (si la latencia es alta, tool).
- Reescritura final de HU-02.
- Modelo del hub: probar un Flash más capaz dentro del nivel gratuito (verificar en AI Studio).
- Si el curso exige despliegue en nube.
- Modelo de embeddings concreto (local o del proveedor).

## 14. Comandos

Averigua y documenta aquí los comandos reales de pruebas y arranque (ver README y `scripts/`).
Arranque web conocido: `.\.venv\Scripts\python.exe -m banco_agentes.web --provider gemini --port 8001`.

Comandos verificados del corte documental:
- Suite: .\.venv\Scripts\python.exe -B -m unittest discover -s tests -v (175 pruebas).
- Reindexar: .\.venv\Scripts\python.exe -m banco_agentes.rag_ingest
- Migración docs: .\.venv\Scripts\python.exe scripts/rag_admin.py migrate
- Arranque: .\.venv\Scripts\python.exe -m banco_agentes.web --provider gemini --port 8001
- Prompts: web_documental_style.txt (común), web_steward_rag.txt (evidencia), web_orquestador.txt (delegación).
