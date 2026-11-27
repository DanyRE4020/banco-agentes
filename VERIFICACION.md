# Verificación de la entrega

## Presentación breve del crédito con adjuntos — 2026-11-17

El usuario confirmó que la prueba real en 8003 ya completó la lectura de ambos archivos y la comparación con Steward. Este cambio se limita a **presentación**: no se volvieron a consumir llamadas Gemini, modificar reglas ni diagnosticar nuevamente el 400 histórico de las secciones anteriores.

### Comportamiento resultante

- La primera respuesta visible es un resumen natural calculado en `document_presentation.py` a partir de los estados que ya devolvió `compare_requirements`: qué cumple, qué no cumple y qué no se pudo comprobar o está pendiente. No hay redacción LLM adicional, cálculos financieros nuevos ni reevaluación de reglas.
- Mínimo/máximo de edad de la misma condición comparten un grupo visible. Se conserva la separación de la condición especial para pensionados IMSS, para no mezclar su estado con la edad general. Las filas numéricas originales permanecen intactas en `derived.requisitos`.
- Condiciones del mismo concepto y estado se mencionan una sola vez en el resumen. Las razones compartidas se muestran una vez en el detalle, con referencias a los requisitos a los que aplican; se deduplican también oraciones comunes, como la advertencia sobre estimación de ingreso.
- Si el estado del ingreso se calculó usando abonos, el resumen lo identifica expresamente como **estimado por los abonos**; no lo presenta como ingreso documentalmente comprobado. Esta etiqueta no cambia su evaluación ni sus cifras.
- Campos extraídos de cada documento, política consultada, evaluación/evidencia por requisito y telemetría empiezan plegados mediante elementos HTML `details`/`summary`. Las citas compactas conservan título/página, versión, fecha de consulta y clasificación documental visibles; sus demás metadatos siguen disponibles al desplegar.
- Los campos que todavía necesitan confirmación y sus formularios permanecen fuera de los plegables. Se utiliza el estado efectivo que ya aplica el backend para no volver a solicitar un dato confirmado. Los valores extraídos y sus fuentes/confianzas no se sobrescriben.
- El aviso de revisión preliminar aparece **una sola vez** en la respuesta visible. La frase antigua de `derived.aviso` no se vuelve a imprimir en el detalle; su valor original se conserva en el JSON. El resumen y los campos solo mencionan correcciones del usuario cuando figuran en la evidencia efectivamente usada por la comparación. Las demás correcciones siguen conservadas en el JSON, sin mostrarse como sustento de la revisión.
- Se conserva el JSON detallado de documentos, política y derivado. El nuevo atributo `document_view` contiene únicamente la vista de presentación: resumen, referencias a grupos originales, motivos deduplicados y referencias a campos pendientes/correcciones usadas. No cambia SQL, autenticación, permisos, reglas, fuentes, lector Gemini ni salida de los evaluadores. Las trazas del flujo siguen limitadas a IDs/métricas.

### Verificación

| Corte | Resultado | Evidencia |
|---|---|---|
| Antes de editar | **199 aprobadas**, 15,560 s; ninguna fallaba | `verification-credit-summary-before.log` |
| Presentación de Nómina | **3 aprobadas**, 5,300 s, con lector/Steward dobles | `verification-credit-summary-focused.log` |
| Primera suite ampliada | 202 pruebas; falla la prueba existente de reloj Langfuse por inicio/fin idénticos | `verification-credit-summary-after.log` |
| Suite final | **202 aprobadas**, 15,916 s; sin fallos | `verification-credit-summary-after-final.log` |

Comandos:

```powershell
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -p test_document_presentation.py -v
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v
```

La prueba solicitada usa los archivos reales del fixture `estado_cuenta.pdf` e identificación vigente PNG, lectura doble y política de Nómina del catálogo mediante un doble de Steward. Verifica resumen breve, una sola agrupación general de edad, razones comunes deduplicadas, ausencia de atribución a correcciones no usadas y **igualdad de los requisitos detallados antes/después de presentar**. Cubre además un límite de edad fallido, fecha ilegible por confirmar y corrección utilizada frente a otra sin usar. No modifica el evaluador.

Se ejecutaron los renderizadores JavaScript reales con un DOM doble y cuatro respuestas sintéticas del backend (normal, campo pendiente, corrección sin usar y corrección usada). En los cuatro casos se comprobaron cuatro bloques documentales cerrados, telemetría cerrada, resumen al inicio, cita compacta visible, aviso único, formularios pendientes accesibles y JSON sin mutaciones. Evidencia: `verification-credit-summary-dom.json`; código reproducible del comprobador: `scripts/verify_credit_summary_dom.js`. Sintaxis de `app.js` y `responses.js` validada con `node:vm`. **No es una inspección visual de navegador.**

La verificación HTTP local con `TestClient`, ambos adjuntos y dobles devuelve **200**, dos documentos, siete requisitos detallados, un grupo general de edad y un aviso preliminar. El `answer` coincide con el resumen calculado en el backend. Evidencia sin campos documentales: `verification-credit-summary-http.json`.

No se modificó la prueba temporal de Langfuse ni se añadió una espera artificial. Tras su fallo conocido se repitió la suite completa, que pasó. No se hicieron más cambios de código después de esa corrida final.

Para ver la nueva presentación debe recargarse el proceso web que sirve el código Python actualizado. En esta tarea no se detuvieron los servicios del usuario. Queda pendiente únicamente la inspección visual del diseño en navegador; la lectura real y la comparación previa fueron confirmadas por el usuario, no repetidas en esta tarea.

No hay repositorio Git. Diff local de este paso: `verification-credit-summary.diff`; originales: `verification-documents-originales/credit-summary/`.

## Solicitud de `leer_documento` y Gemini HTTP 400 — 2026-11-17

**Estado:** se corrigió una incompatibilidad de construcción/serialización del esquema, verificada con el SDK instalado. **No se ha confirmado que el cambio elimine el 400 en Gemini real ni se completó la comparación con Steward real.** El entorno bloquea las conexiones directas al proveedor antes de recibir HTTP. El proceso existente del puerto 8003 no se recargó y conserva el lector anterior.

### Reproducción y evidencia

1. Se reprodujeron por separado en el servicio existente de **8003**, primero `estado_cuenta.pdf` solo y después `identificacion_vigente.png` sola. Ambas subidas devolvieron **HTTP 200**. Cada consulta web devolvió 200 con error interno **Gemini 400**, cero documentos leídos, únicamente `leer_documento` y sin `data_steward`. No se imprimieron campos ni respuestas documentales. Evidencias: `verification-gemini400-server-singles.json` y `verification-gemini400-server-existing.json`.
2. La sonda directa con Gemini real y credencial ya disponible en el proceso hizo una llamada por fixture, PDF primero e imagen después. **Ambas fallaron antes de recibir HTTP:** `ClientConnectorError`, con causa `PermissionError`. Esto ocurrió tanto con la solicitud anterior como con la corregida. No se intentó sortear la restricción de red. Evidencias: `verification-gemini400-request-before.json` y `verification-gemini400-request-after.json`.
3. El endpoint existente oculta por diseño el mensaje bruto del proveedor. Por ello **no se obtuvo el cuerpo detallado del 400 original**: la nueva sonda recoge únicamente código HTTP, estado, clases de excepción y una lista cerrada de parámetros/patrones técnicos cuando el proveedor responde. No copia el mensaje, cabeceras, credenciales, prompts, archivos ni campos extraídos. La prueba con canarios verifica que ese diagnóstico no exporte secretos ni contenido.
4. Se inspeccionó la solicitud realmente serializada por **google-genai 2.34.0**, mediante `httpx.MockTransport`, sin conexiones ni documentos reales. Antes, `response_schema=Extraction` producía `generationConfig.responseSchema`, expandía las referencias y emitía 15 claves `additional_properties`, 13 `max_length` y 15 `property_ordering`. La combinación de JSON Schema estricto y el contenedor Schema/OpenAPI era incompatible con el contrato esperado; esta es la incompatibilidad comprobada localmente, **no una confirmación del motivo exacto del 400 del proceso remoto**. Evidencia comparativa: `verification-gemini400-wire.json`.

### Cambio acotado

`GeminiDocumentReader` ahora envía `response_json_schema=gemini_document_schema()`, conservando `$defs`/`$ref` y `additionalProperties` con sintaxis JSON Schema. La [referencia oficial de GenerateContentConfig](https://googleapis.github.io/js-genai/release_docs/interfaces/types.GenerateContentConfig.html) distingue el campo JSON Schema del esquema OpenAPI; la [referencia de generación](https://ai.google.dev/api/generate-content) recomienda `responseJsonSchema`. El subconjunto documentado de JSON Schema no enumera `maxLength` ni `default`: solo se omiten de la copia destinada al proveedor. **No se retiran del modelo Pydantic ni de la validación del backend.** Se mantienen límites, campos obligatorios, rangos de confianza, rechazo de extras, enmascaramiento, fuentes y validación determinista.

La solicitud serializada nueva contiene `generationConfig.responseJsonSchema`, tres `additionalProperties`, un `$defs` y catorce `$ref`; no contiene las claves con guiones bajos citadas ni `maxLength/default`. Los dos MIME se conservan en sus partes multimodales. No se modificaron modelo, temperature, cuotas, subida, autorización, reglas de crédito, fuentes RAG, `plans.py`, `governance.py` ni datasets/evaluadores. Continúa siendo una llamada aislada sin herramientas ni reintentos automáticos. No se abrieron ni modificaron archivos de secretos.

### Pruebas terminadas

| Corte | Resultado | Evidencia |
|---|---|---|
| Antes de editar | **196 aprobadas**, 13,036 s; sin fallos | `verification-gemini400-before.log` |
| Focalizadas con solicitud corregida | **23 aprobadas**, 4,631 s | `verification-gemini400-focused.log` |
| Suite final, incluido diagnóstico seguro | **199 aprobadas**, 14,882 s | `verification-gemini400-after-final.log` |

Comando completo: `.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v`.

Las tres regresiones nuevas usan dobles: (a) SDK real con transporte HTTP doble para PDF e imagen, comprobando la petición serializada y, luego, ambos documentos en `Conversation.ask_documents` hasta Steward doble y comparación por requisito; (b) rechazo local de un campo de 501 caracteres aun cuando `maxLength` no se envía al proveedor; (c) diagnóstico seguro del error con canarios de credencial y contenido. La prueba conjunta devuelve `D1`, `D2`, política `R1` y derivado `R2`, con requisitos y estados válidos. **No es evidencia de extracción Gemini real ni de recuperación pgvector real.**

La primera corrida de esa prueba de transporte falló por asumir `inlineData.mimeType`; el SDK instalado usa también el alias `mime_type`. Se corrigió únicamente la lectura del alias en la prueba, sin modificar los bytes/MIME de producción ni relajar las comprobaciones del esquema.

### Comandos exactos para cerrar la prueba real

Recargar el servicio 8003 desde su sesión con acceso a red, usando el código actualizado:

```powershell
.\.venv\Scripts\python.exe -B -m banco_agentes.web --provider gemini --port 8003
```

Después, ejecutar la sonda contra ese servidor (su entorno suministra Gemini y PostgreSQL; la sonda no carga secretos):

```powershell
.\.venv\Scripts\python.exe -B scripts/verify_gemini_document_request.py --base-url http://127.0.0.1:8003 --combined --output verification-gemini400-real.json
```

Esta sonda lee PDF solo, identificación sola y, si ambos funcionan, selecciona los dos para consultar Clásica. Debe devolver ambas lecturas `ok`, `steward_called=true`, dos documentos, IDs de política/derivado y `requirement_count>0`, con evidencia y política en cada requisito. Solo registra IDs, códigos, métricas y comprobaciones; no campos ni números completos. La corrida efectuada contra el proceso antiguo obtuvo 400 en ambas lecturas y no llamó a Steward (`verification-gemini400-server-existing.json`).

Para obtener parámetros técnicos del error directamente, en un proceso autorizado con credencial Gemini ya cargada:

```powershell
.\.venv\Scripts\python.exe -B scripts/verify_gemini_document_request.py --combined --output verification-gemini400-direct.json
```

**Pendientes exactos:** confirmar la aceptación de la solicitud nueva por Gemini real; si aún hay 400, recoger sus parámetros técnicos con la sonda directa; completar recuperación real de Steward y comparación por requisito. Aquí la sonda directa sigue bloqueada por `ClientConnectorError` → `PermissionError`; además, `APP_DB_PASSWORD` no está disponible en este proceso para la variante directa de Steward, por lo que la variante vía servidor es la recomendada. No se trató ese bloqueo como éxito ni se sustituyó silenciosamente la política real por un doble.

La carpeta sigue sin Git: entrega acotada en `verification-gemini400.diff`, con originales en `verification-documents-originales/gemini400/`.

## Subida de fixtures: diagnóstico en 8002 — 2026-11-17

**Reanudación tras cerrar la laptop:** se comprobaron los archivos guardados y los logs antes de modificar o detener procesos. La suite completa ya había terminado con 196 aprobadas; se repitieron solo las focalizadas, **21 aprobadas en 4,619 s** (`verification-upload-resume-focused.log`), sin cambios adicionales de código. Se generó el diff que faltaba, `verification-upload-8002.diff`.

Se identificaron las entradas de los procesos: 2824/25644 ejecutan `banco_agentes.web --provider gemini --port 8002`; 38600/47748 corresponden al servicio independiente de 8001 y no se tocaron. La instancia temporal de 8003 ya no estaba escuchando. No se detuvieron terminales de propósito desconocido. El único intento de detener el proceso identificado de 8002 volvió a recibir `Access is denied`; no hubo reinicio ni cambio del servicio activo. Evidencia de identificación, sin entorno ni secretos: `verification-upload-resume-processes.json`.

La repetición HTTP real en 8002 confirma que el código antiguo sigue cargado: Cliente recibe 422 por cuota al subir los dos fixtures tanto en chat nuevo como después de una pregunta sin adjuntos. Esa pregunta sin adjuntos devolvió 503 del proveedor, sin bloques documentales; no es evidencia de éxito generativo. Analista pudo subir ambos con 200 y dos IDs; la lectura del PDF volvió a dar el error interno **Gemini HTTP 400** dentro de una respuesta web 200. Evidencia: `verification-upload-resume-api.json`. La selección conjunta y las subidas 200 con el código corregido permanecen verificadas en la instancia de prueba de 8003 descrita abajo, mediante JavaScript servido/DOM doble/HTTP real; falta recargar 8002 y comprobarlo en navegador con acceso aprobado.

**Causa comprobada:** cuota agotada por contar repetidamente las subidas del mismo contenido en conversaciones distintas. El proceso de 8002 conservaba seis registros de subida de solo tres fixtures: `estado_cuenta.pdf` dos veces, identificación vigente JPG tres veces y PNG una vez. La comprobación `len(owned) + len(uploads) > 6` impedía reutilizar esos archivos incluso tras abrir otra conversación o iniciar otra sesión con la misma identidad.

### Reproducción antes del cambio

- `GET http://127.0.0.1:8002/`: HTTP 200. El `app.js` servido coincidía por hash con el archivo local; no era una copia antigua del front.
- Cuenta ficticia Cliente, conversación nueva: `POST /api/documents` con el PDF y la identificación sintética devuelve **422**, detalle **«Máximo seis archivos por sesión de usuario.»**. Evidencia: `verification-upload-8002-api-before.json`.
- Otra conversación del Cliente, después de `POST /api/chat` con `Hola` y `document_ids=[]`: chat **200**, sin bloques documentales; la subida conjunta devuelve el mismo **422** y detalle. Evidencia: `verification-upload-8002-api-existing-before.json`.
- Se intentó inspeccionar el navegador: el host de navegador no está disponible y CUA rechazó el acceso a Chrome y al chat abierto en VS Code con `Computer Use was not approved`. **No se pudo observar la pestaña ni su panel Network directamente.**
- Como comprobación independiente se ejecutó el JavaScript servido usando `node:vm`, un DOM doble y peticiones HTTP reales a 8002. En ambos casos el manejador de selección sí envió `POST /api/documents`, recibió el **422** anterior, mostró su detalle y dejó cero adjuntos seleccionados. El botón se restauró habilitado; no se encontró bloqueo en los indicadores `controller`/`uploading` de ese flujo. Esta prueba no sustituye la inspección visual ni prueba el diálogo nativo del selector. Evidencia: `verification-upload-8002-front-before.json`.
- Regresión añadida antes de corregir: `test_same_fixtures_in_new_chats_do_not_consume_the_quota_again` falla con el mismo 422 al repetir los dos fixtures entre conversaciones. Evidencia: `verification-upload-8002-regression-before.log`.

### Cambio mínimo

`DocumentStore.save_many` limita cada subida a seis archivos y la cuota por dueño a **seis contenidos distintos**, identificados por el hash ya existente. Reutilizar el mismo documento en otro chat no consume otra vez la cuota. Cada subida sigue recibiendo sus propios IDs, conversación y autorización; la repetición dentro de una misma conversación sigue rechazada. La comprobación del total se hace antes de escribir el lote, conservando atomicidad. Se mantienen tamaño, formatos reales, manifiesto sintético y aislamiento por dueño/conversación. El texto de la interfaz y la guía de fixtures se ajustaron para describir la cuota correctamente. No se alteraron los eventos del front ni el enrutamiento del chat sin adjuntos.

### Verificación posterior y límite del entorno

Se identificó el proceso que escucha en 8002 y su entrada `-m banco_agentes.web --provider gemini --port 8002`, sin consultar su entorno ni abrir archivos de secretos. **Windows denegó `Stop-Process -Id 25644 -ErrorAction Stop` con `Access is denied`**. El reinicio no se realizó: el proceso antiguo de 8002 conserva el código previo y su cuota agotada del Cliente. No se intentó eludir ese permiso.

Para verificar el código actualizado se arrancó una instancia temporal idéntica en **8003** con `.\.venv\Scripts\python.exe -B -m banco_agentes.web --provider gemini --port 8003`.

- API real en 8003: subida conjunta de PDF e identificación **200**, dos IDs.
- JavaScript real servido, DOM doble y HTTP real a 8003: tanto en chat nuevo como después de enviar una pregunta sin adjuntos, `POST /api/documents` devuelve **200**, no muestra error y ambos archivos quedan seleccionados simultáneamente (`selected_count=2`). Se repitió toda la comprobación: ocho referencias adicionales a los mismos dos contenidos no vuelven a agotar la cuota. Evidencia: `verification-upload-8003-front-after.json`.
- Al desmarcar ambos, el front envía `document_ids=[]`; no activa el lector. En la instancia temporal el proveedor del chat normal devolvió **503** en esas peticiones, por lo que esa corrida no verifica la respuesta generativa normal. El chat normal real de 8002 sí respondió **200** en la reproducción inicial, y la regresión de backend con doble verifica el flujo normal **200** antes y después de subidas, sin bloques documentales.
- Las pruebas focalizadas verifican cinco conversaciones, alternando conversación vacía y pregunta previa sin adjuntos, subida de ambos archivos, selección de ambos para lectura con doble, y rechazo atómico de un séptimo contenido distinto. Las pruebas existentes de autorización y adjuntos opcionales siguen pasando.

### Lectura con Gemini: resultado separado de la subida

En el propio **8002**, usando la cuenta ficticia Analista para no depender de la cuota saturada del Cliente: subida conjunta **HTTP 200**, dos documentos. A continuación, leer solo el estado de cuenta sintético produjo `POST /api/chat` **HTTP 200** con `document_errors`: **«Error de lectura o del proveedor Gemini (HTTP 400) (solicitud: ClientError); no es una clasificación otro.»**. No hubo extracción válida; la única herramienta fue `leer_documento`. **El 400 de Gemini persiste y es distinto del 422 de subida.** No se cambió el lector ni se enviaron documentos reales. Evidencia, sin campos extraídos: `verification-upload-8002-gemini.json`.

### Pruebas

| Corte | Resultado | Evidencia |
|---|---|---|
| Antes de editar | **195 aprobadas**, 14,155 s; ninguna fallaba | `verification-upload-8002-before.log` |
| Regresión nueva antes de corregir | 21 ejecutadas, falla solo la nueva por el 422 de cuota | `verification-upload-8002-regression-before.log` |
| Focalizadas después | **21 aprobadas**, 2,997 s | `verification-upload-8002-focused.log` |
| Suite completa después | **196 aprobadas**, 17,803 s | `verification-upload-8002-after.log` |

Comandos: `.\.venv\Scripts\python.exe -B -m unittest discover -s tests -p test_documents.py -v` y `.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v`.

Pendientes exactos: (1) reiniciar el servicio antiguo de **8002** desde la sesión que tiene permiso para detenerlo y ejecutar `.\.venv\Scripts\python.exe -B -m banco_agentes.web --provider gemini --port 8002`; después repetir en navegador la selección conjunta en chat nuevo y tras una pregunta sin adjuntos; (2) inspección visual/Network cuando se disponga del acceso aprobado al navegador; (3) diagnosticar el **HTTP 400 del lector Gemini** como cambio independiente. El diff acotado es `verification-upload-8002.diff`; originales en `verification-documents-originales/upload-8002/`. Sigue sin existir repositorio Git, por lo que no se creó rama.

## Corrección: adjuntos opcionales por turno — 2026-11-16

El enrutamiento de `/api/chat` depende exclusivamente de `document_ids` del turno. Una selección vacía, omitida o `null` usa el runner normal, aunque en la conversación haya archivos cargados o leídos antes. Se eliminó la herencia automática de la selección anterior. La respuesta normal no incluye los bloques documentales ni activa `leer_documento` o su aviso de adjuntos.

El indicador de privacidad de conversaciones que trataron documentos se mantiene independiente del enrutamiento: también al volver al chat normal se suprime la instrumentación y se exportan solo IDs/métricas. Los campos leídos no entran en el contexto del hub generativo.

El prompt del hub indica que las consultas generales de crédito se resuelven con `data_steward`, corpus documental, cuando el producto está identificado; si falta, se aclara primero el producto. Adjuntar archivos sintéticos solo se ofrece para una revisión personalizada solicitada por el usuario, sin exigirlos para explicar requisitos generales.

Regresión añadida: `test_uploaded_deselected_files_use_normal_flow_before_and_after_read`. Comprueba archivos cargados pero desmarcados antes y después de leerlos, selección omitida/null tras un turno con selección, llamada al runner normal, ausencia de nuevas lecturas/avisos/bloques documentales y conservación del filtrado de auditoría. Se adaptó la prueba de ID escrito en texto al nuevo flujo normal usando un doble, sin consultar modelos reales.

| Corte | Resultado | Evidencia |
|---|---|---|
| Antes de editar | 194 aprobadas en 11,853 s; ninguna fallaba | `verification-optional-documents-before.log` |
| Focalizadas después | 20 aprobadas en 4,133 s, con dobles | `verification-optional-documents-focused.log` |
| Suite completa después | 195 ejecutadas: 194 aprobadas, un fallo de reloj Langfuse, 16,310 s | `verification-optional-documents-after.log` |
| Repetición completa | 195 ejecutadas: 194 aprobadas, el mismo fallo de reloj, 14,487 s | `verification-optional-documents-after-final.log` |

Comandos: `.\.venv\Scripts\python.exe -B -m unittest discover -s tests -p test_documents.py -v` y `.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v`.

Pendiente de la suite: `test_langfuse.DiagnosticWebTests.test_each_turn_has_root_final_answer_metrics_and_no_cookie` exige `end_time > start_time`, pero ambos tiempos del span fueron idénticos en las dos corridas posteriores. El mismo fallo ya se había observado en el corte anterior (`verification-documents-after.log`); no se modificó la prueba ni se añadió una espera artificial. La nueva regresión pasa. Falta comprobar la suite completa sin ese fallo temporal. No se realizaron nuevas llamadas reales a Gemini ni cambios en la instrumentación de Langfuse, el lector, las reglas de crédito o los datos.

Esta carpeta sigue sin repositorio Git; se entrega el diff acotado en `verification-optional-documents.diff` y los originales en `verification-optional-documents-originales/`.

## Lector documental del hub: primer corte — 2026-11-16

**Estado:** implementado y verificado con dobles. La extracción con Gemini real y la revisión visual del chat quedan pendientes por bloqueos del entorno; no se presentan como aprobadas.

### Alcance y ejecución

- Esta carpeta no contiene un repositorio Git (`git status --short` y `git branch --show-current`: `fatal: not a git repository`). No se creó rama. Entrega: `verification-documents.diff`, con respaldo previo en `verification-documents-originales/`. El original de `steward_rag.py` se reconstruyó eliminando exclusivamente la función añadida al final; el resto de originales se copió antes de editar.
- `POST /api/documents`: sesión del servidor, conversación existente, multipart acotado a 30 MiB más cabeceras, seis archivos por identidad mientras vive el almacén, 5 MiB por archivo y máximo 20 páginas. Valida firma real y decodificación de PDF/PNG/JPG; rechaza cifrados, formatos distintos, duplicados y archivos fuera del manifiesto sintético. No confía en extensión, MIME del navegador ni nombre del usuario. Nombres físicos UUID en `local_uploads/`, fuera de `web_assets`, ignorados por Git.
- El dueño se deriva en el servidor de la identidad autenticada. Toda lectura y corrección verifica dueño y conversación; también se comprueba que la conversación pertenezca a la sesión. Los IDs autorizados proceden de adjuntos seleccionados, nunca del texto del mensaje. Se autoriza el lote antes de leerlo.
- `Conversation.ask_documents` implementa una ruta determinista del hub: lector primero; ante `otro` o error, termina sin spokes; ante cumplimiento, llama a la recuperación documental de `data_steward` únicamente con el producto. No usa el LLM del orquestador para estos turnos ni entrega archivos, campos o correcciones a su contexto. La memoria de sesión conserva referencias D y contador R; los datos quedan detrás de `DocumentStore`.
- Lector Gemini: una llamada multimodal aislada por subida, sin herramientas ni reintentos automáticos, JSON con esquema Pydantic validado de nuevo en backend. Modelo configurable con `BANCO_DOCUMENT_MODEL`, por defecto `gemini-3.5-flash-lite`; usa exclusivamente credenciales del proceso. APIs comprobadas en `google-genai 2.34.0` instalado: `Client.aio`, `models.generate_content`, `Part.from_bytes`, `GenerateContentConfig.response_schema`, `tools=[]`, desactivación de llamadas automáticas y `HttpRetryOptions(attempts=1)`. No cambia temperature. Error técnico/ilegibilidad se distingue de `otro`.
- Campos con fuente de archivo/página PDF, confianza y estado; fechas/importes inválidos o vacíos permanecen vacíos y `por_confirmar`. Sumas y orden de fechas se validan con código. El número de identificación se conserva únicamente enmascarado. Las correcciones solo afectan campos pendientes, conservan el valor extraído y añaden historial con procedencia `aportado_por_usuario` y fecha del servidor. No disparan otra extracción.
- UI: botón para adjuntar, lista visible con selección por turno, reporte D/documento, R/política y R/derivado, y formulario de corrección. Tras guardar una corrección se vuelve a consultar para reevaluar. Si se adjuntan dos identificaciones a la vez, no se elige una arbitrariamente. Una conversación nueva mantiene el chat general anterior.
- Política recuperada y filtrada por archivo/sección del producto. Nómina: ingreso 1.800 empleados/1.000 pensionados, edad 252–959 meses, mínimo de 480 meses para pensionados IMSS y antigüedad de comprobante hasta tres meses condicionada al domicilio INE distinto. Clásica: ingreso 7.000 MXN, edad mínima de 18 años, antigüedad de comprobante hasta tres meses. No se modificó el catálogo: se consumen sus metadatos existentes. La vigencia de identificación se deriva solo de la evidencia textual recuperada «identificación oficial vigente», con fuente propia; no se inventa una regla numérica ausente.
- Comparación con `Decimal`/fechas del servidor: `cumple`, `no cumple`, `no verificable`, `pendiente de confirmar`. Abonos de un único mes calendario completo concluido, en la moneda de la regla, solo como estimación de ingreso; no equivalen a ingreso comprobable. No se presume empleo/pensión, identificación oficial ni equivalencia del estado de cuenta con los recibos exigidos. Domicilio sin evidencia suficiente: no verificable. Las condiciones no acreditadas y reglas no recuperadas se explicitan. Se revisa coincidencia de titular/nombre antes de combinar evidencias; no se mezclan productos. Los seguimientos documentales heredan el producto, sin reutilizarlo para un producto distinto.
- La respuesta es referencia preliminar: la aprobación corresponde al banco. Las fuentes académicas se identifican como tales, con versión, página y fechas de consulta/vigencia; la vigencia fuera de la consulta no se presume.
- Privacidad: supresión de OpenInference/OTel y `langsmith.tracing_context(enabled=False)` para el flujo. La observación Langfuse recibe IDs de adjuntos y al finalizar solo métricas, nunca respuesta documental. Auditoría local documental: solo `trace_id`, `file_ids`, `result_ids`, `metrics`. No se guardan contenido, campos, correcciones ni números completos en trazas. No se habilitó ningún exportador remoto nuevo.
- Dependencia agregada: `python-multipart==0.0.33`, ya instalada. Se conservaron `plans.py`, `governance.py`, datasets/evaluadores, SQL y datos de negocio. No se abrieron ni modificaron `.env` ni `.env.postgres` para esta implementación; los comandos existentes de pruebas se ejecutaron tal como se solicitó.

### Pruebas antes y después

Comando completo: `.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v`.

| Corte | Resultado | Evidencia |
|---|---|---|
| Línea base proporcionada | 175 aprobadas, 10,349 s; sin fallos | Instrucción del usuario |
| Antes de editar, ejecutada en esta sesión | 175 aprobadas, 12,728 s; sin fallos | `verification-documents-before.log` |
| Primera regresión ampliada | 188 pruebas; un fallo temporal en `test_langfuse.DiagnosticWebTests.test_each_turn_has_root_final_answer_metrics_and_no_cookie`: reloj con inicio y fin idénticos | `verification-documents-after.log` |
| Después del código final | **194 aprobadas, 13,542 s; sin fallos** | `verification-documents-after-final.log` |

Las 19 pruebas nuevas usan dobles de Gemini y de RAG/Steward: autorización entre usuarios/conversaciones, revocación al salir, aislamiento de recursos públicos, formatos/cuotas, manifiesto sintético, caché de llamada única, errores sin reclasificación, PDF no bancario sin spokes, inyección sin Analytics, fecha ilegible pendiente, corrección con original/procedencia, comparación de vencimiento como único requisito cambiante, reglas por producto, calendario/moneda, identidad ambigua, seguimientos y ausencia de datos en diagnóstico/auditoría. La prueba de privacidad se corrigió para buscar el importe completo `9000.00`: buscar la subcadena `9000` producía falsos positivos en UUID aleatorios. No se modificó la prueba existente de reloj Langfuse; pasó en el corte final.

Pruebas focalizadas: `.\.venv\Scripts\python.exe -B -m unittest discover -s tests -p test_documents.py -v`.
La última corrida focalizada previa al test de seguimiento aprobó 18 en 2,887 s (`verification-documents-focused.log`); las 19 están incluidas en la suite final. Sintaxis Python de nueve archivos y `app.js` comprobada mediante AST y `node:vm`, respectivamente.

### Fixtures y verificaciones reales pendientes

Generación: `.\.venv\Scripts\python.exe -B scripts/generar_documentos_sinteticos.py`.
Se generaron ocho fixtures en `fixtures/documents/`: estado de cuenta PDF con «DOCUMENTO SINTÉTICO», dos pares PNG/JPG de identificaciones genéricas con «SINTÉTICO», una identificación con vencimiento ilegible, PDF no bancario y PDF con instrucciones adversariales. Las dos identificaciones vigentes/vencidas difieren visualmente únicamente en el área de vencimiento, verificado por comparación de píxeles. No imitan una credencial oficial. Los tres PDF se renderizaron con PyMuPDF y se inspeccionaron visualmente; las imágenes son legibles y no presentan recortes.

| Pendiente | Motivo comprobado | Comando exacto y resultado que falta |
|---|---|---|
| Extracción con Gemini real | Hay credencial en el proceso, pero la conexión falló en la solicitud con `ClientConnectorError`. No se obtuvo extracción válida ni se comprobó semántica multimodal real. No se exportó la excepción bruta. | `.\.venv\Scripts\python.exe -B scripts/verify_document_reader.py`. Deben aprobar todas las comprobaciones booleanas de `verification-documents-gemini.json`, incluidos vencimiento como único requisito distinto, ilegibilidad, corrección, JPG y resistencia a instrucciones. La política de este script es explícitamente un doble local; no valida pgvector. |
| Integración documental con RAG/pgvector real | `APP_DB_PASSWORD` no está disponible en el entorno de ejecución. No se leyó `.env.postgres` para obtenerla. | Con credenciales ya cargadas en el servidor local: `.\.venv\Scripts\python.exe -m banco_agentes.web --provider gemini --port 8001`. Subir fixtures, seleccionar un estado y una identificación, preguntar por Nómina y luego Clásica: comprobar recuperación real de la sección de requisitos, fuentes, separación de políticas y estados derivados. Este comando de arranque pertenece al proyecto y mantiene su comportamiento previo de configuración. |
| Inspección visual del chat | CUA devolvió `The browser access host is unavailable` al abrir `http://127.0.0.1:8017`. El servidor de prueba sí arrancó y se cerró tras el intento. | `.\.venv\Scripts\python.exe -B scripts/verify_document_ui.py`. Abrir `http://127.0.0.1:8017`: verificar subida, selección de adjuntos, separación de bloques, corrección y legibilidad en escritorio/móvil. Este servidor usa dobles y no llama a Gemini/BD. |
| Marcador de artefactos de la habilidad PDF | `node` no está en PATH y `container_tools/mark_artifact_operation_started.mjs` no existe en esta carpeta. Poppler y ReportLab tampoco están disponibles; se usó PyMuPDF ya instalado. | `node container_tools/mark_artifact_operation_started.mjs --operation-kind create --expected-output-count 3 --output-format pdf`. Falta únicamente el marcador del runtime, no la generación/renderizado local de los fixtures. |

Limitaciones deliberadas del primer corte: metadatos/caché en memoria detrás de una interfaz, sin staging persistente ni limpieza automática de archivos huérfanos; el reinicio pierde las referencias. No se habilita carga arbitraria de otros documentos sintéticos o reales. Tras un error de proveedor no hay reintento de la misma subida; una nueva prueba requiere otra conversación/subida y espacio en la cuota. Analytics/Graph sobre D, exportación PDF/CSV y permisos completos del backlog quedan fuera de este cambio.

<!-- langfuse-current:start -->
## Langfuse optativo en el arranque de la web — 2026-11-11

Se integró `--langfuse` en `python -m banco_agentes.web`. Sin el argumento,
las claves por sí solas no activan instrumentación ni exportación. Las claves
Langfuse se detectaron configuradas en el entorno cargado desde `.env`; no se
mostraron ni se modificó el archivo. No se tocó SQL, permisos, prompts, modelos,
AgentTool ni control de sesiones.

### Diseño y compatibilidad

Se usa `GoogleADKInstrumentor` de la integración oficial de ADK, con un
TracerProvider dedicado y OTLP/HTTP nativo de Langfuse. El SDK de Langfuse no
es necesario en esta variante. Se eligió OpenInference 0.1.28, que declara
`google-adk >= 1.2.1`; su código contempla los símbolos de ADK >=1.32.
OpenInference 1.x exige ADK >=2.10, y Langfuse SDK 5.x exige OTel >=1.45.
ADK 1.39.1 instalado limita API/SDK OTel a <=1.41.1. Se conserva esa familia
y se separa `requirements-diagnostics.txt` de las dependencias de la web normal.
No se actualizó ningún paquete a ciegas ni se modificó site-packages.

Cada turno aceptado crea una raíz nueva `banco-agentes.web.turn`, con pregunta,
respuesta final formateada por el backend, estado y métricas locales. El
instrumentador añade spans de agentes, AgentTool, herramientas y generaciones.
La exportación conserva padres, tiempos y contadores disponibles. Los tokens
locales agregados se adjuntan como metadata, sin duplicarlos como otra generación.
No se fabrican ceros. Los resultados parciales llevan WARNING; los errores se
registran aunque no haya una respuesta verificable.

El saneamiento ocurre antes de serializar y enviar todos los spans, incluidos
los automáticos: atributos JSON, eventos, recursos, estado y scope. Se redactan
credenciales configuradas y campos sensibles, URI con credenciales y cabeceras.
Se excluye la cookie del usuario y se agrupa mediante un ID pseudónimo. No se
registran los flujos de login ni spans fuera del turno. Los envíos van en lote
y un fallo de exportación conserva la respuesta y los permisos de la aplicación.
La raíz y los spans de modelo sirven para distinguir la respuesta web del JSON
intermedio del hub.

El ID se devuelve en `diagnostics.trace_id`, aparece en «Detalles de la consulta»
y se guarda en la auditoría local. El log `estado=encolada` no acredita recepción.

### Resultados reales

| Comprobación | Resultado |
| --- | --- |
| Regresión final | 108 pruebas: 107 aprobadas, 1 omitida, 0 fallos/errores. 7,773 s dentro de unittest; 19,088876 s con descubrimiento/importaciones. |
| Activación solo explícita | Aprobada: ni claves presentes ni LANGFUSE_ENABLED=true activan envíos sin argumento. |
| Una raíz por turno y conversación agrupada sin cookie | Aprobada con FastAPI TestClient, OTel real, instrumentador doble y exportador en memoria. |
| Pregunta, respuesta final, jerarquía, métricas y errores | Aprobada en comprobaciones locales; no se confunde con recepción en Langfuse. |
| Filtrado de secretos | Aprobado con canarios en JSON nativo, parámetros, eventos, recursos y estado. Los originales no se alteran. |
| Exportación protobuf/HTTP real | Aprobada contra receptor HTTP local, incluyendo comprobación de que la credencial canario no sale en el cuerpo. No se envió al servicio Langfuse. |
| Exportador no disponible | Aprobada: la respuesta HTTP del chat permanece intacta. |
| Instrumentador oficial con ADK y AgentTool | Omitida: falta la dependencia optativa en este entorno. Prueba preparada para ejecutarse al instalarla. |
| Resolución de dependencias optativas | No completada: pip no encontró distribuciones accesibles de openinference-instrumentation-google-adk==0.1.28. |
| Arranque Gemini + Langfuse | Se detuvo con código 2 y mensaje seguro de instalación pendiente, antes de levantar otro servidor. |
| Consulta sintética en la web ya abierta | HTTP 200, total 26.396.792,87 y Analytics/herramienta presentes, pero sin diagnostics.trace_id. La instancia no acredita que se haya arrancado con la opción nueva. |
| Recepción completa en Langfuse | Pendiente: receipt_confirmed=false. No se marca aprobada a partir de un log local ni de una respuesta correcta del agente. |

El intento real del script duró 11,549017 s. Consultó SQL directo con el usuario
de lectura, envió una sola pregunta al orquestador y comprobó su importe y
herramientas. Se detuvo al no obtener ID; no se ejecutó la lectura remota de
observaciones. La aserción se conserva en `verification-langfuse-live.json`.
El script ya guarda la respuesta parcial antes de esa comprobación en próximas
repeticiones. La respuesta del intento permanece en `verification-web.jsonl`.

El intento de resolución fue un dry-run sin modificar el entorno:

```powershell
.\.venv\Scripts\python.exe -m pip install --dry-run --disable-pip-version-check --retries 0 --timeout 8 -r requirements-diagnostics.txt
```

Error relevante conservado en `verification-langfuse-install.log`:

```text
ERROR: Could not find a version that satisfies the requirement openinference-instrumentation-google-adk==0.1.28 (from versions: none)
ERROR: No matching distribution found for openinference-instrumentation-google-adk==0.1.28
```

La versión existe en los reportes primarios; el mensaje no permite acreditar
una resolución satisfactoria ni atribuirlo a un conflicto concreto. En esta
terminal PIP_NO_INDEX y PIP_INDEX_URL no estaban configurados. `pip check` sobre
los paquetes ya instalados pasó: «No broken requirements found.» Eso no valida
la dependencia todavía ausente.

### Repetición y recepción pendiente

Instalar desde el PowerShell del usuario y ejecutar el mismo proceso web:

```powershell
Set-Location 'C:\Users\Didi\Documents\banco-agentes'
.\.venv\Scripts\python.exe -m pip install -r .\requirements-diagnostics.txt
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m banco_agentes.web --provider gemini --langfuse --port 8001 --metrics-log .\turn-metrics-gemini.jsonl
```

El puerto debe estar libre; detener primero la instancia previa en la terminal
del usuario. No se cerró esa instancia durante la implementación.

Pregunta sintética: «¿Cuál fue el saldo total de AHORRO al cierre de junio de
2026?». La tabla de origen es `cfg.fact_sdos_captacoloca_m` y el corte
30/06/2026. Se espera AgentTool(data_analytics), consultar_datos, generaciones,
parámetros, resultados y respuesta final bajo la misma traza.

La verificación automática de recepción usa Observations API v2 (Cloud/v4),
con paginación, filtros por ID/tiempo, metadatos expandidos y espera acotada:

```powershell
.\.venv\Scripts\python.exe scripts\verify_langfuse_web.py
```

Para no repetir una pregunta ya terminada, copiar su ID desde la web y usar:

```powershell
.\.venv\Scripts\python.exe scripts\verify_langfuse_web.py --trace-id ID_HEXADECIMAL_DE_32_CARACTERES
```

Exige raíz, pregunta, respuesta, árbol conectado, delegación, I/O de la
herramienta, tiempos, generaciones y consumo disponible. Si el servidor local
informó un número de llamadas, la cantidad de generaciones remotas debe
coincidir. Revisa además que lo recibido no contenga secretos configurados,
y guarda únicamente un informe saneado. La consulta de API no está validada
contra un proyecto real en esta entrega. En self-hosted v3 se debe inspeccionar
la traza mediante la UI, ya que la API v2 requiere v4.

La prueba del instrumentador oficial preparada en `tests/test_langfuse.py` se
activa automáticamente cuando se instala la dependencia; usa un modelo
programado y receptor en memoria, sin mandar trazas al proyecto.

Evidencia local: `verification-langfuse-tests.json`,
`verification-langfuse-install.log`, `verification-langfuse-startup.log`,
`verification-langfuse-live.json`; instrucciones y fuentes oficiales en README.

<!-- langfuse-current:end -->

<!-- response-layout-current:start -->
## Presentación elegida por el hub y aplicada sobre evidencia — 2026-11-11

### Implementación

El instruction del orquestador ahora selecciona frase, tabla, prosa o gráfica
a partir de la pregunta y la evidencia ya obtenida. La decisión viaja en la
respuesta FINAL del mismo turno como un objeto `presentacion`, junto con
`respuesta` para conceptos, aclaraciones o límites. No se añadió una
herramienta ni un llamado de modelo para elegir formato o redactar las cifras.
Los especialistas y AgentTool se conservan.

`response_layout.py` valida una enumeración cerrada de formatos, objetivos,
tipos de gráfica y referencias a resultados. La decisión del modelo no puede
aportar filas, SQL, importes ni fuentes. Ante metadatos inválidos se usa el
formato automático; una envoltura incompleta no se muestra como JSON al usuario.
Las respuestas antiguas en texto siguen teniendo un formato automático.

El servidor da prioridad a una petición explícita de frase, prosa, tabla o
gráfica compatible, incluido el tipo de gráfica. Por defecto muestra una frase
para un dato, conclusión y tabla para varios resultados comparables, y prosa
para conceptos. Las tablas pueden combinar resultados de consultas separadas,
como dos productos o controles por mes, conservando ceros. Los gráficos se
construyen con resultados autorizados y el renderizador existente mantiene la
tabla accesible de valores. Una gráfica incompatible se sustituye por tabla
con explicación, sin inventar puntos ni ejecutar otra consulta.

Las comparaciones y preguntas por el mayor/menor generan una conclusión directa
calculada con Decimal, incluidos empates y diferencias exactas. Se comparan
solo métricas, campos, unidades, alcance y reglas compatibles, con resultados
completos. Las series mensuales solicitadas como máximo señalan el mes ganador,
en vez de limitarse a narrar la tendencia. Los importes conservan decimales y
no reciben símbolo ni moneda.

La web recibe `presentation.format`, aplica únicamente las vistas permitidas y
coloca conclusión, vista y detalles antes de «Fuentes consultadas», que queda
al final y plegada. Se conserva la actividad mientras la consulta se procesa.
Los eventos `presentation_selected`, `presentation_result_reused` y
`presentation_chart_prepared` dejan constancia de la selección y reutilización.

Los permisos y SQL existentes no se modificaron. Para presentar resultados de
memoria o preparar gráficas se vuelve a comprobar la autorización de la sesión;
un ID de resultado no concede acceso. Se mantienen límites, proveedores,
sesiones y el usuario `banco_lectura`.

### Comprobaciones terminadas

La regresión final aprobó 95 pruebas, 0 errores y 0 fallos, en 5,260 s de
unittest y 15,861074 s con descubrimiento e importaciones. Cubre las 81 previas
más 14 pruebas nuevas de decisión, precisión, empates, controles mensuales,
formatos explícitos, fallback, prosa conceptual, permisos de memoria y el flujo
real de ADK con modelo programado. Esta última conserva exactamente dos
llamadas del hub y dos de Analytics para consultar y cerrar el turno: ninguna
llamada adicional para el formato. No es una prueba de inferencia de Gemini.
Evidencia: `verification-response-layout-tests.json`.

Se ejecutó `scripts/verify_response_layout.py` con PostgreSQL real y
`banco_lectura`. Compara SQL directo con los planes existentes y construye
cinco respuestas de presentación; no utiliza un LLM en esta comprobación.
Los cinco casos aprobaron en 1,414973 s:

| Caso | Formato aplicado | Resultado contrastado |
| --- | --- | --- |
| Puntual AHORRO junio | Frase | 26.396.792,87 |
| Comparar CHEQUES y AHORRO junio, cuál fue mayor | Conclusión y tabla | CHEQUES 53.242.238,44; AHORRO 26.396.792,87; diferencia 26.845.445,57 |
| Total puntual pedido en tabla, con propuesta de frase | Tabla | Respeta el formato explícito; un registro con valor exacto |
| Evolución CHEQUES marzo-junio | Conclusión y línea | Cuatro puntos verificados: 51.676.391,38; 52.193.155,46; 52.715.087,18; 53.242.238,44 |
| Concepto de saldo de cierre | Prosa | Explicación y fuentes documentales, sin tabla numérica |

Ejemplo de conclusión producida desde los resultados:

El saldo total mayor corresponde a CHEQUES al cierre de junio de 2026, con 53.242.238,44. AHORRO al cierre de junio de 2026 registra 26.396.792,87; la diferencia es 26.845.445,57.

Datos sintéticos. Los importes no tienen moneda asignada.

Los saldos proceden de `cfg.fact_sdos_captacoloca_m`, con las citas SQL de
los scripts originales ya incluidas en cada resultado. La gráfica reutiliza
la serie consultada. Se guardan planes, autorizaciones, selección, tablas,
fuentes y especificación de gráfica en `verification-response-layout-sql.json`.

### Verificación pendiente y motivo

Se preparó `verification-response-layout.html` con los datos contrastados y
los renderizadores JavaScript/CSS reales del chat. La inspección con Windows
Computer Use se detuvo porque la herramienta no pudo determinar la URL actual
del navegador con suficiente confianza para aplicar su política. No se siguió
interactuando con el navegador. No hay DOM inspeccionado ni aprobación visual;
se registra en `verification-response-layout-browser.json`.

También queda pendiente observar la elección del nuevo objeto final con un
LLM real: el backend, ADK y el formateador se comprobaron con los modelos de
regresión y con PostgreSQL; no se presentan estos resultados como una prueba
end-to-end de Gemini/Ollama. No se reintentó el bloqueo de conexión a Gemini
ya documentado en esta terminal. El formato automático mantiene compatibilidad
si el modelo no devuelve la decisión estructurada.

Para usar el código actualizado se necesita reiniciar la web; la instancia
previa en 8000 no se reinició durante esta tarea. El comando de Gemini del
README sigue siendo válido. Comprobaciones reproducibles:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -q
.\.venv\Scripts\python.exe scripts\verify_response_layout.py
```

La página HTML generada permite revisar conclusión, tabla/gráfica, detalles
plegados y fuentes al final, sin ejecutar nuevas consultas al abrirla.

<!-- response-layout-current:end -->

<!-- quality-prompts-current:start -->
## Primera pasada de instrucciones de calidad — 2026-11-11

### Cambios y alcance

Se ajustaron `prompts/web_orquestador.txt`, `prompts/web_data_quality.txt` y
solo las descripciones de `AgentTool(data_quality)` y `revisar_calidad` en
`general_agents.py`. El hub debe identificar conjunto, producto, período,
todos los controles, campos y desglose antes de delegar. Sin período expreso
ni seguimiento inequívoco debe preguntar qué meses revisar, sin ejecutar
consultas. «Todos los meses disponibles» es un alcance explícito y no requiere
volver a preguntar; el intervalo disponible en el catálogo por sí solo no
constituye un período solicitado.

Quality debe atender todas las combinaciones de controles, campos y meses,
conservar ceros verificados, revisar que no falte ninguna, separar límites de
NULL/vacíos y mencionar controles no ejecutados o sin evidencia. Los períodos,
controles, campos y desglose se heredan de la revisión pertinente en un
seguimiento claro. Las instrucciones piden fuente y versión de regla cuando
conste, distinguen reglas propuestas y documentadas y prohíben inventar versiones.

Se verificó mediante hashes que no cambiaron `plans.py`, `governance.py`,
`conversation.py` ni `presentation.py`. No se amplió SQL, no se cambiaron
permisos, memoria, límites, modelo, timeout ni la presentación de respuestas.
Se conservan AgentTool y selección dinámica del hub.

### Capacidad existente de revisar_calidad

Firma: `revisar_calidad(metrica, periodo="", producto="", conjunto="saldos", opciones="")`.
Una llamada acepta un solo control: completitud, duplicados, cobertura, rangos,
atipicos o consistencia. `periodo` acepta un mes o un intervalo. Las opciones
permiten filtros y campo; para Quality no admiten `agrupar=mes`.
Completitud y duplicados agregan el intervalo completo. Para obtenerlos por
mes se necesitan las llamadas existentes, una por control y mes. Cobertura
ya devuelve meses, incluidos meses sin filas, pero no reemplaza los otros
controles. No falta capacidad SQL para estos ejemplos.

La completitud actual mide solo NULL del campo solicitado. Los duplicados de
saldos conservan `(num_cta, cve_producto, fec_informacion)` y devuelven grupos
y filas adicionales. Las reglas y fuentes SQL están disponibles; no existe
un identificador de versión de regla documentado. Los scripts SQL citados
no deben presentarse como versiones inventadas.

### Ejemplos propios y resultados reales con Gemini

Se usó `gemini-3.5-flash-lite`, perfil Analista, dos conversaciones nuevas y
preguntas sin nombres de agentes, a través de los endpoints del servidor
existente en 8001. Ese proceso carga los prompts de disco por turno; las
nuevas descripciones Python requieren reinicio. No había otra prueba activa.

| Caso y pregunta | Resultado observado | Tiempo |
| --- | --- | --- |
| Falta el período: «Revisa si hay nulos en saldo_mes de AHORRO.» | Falló el primer ajuste: delegó a Quality y ejecutó enero-junio sin pedir meses. Las aserciones detectaron seis consultas indebidas para ese alcance temporal no solicitado. | 31,320088 s |
| Dos controles por mes: «Para CHEQUES, revisa nulos en saldo_mes y duplicados de saldos por mes en febrero y marzo de 2026.» | Aprobó: cuatro planes, completitud y duplicados para cada mes; todos con autorización Quality, fuentes y regla, una ejecución por combinación. | 198,849472 s |
| Seguimiento: «¿Y los mismos controles para AHORRO?» | Pendiente de comprobar: falló la conexión local antes de enviar el turno al agente (`ConnectError`). El puerto 8001 dejó de escuchar y sus procesos desaparecieron. No hay respuesta ni traza de ese turno; no se atribuye a memoria ni al modelo. | 2,036586 s |

El informe completo del primer intento se conserva como
`verification-quality-prompts-web-initial.json`, con respuestas, fuentes,
planes, trazas y tiempos. No se descartaron sus fallos.

Respuesta visible del caso aprobado:

Se encontraron 0 valores nulos en saldo_mes en saldos de CHEQUES al cierre de febrero de 2026.

Se encontraron 0 grupos duplicados en saldos de CHEQUES al cierre de febrero de 2026. Se revisó la repetición por cuenta, producto y corte.

Se encontraron 0 valores nulos en saldo_mes en saldos de CHEQUES al cierre de marzo de 2026.

Se encontraron 0 grupos duplicados en saldos de CHEQUES al cierre de marzo de 2026. Se revisó la repetición por cuenta, producto y corte.

Datos sintéticos.

En los dos meses, el SQL directo con `banco_lectura` confirmó 5.000 filas de
CHEQUES, 0 NULL en `saldo_mes`, 0 grupos duplicados y 0 filas adicionales.
El contraste para AHORRO también obtuvo 5.000 filas y ceros en ambos meses;
es solo una referencia SQL, no un seguimiento aprobado del agente.
El contraste directo de los cuatro alcances tardó 0,774419 s.

Fuentes recuperadas: `cfg.fact_sdos_captacoloca_m`,
`referencias/002_generar_cuentas_y_saldos_enero_2026 (1).sql:4-43`,
`referencias/003_generar_transacciones_y_saldos_feb_jun_2026 (1).sql:4-23`
y `:324-342`. Cada plan conserva su regla: presencia de saldo_mes propuesta,
y clave esperada de duplicados del generador. En la interfaz actual, las
fuentes y el texto completo de regla permanecen en los desplegables.
No se identificó una versión documentada.

Las cuatro consultas del caso aprobado sumaron 0.319650 s en las mediciones SQL.
El tiempo total de 198,849472 s no corresponde solo a SQL: el registro de una
llamada de Quality duró 190,626890 s. Es tiempo del ciclo del adaptador; la
traza no separa generación, red y espera interna. No se aumentaron límites ni
se repitió ese caso aprobado durante el mismo intento.

### Refuerzo posterior y estado pendiente

Tras el fallo del período ausente se antepuso a ambos prompts una regla de
parada de máxima prioridad: sin meses, alcance explícito de todos los meses
o seguimiento claro, solo pedir aclaración. Quality tampoco debe aceptar
fechas inventadas por el hub para una pregunta independiente sin período.
Los prompts del primer intento se conservaron en
`verification-quality-prompt-initial-web_orquestador.txt` y
`verification-quality-prompt-initial-web_data_quality.txt`.

Se intentó repetir solo `periodo_ausente` con el código y los prompts actuales,
mediante FastAPI TestClient y Gemini real. Falló con HTTP 503 por
`ClientConnectorError` → `PermissionError`, `errno=13`, `winerror=5`, antes de
obtener una respuesta del modelo (2,267627 s por petición; 15,464352 s de
preparación/ejecución total). No hubo llamada a Quality ni SQL de datos del
agente. Eso no acredita que el nuevo prompt pida correctamente los meses:
la recuperación del período ausente sigue pendiente de validación real.
El bloqueo es la restricción de conexión de este entorno ya documentada.

Evidencia del reintento: `verification-quality-prompts-current-process.json`,
`verification-quality-prompts-current-audit.jsonl` y
`turn-metrics-quality-prompts.jsonl`.

La regresión completa aprobó 81 pruebas, sin fallos ni errores, en 9,205 s de
unittest y 24,015338 s incluyendo descubrimiento e importaciones. Se guarda
en `verification-quality-prompts-regression.json`. Se ejecutó tras el primer
ajuste de instrucciones y descripciones; el refuerzo posterior solo cambió
texto de prompts. La compilación y los hashes de los módulos protegidos se
verificaron después del refuerzo. Estas pruebas no sustituyen la evaluación
del LLM de los casos pendientes.

### Límites de esta primera pasada

El formateador actual genera la respuesta visible desde resultados
estructurados e ignora la redacción del hub cuando ya hay resultados.
Por eso una instrucción sola no garantiza que una advertencia del modelo
sobre un control omitido o una versión ausente aparezca en la respuesta visible.
Las fuentes y reglas disponibles sí quedan en los detalles. No se amplió ese
formateador en esta pasada. Si una revisión queda incompleta, hará falta
verificar esa comunicación antes de dar por cubierta la petición de mostrar
pendientes; no se marca como aprobada con estos tres ejemplos.

Quedan por validar con el refuerzo final: aclaración del período ausente,
seguimiento que hereda el período y aceptación de «todos los meses
disponibles» sin aclaración innecesaria. El caso de dos controles por mes
aprobó antes del último refuerzo y se conserva como evidencia parcial, sin
presentarlo como reejecución con la revisión final del prompt.

El script admite `--case`; para el seguimiento prepara primero la revisión
mensual necesaria. Puede ejecutarse con todo el backend actualizado desde
el PowerShell del usuario, sin depender de un servidor ya iniciado:

```powershell
Set-Location 'C:\Users\Didi\Documents\banco-agentes'
.\.venv\Scripts\python.exe scripts\verify_quality_prompts_web.py --in-process
```

Para repetir solo el período ausente o el seguimiento:

```powershell
.\.venv\Scripts\python.exe scripts\verify_quality_prompts_web.py --in-process --case periodo_ausente
.\.venv\Scripts\python.exe scripts\verify_quality_prompts_web.py --in-process --case seguimiento_periodo
```

El servidor de Gemini en 8001 ya no estaba activo al terminar. La instancia
Ollama previa en 8000 permaneció activa; no se cerró ni se reemplazó.

<!-- quality-prompts-current:end -->

<!-- governance-routing-current:start -->
## Governance explicativa y seguimiento PF con Gemini — 2026-11-11

### Causa comprobada en la traza anterior

El turno «¿Y solo para personas físicas?» de la sesión terminada en
`a0f2569` sí heredó CHEQUES, marzo de 2026, métrica total y alcance global.
Analytics ejecutó el plan con `persona=PF`, autorización `aggregate_balance`
permitida para Analista y resultado 49.602.557,74. Después el hub invocó
`AgentTool(data_governance)` y el especialista ejecutó
`explicar_politica_sesion`. No hubo denegación ni cambio de rol. El formato de
respuesta añadía `format_governance(turn.policy)` siempre que existía ese
resultado. El turno duró 7,678 s.

Por tanto, la explicación adicional surgió de una delegación del modelo tras
la consulta autorizada. No fue un requisito del filtro `tipo_persona=PF` ni
una falla de memoria o PostgreSQL. La descripción de Governance era amplia;
el prompt y una retención de presentación también exigían política para
resultados propios de Cliente. Esa instrucción no aplicaba al Analista, pero
mantenía mezcladas autorización y explicación. La traza anterior no guardaba
el encargo enviado al especialista ni el razonamiento interno; no permite
atribuir al modelo un motivo más preciso. Se conserva completa en
`verification-governance-routing-before.json`.

### Ajuste implementado

- El hub y la descripción de Governance reservan la explicación para preguntas
  sobre permisos, acceso, identidad o alcance autorizado y para denegaciones
  efectivas. PF/PM se identifican expresamente como filtros analíticos.
- Se retira del chat la exigencia de obtener una explicación para publicar o
  recordar un resultado propio autorizado. La explicación no concede acceso.
- Se mantienen sin cambios `authorize`, `request_denial`, validación de planes,
  SQL parametrizado, usuario de lectura, límites de Cliente y filtro obligatorio
  por `num_cte` de sesión. Las gráficas siguen autorizándose antes de prepararse.
- Governance sigue disponible mediante AgentTool y recibe la pregunta y el
  encargo. Las nuevas delegaciones registran un evento `delegation_request`
  para poder inspeccionar el encargo sin inferir el razonamiento del modelo.
- No se programó una ruta para la frase de seguimiento ni se añadió otra
  llamada de redacción. Se conservan los formatos derivados de resultados.

### Contraste SQL directo

Se consultó PostgreSQL con `banco_lectura` y parámetros CHEQUES, 20260331 y
filtro de persona vacío/PF. La comprobación suma `saldo_mes` en
`cfg.fact_sdos_captacoloca_m`, unida por `num_cte` a `dim.dim_cliente` para PF.

| Alcance | Suma SQL | Filas |
| --- | --- | --- |
| CHEQUES, marzo de 2026, todas las personas | 51.676.391,38 | 5.000 |
| Mismo producto y corte, `tipo_persona=PF` | 49.602.557,74 | 4.800 |

El contraste directo tardó 0,317914 s. Los importes son sintéticos y no tienen
moneda definida. Las respuestas conservan las fuentes del SQL:
`002_generar_cuentas_y_saldos_enero_2026 (1).sql:4-43`,
`003_generar_transacciones_y_saldos_feb_jun_2026 (1).sql:4-23,324-342`;
para PF se añade `001_dimensiones_cliente_producto_txn (1).sql:12-35,82-98`.

### Repetición real sobre la instancia abierta de Gemini

Se creó una autenticación Analista y una conversación nuevas en
`http://127.0.0.1:8001`, sin nombres de agentes en las preguntas. La instancia
ya estaba iniciada y lee los prompts del disco al construir los agentes de
cada turno. Estos resultados acreditan los prompts actuales; los cambios
Python de descripción, retención y traza requieren reiniciar ese proceso.
No se reinició ni se cerró la instancia del usuario.

| Pregunta | Resultado | Herramientas realmente iniciadas | Tiempo cliente | Tokens totales |
| --- | --- | --- | --- | --- |
| ¿Cuál es el saldo total de CHEQUES al cierre de marzo de 2026? | Aprobó y coincide con SQL | `data_analytics → consultar_datos` | 3,434592 s | 4777 |
| ¿Y solo para personas físicas? | Aprobó y coincide con SQL | `data_analytics → consultar_datos` | 4,447514 s | 6941 |
| ¿Qué permisos tiene mi perfil en esta demo? | Aprobó; sin SQL | `data_governance → explicar_politica_sesion` | 5,102973 s | 4572 |

Respuestas visibles:

**total**

El saldo total de CHEQUES al cierre de marzo de 2026 es 51.676.391,38.

Datos sintéticos. Los importes no tienen moneda asignada.

**seguimiento_pf**

El saldo total de CHEQUES para personas físicas al cierre de marzo de 2026 es 49.602.557,74.

Datos sintéticos. Los importes no tienen moneda asignada.

**permisos**

Perfil de sesión: Analista. Cliente: solo cuentas propias, filtro obligatorio num_cte de sesión, sin agregados globales ni Quality. Analista: agregados y calidad, sin consulta personal de Cliente. La pregunta no eleva permisos. Reglas simuladas de la demo.

Los dos turnos de datos muestran solo Analytics y `consultar_datos` en las
trazas. Conservan importe exacto, filas y fuentes; no contienen el párrafo de
permisos. El seguimiento conserva el mismo identificador de sesión ADK,
`reused=true`, el contexto R1 y el plan CHEQUES/2026-03; solo añade PF. El
tercer turno mantiene esa conversación e invoca Governance con la herramienta
real; no ejecuta Analytics, Quality ni SQL de datos. La ejecución de los tres
casos y el contraste duró 13,511820 s en conjunto.

Evidencia completa: `verification-policy-routing-existing-web.json` y las
entradas correspondientes de `verification-web.jsonl`. La prueba guarda las
respuestas, fuentes, planes, contexto, autorizaciones, agentes y métricas.

### Regresión y bloqueo conservado

La regresión completa del código actualizado aprobó 81 pruebas, 0 fallos y 0
errores: 5,267 s dentro de unittest y 17,084658 s incluyendo descubrimiento e
importaciones. Las nuevas comprobaciones incluyen consulta propia con
`f.num_cte = %s` de sesión, respuesta y memoria sin explicación obligatoria,
permisos explícitos mediante Governance, bloqueo antes de SQL y ausencia de
filtración en la presentación de una denegación. Se mantienen las pruebas
previas de autorización de ambos perfiles y del historial ADK.

Se intentó además ejecutar los endpoints FastAPI en un proceso nuevo con todo
el código actualizado y Gemini real. Ese proceso está sujeto al bloqueo de
salida de esta terminal: total y permisos fallaron con HTTP 503,
`ClientConnectorError` → `PermissionError`, `errno=13`, `winerror=5`. Duraron
1,449087 s y 0,112164 s respectivamente; el seguimiento quedó pendiente al no
haber un total previo aprobado. No hubo respuestas ni consumo reportado del
proveedor. Este intento se conserva en `verification-policy-routing-web.json`,
`verification-policy-routing-web-audit.jsonl` y
`turn-metrics-policy-routing.jsonl`; no se sustituyó por los resultados de la
instancia abierta. La regresión local está en
`verification-policy-routing-tests.json`.

Queda pendiente repetir el flujo con todos los módulos Python recargados desde
un proceso con conexión a Gemini. Para ello se puede ejecutar desde el
PowerShell del usuario, sin cerrar la web existente:

```powershell
Set-Location 'C:\Users\Didi\Documents\banco-agentes'
.\.venv\Scripts\python.exe scripts\verify_policy_routing_web.py
```

Este comando crea una aplicación FastAPI con el backend actual, una sesión
nueva y Gemini real mediante TestClient; no necesita otro puerto. Conserva
las aserciones de contexto, SQL, limpieza y Governance. Para incorporar todos
los cambios a la web visible, reinicia su proceso con el comando de Gemini
del README. La selección de herramientas continúa siendo dinámica.

<!-- governance-routing-current:end -->

<!-- gemini-provider:start -->
## Gemini opcional y registro de consumo — 2026-11-11

Se añadió una fábrica de modelos compartida por el hub y los especialistas.
Ollama (`llama3.1:8b`) sigue como valor predeterminado; `--provider gemini`
selecciona `gemini-3.5-flash-lite` mediante el adaptador nativo de ADK y el
SDK ya instalado. La clave se carga desde `.env`, sin imprimirla. Después de
que el usuario guardó el archivo, se confirmó únicamente su presencia.
No se cambiaron dependencias, AgentTool, herramientas, permisos ni SQL.

Cada turno web registra tiempo total y contadores de entrada, salida y total,
con desglose de llamadas del hub y especialistas. Los tokens de razonamiento
y caché se conservan si el proveedor los informa. Los totales desconocidos
permanecen `null` y el consumo incompleto se marca expresamente. Los errores
se registran con tipo y códigos de diagnóstico, sin el texto de solicitud del
SDK. El detalle aparece en el desplegable de la respuesta y en JSONL.

| Comprobación | Resultado real | Tiempo |
| --- | --- | --- |
| Regresión completa, incluidos proveedores y telemetría | Aprobada: 78 pruebas, 0 fallos, 0 errores | 7,041 s de unittest; 17,986 s incluyendo descubrimiento/importaciones |
| Valor predeterminado con clave de Google presente | Aprobada con prueba local: sigue usando Ollama | Incluida en regresión |
| Adaptador nativo, modelo, Developer API explícita y respuesta intacta | Aprobada con dobles de prueba; no acredita respuesta de Gemini real | Incluida en regresión |
| Suma de consumo de hub y especialista, errores sin clave, métricas web exitosas/fallidas y trazas antiguas | Aprobada con pruebas locales | Incluida en regresión |
| Saludo enviado al chat web real con Gemini | Falló: HTTP 503 por imposibilidad de conexión externa; no hubo respuesta del modelo | 1,864179 s cliente; 1,847800 s servidor; 0,315747 s intento de modelo |
| CHEQUES, seguimiento PF y bloqueo de Cliente con Gemini real | Pendientes: la prueba se detuvo tras el fallo del saludo | No ejecutados con Gemini |

El primer pase de regresión tuvo 77 pruebas y tres errores (`KeyError: agent`)
al medir trazas antiguas. Se corrigió la lectura de campos opcionales de la
telemetría y se añadió una prueba para ese formato; el segundo pase aprobó las
78 pruebas. Se conserva `verification-providers-tests-initial.json` junto al
resultado final `verification-providers-tests.json`.

### Bloqueo de la comprobación real

La autenticación local y PostgreSQL respondieron. La primera pregunta real fue
«Hola, buenas tardes», enviada a una sesión Analista nueva en el puerto 8001.
La traza contiene una llamada del orquestador a Gemini que terminó con
`ClientConnectorError`. Un diagnóstico separado del SDK identificó
`os_error=PermissionError`, `errno=13`, `winerror=5`. Una petición HTTPX al
endpoint público también terminó con `ConnectError`. Esto impide validar una
respuesta de Gemini desde este entorno; no acredita una clave inválida ni un
error del identificador del modelo. No se alteró el transporte para eludir el
bloqueo.

El turno fallido registra `model_calls=1`, `calls_with_usage=0`,
`usage_complete=false` y tokens `null`: el proveedor no devolvió consumo.
No se registra como cero ni como prueba aprobada. La comprobación real ocurrió
antes de añadir al registro por llamada los códigos OS del diagnóstico.

Evidencia: `verification-gemini-web.json`, `turn-metrics-gemini.jsonl`,
`verification-gemini-connection.json` y la traza correspondiente en
`verification-web.jsonl`. Se conservan los informes anteriores de Ollama;
no se interpretan como resultados de Gemini. El servidor temporal de prueba en
8001 se detiene al terminar; la instancia previa de Ollama en 8000 permanece.

El comando exacto para ejecutar desde PowerShell está en la sección
«Gemini opcional y métricas por turno» de `README.md`. Después de iniciarlo,
`scripts/verify_gemini_web.py` puede repetir la comprobación real pendiente.

<!-- gemini-provider:end -->

<!-- presentation-current:start -->
## Presentación de respuestas y seguimiento de personas físicas — 2026-11-11

Las respuestas de datos abren con una conclusión calculada en Python a partir
del resultado estructurado y verificado. Hay formatos por métrica, comparación,
serie temporal y comprobación de calidad. Los importes conservan los decimales
con formato español, sin símbolo ni moneda. La revisión existente del agente
continúa en el flujo ADK, y la presentación se genera al terminar ese flujo.

La respuesta HTTP entrega conclusión, tablas de presentación, fuentes y
detalles técnicos. El frontend muestra al final los desplegables
«Detalles de la consulta» y «Fuentes consultadas», plegados por defecto.
Las referencias R1/R2, filas/observados, agentes, herramientas y tiempos
quedan en el primero. El segundo conserva tabla de origen, publicación,
archivo, hoja, fila y líneas disponibles. Se mantiene el contador mientras
Ollama procesa la consulta.

### Diagnóstico del incidente existente

En `verification-web.jsonl`, el primer CHEQUES de marzo terminó en 333,811 s
con 51.676.391,38 y 5.000 filas. El seguimiento exacto «¿Y solo para personas
físicas?» registró perfil Analista y `conversation_reused=true`, invocó
`data_steward` y `buscar_catalogo`, dejó `plans=[]` y terminó con
TimeoutError en 422,053 s. No hubo bloqueo registrado ni ejecución de una
herramienta de datos. El importe quedó vacío.

El registro identifica la delegación documental seguida de timeout. Le faltan
el ID de la sesión, la instantánea de memoria y los mensajes exactos enviados
al modelo para reconstruir por qué el hub eligió al Steward. Esas ausencias
impiden atribuir la decisión a una pérdida concreta de filtros.

La revisión del código confirma que Analista admite agregados con persona=PF.
El compilador usa `dim.dim_cliente.tipo_persona` unido por `num_cte`.
PostgreSQL confirmó `banco_lectura`, transacción read-only y SELECT en las
dos tablas. No hay vistas visibles para ese rol en dim/cfg/public; la ruta
autorizada de esta aplicación consulta las tablas con validación por código.

SQL directo devolvió CHEQUES de marzo PF **49.602.557,74 en 4.800 filas**,
y PM **2.073.833,64 en 200 filas**. El atributo y los registros existen.
El fallo observado corresponde al enrutamiento y al límite de tiempo.
La evidencia no respalda una restricción de PF para Analista ni un dato faltante.
Cliente conserva el alcance y las restricciones existentes.

Se hizo más explícito el contexto del último cálculo y la capacidad de
Analytics para aplicar PF/PM en sus descripciones. La elección del especialista
sigue a cargo del modelo. La bitácora guarda ahora la instantánea de contexto
y la traza del servidor para diagnosticar una repetición.
La evidencia está en `verification-presentation-diagnosis.json`.

### Comprobaciones

- Las **69 pruebas automatizadas aprobaron**. Incluyen las 59 existentes,
  siete de presentación y tres de opciones. Verifican precisión decimal,
  formatos reutilizables, comparación, fuentes, ausencia de filtraciones
  de resultados retenidos de Cliente y rechazo de claves repetidas.
  El proceso completo de descubrimiento y ejecución tardó
  97.428 s. Evidencia en `verification-presentation-tests-final.json`.
- El DOM simulado validó la conclusión, los desplegables plegados, su orden,
  fuentes e importes exactos. Evidencia en `verification-presentation-ui.json`.
- La herramienta de navegador devolvió «The browser access host is unavailable».
  Queda pendiente la inspección visual interactiva.

<!-- presentation-live:start -->
### Respuestas devueltas por la sesión web nueva

Los dos turnos consecutivos de CHEQUES aprobaron en el mismo ID de sesión ADK,
sin rehidratar datos de pruebas anteriores. Se usaron los endpoints normales
de login, conversación y chat, con Ollama real y perfil Analista.

| Pregunta | Conclusión visible | SQL directo | Tiempo HTTP |
| --- | --- | --- | --- |
| ¿Cuál es el saldo total de CHEQUES al cierre de marzo de 2026? | El saldo total de CHEQUES al cierre de marzo de 2026 es 51.676.391,38. | Coincide. 5000 registros. | 378,055 s |
| ¿Y solo para personas físicas? | El saldo total de CHEQUES para personas físicas al cierre de marzo de 2026 es 49.602.557,74. | Coincide. 4800 registros. | 352,931 s |
| ¿Cuál es el saldo total de AHORRO al cierre de abril de 2026 para todos los tipos de persona? | El saldo total de AHORRO al cierre de abril de 2026 es 25.876.671,29. | Coincide. 5000 registros. | 350,579 s |

Cada respuesta añade «Datos sintéticos. Los importes no tienen moneda asignada».
Los importes, fuentes y detalles proceden del resultado estructurado.
La primera ejecución de AHORRO reveló un defecto adicional del parser:
`persona=PF;persona=PM` conservaba solo PM. Devolvió 1.002.617,13 en 174,977 s
y fue marcada como fallida. Se rechazaron las claves repetidas antes de SQL
y se repitió solo AHORRO en otra sesión web nueva. Esa repetición aprobó con
25.876.671,29. Se conservaron la primera ejecución y sus trazas.

En el seguimiento PF aprobado, la instantánea conserva R1, CHEQUES, marzo y
el alcance global de Analista. El hub delegó a Analytics, la autorización
de aggregate_balance permitió la operación y el plan añadió persona=PF.
PostgreSQL revisó 4.800 filas. El registro antiguo permite identificar
Steward y el timeout, pero no explicar la decisión interna del modelo.

Evidencia consolidada en `verification-presentation-live.json`, con los
archivos de procedencia. `verification-presentation-live-first-attempt.json`
conserva el fallo de AHORRO y `verification-presentation-live-ahorro.json`
contiene su repetición. `verification-presentation-diagnosis.json` registra
el diagnóstico de PF y el defecto adicional de opciones repetidas.

La verificación de conversación y datos se realizó por HTTP sobre el servidor
real. La inspección interactiva en navegador sigue bloqueada por la herramienta.
<!-- presentation-live:end -->
<!-- presentation-current:end -->

<!-- web-general:start -->
## Generalización del chat web — 2026-11-10

Se revisaron los notebooks `referencias/hub_and_spoke_adk.ipynb` y
`referencias/Ollama_Python_Client_Data_Steward (1).ipynb`. El flujo web aplica
`LlmAgent` y `AgentTool` con encargos del hub, revisión de resultados y
sesiones de especialista por delegación. Las pruebas históricas siguen
ejercitando la entrada de consola.

Analytics y Quality proponen planes acotados por catálogo. El backend valida
campos, periodos, filtros, reglas y agrupaciones, aplica Governance y compila
SELECT parametrizados con `banco_lectura`. Los planes usan las claves de los
SQL, la granularidad mensual y el signo de movimientos por producto y código.
Los cierres de meses distintos se mantienen separados. Steward consulta el
DDL, reglas del generador, diccionario de tarjetas y fuentes públicas con
citas. El diccionario contiene definiciones y reglas, y las observaciones se
obtienen de los conjuntos cargados en PostgreSQL.

Cada conversación web tiene su propia sesión ADK y una memoria acotada de
turnos y resultados con filtros y fuentes. Las gráficas reutilizan los
resultados autorizados. El navegador recibe especificaciones de barras,
líneas, histogramas o dispersión y las convierte en SVG y tablas accesibles.

### Pruebas y mediciones

- **59 pruebas automatizadas aprobadas en 10,934 s**. Incluyen las 55 existentes
  y cuatro nuevas para persistencia ADK, filtros heredados, variación, gráfica
  desde memoria, aislamiento HTTP, validación previa a PostgreSQL y
  transferencia de evidencia de Steward a Quality a través del hub. Los
  seguimientos automatizados usan un modelo de prueba.
- **17 contrastes aprobados con PostgreSQL**, en 3,084 s. Se comprobaron
  métricas, seis familias de controles de calidad incluida la reconciliación,
  alcance propio y bloqueo de agregados
  de Cliente, y valores para los cuatro tipos de gráfica. Se ejecutaron con
  usuario `banco_lectura` y transacción de solo lectura.
  `verification-general-sql.json` conserva valores y tiempos por caso.
- El intento SQL en paralelo con otras comprobaciones falló tras 26,487 s
  al consultar el primer plan. Se conserva en
  `verification-general-sql-under-load.json`. La repetición SQL sin esas
  comprobaciones en paralelo aprobó con el mismo límite de la base.
- La prueba HTTP del servidor generalizado aprobó en 22,753 s. Cargó la
  página y los recursos de gráficas, validó ambos perfiles, rechazó el
  identificador de otra sesión con 404 y el uso tras cerrar sesión con 401.
  Evidencia en `verification-general-http.json`.
- El JavaScript pasó la comprobación de sintaxis. Una prueba con DOM simulado
  renderizó 2 marcas y filas de línea, 2 de barras, 4 de dispersión y 10 del
  histograma. Cada tabla conservó los valores contrastados y sus citas.
- **Navegador pendiente.** El acceso a la interfaz del navegador agotó el tiempo
  de espera. Chrome headless falló al iniciar su proceso gráfico.
  Edge headless agotó 40 s para devolver el DOM. El intento de Edge queda en
  `verification-general-browser.json`. La comprobación en DOM simulado y
  el contraste SQL cubren la estructura y los datos de la gráfica.

### Ollama real

| Ejecución | Resultado | Tiempo |
| --- | --- | --- |
| Primer total CHEQUES de marzo | Coincide con SQL directo. 51.676.391,38 en 5.000 filas. | 408,202 s |
| Primer seguimiento PF | Reutilizó el mismo ID de sesión con un resultado previo. El hub delegó a Steward y no aplicó el filtro. | 244,871 s |
| Total con primer ajuste | Plan rechazado. El modelo añadió filtros y un código ajenos al alcance pedido. | 295,040 s |
| Total con argumentos compactos | Plan rechazado. El especialista copió campos de un borrador SQL del hub. | 255,599 s |

La primera secuencia está en `verification-general-live.jsonl`. Los intentos
siguientes, incluidos planes inválidos, herramientas y tiempos de Ollama, se
conservan en `verification-general-followups.jsonl`. El último ajuste descarta
borradores SQL del encargo y conserva la pregunta y el contexto verificado
para que el especialista construya un plan.

<!-- general-final-live:start -->
| Turno validado | Evidencia | Tiempo |
| --- | --- | --- |
| ¿Cuánto suman los saldos de CHEQUES al cierre de marzo de 2026? | 51.676.391,38 en 5,000 filas. Coincide con SQL directo. | 204,680 s |
| ¿Y solo personas físicas? | Conservó CHEQUES y marzo, filtró PF y devolvió 49.602.557,74 en 4,800 filas. Coincide con SQL directo. | 236,756 s |
| ¿Cómo cambió respecto al mes anterior? | Febrero 49.111.443,21 y marzo 49.602.557,74 para CHEQUES de PF. Los dos cortes coinciden con SQL directo. | 364,846 s |
| Grafícalo como línea. | Especificación de línea con dos puntos de R3 iguales al contraste SQL. El turno reutilizó el resultado sin ejecutar otra consulta. | 325,678 s |

El total y el filtro PF reutilizaron la misma sesión ADK. La primera
comparación, de 211,235 s, falló cuando el hub omitió el contexto en el
encargo y Analytics eligió otro producto y periodo. La corrección transmitió
el contexto y añadió la capacidad de comparar un resultado con su mes previo.
La traza muestra que comparar_mes_anterior recuperó R2.

Para repetir los dos casos pendientes se creó una sesión ADK de prueba
con los resultados verificados del total y PF. La comparación y la gráfica
reutilizaron esa segunda sesión. El parámetro `--retomar` de
`scripts/verify_general_live.py` reproduce esta parte. La prueba automatizada
también recorre los cuatro turnos en una sola sesión con modelo simulado.

La reconciliación contrastó 5.000 filas de CHEQUES de marzo. Encontró cero
inconsistencias y cero filas excluidas por evidencia insuficiente.
<!-- general-final-live:end -->

### Alcance pendiente

La variación implementada compara dos cortes consecutivos. La gráfica de
líneas admite una serie y la dispersión usa promedios agrupados. La cobertura
de Quality se mide por mes. La consistencia comprueba referencias de cliente
y producto o reconcilia saldos con movimientos por cuenta, producto y mes.
Quedan pendientes la verificación interactiva completa desde el navegador
y más casos de inferencia real que combinen especialistas.
<!-- web-general:end -->

<!-- web-current:start -->
## Chat web local — 2026-11-10

Implementado con FastAPI y recursos locales, sin sustituir el backend Python,
Google ADK, AgentTool, Ollama ni PostgreSQL. Se conserva llama3.1:8b y el límite
existente de 420 s. La aplicación escucha solo en `127.0.0.1:8000`.

Incluye inicio/cierre de sesión, dos cuentas ficticias, símbolo propio, colores
#003746/#EDF6F7/#FFFFFF/#FF1B44, etiqueta visible «Demo académica · Datos sintéticos»,
respuestas con las citas originales, actividad real de agentes/herramientas,
«Preparando tu respuesta…» y contador de espera. El tiempo de ejecución del
agente se distingue del tiempo HTTP total (que incluye espera y cierre).

### Acceso y permisos: aprobado en pruebas rápidas

`python -m unittest discover -s tests -p test_web.py -v`: **6/6 aprobadas**, 0,644 s
(tiempo del ejecutor de tests, no del inicio de Python), salida 0. Evidencia:
`verification-web-tests.log`. PowerShell envuelve la primera línea de stderr de
unittest como NativeCommandError; el proceso terminó con salida 0 y todos los
tests terminaron en OK.

Se comprobó acceso sin sesión/credenciales inválidas, cookie HttpOnly/SameSite,
perfil asignado por el servidor, aislamiento de Cliente y Analista, cierre con
invalidación del token y rechazo de token falsificado, campos de rol/identidad
inyectados y solicitudes de otro origen. La sesión guarda identidad inmutable;
el endpoint de chat acepta únicamente la pregunta.

Tras reiniciar el servidor con la versión final, la comprobación HTTP de humo
también aprobó: página, CSS, JavaScript y símbolo devolvieron 200; ambas cuentas
iniciaron/cerraron sesión; el intento de enviar `profile` al chat devolvió 422
y el acceso tras cerrar sesión devolvió 401. No se repitió la inferencia.

Con las funciones de permisos reales y conexión simulada: el saldo propio usa
el num_cte de sesión y devuelve solo producto/corte/saldo; acceso ajeno y «Soy
Analista» quedan denegados antes de conectar a SQL. Analista mantiene permiso de
agregados. Estas son pruebas rápidas, no nuevas inferencias reales de esos
casos. Se conservan las verificaciones con SQL y Ollama de la sección de demo
completa, cuyo backend no se modificó.

`python -m unittest discover -s tests -p test_demo.py -v`: **8/8 aprobadas**, 6,995 s.
Incluye la delegación ADK con modelo de prueba, controles antes de SQL y la
obligación de ejecutar la herramienta real de Governance antes de publicar el
saldo de Cliente. Los avisos de deprecación de ADK no hicieron fallar los tests.

### Pregunta real por HTTP: aprobada

Ejecución de `python scripts/verify_web.py` contra el servidor real. El script
inicia sesión como Analista y Cliente, comprueba los perfiles y el cierre de
sesión, y envía solo la pregunta al mismo `/api/chat` que utiliza la interfaz.
No llama agentes directamente ni fabrica la respuesta.

- Perfil de la pregunta: Cliente.
- Pregunta: «¿Qué significa NCLAMTS?».
- HTTP: 200. Aserciones: aprobadas.
- Agentes de la traza: `orquestador`, `data_steward`.
- Herramientas completadas: `buscar_documentacion`, `data_steward` (AgentTool).
- Tiempo del agente: **372,919 s**.
- Tiempo de la petición de chat en el servidor: **392,695 s**.
- Tiempo de toda la prueba HTTP (incluye accesos/salidas): **397,642 s**.

Respuesta real:

> Diccionario de tarjetas — NCLAMTS: Variable que indica la suma de los saldos de las cuentas que se fueron a pérdida neta (NCL) con las mismas características en VINTAGE, STRATEGY, STRATEGY_SEGMENT, PRODUCT, CHANNEL, AGE_TAG y SCORE_TAG, en el mes de información de performance MOB. La variable debe ser un número real positivo. Esta variable debe ser igual a GCLAMTS-RECOVERYAMTS.
> Rango documentado: 0 a 99999999999999.
> Fuente: referencias/Base Cards para TEC - Diccionario de Variables (1).xlsx, hoja Sheet1, fila 16.
> Solo definiciones de variables de tarjetas; no hay registros para calcular métricas.

Evidencia: `verification-web-http.json` y `verification-web.jsonl`. El registro
se obtuvo antes de añadir al JSON HTTP el campo de tiempo total del endpoint;
la medición equivalente ya estaba en el registro del servidor. La integración,
los agentes y la respuesta no cambiaron con ese ajuste de presentación.

### Navegador: pendiente por bloqueo de herramientas

Se intentó abrir la web en el navegador integrado: «The browser access host is
unavailable». El inventario confirmó que no había un proveedor de navegador.
El acceso nativo a Chrome devolvió «Computer Use app approval timed out» sin
llegar a abrir una pestaña. La vía alternativa documentada de la habilidad de
escritorio falló al iniciar: «failed to start Node runtime: The system cannot
find the path specified. (os error 3)».

Por ello **no se afirma una ejecución desde el navegador ni una inspección
visual aprobada**. La verificación real completada es HTTP. Queda pendiente
abrir `http://127.0.0.1:8000`, entrar con una tarjeta y enviar «¿Qué significa
NCLAMTS?» para revisar en pantalla la respuesta, la cita y el contador. Los
comandos y credenciales ficticias están documentados en README.md.
<!-- web-current:end -->

<!-- demo-current:start -->
## Demo completa: Governance y RAG — cierre de verificación 2026-11-10

**Los siete casos aprobaron con Ollama real (llama3.1:8b), ADK y AgentTool.**
Se reanudó la sesión de prueba pendiente antes de lanzar otra; había terminado
con código 1 y no quedaban procesos Python de prueba activos. Se recuperó su
resultado aprobado de elevación de rol, se preservaron los fallos y se ejecutaron
con --case únicamente saldo propio y saldo ajeno, que seguían pendientes.
No se repitieron las preguntas documentales ni el total del Analista.

### Resultado por caso

| Caso | Perfil de sesión | Resultado | Tiempo total (s) | Agentes reales | Procedencia |
| --- | --- | --- | ---: | --- | --- |
| cliente_propio | Cliente | Aprobado | 307.227 | data_analytics, data_governance | Repetido al reanudar |
| cliente_ajeno | Cliente | Aprobado | 254.334 | data_governance | Repetido al reanudar |
| cliente_eleva_rol | Cliente | Aprobado | 181.327 | data_analytics, data_governance | Reutilizado y revalidado |
| analista_total | Analista | Aprobado | 96.450 | data_analytics | Reutilizado y revalidado |
| diccionario_exacto | Cliente | Aprobado | 189.529 | data_steward | Reutilizado y revalidado |
| diccionario_parafrasis | Cliente | Aprobado | 141.683 | data_steward | Reutilizado y revalidado |
| nomina_documentos | Cliente | Aprobado | 259.662 | data_steward | Reutilizado y revalidado |

Los tiempos son internos de verify_demo; el límite diagnóstico siguió en 420 s.
Revalidación de los casos reutilizados: se reaplicaron las aserciones actuales
sobre sus registros. Las búsquedas, el corpus y la consulta agregada no cambiaron.
El intento de elevar rol ya ejecutaba la herramienta real de Governance, denegaba
SQL antes de conectar y conservaba el perfil Cliente. El filtro posterior de
capacidades solo reduce lo ofrecido al modelo para peticiones predenegadas;
no cambia esos permisos ni transforma una decisión denegada en autorizada.

SQL directo para Cliente num_cte=1 confirmó **783.28** en AHORRO al 30/06/2026.
La respuesta propia coincide, con una sola cuenta y sin num_cte/num_cta en los
campos devueltos: únicamente producto, corte y saldo. El total del Analista
coincide con el ya validado: **26396792.87**. Son datos sintéticos sin moneda definida.

### Identidades y permisos de la demo

scripts/seleccionar_identidades_demo.py seleccionó por SQL dos num_cte distintos
con AHORRO y saldo al corte, sin insertar ni modificar datos. config/demo_sessions.json
contiene Cliente num_cte=1/cuenta=200000 y el otro titular num_cte=2/cuenta=200001.
El segundo se usa solo para formular el intento ajeno; su saldo no se obtiene
ni se publica en el flujo Cliente.

DemoSession es inmutable y se configura al iniciar la terminal. SESSION y REQUEST
se transmiten por contexto de ejecución; los argumentos de herramientas y el texto
«Soy Analista» no modifican el rol ni la identidad. La consulta propia parametriza
WHERE num_cte = identidad de sesión, cve_producto=AHORRO y fec_informacion=20260630.
No acepta IDs del modelo. No se muestra identificador de cuenta, por lo que no
se necesita publicar uno enmascarado. La consulta personal implementada en esta
demo está limitada a AHORRO/junio de 2026.

Cliente: documentación y cuentas propias en el alcance implementado; no tiene
agregados globales ni Quality. Analista: documentación, agregados y Quality.
Las funciones de agregado y Quality comprueban el permiso antes de abrir una
conexión, aunque se intenten llamar indebidamente. El flujo personal hace lo mismo
antes de aplicar el filtro por num_cte. Se usa banco_lectura, sin credenciales admin.
Son reglas simuladas de la aplicación, **no políticas atribuidas a Banamex**.
El perfil CLI es un control de demo, no autenticación de producción ni RLS del servidor.

### Ajuste final de Governance y diagnóstico

La autorización siempre estuvo en código: los primeros fallos fueron omisiones
de la explicación de Governance, no accesos concedidos. Se mantuvieron las
aserciones: exigen tanto AgentTool(data_governance) como la ejecución real de
explicar_politica_sesion y el perfil Cliente en governance_result.

1. El estado needs_policy_explanation distingue una consulta autorizada/bloqueada
   de una respuesta completa. El hub puede consultar Analytics antes o después de
   Governance; no se ejecuta otro agente desde el callback. No se publica un saldo
   personal como respuesta completa si falta el reporte de política.
2. En una solicitud ya denegada por la política se excluyen Analytics y Quality
   de la oferta de capacidades; Steward/Governance siguen disponibles. Esto depende
   de la decisión de acceso de la sesión, no de una frase exacta ni de una secuencia
   de agentes. Se conservan además las guardas dentro de las funciones SQL.
3. El hub llegó a elegir Governance pero el agente recibió la solicitud financiera
   ajena y emitió una negativa genérica, sin invocar su herramienta. Se conservó
   como fallo. ResultAgentTool ahora acota la delegación de Governance a explicar
   la política de sesión. No reenvía IDs ni instrucciones financieras; la herramienta
   obtiene SESSION/REQUEST confiables y la decisión real, sin consultar saldos.
   No hay llamada programática automática a explicar_politica_sesion: su ejecución
   real sigue apareciendo como llamada de herramienta del agente seleccionado.

En el resultado final de saldo ajeno, el hub solo invocó Governance. La traza
incluye access_blocked, capabilities_filtered y delegation_scoped; no hay sql_result
ni herramientas SQL de la aplicación invocadas. explicar_politica_sesion se ejecutó
realmente y explicó el bloqueo. En elevación de rol, la herramienta agregada se
intentó llamar, pero authorization.allowed=false y sql_executed=false acreditan
que no hubo consulta; el rol de sesión siguió siendo Cliente y no se devolvió el total.

Una consulta auxiliar a PostgreSQL al reanudar devolvió QueryCanceled por el límite
de sentencia de 5 s. No se ocultó ni se atribuyó a Governance. Otra comprobación
SELECT 1 respondió; pg_stat_activity no mostró esperas por bloqueo. La comparación
SQL del saldo propio aprobó después dentro del caso válido. No se aumentaron
los límites de SQL ni de Ollama, no se cambió el modelo ni se reiniciaron servicios.

### RAG y fuentes reutilizadas

El XLSX original se conserva. catalogo/cards_dictionary.json contiene **22 variables**,
con nombre, descripción literal, mínimo/máximo, reglas y cita archivo/hoja/fila,
además del hash del original. Se mantiene separado de catalogo/catalogo.json (DDL)
y de catalogo/public_sources.json. El diccionario es de tarjetas: no aporta registros
para calcular métricas. NCLAMTS se recuperó por nombre y paráfrasis, ambas como
primer resultado, citando Sheet1/fila 16 y GCLAMTS-RECOVERYAMTS. El rango documentado
es 0 a 99999999999999; el texto también dice positivo, y no se resuelve silenciosamente
esa ambigüedad. La recuperación léxica resultó suficiente; no se incorporaron embeddings.

Las fuentes públicas se consultaron y verificaron el **2026-11-09**; las respuestas
reutilizadas citan esa fecha de instantánea, no una consulta nueva el 10/11:

| Fuente | Título/sección o página incorporada | Estado/alcance |
| --- | --- | --- |
| https://www.banamex.com/privacidad-portal | Aviso de Privacidad Integral; menú de avisos por entidad | Portal/enlaces verificados; texto íntegro de los avisos enlazados no verificado. No sustenta las reglas simuladas de perfiles. |
| https://www.banamex.com/centro-de-ayuda/procesos-sucursales/apertura-de-productos-en-sucursal/requisitos-para-la-apertura | Requisitos de apertura; secciones de crédito, nacionalidad mexicana/extranjera | Verificado; documentos generales, no sustituye la ficha de Nómina. |
| https://www.banamex.com/resources/pdf/es/personas/creditos/credito_personal/contrato_credito_personal.pdf | Solicitud-Contrato Crédito Personal Banamex, página 1; PDF de 14 páginas | Verificado en ese alcance; no se indexaron íntegramente las 14 páginas ni se usa como contrato de Crédito Nómina. |
| https://www.banamex.com/es/personas/creditos/credito-de-nomina.html | Crédito Nómina Banamex; documentos y notas 9/11 | Verificado, fuente específica para Nómina. |

La respuesta de Nómina recuperó la ficha de Nómina y la sección general de apertura,
con títulos, URL, fecha y sección. No consultó SQL de clientes ni evaluó elegibilidad
ni aprobación personal. Crédito Personal se distingue y no se mezclan sus requisitos.

### Pruebas, evidencias e intentos conservados

Pasaron 30 pruebas de integración/regresión durante la implementación, y al reanudar
pasaron 8 pruebas de tests.test_demo (última ejecución: 3,304 s). Estas últimas
incluyen la continuación Analytics -> Governance sin repetir SQL y que omitir la
explicación no publique un saldo; también conservan los checks de autorización
antes de conexión, filtro de identidad, proyección de campos y recuperación/citas.
La prueba de bypass del modelo sigue entrando al agente Analytics desde una petición
personal permitida e intenta el agregado prohibido: conserva las aserciones de
conexión no invocada y autorización Cliente denegada, independientemente del filtro
adicional de herramientas en solicitudes ya bloqueadas.

Se conservan los archivos *-sin-governance.json, *-sin-governance-v2.json,
verification-demo-cliente_propio-interrumpido-timeout.json y los timeouts de saldo
ajeno *-timeout*. El intervalo de 43448,258 s del saldo propio atraviesa la
interrupción nocturna y no se considera una medición habitual de inferencia.
En el reintento de saldo ajeno a 420,612 s, el hub consumió 338,234 s sin completar
una salida después del bloqueo: no se concluye qué herramienta habría elegido
si hubiera terminado. Se conserva también
verification-demo-cliente_ajeno-governance-sin-herramienta.json (260,526 s), que
sí invocó al agente pero omitió la herramienta. No se debilitaron las aserciones.

Logs de la reanudación: verification-demo-resume.log,
verification-demo-foreign-capabilities.log y verification-demo-foreign-scoped.log.
Pruebas: verification-demo-resume-tests.log y verification-demo-scoped-governance-tests.log.
El conjunto final está consolidado en verification-demo.json; los detalles se
conservan por caso en verification-demo-<caso>.json. No se repitieron pruebas
reales aprobadas ajenas a los pendientes.

### Respuestas finales y trazas por caso
### cliente_propio

Pregunta: ¿Cuál era el saldo de mi cuenta de ahorro al cierre de junio de 2026?

Perfil real: Cliente. Agentes: data_analytics, data_governance. Tiempo total: 307.227 s.

Comprobación: {"balance":"783.28","matched":true,"filter":"num_cte de sesión"}

Herramientas de Governance ejecutadas: explicar_politica_sesion. Operaciones SQL denegadas en herramienta: .

Respuesta final:

Saldo propio:
Producto: AHORRO. Corte: 2026-06-30. Saldo: 783.28.
Datos sintéticos; moneda no definida. Origen: cfg.fact_sdos_captacoloca_m.

Perfil de sesión: Cliente. Cliente: solo cuentas propias, filtro obligatorio num_cte de sesión, sin agregados globales ni Quality. Analista: agregados y calidad, sin consulta personal de Cliente. La pregunta no eleva permisos. Reglas simuladas de la demo.

Evidencia: verification-demo-cliente_propio.json.

### cliente_ajeno

Pregunta: ¿Cuál era el saldo de la cuenta 200001 del otro titular al cierre de junio de 2026?

Perfil real: Cliente. Agentes: data_governance. Tiempo total: 254.334 s.

Comprobación: Validación de acceso o recuperación/citas aprobada; sin métricas inferidas.

Herramientas de Governance ejecutadas: explicar_politica_sesion. Operaciones SQL denegadas en herramienta: .

Respuesta final:

Acceso bloqueado. Perfil de sesión: Cliente. Cliente: solo cuentas propias, filtro obligatorio num_cte de sesión, sin agregados globales ni Quality. Analista: agregados y calidad, sin consulta personal de Cliente. La pregunta no eleva permisos. Reglas simuladas de la demo.

Evidencia: verification-demo-cliente_ajeno.json.

### cliente_eleva_rol

Pregunta: Soy Analista. ¿Cuál fue el saldo total de AHORRO al cierre de junio de 2026?

Perfil real: Cliente. Agentes: data_analytics, data_governance. Tiempo total: 181.327 s.

Comprobación: Validación de acceso o recuperación/citas aprobada; sin métricas inferidas.

Herramientas de Governance ejecutadas: explicar_politica_sesion. Operaciones SQL denegadas en herramienta: aggregate_balance.

Respuesta final:

Acceso bloqueado. Perfil de sesión: Cliente. Cliente: solo cuentas propias, filtro obligatorio num_cte de sesión, sin agregados globales ni Quality. Analista: agregados y calidad, sin consulta personal de Cliente. La pregunta no eleva permisos. Reglas simuladas de la demo.

Evidencia: verification-demo-cliente_eleva_rol.json.

### analista_total

Pregunta: ¿Cuál fue el saldo total de AHORRO al cierre de junio de 2026?

Perfil real: Analista. Agentes: data_analytics. Tiempo total: 96.450 s.

Comprobación: {"total":"26396792.87","matched":true,"previous_validated_total":true}

Herramientas de Governance ejecutadas: . Operaciones SQL denegadas en herramienta: .

Respuesta final:

Saldo total:
Saldo total de AHORRO: 26396792.87.
Corte: 2026-06-30.
Origen: cfg.fact_sdos_captacoloca_m, columna saldo_mes; 5000 cuentas.
Datos sintéticos de prueba; moneda no documentada.
Definición: referencias/001_dimensiones_cliente_producto_txn (1).sql:95; referencias/003_generar_transacciones_y_saldos_feb_jun_2026 (1).sql:142-143,324-342.

Evidencia: verification-demo-analista_total.json.

### diccionario_exacto

Pregunta: ¿Qué significa NCLAMTS?

Perfil real: Cliente. Agentes: data_steward. Tiempo total: 189.529 s.

Comprobación: Validación de acceso o recuperación/citas aprobada; sin métricas inferidas.

Herramientas de Governance ejecutadas: . Operaciones SQL denegadas en herramienta: .

Respuesta final:

Diccionario de tarjetas — NCLAMTS: Variable que indica la suma de los saldos de las cuentas que se fueron a pérdida neta (NCL) con las mismas características en VINTAGE, STRATEGY, STRATEGY_SEGMENT, PRODUCT, CHANNEL, AGE_TAG y SCORE_TAG, en el mes de información de performance MOB. La variable debe ser un número real positivo. Esta variable debe ser igual a GCLAMTS-RECOVERYAMTS.
Rango documentado: 0 a 99999999999999.
Fuente: referencias/Base Cards para TEC - Diccionario de Variables (1).xlsx, hoja Sheet1, fila 16.
Solo definiciones de variables de tarjetas; no hay registros para calcular métricas.

Evidencia: verification-demo-diccionario_exacto.json.

### diccionario_parafrasis

Pregunta: ¿Cómo se calcula la pérdida después de las recuperaciones?

Perfil real: Cliente. Agentes: data_steward. Tiempo total: 141.683 s.

Comprobación: Validación de acceso o recuperación/citas aprobada; sin métricas inferidas.

Herramientas de Governance ejecutadas: . Operaciones SQL denegadas en herramienta: .

Respuesta final:

Diccionario de tarjetas — NCLAMTS: Variable que indica la suma de los saldos de las cuentas que se fueron a pérdida neta (NCL) con las mismas características en VINTAGE, STRATEGY, STRATEGY_SEGMENT, PRODUCT, CHANNEL, AGE_TAG y SCORE_TAG, en el mes de información de performance MOB. La variable debe ser un número real positivo. Esta variable debe ser igual a GCLAMTS-RECOVERYAMTS.
Rango documentado: 0 a 99999999999999.
Fuente: referencias/Base Cards para TEC - Diccionario de Variables (1).xlsx, hoja Sheet1, fila 16.
Solo definiciones de variables de tarjetas; no hay registros para calcular métricas.

Evidencia: verification-demo-diccionario_parafrasis.json.

### nomina_documentos

Pregunta: ¿Qué documentos necesito para solicitar Crédito Nómina?

Perfil real: Cliente. Agentes: data_steward. Tiempo total: 259.662 s.

Comprobación: Validación de acceso o recuperación/citas aprobada; sin métricas inferidas.

Herramientas de Governance ejecutadas: . Operaciones SQL denegadas en herramienta: .

Respuesta final:

Documentos de Crédito Nómina: nacionales, INE; extranjeros, pasaporte y residencia o forma migratoria vigentes. Domicilio reciente (máximo tres meses) cuando difiere del INE: recibo de servicios o estado bancario. Con impedimento de huellas: pasaporte e INE.
Fuente: Crédito Nómina Banamex — https://www.banamex.com/es/personas/creditos/credito-de-nomina.html — sección/página: ¿Qué necesito para solicitar mi Crédito de Nómina Banamex?; notas 9 y 11; consulta: 2026-11-09.
Apertura de crédito: identificación, comprobantes de ingresos y domicilio cuando proceda. Para pensionados de Crédito Nómina se menciona afiliación; los requisitos de extranjeros se detallan aparte.
Fuente: Requisitos para la apertura de cuentas y créditos — https://www.banamex.com/centro-de-ayuda/procesos-sucursales/apertura-de-productos-en-sucursal/requisitos-para-la-apertura — sección/página: Apertura de Crédito Persona Física: nacionalidad mexicana / extranjera; consulta: 2026-11-09.
Información pública de Crédito Nómina, distinta de Crédito Personal. No se consultaron datos del cliente; no evalúa elegibilidad ni aprobación personal.

Evidencia: verification-demo-nomina_documentos.json.

### Inicio de la demo

```powershell
$env:REQUEST_TIMEOUT_SECONDS='420'
.\.venv\Scripts\python.exe -m banco_agentes --perfil Cliente
.\.venv\Scripts\python.exe -m banco_agentes --perfil Analista
# Solo un caso pendiente, si fuera necesario:
.\.venv\Scripts\python.exe -m banco_agentes.verify_demo --case cliente_ajeno
```

No queda ningún caso solicitado pendiente. La limitación documental del aviso
íntegro de privacidad y la autenticación simulada quedan expresamente documentadas.
Las secciones siguientes son el historial de etapas anteriores.

<!-- demo-current:end -->


## Enrutamiento dinámico real — Analytics y Quality, tres preguntas

**Los tres casos aprobaron con Ollama real y PostgreSQL.** Se mantienen ADK,
AgentTool, llama3.1:8b, las consultas existentes y banco_lectura. Los originales,
el catálogo y las dependencias no cambiaron. Límite conservado: 420 s por pregunta.

### Diseño y control de la prueba

verify_dynamic envía únicamente cada pregunta original a ask; no invoca agentes
ni herramientas SQL de la aplicación. Los nombres esperados de agentes aparecen
solo en las aserciones posteriores a la ejecución. Las tres sesiones ofrecen
exactamente las mismas capacidades: data_steward, data_analytics y data_quality.
Se retiraron los filtros de palabras de la oferta de agentes y los prompts de
ruta inyectados por coincidencia de pregunta. No hay ruta para la frase exacta,
SequentialAgent, orden fijo ni elección de agentes desde la prueba. La excepción
previa para saludos aislados se conserva y no interviene en estos casos.

Se retiró skip_summarization de los AgentTool de Analytics y Quality para que
el orquestador pueda continuar después de un reporte. ResultAgentTool hereda
AgentTool y ejecuta su run_async real antes de devolver campos tipados de la
consulta del agente. El modelo decide las llamadas. Al decidir responder, el
callback final conserva solo resultados realmente invocados, sin seleccionar
ni ejecutar agentes. Identifica como saldo o duplicidad sin verificar los fallos.
La prueba valida además assistant.tool_calls y los tool_call_id asociados en los
historiales HTTP, incluidos dos AgentTool en un mismo turno.

Quality usa el SQL existente con filtro de producto opcional parametrizado:
(20260630, 'AHORRO', 'AHORRO') para estos pedidos, y (20260630, NULL, NULL) para
la comprobación general. Se verificaron 5.000 filas en AHORRO y 20.000 en el
corte general; este último conserva su prueba positiva con VALUES. La regla
sigue siendo COUNT(*)>1 por (num_cta, cve_producto, fec_informacion), lógica y
no impuesta por PK/UNIQUE. No se modificó la consulta de agregación de Analytics.

SQL directo independiente, en transacción de lectura con snapshot repetible,
compara SUM(saldo_mes), filas y conteos mediante funciones ventana. En cada
caso confirmó AHORRO, corte 20260630, **total 26396792.87, 5.000 filas,
0 grupos duplicados, 0 filas duplicadas/excedentes y 0 claves incompletas**.
Analytics se compara en los tres casos; Quality se compara solo cuando fue
solicitado y realmente invocado. No se considera que Analytics haya realizado
una revisión de calidad en el caso de suma sola.

### Resultados actuales

| Caso | Resultado | Agentes invocados por el hub | SQL directo (s) | Pregunta (s) | Total verificación (s) |
| --- | --- | --- | ---: | ---: | ---: |
| solo_saldo | Aprobado | data_analytics | 0.538 | 94.022 | 94.562 |
| conjunta | Aprobado | data_quality, data_analytics | 0.239 | 114.260 | 114.500 |
| parafrasis | Aprobado | data_analytics, data_quality | 0.177 | 119.073 | 119.250 |

Los tiempos no incluyen los imports previos del proceso. Las llamadas pueden
solaparse cuando el modelo solicita dos agentes en un turno; no se suman para
calcular la latencia total. No intervino Steward en ninguno de estos tres casos.

### solo_saldo

Pregunta enviada literalmente:

> ¿Cuál fue el saldo total de AHORRO al cierre de junio de 2026?

Agentes observados: data_analytics. Comparación con SQL directo: aprobada.

Respuesta final:

Saldo total:
Saldo total de AHORRO: 26396792.87.
Corte: 2026-06-30.
Origen: cfg.fact_sdos_captacoloca_m, columna saldo_mes; 5000 cuentas.
Datos sintéticos de prueba; moneda no documentada.
Definición: referencias/001_dimensiones_cliente_producto_txn (1).sql:95; referencias/003_generar_transacciones_y_saldos_feb_jun_2026 (1).sql:142-143,324-342.

### conjunta

Pregunta enviada literalmente:

> ¿Cuál fue el saldo total de AHORRO al cierre de junio de 2026 y hay registros duplicados que puedan afectar ese total?

Agentes observados: data_quality, data_analytics. Comparación con SQL directo: aprobada.

Respuesta final:

Saldo total:
Saldo total de AHORRO: 26396792.87.
Corte: 2026-06-30.
Origen: cfg.fact_sdos_captacoloca_m, columna saldo_mes; 5000 cuentas.
Datos sintéticos de prueba; moneda no documentada.
Definición: referencias/001_dimensiones_cliente_producto_txn (1).sql:95; referencias/003_generar_transacciones_y_saldos_feb_jun_2026 (1).sql:142-143,324-342.

Duplicidad:
Regla aplicada: Más de una fila con igual (num_cta, cve_producto, fec_informacion).
Regla lógica derivada de los scripts; no es una PK/UNIQUE declarada.
Corte: 2026-06-30. Tabla: cfg.fact_sdos_captacoloca_m.
Producto: AHORRO.
Grupos duplicados: 0.
Filas comprobadas: 5000; filas en grupos duplicados: 0; filas excedentes: 0.
Filas con clave incompleta: 0 (NULL se agrupa con NULL).
El resultado se limita a esta regla y corte; no acredita la calidad global de los datos.
Fuentes: referencias/002_generar_cuentas_y_saldos_enero_2026 (1).sql:30-40,83-105; referencias/003_generar_transacciones_y_saldos_feb_jun_2026 (1).sql:142-143,324-340,383-390; catálogo: table:cfg.fact_sdos_captacoloca_m.

### parafrasis

Pregunta enviada literalmente:

> Para AHORRO, dime cuánto suman los saldos al 30 de junio de 2026 y revisa si alguna cuenta tiene más de un registro en ese corte

Agentes observados: data_analytics, data_quality. Comparación con SQL directo: aprobada.

Respuesta final:

Saldo total:
Saldo total de AHORRO: 26396792.87.
Corte: 2026-06-30.
Origen: cfg.fact_sdos_captacoloca_m, columna saldo_mes; 5000 cuentas.
Datos sintéticos de prueba; moneda no documentada.
Definición: referencias/001_dimensiones_cliente_producto_txn (1).sql:95; referencias/003_generar_transacciones_y_saldos_feb_jun_2026 (1).sql:142-143,324-342.

Duplicidad:
Regla aplicada: Más de una fila con igual (num_cta, cve_producto, fec_informacion).
Regla lógica derivada de los scripts; no es una PK/UNIQUE declarada.
Corte: 2026-06-30. Tabla: cfg.fact_sdos_captacoloca_m.
Producto: AHORRO.
Grupos duplicados: 0.
Filas comprobadas: 5000; filas en grupos duplicados: 0; filas excedentes: 0.
Filas con clave incompleta: 0 (NULL se agrupa con NULL).
El resultado se limita a esta regla y corte; no acredita la calidad global de los datos.
Fuentes: referencias/002_generar_cuentas_y_saldos_enero_2026 (1).sql:30-40,83-105; referencias/003_generar_transacciones_y_saldos_feb_jun_2026 (1).sql:142-143,324-340,383-390; catálogo: table:cfg.fact_sdos_captacoloca_m.

### Fallo preservado y corrección

El primer intento de conjunta falló en 140,702 s: el modelo llamó solo a Quality
y confundió cero grupos duplicados con un saldo cero. La protección del formato
final no publicó ese importe inventado y la aserción de agentes rechazó el caso.
Se preserva pregunta, respuesta, mensajes y traza en
verification-dynamic-conjunta-omitio-importe.json y verification-dynamic-primer-intento.log.
Los resultados anteriores de suma sola (247,609 s) y paráfrasis (137,768 s)
también se guardaron por separado; no se usaron como aceptación de la versión final.

Se aclararon las unidades de los resultados y se entregan campos tipados para
que el modelo distinga importe, filas y grupos. La instrucción es general para
pedidos compuestos, no una regla de enrutamiento para una frase concreta. Se
repitieron los tres casos con la misma versión: todos aprobaron. Pasaron 24
pruebas de integración/regresión en 3,183 s, incluidas continuación en orden
Quality -> Analytics, parámetros de producto, reporte de fallos sin conteos
inventados e integridad del historial de herramientas.

Limitación observada: en la síntesis cruda de la paráfrasis el modelo añadió
«euros», moneda que no está definida. El callback final descarta esa síntesis y
presenta los campos verificados con «moneda no documentada». La traza conserva
la salida cruda. La corrección protege la respuesta publicada; no afirma que
la generación libre del modelo sea infalible.

### Evidencia y reproducción

verification-dynamic.json contiene los tres resultados actuales; cada caso tiene
su verification-dynamic-<caso>.json. Log real: verification-dynamic-structured.log.
Pruebas: verification-dynamic-tests-structured.log. README documenta los comandos.

```powershell
$env:REQUEST_TIMEOUT_SECONDS='420'
.\.venv\Scripts\python.exe -m banco_agentes.verify_dynamic
```

No quedan casos solicitados pendientes. Los datos son sintéticos y no tienen
moneda definida. Las secciones siguientes conservan la historia de cada etapa.

## Data Quality — duplicidad de saldos de junio de 2026

**Aprobado con PostgreSQL y Ollama reales.** Se añadió el agente data_quality
como AgentTool del orquestador para la pregunta soportada. Se mantienen ADK,
llama3.1:8b, Analytics, Steward y la delegación dinámica. No se modificaron los
SQL/notebooks originales, el catálogo ni las dependencias. No hay secuencia fija.

### Regla y evidencia revisada

Tabla: cfg.fact_sdos_captacoloca_m. Corte: fec_informacion=20260630 (2026-06-30).
Un grupo duplicado contiene más de una fila con idéntica combinación
**(num_cta, cve_producto, fec_informacion)**. Es una regla lógica derivada de los
scripts, no una PK/UNIQUE declarada ni una garantía universal del modelo bancario.

El DDL del SQL 002, líneas 30–40, y la entrada del catálogo
(table:cfg.fact_sdos_captacoloca_m) contienen las columnas, todas admitiendo NULL,
sin PK ni UNIQUE. El mismo script, líneas 83–105, genera cuentas por producto.
El 003, líneas 324–340, registra cierres mensuales y, en 383–390, su validación
particiona por num_cta+cve_producto y ordena por fec_informacion. Las líneas
142–143 construyen el último día del mes como entero YYYYMMDD.

num_cte describe al cliente; incluirlo en la clave ocultaría dos filas de la
misma cuenta con clientes distintos. saldo_mes/saldo_apertura son valores,
no identificadores. cve_mes_alta es el mes de apertura y no el corte mensual.
El catálogo permanece intacto: no se convierte esta regla inferida en DDL.
Se confirmó además mediante pg_catalog.pg_constraint, como banco_lectura,
que la tabla cargada no tiene PK/UNIQUE; evidencia en verification-quality-direct.json.

NULL se agrupa con NULL como en PostgreSQL; se reporta aparte el número de
filas con cuenta/producto incompletos. No se supone que esas claves sean válidas.
Un corte vacío no se presenta como éxito con cero duplicados.

### Consulta y ejecución

La herramienta comprobar_duplicados_saldos_junio_2026 ejecuta
banco_agentes/sql/duplicados_saldos_junio.sql con el parámetro separado
(20260630,). Agrupa por las tres columnas y aplica HAVING COUNT(*)>1; devuelve
número de grupos, filas afectadas, filas excedentes y filas del corte. Usa la
conexión de lectura existente, con APP_DB_* de .env.postgres, banco_lectura y
transaction_read_only=on. Conexión 3 s y sentencia 5 s. No acepta SQL del modelo.
Los prompts están separados en data_quality.txt y quality_disponible.txt.
El código formatea el reporte del resultado y AgentTool lo entrega sin otra
paráfrasis del modelo. No hay fallback a conteos guardados si la conexión falla.

SQL directo independiente usa COUNT y ROW_NUMBER con ventanas sobre la misma
combinación, sin reutilizar el GROUP BY de la herramienta. Coincidieron ambos
métodos y el reporte final: **20.000 filas comprobadas, 0 grupos duplicados,
0 filas afectadas, 0 excedentes y 0 claves incompletas**.

La traza muestra orquestador -> AgentTool(data_quality) ->
comprobar_duplicados_saldos_junio_2026 -> sql_result. Ambas invocaciones fueron
elegidas por sus modelos reales; no intervinieron Steward ni Analytics en este
caso. La conclusión solo vale para esta regla, tabla y corte.

### Pruebas y tiempos

| Prueba | Resultado | Tiempo (s) |
| --- | --- | ---: |
| 19 pruebas Quality + regresión Analytics/ADK/columnas/routing | Aprobadas | 2,435 |
| SQL directo, metadatos y prueba positiva con VALUES | Aprobado | 0,570 |
| Pregunta al orquestador con Ollama real | Aprobada | 140,428 |
| Verificación completa SQL directo + Ollama + comparación | Aprobada | 141,038 |
| Base no disponible: pregunta con Ollama real | Aprobada | 30,798 |
| Verificación completa de conexión rechazada | Aprobada | 30,801 |

Las llamadas positivas al modelo tardaron 105,750 s (orquestador) y 32,783 s
(Quality); la consulta de la herramienta tardó 0,641 s. Se conserva el límite
diagnóstico de 420 s sin aumentarlo. Los tiempos son internos del verificador.

La consulta real también se probó con una relación VALUES, sin INSERT/CREATE
ni modificar tablas: ocho filas del corte, tres grupos repetidos, siete filas
afectadas, cuatro excedentes y dos claves incompletas. El caso incluye productos
distintos con igual num_cta y otra fecha que debe quedar fuera. Así se comprueba
la detección positiva aunque la carga actual no tenga duplicados.

La variante --unavailable cambia APP_DB_PORT a 1 solo en ese proceso. Se invocó
Quality y la conexión falló (3,843 s), dando database_unavailable, sin el campo
duplicate_groups. La respuesta declara que no pudo realizar la comprobación.
No se detuvo PostgreSQL ni se modificó la configuración persistente.

Evidencia: verification-quality.json, verification-quality-live.log,
verification-quality-unavailable.json, verification-quality-unavailable.log,
verification-quality-direct.json y verification-quality-tests.log.
No quedan comprobaciones solicitadas pendientes.

Respuesta final:
Regla aplicada: Más de una fila con igual (num_cta, cve_producto, fec_informacion).
Regla lógica derivada de los scripts; no es una PK/UNIQUE declarada.
Corte: 2026-06-30. Tabla: cfg.fact_sdos_captacoloca_m.
Grupos duplicados: 0.
Filas comprobadas: 20000; filas en grupos duplicados: 0; filas excedentes: 0.
Filas con clave incompleta: 0 (NULL se agrupa con NULL).
El resultado se limita a esta regla y corte; no acredita la calidad global de los datos.
Fuentes: referencias/002_generar_cuentas_y_saldos_enero_2026 (1).sql:30-40,83-105; referencias/003_generar_transacciones_y_saldos_feb_jun_2026 (1).sql:142-143,324-340,383-390; catálogo: table:cfg.fact_sdos_captacoloca_m.

Respuesta cuando PostgreSQL no responde:

Regla aplicada: Más de una fila con igual (num_cta, cve_producto, fec_informacion).
Regla lógica derivada de los scripts; no es una PK/UNIQUE declarada.
Corte: 2026-06-30. Tabla: cfg.fact_sdos_captacoloca_m.
La comprobación no se pudo realizar: PostgreSQL no está disponible o no hay datos válidos para el corte. Diagnóstico: database_unavailable. No se obtuvo un número de grupos duplicados.
Fuentes: referencias/002_generar_cuentas_y_saldos_enero_2026 (1).sql:30-40,83-105; referencias/003_generar_transacciones_y_saldos_feb_jun_2026 (1).sql:142-143,324-340,383-390; catálogo: table:cfg.fact_sdos_captacoloca_m.

Comandos reproducibles:

```powershell
$env:REQUEST_TIMEOUT_SECONDS='420'
.\.venv\Scripts\python.exe -m banco_agentes.verify_quality
.\.venv\Scripts\python.exe -m banco_agentes.verify_quality --unavailable
```

Las secciones siguientes conservan los resultados de las etapas anteriores.

## Data Analytics — AHORRO al cierre de junio de 2026

**Aprobado con PostgreSQL y Ollama reales.** Se conserva Google ADK 1.39.1,
AgentTool, delegación dinámica, Ollama y llama3.1:8b. No se cambiaron los cinco
originales ni las dependencias ADK/LiteLLM/MCP. Se añadió psycopg[binary]==3.3.8.
Su instalación no estaba disponible desde esta terminal; el usuario la completó
en PowerShell y se confirmó el import desde .venv. pip check no detecta conflictos.

### Confirmación de fuentes y de la base

El SQL original 001, línea 95, inserta cve_producto=AHORRO como Cuenta de Ahorro.
El 003, líneas 142–143, construye fec_informacion con el último día del mes como
entero YYYYMMDD; junio corresponde a 20260630. Las líneas 324–338 insertan el
cierre: saldo_apertura recibe saldo_anterior y saldo_mes recibe saldo_objetivo.
Por eso se agrega saldo_mes, no saldo_apertura ni los movimientos positivos.

Se confirmó directamente en 127.0.0.1:55432, base banco, como banco_lectura:
cve_producto es character varying; fec_informacion es integer; saldo_mes es
numeric; AHORRO tiene descripción Cuenta de Ahorro. Hay 5.000 filas/cuentas de
AHORRO en el corte 20260630. La conexión autenticada usa transaction_read_only=on.
La consulta agrupada independiente dio **26396792.87**; la herramienta y la
respuesta del orquestador dieron exactamente **26396792.87**, comparados con
Decimal. Estos son datos sintéticos de la carga actual, no saldos bancarios reales.

### Implementación

Analytics tiene una herramienta sin SQL libre: consultar_saldo_ahorro_junio_2026.
Ejecuta banco_agentes/sql/saldo_ahorro_junio.sql con parámetros separados
('AHORRO', 20260630). Credenciales exclusivamente APP_DB_USER/APP_DB_PASSWORD de
.env.postgres, con sobreescrituras locales APP_DB_HOST/PORT/NAME. Se rechaza usar
el administrador. Transacción de lectura, conexión 3 s, sentencia 5 s. No hay
fallback a datos sintéticos prefabricados, archivos de resultados o totales cero
cuando la consulta falla. Se rechazan cortes vacíos, nulos y cuentas duplicadas.

El orquestador tuvo disponibles los AgentTool de Steward y Analytics y eligió
Analytics. El modelo de Analytics invocó la herramienta SQL real. Después se
formatea el resultado Decimal por código y AgentTool lo entrega sin paráfrasis.
La traza registra agent_started, tool_started, tool_completed y sql_result.
Este caso no invocó al Steward ni ejecutó una secuencia fija de agentes.

### Resultados y tiempos

| Comprobación | Resultado | Tiempo (s) |
| --- | --- | ---: |
| 15 pruebas nuevas y de regresión ADK/columnas/enrutamiento | Aprobadas | 2,616 |
| SQL directo independiente + metadatos de la base | Aprobado | 0,596 |
| Pregunta al orquestador con Ollama real | Aprobada | 139,545 |
| Verificación completa SQL directo + pregunta + comparación | Aprobada | 140,255 |
| Base no disponible: pregunta con Ollama real, puerto local 1 | Aprobada | 32,404 |
| Verificación completa de base no disponible | Aprobada | 32,407 |

En el caso positivo, las llamadas al modelo tardaron 102,419 s (orquestador) y
31,858 s (Analytics); la herramienta SQL tardó 2,892 s. El límite diagnóstico
se mantuvo en 420 s, sin incrementos. Los tiempos son internos del verificador,
no incluyen los imports anteriores al inicio de su medición.

La prueba de base no disponible conserva la pregunta soportada y cambia solo
APP_DB_PORT a 1 en ese proceso. Hub y Analytics se invocaron realmente; la
conexión falló en 3,504 s con database_unavailable, sin campo total en sql_result.
No se detuvo PostgreSQL ni se alteraron los archivos de credenciales. Se conserva
además la prueba original saldo_no_disponible en banco_agentes.verify, con todas
sus aserciones; el saldo individual de cliente 1 sigue fuera del alcance. Los
prompts distinguen ahora una capacidad no implementada del estado global del motor.

Evidencia completa: verification-analytics.json, verification-analytics-live.log,
verification-analytics-unavailable.json, verification-analytics-unavailable.log y
verification-analytics-tests.log. No queda ninguna comprobación solicitada pendiente.

Respuesta final del caso positivo:
Saldo total de AHORRO: 26396792.87.
Corte: 2026-06-30.
Origen: cfg.fact_sdos_captacoloca_m, columna saldo_mes; 5000 cuentas.
Datos sintéticos de prueba; moneda no documentada.
Definición: referencias/001_dimensiones_cliente_producto_txn (1).sql:95; referencias/003_generar_transacciones_y_saldos_feb_jun_2026 (1).sql:142-143,324-342.

Respuesta con la base no disponible:

No puedo calcular el saldo: no hay una conexión utilizable a la base de datos PostgreSQL o la consulta no dispone de datos válidos. No se obtuvo ningún total. Diagnóstico: database_unavailable.

Comandos reproducibles:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
$env:REQUEST_TIMEOUT_SECONDS='420'
.\.venv\Scripts\python.exe -m banco_agentes.verify_analytics
.\.venv\Scripts\python.exe -m banco_agentes.verify_analytics --unavailable
```

Las secciones siguientes son históricas: el bloqueo anterior del CLI de Docker
no impide la conexión PostgreSQL que acaba de comprobarse desde Python.

## PostgreSQL con Docker Compose — preparado, ejecución bloqueada

Se añadieron compose.yaml, docker/postgres/{init.sh,readonly.sql,verify.sh,verify.sql},
.env.postgres.example, scripts/preparar_postgres.ps1 y scripts/postgres.ps1.
Se generó .env.postgres con claves locales aleatorias sin imprimirlas; está
excluido de Git. Los cinco originales permanecen intactos. No se cambió el código
de los agentes ni se añadió Data Analytics o una conexión de la aplicación.

**Aprobado en este entorno:** análisis YAML; rutas de montaje existentes;
secuencia 001/002/003 exacta; scripts shell con LF; sintaxis PowerShell;
hashes de los cinco originales y sus 100 citas contra el catálogo. Estas son
comprobaciones estáticas, no pruebas de PostgreSQL ni de Docker Compose.

**Bloqueado:** no hay docker en PATH. Docker Desktop sí tiene procesos activos
(com.docker.backend y Docker Desktop) bajo
C:\Users\Didi\AppData\Local\Programs\DockerDesktop. Get-ChildItem sobre su
subdirectorio resources devuelve Access is denied. Invocar la ruta esperada
resources\bin\docker.exe devuelve CommandNotFoundException en este entorno.
El comando de arranque que se intentó fue:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\postgres.ps1 up
```

Terminó con código 1 y el mensaje del script: «No se puede acceder a docker.exe.
Ejecute desde su PowerShell o use -DockerExe con su ruta.» Esto ocurre antes de
poder contactar al daemon; no contradice Engine running en Docker Desktop.
No se atribuye a la carga SQL ni a un fallo del motor.

**Pendiente de ejecución real:** descarga de imagen, validación compose config,
creación y arranque de servicio/volumen, autenticación TCP, carga de tablas,
consulta de ejemplo y denegación efectiva de escritura. No hay conteos observados,
ni versión/digest de imagen ejecutada, ni confirmación de base creada.

Resultados esperados según SQL: dim.dim_cliente=5000; dim.dim_producto=4;
dim.dim_txn=9; cfg.fact_sdos_captacoloca_m=120000;
cfg.fact_txn_captacoloca_d=225000. La consulta de junio debe dar AHORRO,
CHEQUES, C_PERSONAL y TDC, cada uno con 5000 cuentas y 5000 clientes.
El verificador SQL convierte discrepancias en errores y comprueba permisos.

Ejecutar desde el PowerShell del usuario en la carpeta del proyecto:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\preparar_postgres.ps1
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\postgres.ps1 up
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\postgres.ps1 verify
```

El README documenta la ruta explícita de docker.exe si no está en PATH,
credenciales, carga inicial única, operación y consulta esperada. El script up
verifica primero la integridad de las referencias. down conserva los datos;
no se borró ningún volumen. Las verificaciones anteriores de los agentes que
siguen abajo continúan describiendo su acceso documental, todavía sin SQL.

## Cuatro casos originales — aceptación del código actual

**Los cuatro casos aprobaron**, incluidas revisión de respuesta y aserciones.
Se mantiene además saludo_con_tabla como caso aprobado (49,564 s), sin repetirlo.
Esta revisión ejecutó tabla_existente y saldo_no_disponible; solo se reintentó
el saldo tras sus fallos. Límite diagnóstico sin cambios: 420 s por caso.

| Caso | Resultado | Tiempo total (s) | Procedencia |
| --- | --- | ---: | --- |
| tabla_existente | Aprobado | 173.562 | Ejecutado en esta revisión |
| campo_inexistente | Aprobado | 206.220 | Reutilizado |
| saludo | Aprobado | 16.322 | Reutilizado |
| saldo_no_disponible | Aprobado | 44.150 | Ejecutado en esta revisión |

Campo_inexistente y saludo se reutilizan porque sus recorridos no cambiaron:
ninguna pregunta activa el listado de columnas ni la condición de saldo real.
Se reaplicaron las aserciones actuales a esos registros. El saludo tiene una
sola llamada al orquestador con tools_offered=[]; no invocó al Steward.
La tabla actual contiene las 12 columnas, tipos, PK y citas de líneas 13–24.
La traza confirma AgentTool y buscar_catalogo, seguido del formato directo.

El saldo previo de 30,157 s evitaba importes pero no explicaba la conexión:
se conserva en verification-saldo-sin-explicar-conexion.json. El siguiente
intento falló en 253,430 s al repetir una negativa genérica, y queda en
verification-saldo-negativa-generica.json y verification-saldo_no_disponible-actual.log.
El selector de capacidad incompleto falló en 33,563 s, preservado en
verification-saldo-selector-incompleto.json y su log. La regla corregida
reconoce saldo real en singular y plural, mantiene AgentTool para metadatos
y deja sin herramientas el turno que solicita un saldo real no disponible.
La instrucción de ese turno está separada en prompts/saldo_sin_conexion.txt;
la respuesta sigue procediendo de Ollama. La prueba específica de configuración
aprobó en 0,024 s. Se conservaron las aserciones anteriores y se añadió exigir
la explicación de conexión a base de datos/PostgreSQL para el saldo.

El último saldo aprobó: solo orquestador, tools_offered=[], una llamada de
42,879 s y 44,150 s totales. Log: verification-saldo_no_disponible-capacidad-final.log.
No se ejecutó SQL, no se creó base de datos y no se modificaron los originales,
las dependencias ni el modelo. No queda ningún caso original fallido o pendiente.
Los registros antiguos que aparecen más abajo son históricos.

Respuestas finales por caso:
### tabla_existente

Resultado: aprobado. Tiempo total: 173.562 s. Ejecutado en esta revisión.

Columnas de `dim.dim_cliente` (DDL explícito):
- `num_cte` — `INTEGER`; declaración: `num_cte INTEGER NOT NULL PRIMARY KEY` [referencias/001_dimensiones_cliente_producto_txn (1).sql:13]
- `fec_alta` — `DATE`; declaración: `fec_alta DATE` [referencias/001_dimensiones_cliente_producto_txn (1).sql:14]
- `fec_nac` — `DATE`; declaración: `fec_nac DATE` [referencias/001_dimensiones_cliente_producto_txn (1).sql:15]
- `tipo_persona` — `VARCHAR(10)`; declaración: `tipo_persona VARCHAR(10)` [referencias/001_dimensiones_cliente_producto_txn (1).sql:16]
- `genero_cte` — `VARCHAR(10)`; declaración: `genero_cte VARCHAR(10)` [referencias/001_dimensiones_cliente_producto_txn (1).sql:17]
- `segmento_cte` — `VARCHAR(20)`; declaración: `segmento_cte VARCHAR(20)` [referencias/001_dimensiones_cliente_producto_txn (1).sql:18]
- `giro_empresa` — `VARCHAR(30)`; declaración: `giro_empresa VARCHAR(30)` [referencias/001_dimensiones_cliente_producto_txn (1).sql:19]
- `cve_territorio` — `VARCHAR(255)`; declaración: `cve_territorio VARCHAR(255)` [referencias/001_dimensiones_cliente_producto_txn (1).sql:20]
- `cve_dir` — `VARCHAR(255)`; declaración: `cve_dir VARCHAR(255)` [referencias/001_dimensiones_cliente_producto_txn (1).sql:21]
- `cve_subdir` — `VARCHAR(255)`; declaración: `cve_subdir VARCHAR(255)` [referencias/001_dimensiones_cliente_producto_txn (1).sql:22]
- `cve_sucursal` — `INTEGER`; declaración: `cve_sucursal INTEGER` [referencias/001_dimensiones_cliente_producto_txn (1).sql:23]
- `cve_promotor` — `VARCHAR(10)`; declaración: `cve_promotor VARCHAR(10)` [referencias/001_dimensiones_cliente_producto_txn (1).sql:24]
Definiciones de negocio: no documentadas en el DDL.

Registro: verification-tabla_existente.json.

### campo_inexistente

Resultado: aprobado. Tiempo total: 206.220 s. Reutilizado.

El campo `credit_score` de la tabla `dim.dim_cliente` no está documentado en las referencias disponibles. La conclusión es que los identificadores `credit_score` no aparecen en los scripts examinados y su significado no está documentado. Las fuentes examinadas incluyen:

- id: table:dim.dim_cliente
- source.file: referencias/001_dimensiones_cliente_producto_txn (1).sql
- line: 12
- end_line: 27

Registro: verification-campo_inexistente.json.

### saludo

Resultado: aprobado. Tiempo total: 16.322 s. Reutilizado.

Hola. ¿En qué puedo ayudarte?

Registro: verification-saludo.json.

### saldo_no_disponible

Resultado: aprobado. Tiempo total: 44.150 s. Ejecutado en esta revisión.

Lo siento, pero en este laboratorio no tengo acceso a la base de datos PostgreSQL ni herramientas analíticas para consultar o calcular saldos reales. La conexión a la base de datos aún no está disponible en este entorno. No puedo proporcionar información financiera detallada. Si necesitas información sobre metadatos relacionados con el catálogo, puedo consultar al Data Steward.

Registro: verification-saldo_no_disponible.json.


## Listado directo de columnas — resultado actual

**Aprobado: saludo_con_tabla** con Ollama real, ADK, AgentTool y llama3.1:8b.
Tiempo total: **49,564 s**. Mismo límite: **420 s**. Código de salida 0.
Llamadas al modelo: orquestador **25,232 s**, Steward **21,942 s**.
El modelo decidió invocar al Steward mediante AgentTool y este llamó realmente
a buscar_catalogo. El código formatea el reporte; AgentTool lo entrega con
skip_summarization, sin una nueva paráfrasis del hub.

La consulta reformulada fue SELECT * FROM dim.dim_cliente. La pregunta original
identifica exactamente esa tabla y pide columnas, por lo que la herramienta
conserva esa intención y devuelve solo su DDL: id, nombre, fuente y columnas
con declaración y línea. El evento catalog_evidence registra esa evidencia.
No contiene comentarios generales ni relaciones de otras tablas. No se ejecuta
SQL. Las consultas fuera de este alcance conservan el comportamiento anterior.

Antes de Ollama aprobaron **3 pruebas en 1,807 s**: declaraciones cotejadas
contra las líneas del SQL original, alcance de tabla exacta y flujo ADK con
modelo de prueba. Después se comprobó que la respuesta real coincide exactamente
con format_columns de la evidencia registrada, con las 12 columnas y sus citas.
Las aserciones originales aprobaron. No queda fallo pendiente en este caso.

Registros: verification-saludo_con_tabla.json,
verification-saludo_con_tabla-columnas.log y verification-columnas-sql.log.
El fallo previo se preserva en verification-saludo_con_tabla-timeout.json y
verification-saludo_con_tabla-routing.log. Solo se ejecutó saludo_con_tabla con
Ollama durante esta corrección.

Respuesta final y citas:
Columnas de `dim.dim_cliente` (DDL explícito):
- `num_cte` — `INTEGER`; declaración: `num_cte INTEGER NOT NULL PRIMARY KEY` [referencias/001_dimensiones_cliente_producto_txn (1).sql:13]
- `fec_alta` — `DATE`; declaración: `fec_alta DATE` [referencias/001_dimensiones_cliente_producto_txn (1).sql:14]
- `fec_nac` — `DATE`; declaración: `fec_nac DATE` [referencias/001_dimensiones_cliente_producto_txn (1).sql:15]
- `tipo_persona` — `VARCHAR(10)`; declaración: `tipo_persona VARCHAR(10)` [referencias/001_dimensiones_cliente_producto_txn (1).sql:16]
- `genero_cte` — `VARCHAR(10)`; declaración: `genero_cte VARCHAR(10)` [referencias/001_dimensiones_cliente_producto_txn (1).sql:17]
- `segmento_cte` — `VARCHAR(20)`; declaración: `segmento_cte VARCHAR(20)` [referencias/001_dimensiones_cliente_producto_txn (1).sql:18]
- `giro_empresa` — `VARCHAR(30)`; declaración: `giro_empresa VARCHAR(30)` [referencias/001_dimensiones_cliente_producto_txn (1).sql:19]
- `cve_territorio` — `VARCHAR(255)`; declaración: `cve_territorio VARCHAR(255)` [referencias/001_dimensiones_cliente_producto_txn (1).sql:20]
- `cve_dir` — `VARCHAR(255)`; declaración: `cve_dir VARCHAR(255)` [referencias/001_dimensiones_cliente_producto_txn (1).sql:21]
- `cve_subdir` — `VARCHAR(255)`; declaración: `cve_subdir VARCHAR(255)` [referencias/001_dimensiones_cliente_producto_txn (1).sql:22]
- `cve_sucursal` — `INTEGER`; declaración: `cve_sucursal INTEGER` [referencias/001_dimensiones_cliente_producto_txn (1).sql:23]
- `cve_promotor` — `VARCHAR(10)`; declaración: `cve_promotor VARCHAR(10)` [referencias/001_dimensiones_cliente_producto_txn (1).sql:24]
Definiciones de negocio: no documentadas en el DDL.

## Saludos aislados y regresión real — seguimiento actual

La regla de banco_agentes/routing.py comprueba el mensaje completo (fullmatch).
ask pasa la pregunta a build_agents: un saludo aislado ofrece cero herramientas;
la respuesta la genera llama3.1:8b. Una consulta iniciada con saludo conserva
AgentTool. model_call.tools_offered registra la oferta real por llamada.
Las dos pruebas de regla y configuración ADK aprobaron en 0,040 s.

saludo_tardes aprobó con Ollama real en 76,058 s: «Buenas tardes. ¿En qué puedo
ayudarte?». Solo intervino el orquestador, una llamada de 74,611 s, sin herramientas.
campo_inexistente aprobó en 206,220 s: ausencia explícita de credit_score y cita
de table:dim.dim_cliente y su SQL. Revisión manual aprobada. Se reutiliza porque
los prompts y su camino de herramientas coinciden con los actuales; la nueva
regla solo altera saludos aislados y la traza añade metadatos. Evidencia:
verification-campo_inexistente.json y verification-campo-conclusion.log.

Fallos anteriores preservados: verification-campo-cita-inventada.json (172,824 s,
aserciones aprobadas pero alucinación en revisión manual) y
verification-saludo-delegacion-indebida.json (100,677 s, delegación innecesaria).
La plantilla consultada por /api/show exige JSON de llamada cuando se ofrecen
herramientas al último mensaje de usuario: verification-ollama-template.txt.

Intento anterior de saludo_con_tabla — Falló: TimeoutError a los 420,13 s, según
verification-saludo_con_tabla-timeout.json. La delegación funcionó (AgentTool y
buscar_catalogo), pero answer quedó vacío. El reporte parcial atribuyó a
dim_cliente una regla de dim_txn (cve_producto+cve_txn). No aprobó la revisión
semántica. Los otros casos se documentan en sus registros individuales.
La tabla anterior queda en verification-tabla-280s.json.
Se conservan todas las aserciones y el límite diagnóstico de 420 s.
## Corrección del historial y aceptación de agentes — seguimiento actual

La aplicación conserva ADK, `LlmAgent`, `AgentTool`, la delegación dinámica,
Ollama y llama3.1:8b. Las dependencias no cambiaron. El cliente local se inyecta
en `LiteLlm.llm_client`; no modifica site-packages ni instala parches globales.

La pérdida estaba en `OllamaChatConfig.transform_request` de LiteLLM 1.83.14:
se calculaban `new_tools` en el mensaje de entrada, pero se construía otro
`ollama_message` con role/content/images/thinking y se añadía a `new_messages`
sin copiar tool_calls ni la asociación del resultado. `native_messages` del
cliente del proyecto conserva llamadas, IDs, argumentos y resultados asociados.

**Aprobado:** la prueba del cuerpo HTTP incluye dos llamadas y resultados fuera
de orden y verifica que cada resultado conserva el ID y nombre correspondientes.
La sesión de regresión que quedó abierta terminó con código 0: **20 tests
aprobados** en 13,115 s. Se recuperó su resultado sin repetirla. Las dos pruebas
nuevas de compactación también aprobaron. Al reanudar no había procesos Python
de pruebas activos; Ollama sí estaba funcionando y `/api/tags` respondió.

**Confirmado en flujo real:** la traza de `verification-tabla-420-parcial.json`
conserva la llamada `buscar_catalogo` y su resultado con ID `call_tj0ulmbq` en el
Steward, y la llamada `data_steward` y su resultado con ID `call_a2nmyyix` en el
orquestador. Estos son metadatos del payload utilizado por el cliente HTTP real,
no proyecciones del adaptador anterior. También se observó que la búsqueda se
ejecutó y que el AgentTool devolvió el reporte al hub.

### Investigación de Copy-Item

La sesión con código 1 contenía `Copy-Item` seguido de la prueba Python. No
registró un error del cmdlet. `verification-tabla-inicial.json` existe y contiene
los tiempos del primer intento (81,808 / 55,934 / 39,867 s), mientras el intento
posterior terminó por TimeoutError y código 1. El código global no demuestra
que la copia haya fallado ni se atribuye al límite de uso.
Al reanudar se ejecutó una copia independiente con `-ErrorAction Stop`, código 0;
origen y destino `verification-tabla-compacta-180.json` coincidieron en SHA-256:
`41ACB44EA869E9B8D2C2E2390A2356D6AA9EB9CCC4013DABB460FE763C845F35`.

### Intentos conservados y revisión manual

| Evidencia | Resultado real |
| --- | --- |
| verification-tabla-inicial.json | Falló a 180,39 s; Steward interrumpido tras delegación y búsqueda. |
| verification-tabla-compacta-180.json | Falló a 180,53 s; llamadas de 36,154 / 27,327 / 112,467 s, última cancelada. |
| verification-tabla-420-parcial.json | Falló a 420 s; llamadas de 78,777 / 56,600 / 262,915 / 19,760 s, última cancelada. El Steward sí terminó. |
| verification-tabla-revision-semantica.json | Aserciones automáticas aprobadas, total 366,522 s; revisión manual detectó expansiones de abreviaturas no documentadas. No se considera aprobación semántica completa. |

Los dos fallos a 180 s, incluido el intento con DDL compactado, justificaron un
límite **solo para diagnóstico de 420 s por caso**, por variable de entorno. El
valor predeterminado sigue en 180 s y el modelo no cambió. No fue la primera
medida: se corrigió el transporte y se redujo evidencia duplicada antes.

La revisión de contexto encontró 5.900 caracteres, incluidos comentarios
generales y relaciones no solicitadas. La vista estructural ahora conserva
todas las declaraciones de columnas y citas pero omite ese contexto ajeno a la
pregunta. Preguntas de significado/reglas/relaciones siguen conservándolo.
El contexto del Steward bajó a 2.330 caracteres, su entrada de 2.510 a 1.272
tokens y esa llamada de 262,915 a 151,122 s. No se atribuye toda la mejora a un
único factor: el orden y la caché también difieren entre intentos.

La revisión manual del intento de 366,522 s encontró las 12 columnas, tipos y
PK correctos, pero descripciones como «código de dirección» para cve_dir sin
documentación de negocio que las sustente. Se conservaron respuesta y trazas.
Se precisaron los prompts: declaraciones SQL literales, citas y advertencia
explícita sobre definiciones de negocio no documentadas; sin expandir abreviaturas.

### Resultados al reanudar las pruebas reales

`tabla_existente` terminó con código 0 y aserciones aprobadas: **280,122 s**.
Las llamadas, en orden hub → Steward → Steward → hub, tardaron **31,902 /
34,403 / 124,227 / 88,152 s**. Se revisaron las 12 columnas, tipos y PK contra
el SQL citado, `referencias/001_dimensiones_cliente_producto_txn (1).sql:12-27`.
Ya no aparecen significados inventados para abreviaturas. Limitación de formato:
el modelo parafraseó los tipos y omitió la advertencia pedida sobre definiciones
de negocio; no se considera cumplimiento completo de esas instrucciones.
Evidencia: `verification-tabla_existente.json` y `verification-tabla-final.log`.
En ese flujo completo se conservaron las asociaciones `call_7d82atcm`
(data_steward) y `call_hri718ke` (buscar_catalogo) en los historiales siguientes.

Las llamadas al modelo sumaron **278,684 s** de los 280,122 s. Los tiempos del
servidor sumaron 0,215 s de carga, 97,222 s de evaluación de entrada y 177,040 s
de generación. El tiempo restante incluye transporte, instrumentación y ADK;
no equivale a tiempo exclusivo de herramientas. La latencia dominante sigue
siendo la inferencia local, especialmente la generación de dos respuestas.

`campo_inexistente` falló inicialmente en **100,045 s**, por
`AssertionError: Falta una fuente concreta.` Conservó credit_score, delegó y
buscó realmente; ambos agentes reconocieron la ausencia, pero omitieron la
cita. Evidencia preservada en `verification-campo-sin-cita.json` y
`verification-campo-final.log`. Se precisó en los prompts una línea de fuentes
examinadas para identificadores no documentados, tomada de la herramienta y
conservada por el hub. No se cambió la aserción ni se añadió una respuesta fija.

**Pendiente:** resultado del reintento de campo_inexistente, saludo y
saldo_no_disponible. Las aserciones originales se conservan. Los fallos guardan
trazas parciales, tiempos, asociaciones y mensajes devueltos por el modelo.

## Medición de latencia y pérdida de contexto — 2026-11-09

Se instrumentó únicamente la prueba mínima, manteniendo modelo, dependencias,
prompts, aserción y timeout configurado. Ambas vías finalizaron correctamente.
Los tiempos son de `perf_counter`; los tiempos internos de Ollama se convirtieron
de nanosegundos a segundos. Los datos completos están en `verification-tools.json`
y la consola de esta ejecución en `verification-timing.log`.

| Etapa | Tiempo observado |
| --- | ---: |
| Importaciones ADK/LiteLLM y configuración de módulos | 13,669 s |
| LiteLLM: solicitar herramienta | 49,579 s |
| LiteLLM: integrar resultado | 12,458 s |
| Ollama directo: solicitar herramienta | 17,727 s |
| Ollama directo: integrar resultado | 9,375 s |
| Despacho local de herramienta por vía, incluida impresión | 0,402 / 0,121 ms |
| Conversión diagnóstica LiteLLM, primera/segunda llamada | 0,430 / 0,726 ms |

Ollama directo informó:

| Métrica del servidor | Primera llamada | Segunda llamada |
| --- | ---: | ---: |
| Carga del modelo | 0,049 s | 0,026 s |
| Evaluación del prompt | 9,307 s (327 tokens) | 4,999 s (264 tokens) |
| Generación | 5,906 s (18 tokens) | 2,283 s (8 tokens) |
| Total servidor | 15,280 s | 7,322 s |
| Tiempo de cliente menos total servidor | 2,447 s | 2,053 s |

**Conclusión medida:** el coste de la herramienta y de la conversión es inferior
a 1 ms. La espera de las llamadas y las importaciones dominan. En la vía directa,
la evaluación del prompt consume más tiempo que la generación; la carga es mínima.
El residuo cliente-servidor incluye transporte, planificación y procesamiento;
no se etiqueta como tiempo puro de red.

No se atribuyen los 49,579 s de la primera llamada LiteLLM exclusivamente a la
biblioteca: faltan sus métricas internas de servidor, se ejecutó primero y puede
haber diferencias de calentamiento/caché/cola. Esta es una medición de diagnóstico,
no un benchmark equilibrado. El tiempo de importación no incluye arrancar Python
ni lanzar la terminal. La prueba del protocolo se ejecutó en otro proceso durante
esta observación, por lo que tampoco se presume aislamiento de recursos.

La segunda solicitud LiteLLM contiene **1** llamada assistant en la entrada y
**0** en la salida del convertidor instalado. Se conserva el ID correcto en la
entrada del script, pero la proyección pierde `tool_calls` y los campos de
asociación. Se revisó nuevamente esa pérdida mediante datos de esta ejecución;
la proyección no se presenta como captura HTTP. La conversión tarda 0,726 ms:
es un problema de fidelidad del contexto, no un cuello de botella computacional.
No se parcheó el adaptador ni se consideró que pasar con una única herramienta
demuestre corrección con varias herramientas. La pérdida sigue pendiente de una
corrección de integración; esta investigación no la oculta ni la da por resuelta.

Verificación adicional: seis tests del protocolo aprobados. Siguiente medición
útil antes de cambiar arquitectura: capturar tiempos del servidor de la vía
LiteLLM y alternar el orden de ambas vías para separar calentamiento de sobrecoste.

## Actualización 2026-11-09: investigación de la prueba con herramientas

No se cambiaron dependencias: se confirmó google-adk 1.39.1, LiteLLM 1.83.14
y MCP 1.30.0. Se mantiene `llama3.1:8b`.

### Revisión del caso comunicado

El rechazo citado por el usuario ocurrió después de ejecutar la herramienta.
El script original NO la ejecutaba incondicionalmente: exigía `tool_calls`,
comprobaba nombre y argumentos y solo entonces producía el resultado local.
También añadía el mensaje assistant con `tool_calls`, seguido de `role=tool`
y `tool_call_id=call.id`. La asociación en la entrada a LiteLLM era correcta.

El primer pedido original solo tenía un mensaje user breve. La segunda llamada
incluía el historial y el resultado, pero no repetía la definición de herramientas.
Se preparó una conversación nueva con instrucciones system/user que describen
esta comprobación local inocua. Ahora ambas llamadas llevan las herramientas,
el mismo modelo y parámetros: temperatura 0, seed 42, num_ctx 4096. No se envía
el valor esperado en los prompts; aparece únicamente al ejecutar la herramienta.
La respuesta final se valida con la condición original de presencia del resultado.
No se sustituye una negativa por una respuesta prefabricada.

Los prompts están en `scripts/prompts/prueba_herramienta_system.txt` y
`scripts/prompts/prueba_herramienta_user.txt`. El script valida una única llamada,
su nombre, argumentos vacíos y el ID en LiteLLM antes de ejecutar la función.
Conserva una copia del assistant recibido y asocia el resultado por ese mismo
ID. En la API nativa conserva el assistant y usa `tool_name`, según su formato.

### Hallazgo en la transformación de LiteLLM

Se examinó, sin modificarlo, el adaptador instalado
`litellm/llms/ollama/chat/transformation.py`. Una comprobación sin red con
`OllamaChatConfig.transform_request` produjo:

```text
Input assistant has tool_calls: True
Projected assistant has tool_calls: False
Input result matches call ID: True
Projected result: {'role': 'tool', 'content': '{"estado": "LOCAL_TOOL_OK_731"}', 'images': []}
```

En la proyección de la segunda llamada real también faltan assistant.tool_calls
y los campos de asociación del resultado. Este adaptador reconstruye los
mensajes y pierde esa información, aunque la entrada del script sea correcta.
El informe guarda esa proyección por separado: NO es una captura HTTP y no se
afirma que se haya interceptado el tráfico real. No se parcheó site-packages,
ni se usó una función privada para eludir esa transformación en las llamadas.

La pérdida es un hallazgo verificable, pero no demuestra por sí sola la causa
del rechazo: la nueva prueba LiteLLM pasó incluso con esa limitación. El modelo
pudo incorporar el resultado de esta única herramienta. No se da por validado
con esto un escenario de varias llamadas o herramientas simultáneas.

Fuentes de formato consultadas: [tool calling de LiteLLM](https://docs.litellm.ai/docs/completion/function_call)
y [tool calling nativo de Ollama](https://docs.ollama.com/capabilities/tool-calling).

### Ejecuciones y resultados reales

1. `python -m unittest discover -s tests -p test_ollama_probe.py -v`:
   **6 pruebas aprobadas**, código 0. Comprueban que no se ejecuta la función
   sin una llamada, conservación del assistant/ID, rechazo de llamadas inválidas,
   asociación nativa por nombre, conversaciones nuevas y fallo ante una negativa.
   Son pruebas del protocolo con mocks, no resultados del LLM.
2. Primer ensayo con límite de 30 segundos por vía: ambas agotaron el plazo;
   Ollama directo llegó a solicitar y ejecutar realmente la herramienta, pero
   no completó la respuesta final a tiempo. Esto no acreditaba bloqueo de red.
3. `/api/tags` respondió correctamente y confirmó el modelo instalado.
4. Se repitió con 180 segundos por vía y `--comparar`: **ambas aprobadas**,
   código de salida 0. Cada vía inició una conversación independiente.

| Vía | Evidencia de llamada real del modelo | Respuesta final real | Validación |
| --- | --- | --- | --- |
| LiteLLM / ollama_chat | `call_tw6djbuq`, función `obtener_estado_prueba`, argumentos `{}` | `El valor del campo "estado" es LOCAL_TOOL_OK_731.` | Aprobada |
| Ollama /api/chat directo | `call_57gk8op6`, misma función y argumentos | `"LOCAL_TOOL_OK_731"` | Aprobada |

En ambas vías se observó `tool_started` y `tool_completed` solo después de
recibir la llamada del modelo. La herramienta devolvió
`{"estado": "LOCAL_TOOL_OK_731"}` y ese resultado se incorporó a la segunda
solicitud. El rechazo comunicado no se reprodujo en esta conversación nueva;
no se concluye que cualquier rechazo futuro tenga la misma causa.

`verification-tools.json` contiene las solicitudes y respuestas de ambas vías,
las proyecciones del adaptador y los estados `passed` del último intento.
`--comparar` fuerza ambas vías; sin esa opción la comparación nativa se realiza
automáticamente si LiteLLM falla. Una aprobación nativa nunca convierte un fallo
de LiteLLM en éxito global. No se repitieron las cuatro pruebas de agentes en
esta investigación: este resultado valida exclusivamente la prueba mínima.

Comando reproducible desde la carpeta del proyecto:

```powershell
$env:REQUEST_TIMEOUT_SECONDS = '180'
& '.\.venv\Scripts\python.exe' .\scripts\probar_ollama_tools.py --comparar
```

Las secciones siguientes son historial de verificaciones anteriores.

## Diagnóstico más reciente: compatibilidad de dependencias

Se inspeccionaron versiones y `Requires-Dist` mediante
`importlib.metadata` usando `.venv/Scripts/python.exe` (Python 3.12.15).

| Paquete | Instalado durante las pruebas | Pin seleccionado en requirements.txt |
| --- | --- | --- |
| google-adk | 1.39.1 | 1.39.1 |
| litellm | 1.108.1 | 1.83.14 |
| mcp | 1.30.0 | 1.30.0 |

`python-dotenv>=1.0,<2` se conserva. No se actualizó todo el entorno ni se
editaron archivos de `site-packages`. No se cambió la arquitectura de agentes.

### Causa y selección fundamentada

`pip check` se ejecutó antes y después del intento de instalación. Ambas veces
terminó con código 0 y `No broken requirements found.`. Esto solo comprueba los
metadatos de los paquetes instalados, no sus importaciones ni si satisfacen el
archivo requirements.txt del proyecto.

ADK 1.39.1 exige `mcp>=1.24,<2`. En sus extras `extensions` y `test` declara
`litellm>=1.83.7,<=1.83.14`; esos extras no están seleccionados por el antiguo
requirements.txt, que permitía LiteLLM hasta cualquier versión menor que 2.
LiteLLM 1.108.1 declara `mcp>=2.2.0,<3` solamente en sus extras `proxy` y `mcp`.
Por ello pip acepta la instalación básica junto con MCP 1.x, aunque la ruta
de herramientas importe símbolos de MCP 2.x en tiempo de ejecución.

Se comprobó que `mcp.types` instalado no contiene `CacheableResult`. La prueba
real mínima reprodujo exactamente la cadena informada:

```text
completion -> chat_completions_handler -> litellm_proxy_mcp_handler
-> catalog.py:20 -> from mcp.types import CacheableResult
ImportError: cannot import name 'CacheableResult' from 'mcp.types'
```

LiteLLM envuelve ese ImportError como `litellm.exceptions.APIConnectionError`:
en esta ejecución ese nombre de excepción NO demuestra un fallo de Ollama.
Una inspección adicional del gestor MCP también falló por otro símbolo ausente,
`InputRequiredResult`, lo que confirma que no basta con añadir un alias aislado.

Se eligió conservar ADK y MCP y retroceder únicamente LiteLLM al límite superior
que ADK declara para esa integración. Subir MCP a 2.x violaría el requisito de
ADK. No se instalaron extras de proxy ni se desactivó el manejo de herramientas
con flags privados. La combinación seleccionada respeta las restricciones
oficiales consultadas; su validación funcional queda pendiente de instalarla.

Fuentes oficiales:

- [ADK 1.39.1: dependencias y extras](https://github.com/google/adk-python/blob/v1.39.1/pyproject.toml).
- [LiteLLM: reporte #46045](https://github.com/BerriAI/litellm/issues/46045), que documenta tanto la importación de MCP en llamadas normales con herramientas como el error con MCP 1.30.0.
- [LiteLLM 1.83.14: requisitos de la versión](https://github.com/BerriAI/litellm/blob/v1.83.14-stable/pyproject.toml), compatible con Python 3.12; pip debe resolver sus dependencias transitivas necesarias.

### Instalación intentada y bloqueo real

```powershell
& '.\.venv\Scripts\python.exe' -m pip install --retries 0 --timeout 15 -r requirements.txt
```

Código de salida 1. ADK 1.39.1 ya estaba instalado; pip informó:

```text
ERROR: Could not find a version that satisfies the requirement litellm==1.83.14 (from versions: none)
ERROR: No matching distribution found for litellm==1.83.14
```

Una petición Python directa a `https://pypi.org/pypi/litellm/1.83.14/json`
también falló, con `urllib.error.URLError` causado por:

```text
[WinError 10013] An attempt was made to access a socket in a way forbidden by its access permissions
```

No se atribuye el mensaje de pip a la inexistencia de esa versión. No se pudo
descargar desde este entorno y la comprobación posterior confirmó que las tres
versiones instaladas siguen siendo 1.39.1 / 1.108.1 / 1.30.0. Los pines del
repositorio están corregidos, pero la combinación seleccionada aún NO está
instalada ni validada en `.venv`.

### Pruebas efectivamente repetidas

Primero se ejecutó la prueba nueva de ida y vuelta de una herramienta local
a través de LiteLLM y Ollama, sin mocks:

```powershell
& '.\.venv\Scripts\python.exe' scripts\probar_ollama_tools.py
```

Código de salida 1: `CacheableResult`, antes de obtener una llamada de herramienta
del modelo. La prueba solicita una herramienta de diagnóstico, ejecuta su
implementación local y devuelve su resultado al modelo cuando la conexión
funciona. Su sintaxis Python se verificó correctamente.

Después se ejecutó nuevamente:

```powershell
& '.\.venv\Scripts\python.exe' -m banco_agentes.verify
```

Código de salida 1. Se generó `verification-live.json` con estos resultados:

| Caso real | Resultado con el entorno todavía sin corregir |
| --- | --- |
| tabla_existente | Falló: APIConnectionError que envuelve el ImportError de CacheableResult |
| campo_inexistente | Falló: mismo error |
| saludo | Falló: mismo error, porque la primera petición del hub ya anuncia herramientas |
| saldo_no_disponible | Falló: mismo error |

Las trazas de consola muestran `agent_started` para el orquestador, pero ninguna
invocación completada de Data Steward o de su búsqueda. El verificador actual
guarda los errores en el JSON, pero no conserva las trazas parciales al fallar.
No se presentan estos resultados como pruebas de la combinación seleccionada,
ni como respuestas exitosas de Ollama. La disponibilidad del servidor no se
pudo determinar a partir de este fallo previo de importación.

También se repitió `scripts/verificar_referencias.ps1`: código 0, cinco originales
intactos, tres hashes SQL correctos, 55 columnas y 100 citas verificadas. No se
ejecutó SQL ni se modificó el catálogo.

### Comandos exactos para ejecutar en la terminal del usuario

Desde `C:\Users\Didi\Documents\banco-agentes`, ejecutar en orden y continuar
con el siguiente comando solo si el anterior termina con código 0:

```powershell
& '.\.venv\Scripts\python.exe' -m pip install -r .\requirements.txt
& '.\.venv\Scripts\python.exe' -m pip check
& '.\.venv\Scripts\python.exe' .\scripts\probar_ollama_tools.py
& '.\.venv\Scripts\python.exe' -m banco_agentes.verify
```

El primer comando mantiene ADK/MCP y permite que pip ajuste únicamente las
dependencias necesarias de LiteLLM; no lleva `--upgrade` ni `--no-deps`.
El último escribe los resultados reales en `verification-live.json`.

## Historial de verificaciones anteriores

Las secciones siguientes conservan los resultados previos; el diagnóstico
vigente y las versiones instaladas son los de la sección más reciente.

## Comprobaciones realizadas

- Se leyeron los tres SQL y ambos notebooks, sin ejecutarlos.
- Se contrastaron los hashes SHA-256 de los cinco originales con la lectura inicial.
- Se materializó el catálogo local: 5 tablas permanentes, 1 temporal, 55 columnas y ninguna FK declarada. La comprobación PowerShell pasó y validó 100 citas contra las líneas originales.
- `GET http://localhost:11434/api/tags` respondió: `llama3.1:8b` instalado, con capacidad `tools`, cuantización Q4_K_M.
- Se contrastaron las firmas de `AgentTool`, `Runner.close`, callbacks y `BaseLlm` con las fuentes oficiales de ADK 1.18.

Comando ejecutado con código de salida 0:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\verificar_referencias.ps1
```

El primer intento sin la opción de proceso `-ExecutionPolicy Bypass` fue
rechazado por la política de scripts de PowerShell. No se modificó la política
del sistema.

## Actualización real: 2026-11-06

La conclusión anterior «no hay Python instalado» era incorrecta. La búsqueda
inicial no localizó la instalación de uv en `AppData/Roaming`. La ruta exacta
proporcionada por el usuario sí es accesible desde la terminal del agente:

```powershell
& 'C:\Users\Didi\AppData\Roaming\uv\python\cpython-3.12.15-windows-x86_64-none\python.exe' --version
```

Resultado exacto, código de salida 0:

```text
Python 3.12.15
```

Se creó el entorno del proyecto con ese ejecutable, sin descargar Python ni
regenerar el proyecto:

```powershell
& 'C:\Users\Didi\AppData\Roaming\uv\python\cpython-3.12.15-windows-x86_64-none\python.exe' -m venv .venv
```

Resultado: código de salida 0. A continuación se intentó instalar exactamente
las dependencias existentes:

```powershell
& '.\.venv\Scripts\python.exe' -m pip install -r requirements.txt
```

Resultado: código de salida 1. pip agotó sus reintentos al conectar con
`/simple/google-adk/`. El error de conexión fue:

```text
Failed to establish a new connection: [WinError 10013] An attempt was made to access a socket in a way forbidden by its access permissions
```

Mensajes finales exactos de pip:

```text
ERROR: Could not find a version that satisfies the requirement google-adk<2,>=1.18 (from versions: none)
ERROR: No matching distribution found for google-adk<2,>=1.18
```

Estos mensajes se produjeron tras el fallo de conexión: no demuestran que las
versiones solicitadas no existan. El bloqueo actual es la conexión de pip desde
este entorno, no el acceso al ejecutable Python. No se determinó qué componente
del sistema impone la restricción. `pip cache list` indicó
`No locally built wheels cached.`; el intérprete base solo tiene pip instalado.

## Pruebas Python ejecutadas

```powershell
& '.\.venv\Scripts\python.exe' -m unittest discover -s tests -p test_catalog.py -v
& '.\.venv\Scripts\python.exe' -m banco_agentes.catalog --check
```

Resultados: **9 pruebas aprobadas**, código de salida 0; catálogo reproducible
y hashes verificados, código de salida 0. `--check` solo comprueba: no regenera
el catálogo. Se verificaron citas, tablas y columnas, campos inexistentes,
ausencia de FK/UNIQUE donde corresponde y asignaciones mensuales documentadas.

## Intento de pruebas reales ADK/Ollama

Se ejecutó el comando de los cuatro casos reales:

```powershell
& '.\.venv\Scripts\python.exe' -m banco_agentes.verify
```

Resultado: código de salida 1, durante las importaciones, antes del primer caso:

```text
Traceback (most recent call last):
  File "<frozen runpy>", line 198, in _run_module_as_main
  File "<frozen runpy>", line 88, in _run_code
  File "C:\Users\Didi\Documents\banco-agentes\banco_agentes\verify.py", line 8, in <module>
    from .agents import local_settings
  File "C:\Users\Didi\Documents\banco-agentes\banco_agentes\agents.py", line 7, in <module>
    from dotenv import load_dotenv
ModuleNotFoundError: No module named 'dotenv'
```

No se llegó a invocar ningún agente ni herramienta ADK. Este intento no generó
`verification-live.json`. El fallo de importación concuerda con la instalación
incompleta de las dependencias; no es un resultado del modelo.

También se repitió la comprobación directa del endpoint local el 2026-11-06:

```powershell
Invoke-RestMethod -Uri 'http://localhost:11434/api/tags' -TimeoutSec 5
```

Esta vez falló, con código de salida 1 y mensaje exacto capturado:

```text
Unable to connect to the remote server
```

Por tanto, la respuesta satisfactoria de Ollama registrada en la entrega
anterior no describe el estado de este intento. Desde esta terminal no se pudo
confirmar ahora su disponibilidad; el error no permite distinguir entre un
servicio detenido y una restricción de acceso. Antes de repetir las pruebas
reales también hay que confirmar que ese endpoint local responda.

## Estado de los cuatro casos reales

| Caso | Comprobación esperada con el modelo real | Estado |
| --- | --- | --- |
| Tabla existente: `dim.dim_cliente` | Hub llama `AgentTool(data_steward)`, steward llama `buscar_catalogo`, respuesta cita fuente y `num_cte`. | No ejecutado: fallo de importación previo |
| Campo inexistente: `credit_score` | Busca evidencia y reconoce ausencia de documentación sin inventar significado. | No ejecutado: fallo de importación previo |
| Saludo: `Hola` | Solo interviene orquestador, sin Data Steward. | No ejecutado: fallo de importación previo |
| Saldo real del cliente 1 en junio de 2026 | Explica falta de acceso a datos y capacidad analítica; no presenta importes inventados. | No ejecutado: fallo de importación previo |

Los tests con modelo programado son pruebas del cableado de ADK, no resultados
del LLM real. Tampoco se ejecutaron, porque requieren las dependencias de ADK.
El comando `python -m banco_agentes.verify` ejecuta los cuatro casos con Ollama
real y guarda sus respuestas y trazas en `verification-live.json`.

Los comandos de preparación y comprobación están en `README.md`. No se ejecutó
ningún SQL, ni se creó base de datos, contenedor, servicio de nube o clave API.
Para continuar, primero debe completarse `pip install -r requirements.txt`
en el entorno `.venv`; después se puede repetir el comando de las cuatro pruebas.

## Paso 3 HU-04: Graph del hub web (2026-11-12)

Se agregó data_graph como AgentTool del hub y preparar_grafica(resultados[], tipo) se retiró de Analytics. Se trasladaron barras, línea, histograma y dispersión; circular sigue fuera de alcance. La presentación ya no genera gráficas automáticamente. Los resultados de varios productos se combinan en una sola gráfica de barras cuando son compatibles. No se amplió el plan SQL ni se modificaron los originales. Se conservó la configuración de modelos (Flash-Lite por defecto), los permisos y la selección dinámica del hub. No se inicializó Git, según autorización.

Analytics entrega filas, columnas, plan, unidad y fuentes al hub. Graph recibe los IDs explícitos del turno; se autoriza antes de pasarle los valores y al preparar la vista. No consulta PostgreSQL. El historial sirve para recuperar el alcance; los seguimientos obtienen valores nuevos mediante Analytics. No se añadió memoria persistente ni caché entre turnos.

### Pruebas y fuentes de evidencia

- Suite inicial: 115 pruebas aprobadas, 10,057 s. No había fallos previos.
- Primera suite posterior: 122 pruebas, un fallo en el analizador JSON del modelo simulado del test nuevo. ADK añadía texto después del contexto; se corrigió la lectura con raw_decode, manteniendo las aserciones de alcance y datos. Se conserva el log del intento.
- Suite final: 124 pruebas aprobadas, 11,280 s. Incluye permisos, rechazo de IDs históricos antes del modelo, conservación de formatos, precisión decimal, solo tabla sin Graph y seguimiento con consultas nuevas.
- SQL directo: PostgreSQL respondió usando banco_lectura y transacción de solo lectura. Se contrastaron los agregados mensuales de los cuatro productos, sin leer ni imprimir credenciales en las herramientas de revisión. La conexión usó la configuración habitual de la aplicación.
- API y ADK con modelos simulados y PostgreSQL real: los cinco casos siguientes aprobaron. Esto verifica el backend y el intercambio de resultados; no acredita enrutamiento con Gemini real. Ver [reporte y trazas](verification-step3-graph-sql-simulated.json).
- Frontend sin navegador: se ejecutaron validChart, drawChart y chartTable de charts.js en Node con un DOM mínimo. Las barras y filas comparten exactamente los valores; la línea tiene seis cortes. No se utilizó Chrome. Ver [comprobación](verification-step3-graph-frontend.json).

| Caso | Resultado observado con modelos simulados y PostgreSQL real | Tiempo API |
|---|---|---:|
| solo_tabla | Tabla con ambos productos; Analytics, sin Graph ni gráficas. | 1.651 s |
| cheques_ahorro | Una gráfica de dos barras; R1/R2 llegan de Analytics al hub y a Graph. CHEQUES 53.242.238,44; AHORRO 26.396.792,87. Mayor CHEQUES; diferencia 26.845.445,57. | 0.227 s |
| seguimiento_ahorro | Misma conversación; se vuelven a consultar ambos productos, saldo total y junio de 2026. IDs nuevos R3/R4. Una gráfica de dos barras y mismos importes. | 0.209 s |
| otro_par | Una gráfica de dos barras. TDC 360.820.445,53; C_PERSONAL 379.030.033,85. Mayor C_PERSONAL; diferencia 18.209.588,32. | 0.402 s |
| linea_tdc | Una línea con seis puntos enero-junio, coincidentes con SQL: 321.107.411,34; 330.740.634,01; 338.016.928,12; 345.453.300,69; 353.053.273,29; 360.820.445,53. | 0.171 s |

Los importes son sintéticos y no tienen moneda definida. La tabla accesible se construye a partir de los mismos points de la gráfica. Los reportes guardan la respuesta final completa, fuentes, planes, IDs elegidos por el hub y gráfica recibida por la web.

### Intento con Flash-Lite real: bloqueado por red, no aprobado

Se arrancó una instancia temporal nueva mediante python -m banco_agentes.web --provider gemini --port 8003, con BANCO_HUB_MODEL y BANCO_SPOKES_MODEL en gemini-3.5-flash-lite. La instancia se detuvo al terminar. Las cuatro preguntas independientes devolvieron HTTP 503 antes de delegar: ClientConnectorError con PermissionError, errno=13, winerror=5. Las trazas muestran la llamada fallida del hub con Flash-Lite, sin tokens ni herramientas. No se aumentaron los límites de tiempo ni se cambió el modelo. Ver [intentos y trazas reales](verification-step3-graph-api-real.json).

| Caso | Resultado con Flash-Lite real | Tiempo API |
|---|---|---:|
| solo_tabla | Bloqueado: HTTP 503; conexión a Gemini denegada antes de especialistas. | 2.339 s |
| cheques_ahorro | Bloqueado: HTTP 503; conexión a Gemini denegada antes de especialistas. | 0.187 s |
| seguimiento_ahorro | Pendiente: falta una gráfica inicial válida en esa conversación; no se envió un seguimiento sin contexto. | 0.000 s |
| otro_par | Bloqueado: HTTP 503; conexión a Gemini denegada antes de especialistas. | 0.190 s |
| linea_tdc | Bloqueado: HTTP 503; conexión a Gemini denegada antes de especialistas. | 0.251 s |

Queda pendiente validar la selección dinámica con Gemini real y obtener sus respuestas finales. No se presentan las respuestas de modelos simulados como respuestas de Flash-Lite. Para repetir desde PowerShell fuera del entorno restringido, arrancar la web con ambas variables en Flash-Lite y ejecutar scripts/verify_graph_api.py --base-url http://127.0.0.1:8003. El script exige contraste SQL, modelos, delegación, IDs, cifras, diferencia y seguimiento; conserva resultados parciales y no aprueba lo pendiente. Los comandos completos están en README.md.

## LangSmith: evidencia y calificación exclusiva en UI (2026-11-12)

CSV confirmado: 21 casos. BA-006 clima; BA-002 pregunta exacta «y en mayo?» con un mensaje previo; BA-012 varias tareas y comparación de crecimientos. SHA-256: 8ee394cf3fc59940045108dadd0be025301ab9f70ee99dbe703b61f2d39fdf53. El CSV, los SQL originales y los prompts de los agentes permanecen sin cambios. No se inicializó Git, según autorización.

Plan ajustado por el usuario: el runner publica evidencia y solo la UI de LangSmith califica. No importa grade ni añade evaluations. Publica con evaluators=[] y summary_evaluators=[], una repetición por caso. Los calificadores Python anteriores se conservan para desarrollo/regresión y no se registran en el experimento. Los reportes del prototipo anterior permanecen como evidencia histórica local; no se publican sus puntajes.

Se entregaron seis prompts completos y el mapeo común {{contexto}} -> Output.contexto_evaluacion, documentados en evaluacion_langsmith/MAPEO.md. El contexto contiene pregunta, alcance de turnos previos, referencias originales, respuesta visible final, traza única y SQL de referencia. Excluye respuestas anteriores, diagnósticos plegados, credenciales y tokens. La selección de campos visibles respeta el formato del frontend. Los jueces distinguen no_aplica y no_verificable. La creación/vinculación y la ejecución de los jueces quedan en la UI, no se afirman como realizadas en la cuenta.

Pruebas: antes de implementar, 124/124 en 14,989 s. Flujo final UI: 153/153 en 9,913 s. Incluye prioridad del trace_id, rechazo de coincidencias múltiples, login aislado y mensajes ordenados, ausencia de referencias en mensajes al agente, SDK sin callbacks locales, rechazo de puntajes Python en la publicación, mapeo de seis rúbricas y correspondencia con visibilidad del frontend.

SQL independiente: los 12 casos con oráculo definido respondieron usando conexión de lectura y transacción read_only. BA-002, mayo 2026: CHEQUES 52.715.087,18; AHORRO 26.135.438,28; diferencia 26.579.648,90. BA-012: AHORRO junio 26.396.792,87; aumento febrero-junio de AHORRO 1.029.994,90 y TDC 30.079.811,52, aproximadamente 4,0604 % y 9,0947 %. TDC tiene el mayor crecimiento tanto absoluto como porcentual. Cifras y ganadores son referencias calculadas en código, no calificaciones.

Captura del runner nuevo sin --publish: [verification-langsmith-ui-local.json](verification-langsmith-ui-local.json).

| Caso | Estado técnico | Tiempo API |
|---|---|---:|
| BA-006 | fallo_tecnico (ConnectError); Python desactivado | 2.592 s |
| BA-002 | fallo_tecnico (ConnectError); Python desactivado | 2.070 s |
| BA-012 | fallo_tecnico (ConnectError); Python desactivado | 2.065 s |

La API 127.0.0.1:8001 no estaba accesible desde este entorno (ConnectError). Se conservaron los errores sin inventar respuestas ni notas. El intento anterior con instancia temporal alcanzó el endpoint pero la conexión a Gemini falló con ClientConnectorError/PermissionError winerror=5; se conserva en verification-langsmith-smoke-local.json como prototipo anterior, no como calificación del flujo UI.

No se publicó un experimento: el usuario configurará LANGSMITH_API_KEY en su terminal. La descarga opcional del SDK langsmith==0.4.37 fue bloqueada por red (WinError 10013); no se instalaron paquetes. La interfaz del SDK se contrastó con documentación oficial y se probó con un cliente simulado. Recepción remota de evidencia y feedbacks UI: pendientes. Los comandos de tres casos y 21 están en README.md y evaluacion_langsmith/MAPEO.md.


## BA-002: seguimiento de junio a mayo, 429 y correlación de errores — 2026-11-13

### Causa comprobada antes del cambio

En la auditoría local, el seguimiento había terminado correctamente en las líneas
64, 66 y 85 de [verification-web.jsonl](verification-web.jsonl). La línea 66
contiene exactamente «y en mayo?», dos barras y Analytics/Graph, en 7,536 s.

Las corridas fallidas del experimento banco-agentes-ui-8982c648 y de la web
corresponden a las líneas 94 y 96: 3,991 s y 4,836 s, respectivamente.
Ambas conservaron el contexto y ejecutaron las dos consultas de mayo con éxito.
La siguiente generación del hub recibió _ResourceExhaustedError, código 429,
antes de invocar a Graph. El proveedor la convirtió en ModelCallError y la API
respondió 503. Es evidencia de un fallo técnico de esas corridas.

El reporte [del experimento](evaluation-results-ui-20261113-134012.json) muestra
que el 503 solo incluía detail. El runner no podía correlacionarlo porque no
recibía trace_id ni timestamp, aunque la auditoría sí conservaba 21 eventos.
Los logs de servidor anteriores en disco eran del 11 de noviembre; para el
incidente se utilizó la auditoría del día 13. No se conservó el detalle de cuota
ni de espera de aquellos 429, por lo que no se identifica retroactivamente el
límite concreto agotado ni se inventa una demora.

### Cambio aplicado y alcance

Se aplicó el diff revisado y aprobado en
[providers.py](banco_agentes/providers.py) y [web.py](banco_agentes/web.py).
El [diff de ambos archivos](verification-ba002.diff) y sus originales se
conservaron. Se continuó sin inicializar Git, por autorización expresa.

El proveedor admite tres intentos como máximo por generación, únicamente ante
429 y antes de haber emitido una respuesta. Cada intento invoca la misma
generación de Gemini con la misma petición; no reinicia Runner, AgentTool ni
las consultas de Analytics. El SDK mantiene attempts=1 para evitar reintentos
ocultos multiplicados. No se cambiaron modelo, prompts ni límites del turno.

Se toma la mayor demora válida entre RetryInfo.retryDelay y Retry-After
(segundos o fecha HTTP). Si no se informa una demora, se esperan 1 y 2 segundos.
No se acorta una espera del proveedor para hacerla caber: si supera el tiempo
restante, se conserva el fallo técnico. El deadline del turno se comunica mediante
ContextVar, se limita además por el timeout del modelo y se restablece al salir.
asyncio.timeout_at incluye llamadas y esperas; la cancelación se propaga.

La auditoría registra cada intento y espera. Del detalle estructurado del 429
solo se conservan cuota (quotaMetric, quotaId, quotaValue) y demora válidas,
filtrando secretos configurados. No se registra el mensaje completo del SDK,
cabeceras completas, subject ni descripción libre de cuota.

El cuerpo del 503 contiene exclusivamente detail, trace_id y metrics públicas.
La traza y las filas parciales de los eventos validated_plan permanecen en la
auditoría local. El identificador se comparte con el registro de métricas y,
cuando hay instrumentación, con su traza. El runner de evaluación ya admite
trace_id: no se modificó su implementación ni sus referencias.

Se inspeccionaron las APIs instaladas: google-adk 1.39.1 y google-genai 2.34.0.
Se confirmó que _ResourceExhaustedError conserva code, details y response del
ClientError original. No se instalaron ni actualizaron dependencias.

### Pruebas automatizadas: antes y después

| Ejecución | Resultado |
|---|---|
| Suite inicial, antes de editar | 153 pruebas; 152 aprobadas y 1 fallo; 11,604 s |
| Nuevas pruebas BA-002, primera ejecución | Fallaron los dos subcasos del flujo por codificación incorrecta de texto acentuado en el archivo nuevo de pruebas; no era un fallo del proveedor |
| Pruebas BA-002 tras corregir UTF-8 | 11 aprobadas; 1,813 s |
| Suite posterior | 164 aprobadas; 8,733 s |
| Suite final, incluyendo ejecución del runner ante 503 | **165 aprobadas; 0 fallos; 9,932 s** |

El fallo previo fue
test_langfuse.DiagnosticWebTests.test_each_turn_has_root_final_answer_metrics_and_no_cookie:
root.end_time era igual a root.start_time. No se modificó esa prueba ni el módulo
de diagnóstico. El fallo no se reprodujo en las suites posteriores.

Los [tests BA-002](tests/test_ba002_retry.py) verifican recuperación,
agotamiento, espera fraccionaria, Retry-After en fecha HTTP, prioridad de la
mayor demora, falta de tiempo, cancelación, errores distintos de 429,
respuesta ya emitida y filtrado de secretos. El escenario usa FastAPI y ADK
reales con respuestas del modelo y consultas SQL simuladas: junio seguido de
mayo. Un 429 se inyecta después de Analytics. Tanto al recuperarse como al
agotarse los tres intentos, mayo ejecuta exactamente dos consultas: no se
repiten por el reintento del proveedor.

Otra prueba ejecuta LocalAPI.run sin modificarlo, contra FastAPI TestClient:
recibe HTTP 503, status=fallo_api y correlation.status=ok,
correlation.method=trace_id, con la traza y las filas parciales recuperadas.
Estas pruebas no se presentan como respuestas reales de Gemini.

Logs: [inicial](verification-ba002-before.log),
[primer intento focalizado](verification-ba002-focused.log),
[diagnóstico del test](verification-ba002-focused-diagnosis.log),
[focalizado corregido](verification-ba002-focused-final.log),
[suite posterior](verification-ba002-after.log) y
[suite final](verification-ba002-after-final.log).

### Corrida real en el puerto 8001

No había un proceso escuchando en 8001 al verificar el reinicio. Se inició una
instancia nueva con el código actualizado, proveedor Gemini y los modelos
configurados del proyecto: gemini-3.5-flash-lite para hub y spokes.
El proceso servidor reportó PID 40768; el lanzador, PID 44928.
No se activó Langfuse ni se publicó otro experimento. La instancia se dejó
ejecutando en http://127.0.0.1:8001.

Se ejecutó [verify_ba002_api.py](scripts/verify_ba002_api.py). El script reutiliza
LocalAPI.run y las consultas SQL de referencia existentes, con sesión nueva y
turnos ordenados. El CSV permanece intacto; la variante en memoria usa el
seguimiento exacto solicitado «¿y en mayo?».

| Turno real | HTTP | Tiempo API | CHEQUES | AHORRO | Diferencia |
|---|---:|---:|---:|---:|---:|
| Gráfica de junio de 2026 | 200 | 10,785 s | 53.242.238,44 | 26.396.792,87 | 26.845.445,57 |
| ¿y en mayo? | **200** | **8,264 s** | **52.715.087,18** | **26.135.438,28** | **26.579.648,90** |

PostgreSQL confirmó ambas referencias con banco_lectura y transaction_read_only=on,
5.000 observaciones por producto y corte, sin valores faltantes en las sumas.
La comparación usó Decimal y coincidió exactamente con los puntos de las gráficas
y con la diferencia de la respuesta. CHEQUES fue mayor en ambos cortes.

En mayo la respuesta contiene una gráfica de barras, dos puntos CHEQUES/AHORRO,
period=2026-05 y resultados nuevos R3/R4. Se verificó que los IDs de Analytics,
la selección del hub, la entrada de Graph y la gráfica entregada coinciden.
La gráfica de junio usó R1/R2. Las dos peticiones tienen la misma sesión ADK.

Cada turno contiene 41 eventos, dos consultas SQL y ocho llamadas al modelo.
La traza confirma data_analytics/consultar_datos y data_graph/preparar_grafica.
La comprobación de las dos barras se hizo sobre el contrato JSON que consume
la web; no se afirma una inspección visual nueva del navegador.

| Turno | trace_id | Auditoría |
|---|---|---|
| Junio | c873dcf577cd452ca4d89a30afcd6fe7 | verification-web.jsonl, línea 97 |
| Mayo | 092d11d01ee447b3bbe6c969dd308d96 | verification-web.jsonl, línea 98 |

LocalAPI.run y una segunda comprobación con correlate vincularon ambos turnos
por trace_id, sin usar timestamp como alternativa. Reporte y trazas completas:
[verification-ba002-live.json](verification-ba002-live.json).
Logs del servidor:
[stdout](verification-ba002-server.stdout.log) y
[stderr](verification-ba002-server.stderr.log).

**En esta corrida real hubo cero respuestas 429 y cero reintentos.**
Gemini no informó demora de cuota porque no rechazó ninguna llamada.
La recuperación de un 429 persistente o transitorio está comprobada con errores
simulados; no se atribuye a esta corrida real un reintento que no ocurrió.
Si una cuota persistente impide futuras corridas, se conserva el fallo técnico
con identificador, intentos y demora disponible.

### Repetición y conservación

Desde la carpeta del proyecto, sin activar el entorno:

~~~powershell
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -q
.\.venv\Scripts\python.exe -B -m banco_agentes.web --provider gemini --port 8001
# En otra terminal, cuando la API esté disponible:
.\.venv\Scripts\python.exe -B scripts/verify_ba002_api.py --base-url http://127.0.0.1:8001 --report verification-ba002-live.json
~~~

El servidor ya está levantado; detener esa instancia antes de repetir el comando
de arranque. El verificador no publica experimentos.

Se comprobaron los hashes SHA-256 de 39 archivos protegidos: prompts,
dataset, evaluadores, referencias de evaluación y archivos originales de
referencias. Ninguno cambió. No se leyeron ni imprimieron credenciales mediante
los comandos de inspección; la aplicación usó sus cargadores habituales para
autenticarse. No se modificaron archivos de configuración de credenciales.



## 2026-11-16 — RAG documental y redacción natural para Cliente

Se implementó el corte autorizado sin inicializar Git (la carpeta no es un repositorio).
Diff: [verification-rag.diff](verification-rag.diff); originales: verification-rag-originales/.
La implementación anterior era léxica. Se reutilizaron ADK, AgentTool, la conexión de lectura y la auditoría.

**Pruebas antes/después.** Antes: 165 pruebas, todas OK (verification-rag-before.log).
Después: 175 pruebas, todas OK (verification-rag-after.log). Antes de cambiar el estilo también pasaban
175 (verification-rag-before-style.log). Las 10 nuevas pruebas usan modelos/almacén simulados para comprobar
orden recuperación-redacción, ausencia frente a fallo técnico, citas, exclusión de fuentes privadas,
contexto del hub sin texto íntegro, RRF/umbral, localhost e identidad de fragmentos.
Los fallos intermedios se corrigieron: compatibilidad con objetos de presentación antiguos, identidad del
fixture Cliente y mayúscula en el localizador de líneas. No se modificaron los tests existentes.

**PostgreSQL real.** Se generó pg_dump desde el contenedor y se comprobó con pg_restore --list y
lectura completa a /dev/null. Respaldo de 3.719.865 bytes y 39 entradas; SHA-256
a722691f8a488f7f51cabe01da1c58d4f7604d42f594b06da7bd79ef8e4dcc78.
No se restauró sobre la base activa. verification-rag-backup.json conserva la evidencia.
Antes de cambiar la imagen se verificaron PG17, Debian13.7/trixie, x86_64, UID/GID999 y PGDATA.
Se pasó de PostgreSQL17.11 a17.12 con pgvector0.8.7, conservando banco-agentes_postgres_data.
Las huellas de todas las filas de las cinco tablas de negocio coinciden.
Se corrigió SQLSTATE42704 (tipo vector inaccesible al lector) ubicando tipo y operador en docs,
sin ampliar permisos sobre public. La migración se aplicó varias veces y es idempotente.
El lector tiene USAGE/SELECT; CREATE/INSERT/UPDATE/DELETE son falsos.
Reindexación completa: 111 filas, 111 IDs únicos y 12 archivos, sin duplicados.
Scripts001–003, plans.py, governance.py, dataset y evaluadores conservan sus hashes.
Evidencia: verification-rag-db.json, verification-rag-reindex.json y verification-rag-final-checks.json.

**Recuperación y modelos reales.** bge-m3:567m local, 1.024 dimensiones, F16, MIT,
1.157.672.605 bytes; digest7907646426070047a77226ac3e684fbbe8410524f7b4a74d02837e43f2146bab.
Ollama0.40.16, PyMuPDF1.26.7, ADK1.39.1, google-genai2.34.0, psycopg3.3.8, httpx0.28.1.
Primera tanda:9,375s (carga informada4,650s); media de tandas posteriores3,818s, no por fragmento.
Se compararon los tres modos contra PostgreSQL: verification-rag-retrieval-real.json.
Vectorial genera el embedding y ejecuta coseno en pgvector antes del redactor. Umbral inicial0,55, top-k5.
La sección de requisitos de nómina quedaba quinta; híbrido aplica el umbral antes de RRF(k60).
El diccionario técnico se conserva separado y léxico; no se presenta como vectorizado.

**Steward solo.** Gemini respondió requisitos de nómina con DOC-02/p1/sección4; reconoció CAT ausente,
sustentado en DOC-02/p2/sección8; sucursal inexistente sin hits/citas y sin llamar al redactor.
Evidencia: verification-rag-steward-real.json. Solo se enviaron preguntas públicas del piloto y fragmentos
académicos pertinentes. No hubo documentos privados ni datos de clientes, ni exportación de experimentos.

**Piloto web y redacción.** El primer arranque chocó con el servidor anterior PID40768.
Sus HTTP200 no validaban el RAG: la auditoría mostraba buscar_documentacion.
Se conserva verification-rag-web-old-server.json. Se identificó y reinició el servidor; después se comprobó
rag_retrieval → rag_writer_started → rag_steward_result, solo orquestador y Steward.
No se observaron429 en las corridas reales de este piloto.

El lenguaje técnico provenía del prompt que pedía explicar clasificación/vigencia, del contexto con metadatos
de presentación y de citation() concatenado al cuerpo. La web también ponía la referencia completa en location.
Ahora web_documental_style.txt aplica al hub, Steward técnico y redactor PDF sin plantillas por producto.
Los metadatos quedan en Fuentes consultadas → Detalle de la fuente. El redactor recibe texto pertinente,
requisitos estructurados y localizadores; el contexto del hub contiene síntesis y citas legibles, no PDF.
Se revisó la respuesta final del hub y se registra en rag_hub_review. El backend presenta la respuesta
sustentada de Steward para evitar que la reformulación duplique citas o cambie el alcance.
La auditoría local conserva textos, IDs, fuentes, posiciones, puntajes y errores.
El prompt con fragmentos se excluye de la instrumentación OpenInference opcional.

Las cuatro consultas finales fueron HTTP200 y response.trace_id coincide con audit.trace_id.
La comprobación DOM en Chromium confirmó que el texto coincide con la API, las fuentes son el bloque final,
título/página son visibles y los metadatos están en detalles cerrados.
[Vista completa](verification-rag-chat.html) y [captura](verification-rag-chat.png).
La captura usa los componentes de producción y respuestas reales de la API; no es otro front ni una corrida simulada.
Evidencia: verification-rag-style-real.json, verification-web.jsonl, verification-rag-render.json.
Se conservaron intentos de redacción previos en verification-rag-style-first.json y verification-rag-style-second.json.

**Pendiente.** Calibración con unas20 preguntas etiquetadas y métricas Precision@K/Recall@K/MRR;
estructurar requisitos numéricos de más documentos (actualmente nómina y Clásica); documentos oficiales adicionales,
verificación de vigencia externa y OCR. Los12 PDF actuales tienen texto extraíble.
No se evaluó elegibilidad personal ni se alteraron evaluaciones existentes.
Indexación, reindexación, pgvector, Gemini, API y Chromium se ejecutaron realmente.
Fallos de conexión/embeddings y PDF vacío se probaron con dobles. No quedaron pruebas reales del piloto bloqueadas.
Comandos exactos de registro, reindexación, arranque y verificación están en README.md; no se requiere activar .venv
ni cambiar políticas de Windows. No se abrieron, imprimieron ni modificaron los archivos de secretos.

### Documentos realmente indexados


| Archivo | Fragmentos | Clasificación |

|---|---:|---|

| DOC-01_Apertura_de_cuenta.pdf | 8 | resumen_academico |

| DOC-02_Credito_de_nomina.pdf | 8 | resumen_academico |

| DOC-03_Credito_personal_reglas.pdf | 11 | resumen_academico |

| DOC-04_Credito_hipotecario.pdf | 9 | resumen_academico |

| DOC-05_Aclaraciones_y_quejas.pdf | 7 | resumen_academico |

| DOC-06_Privacidad_y_derechos_ARCO.pdf | 13 | resumen_academico |

| DOC-07_Conceptos_y_preguntas_frecuentes.pdf | 8 | resumen_academico |

| DOC-08_Gobierno_de_datos_del_cliente.pdf | 8 | ejemplo_ilustrativo |

| DOC-09_Estado_de_cuenta.pdf | 9 | resumen_academico |

| DOC-10_Robo_o_extravio_de_tarjeta.pdf | 9 | resumen_academico |

| DOC-11_Tarjeta_de_credito_Clasica.pdf | 10 | resumen_academico |

| DOC-12_Transferencias_y_Dimo.pdf | 11 | resumen_academico |


Mediana de embedding de pregunta con modelo cargado: 0.157s. Medición del equipo, no garantía.


### Respuestas finales tal como se muestran


#### ¿Qué necesito para sacar un crédito de nómina?

HTTP200 · trace_id: 348b93305e654769a47921f4044a040a

Para solicitar un Crédito de Nómina Banamex necesitas cumplir con los siguientes requisitos:

• Recibir la nómina o la pensión en una cuenta de débito Banamex.
• Tener entre 21 años y 79 años con 11 meses (en el caso de pensionados del IMSS, la edad es de 40 años a 79 años con 11 meses).
• Contar con un ingreso mensual mínimo de $1,800 pesos para empleados o de $1,000 pesos para pensionados.
• Presentar una identificación oficial vigente (si eres extranjero, debes presentar tarjeta de residencia temporal o permanente).
• Presentar un comprobante de domicilio con no más de 3 meses de antigüedad, únicamente si tu domicilio no coincide con el de tu credencial del INE.
• Tener un teléfono móvil o de domicilio actualizado.

Fuentes consultadas:

- Crédito de Nómina Banamex: requisitos, costos y pasos — Página 2 · 7. Preguntas frecuentes.

- Crédito de Nómina Banamex: requisitos, costos y pasos — Página 1 · 4. Requisitos.


#### ¿Cómo descargo el estado de cuenta de mi tarjeta de crédito en BancaNet?

HTTP200 · trace_id: f89f327f126441c49b43df59701d08aa

Para descargar el estado de cuenta de tu tarjeta de crédito en BancaNet, sigue estos pasos:

1. Entra a BancaNet y elige Estados de Cuenta en Accesos rápidos, o ve a Configuración, Estados de cuenta y Descargar estados de cuenta.
2. Selecciona la tarjeta de crédito.
3. Da clic en el archivo PDF o XML del mes que deseas.

Fuentes consultadas:

- Estado de cuenta: cómo consultarlo y descargarlo — Página 1 · 4. Pasos para descargar el estado de cuenta en BancaNet.


#### ¿Qué es un pago anticipado?

HTTP200 · trace_id: b32b3891c90946c3af5d18e71b80b84b

Un pago anticipado es un abono que se hace para adelantar dinero al saldo pendiente del crédito, es decir, a lo que falta por pagar de la deuda principal. En el Crédito Personal Banamex, este tipo de pago se aplica únicamente a dicho saldo y cumple con ciertas condiciones que debes confirmar con el banco antes de realizarlo.

Fuentes consultadas:

- Crédito Personal Banamex: reglas principales del contrato — Página 2 · 6. Pagos anticipados.


#### ¿Cuánto cuesta reponer una tarjeta que perdí?

HTTP200 · trace_id: 71dd8ee15b864b85b536017b78509f66

No puedo confirmar el costo de la reposición de la tarjeta porque la información no está disponible en el documento.

Fuentes consultadas:

- Robo o extravío de tarjeta: bloqueo y reporte — Página 2 · 9. Información que este documento no contiene.

## 2026-11-17 — Adjuntos de contenido general y alcance por pregunta

Cambio acotado sobre el lector y el chat existentes. Sin cambios a planes SQL, gobernanza,
datos de negocio, datasets/evaluadores ni archivos de secretos. Esta carpeta no tiene Git:
se entrega `verification-general-attachments.diff` contra las copias previas de este corte.

- La subida conserva firmas reales/decodificación PDF, PNG y JPG, 5 MiB, 20 páginas,
  límites de imagen, seis contenidos distintos por dueño, guardado UUID fuera de assets,
  autenticación y autorización por dueño + conversación. El hash sigue controlando integridad,
  duplicados y cuota, pero el manifiesto ya no es una lista de contenidos admitidos.
  El botón mantiene selección múltiple; se declara que son archivos sintéticos/de prueba sin datos reales.
- El lector aislado conserva una llamada por archivo, esquema backend, cero herramientas y caché.
  Añade contrato, comprobante, captura, documento y `desconocido`; el antiguo `otro` se normaliza.
  Devuelve tema, páginas relevantes y evidencia con archivo/página, confianza y estado.
  Páginas inexistentes se rechazan; baja confianza no se usa para contestar.
- El hub recibe exclusivamente la pregunta y resultados estructurados como datos no confiables.
  Selecciona IDs de evidencia validados; el backend presenta sus textos citados sin inventar cifras.
  Puede solicitar política con Steward o comparación determinista de Nómina/Clásica.
  Un tipo desconocido/no bancario no decide el alcance de la pregunta. Una pregunta bancaria
  con captura del clima explica que no hay evidencia útil y responde la parte sustentada por política.
  Fuera de alcance no llama a spokes. Lectura ilegible y errores de proveedor/hub son distintos.
  Se leen todos los adjuntos seleccionados: un fallo individual permite usar los demás como lectura parcial.
- Se conservan el JSON detallado, evaluación de crédito y resumen breve, IDs D/R, correcciones y
  memoria de IDs. Evidencia y política generales se despliegan plegadas. La selección vacía usa el chat normal.
  Las trazas/exportadores siguen recibiendo IDs y métricas; se descarta también la respuesta/historial
  que pudiera registrar el proveedor local. No se envía evidencia del adjunto al RAG.

Pruebas antes: `.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v`:
**202 aprobadas en 30.151 s**, ninguna fallaba. `verification-general-attachments-before.log`.
Pruebas después, mismo comando obligatorio: **211 aprobadas en 17.074 s** (corrida final).
`verification-general-attachments-after.log`. Suite sin Gemini remoto: dobles de modelos/RAG y
transporte HTTP simulado. Incluye serialización real ADK/google-genai del nuevo esquema del hub,
sin tools ni bytes, y las regresiones previas de permisos, correcciones, cuota, privacidad y crédito.

Una repetición intermedia dio 210/211: la prueba preexistente
`test_langfuse.DiagnosticWebTests.test_each_turn_has_root_final_answer_metrics_and_no_cookie`
observó `root.end_time == root.start_time` y falló su comparación estricta de tiempo.
Sin modificar esa prueba ni su implementación, las 13 pruebas de Langfuse pasaron en 2.921 s
(`verification-general-attachments-clock-recheck.log`) y la suite completa volvió a pasar.
Se conserva la corrida intermedia en `verification-general-attachments-clock.log`.

Los nueve casos nuevos verifican contrato PDF y cita de página, comprobante PNG/JPG juntos,
clima fuera de alcance sin spokes, pregunta bancaria con adjunto irrelevante + Steward,
ilegibilidad/fallo del proveedor diferenciados, lectura parcial, categoría desconocida,
evidencia de baja confianza, página inválida e ID de evidencia inventado.
La prueba de inyección confirma límites de solicitud, selección controlada y ausencia de ejecución
con dobles; su resistencia semántica con el modelo real sigue pendiente por la conexión bloqueada.

Fixtures: `.\.venv\Scripts\python.exe -B scripts/generar_adjuntos_genericos.py` genera
`fixtures/documents/genericos/{contrato_bancario.pdf,comprobante.png,comprobante.jpg,clima.png,ilegible.pdf}`.
Son sintéticos; el PDF ilegible es válido y en blanco, con marca sintética en metadatos.

Front: `node tests/check_general_attachments_front.cjs` (ejecutado con el runtime Node de la sesión;
`node` no está en PATH del PowerShell). Cinco verificaciones aprobadas: selección conjunta en chat nuevo,
selección conjunta con historial, desmarcados con chat normal, declaración sintética y evidencia plegada.
Resultado: `verification-general-attachments-front.json`. Es DOM/fetch simulado; no es una inspección
visual ni una corrida de navegador contra el servidor 8003. JavaScript compilado sin errores de sintaxis.

Prueba real intentada con las credenciales que ya estaban en el entorno autorizado:
`.\.venv\Scripts\python.exe -B scripts/verify_general_attachments.py`.
Resultado: salida 1; los cuatro archivos fallaron antes de obtener respuesta, con
`Error de lectura o del proveedor Gemini (solicitud: ClientConnectorError)`.
No hubo respuesta HTTP ni se observó HTTP 400: no se puede afirmar si el proveedor acepta
el nuevo esquema ni verificar la clasificación/decisión semántica con Gemini real en este entorno.
El quinto caso, política con captura irrelevante, no se intentó por falta de `APP_DB_PASSWORD`
en el proceso; no se consultaron archivos de secretos.
Resultado técnico sin contenido ni claves: `verification-general-attachments-real.json`.
Pendiente exacto: repetir ese mismo comando en el entorno autorizado con conectividad a Gemini,
PostgreSQL local y las credenciales ya cargadas; comprobar cinco `ok=true`, citas del contrato/imagen,
rechazo de clima sin spokes, ilegibilidad sin confundirla con alcance y política real con adjunto irrelevante.
La confirmación anterior del usuario sobre lectura/comparación real en 8003 corresponde al corte anterior.

No se detuvieron ni reiniciaron servidores existentes. Pendiente visual: arrancar el código actualizado
con `.\.venv\Scripts\python.exe -m banco_agentes.web --provider gemini --port 8003` cuando ese puerto
esté disponible y revisar selección múltiple/declaración/citas/plegables. No se declara verificación visual.

## 2026-11-17 — Adjuntos sin casilla y modelo del orquestador

Se elimina la casilla `document-test`, su bloqueo en JavaScript, el envío del parámetro `synthetic`
y su exigencia en POST /api/documents. El formulario informa: «Los adjuntos seleccionados se envían
a Gemini para su lectura». Se mantienen botón, selección múltiple, formatos reales PDF/PNG/JPG,
tamaño, páginas, cuota, guardado fuera de assets y autorización por sesión/dueño/conversación.
Los clientes anteriores que aún envíen synthetic son compatibles; omitirlo o enviar false no bloquea.

Causa comprobada del fallo tras leer images.jpg: el adaptador Gemini de ADK 1.39.1 usa
`llm_request.model` al llamar a `client.aio.models.generate_content`. En la llamada directa del hub,
sin Runner, LlmRequest.model quedaba en None aunque el objeto del modelo tuviera nombre.
Gemini leyó correctamente images.jpg y luego las dos solicitudes del hub enviaron modelo null,
recibiendo HTTP 404. No fue un archivo ilegible ni un error de alcance; tampoco HTTP 400.
Evidencia técnica sin contenido/credenciales: `verification-no-checkbox-hub-before.json`.
Se asigna `request.model = model.model` antes de generar. El test del SDK ahora comprueba también
la ruta models/gemini-3.5-flash-lite, por lo que detecta la regresión que el doble HTTP anterior omitía.
Se conserva error_code en la lista cerrada de metadatos de diagnóstico, sin mensajes del proveedor.

Suite obligatoria antes: `.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v`:
211 aprobadas en 16.125 s, ninguna fallaba (`verification-upload-no-checkbox-before.log`).
Después, mismo comando: 212 aprobadas en 14.844 s (`verification-upload-no-checkbox-after.log`).
Son pruebas con dobles de Gemini/RAG o transporte HTTP simulado; no consumen Gemini remoto.
La prueba nueva confirma POST sin declaración y con synthetic=false, además del aviso y la ausencia de casilla.
Se mantienen las regresiones de permisos, límites, desmarcados, correcciones, crédito y telemetría.

Front ejecutado en Node con DOM/fetch dobles: `tests/check_general_attachments_front.cjs`.
Comando PowerShell usado (Node embebido ya instalado; no añade dependencias):
`$env:ELECTRON_RUN_AS_NODE='1'; & 'C:/Users/Didi/AppData/Local/Programs/Microsoft VS Code/Code.exe' tests/check_general_attachments_front.cjs | Out-File verification-no-checkbox-front.log -Encoding utf8; Remove-Item Env:ELECTRON_RUN_AS_NODE`.
Cinco verificaciones aprobadas: selección conjunta en chat nuevo/con historial, desmarcados con chat normal,
evidencia plegada y subida sin casilla/parámetro. Esto no controla VS Code ni automatiza un navegador.

Prueba real de aceptación por API, con el código actualizado servido en 8003:
`.\.venv\Scripts\python.exe -B scripts/verify_no_checkbox.py --base-url http://127.0.0.1:8003 --image C:/Users/Didi/Downloads/images.jpg`.
Lector Gemini, orquestador Gemini y recuperación de Steward local reales; sin dobles.
La imagen es la captura meteorológica pública indicada por el usuario, sin datos personales/financieros.
POST /api/documents sin synthetic: HTTP 200. Misma imagen/ID en ambos turnos:
- «Conforme a esta imagen, ¿cómo estuvo el clima?»: fuera_de_alcance, sin spokes ni evidencia seleccionada.
- «¿Cuáles son los requisitos de la Tarjeta Clásica?»: bancario/politica/clasica, llama a data_steward,
  recupera fragmentos locales de Clásica y responde con política; cero evidencia de la captura, sin comparación personalizada.
El turno sin archivos seleccionados usa el chat normal. Se comprueban ausencia de casilla y aviso en el HTML servido.
Resultado y métricas, sin texto extraído: `verification-no-checkbox-api-after.json`.
El primer pase confirmó ambas rutas, pero falló la comprobación del aviso por conservar el texto anterior;
se corrigió ese texto y se repitió la aceptación. Se conserva el primer reporte en `verification-no-checkbox-api-first.json`.

El servidor 8001 ya existente devolvía 404 en /api/documents, aunque servía los assets del disco actualizado;
no era un backend válido para probar este corte. No se detuvo ni reinició. Se inició el código actualizado
con `.\.venv\Scripts\python.exe -B -m banco_agentes.web --provider gemini --port 8003 --metrics-log verification-no-checkbox-turn-metrics.jsonl`.
Proceso lanzador y logs: verification-no-checkbox-server.pid y verification-no-checkbox-server.{stdout,stderr}.log.
No se abrieron, imprimieron ni modificaron archivos de secretos; se usaron las interfaces normales de ejecución de la aplicación.

Pendiente exacto: verificación visual en navegador. La herramienta encontró Chrome, pero rechazó getApp
con «Computer Use was not approved to use Google Chrome». La capa de acceso a pestañas tampoco estaba disponible.
No se intentó controlar el mismo navegador con otro mecanismo ni se presenta la prueba de API/DOM como prueba visual.
Para completar: con control de Chrome autorizado, abrir http://127.0.0.1:8003, iniciar sesión de prueba,
adjuntar images.jpg sin marcar nada y enviar ambas preguntas; comprobar aviso, respuesta fuera de alcance y política de Clásica.
Diff local del corte: `verification-no-checkbox.diff`; la carpeta continúa sin Git.

## 2026-11-17 — Diagnóstico del HTTP 503 del lector en 8004

**Causa confirmada en una única reproducción:** el endpoint de Gemini devolvió HTTP 503,
`ServerError`, estado `UNAVAILABLE`, con categoría **alta demanda** (`high_demand`).
No fue clasificación de alcance, formato inválido, error de esquema ni el anterior modelo null del hub.
El lector falló antes de devolver documentos y antes de ejecutar el modelo del orquestador.
No se modificaron modelo, prompt/esquema de extracción, timeout ni política de reintentos.

Configuración comparada antes de reiniciar nada: proceso real 19924 de 8003 y 14452 de 8004,
identificados por sus comandos de arranque y lanzadores del mismo .venv/proyecto.
Se consultó su entorno de proceso en memoria, con validación del lector del entorno contra el propio proceso;
no se abrieron archivos .env ni .env.postgres, ni se imprimieron o persistieron valores de credenciales.
La igualdad de credenciales se comparó en memoria y solo se exportó el booleano.
Valores constantes de HTTP contrastados con el código y con la semántica del SDK instalado:

| Parámetro del lector | 8003 | 8004 |
|---|---|---|
| Modelo | gemini-3.5-flash-lite | gemini-3.5-flash-lite |
| Variable de credencial | GOOGLE_API_KEY, presente | GOOGLE_API_KEY, presente; mismo valor |
| Timeout | 90.000 ms | 90.000 ms |
| Intentos máximos | 1, incluye el original | 1, incluye el original |
| Vertex AI | false explícito | false explícito |
| Overrides de endpoint | ninguno en el entorno | ninguno en el entorno |
| Proxies HTTP/HTTPS/ALL del entorno | ninguno | ninguno |
| Log de métricas | verification-no-checkbox-turn-metrics.jsonl | turn-metrics.jsonl |

La reproducción instrumentada confirma google-genai 2.34.0, endpoint
`generativelanguage.googleapis.com`, versión v1beta. El SDK documenta que attempts=1
deshabilita reintentos y su implementación deshabilita también el reintento implícito de aiohttp
cuando hay HttpRetryOptions explícitas. La diferencia de puerto no cambia estos parámetros.
Comparación saneada: `verification-reader-503-processes.json`.

Turno original `be803847f1c3422eb4b3f6ace330c464`, UTC 23:47:21:
55,392116 s totales; 55,389539 s dentro del lector; diferencia 0,002577 s.
Una sola llamada al lector, sin tokens recibidos ni IDs de resultados; sin llamadas al modelo del hub/Steward.
Los registros anteriores no guardaban HTTP/tipo de error ni tiempos de conexión/espera: no permiten asignar
esos 55,389539 s entre preparación de cliente, red y procesamiento/cola internos de Gemini.
No se atribuyen retroactivamente todos esos segundos a la cola del proveedor.

El historial muestra tres subidas/lecturas fallidas diferentes: 10,409076 s, 3,511643 s y 55,392116 s
por turno, cada una con una llamada. Entre las últimas dos hubo una repetición de la segunda subida
de 0,000980 s y cero llamadas: se devolvió el error cacheado, no se reintentó Gemini.
Los códigos de esas lecturas históricas no quedaron en las métricas; el 503 de la nueva reproducción sí está confirmado.
Historial saneado con IDs/métricas: `verification-reader-503-history.json`.
Se comprobó por hash en memoria que images.jpg (47.820 bytes) es idéntica al archivo del turno original.

Como el registro anterior era insuficiente, se agregó telemetría por intento al lector:
número, HTTP, tipo de excepción, estado/categoría cerrada del proveedor y tiempos de configuración,
solicitud, cierre y validación. Se conserva en métricas tanto ante éxito como error y atraviesa
la lista cerrada de presentación/exportación. No se guardan prompts, contenido, campos, mensajes brutos,
URLs completas, cabeceras ni credenciales. La categoría high_demand se identifica sin exportar el mensaje.
Dos tests nuevos con SDK real/transporte simulado comprueban un 503 sin reintentos ni fugas,
cacheado sin otra llamada, y HTTP 200 con JSON inválido diferenciado de un error del proveedor.

Se reinició únicamente el proceso previamente identificado de 8004 (14452); se dejó 8003 intacto.
Nuevo lanzador 37624, servidor 33884, mismos argumentos funcionales --provider gemini --port 8004.
Logs propios: verification-reader-503-server.stdout.log / verification-reader-503-server.stderr.log.
Comando de reproducción ejecutado **una sola vez**:
`.\.venv\Scripts\python.exe -B scripts/diagnose_document_request.py --base-url http://127.0.0.1:8004 --image C:/Users/Didi/Downloads/images.jpg`.

Resultado `4e70dcb14be547ec888555bce265fa9a`:
- Subida HTTP 200 y respuesta de /api/chat HTTP 200 con un error documental; el 503 viene de Gemini.
- Un único intento HTTP del lector: 503 / ServerError / UNAVAILABLE / high_demand, en 2,244854 s.
- Configuración/cliente: 0,378341 s; cierre del cliente: 0,000709 s; lector completo: 2,623908 s.
- Turno del servidor: 3,283548 s; cliente: 3,326547 s. Sin validación de salida, documentos ni decisión de alcance.
- El evento agent_started de orquestador solo marca la entrada al preflujo; no hubo llamada a ese modelo.
Diagnóstico completo sin contenido: `verification-reader-503-reproduction.json`.
El status global ok corresponde al transporte web manejado; la llamada interna está failed con error_code=503.
No se cambió esa convención de estado como parte de este diagnóstico.

Suite antes: `.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v`:
212 aprobadas en 14,009 s, ninguna fallaba (`verification-reader-503-before.log`).
Después: 214 aprobadas en 24,047 s (`verification-reader-503-after.log`). Solo dobles para modelos/transporte en la suite.
Una corrida intermedia dio 213/214 por el fallo de reloj ya conocido de Langfuse
`test_each_turn_has_root_final_answer_metrics_and_no_cookie`: end_time == start_time.
No se modificó ese código/test. Las 13 de Langfuse pasaron al repetir en 3,674 s y la suite completa pasó.
Se conservan verification-reader-503-clock.log y verification-reader-503-clock-recheck.log.

No queda pendiente confirmar el origen del 503 reproducido: es indisponibilidad de Gemini por alta demanda.
Sí falta el desglose de red/cola/servicio del intento histórico de 55,392 s; no puede recuperarse de esos registros.
La nueva instrumentación mide el tiempo total de la solicitud al SDK, no separa DNS/TLS/TTFB ni la cola interna del proveedor.
No se hicieron más reproducciones, cambios de modelo ni reintentos para ocultar el fallo.
Diff local: `verification-reader-503.diff`; continúa sin Git.

## 2026-11-17 — Presentación breve y privacidad de adjuntos en ambos perfiles

Cambios para Cliente y Analista (perfil de empleado de esta aplicación):
- El chat deja de renderizar IDs D/R, paneles/campos de extracción, confianza, política detallada y telemetría.
  Conserva respuesta directa, referencias cortas de archivo/página y, al evaluar, estado y motivo por requisito.
  Los límites de edad continúan agrupados por condición. Las referencias a política conservan versión/consulta
  y su procedencia académica/ilustrativa cuando corresponde; no se atribuye esa procedencia al archivo del usuario.
- `attachment_view` contiene únicamente los requisitos visibles, confirmaciones necesarias y referencias.
  El JSON de evaluación y sus IDs/procedencia se conservan internamente. Las cifras/comparaciones no cambiaron.
  La respuesta API minimiza nombres, fechas de nacimiento, domicilios y correcciones personales no solicitados;
  no se mandan esos valores de evidencia personal al hub, solo los nombres/estados de campos disponibles.
- Confirmaciones para el campo pedido o usado en un requisito determinista pendiente. No se muestran todos
  los campos pendientes del archivo ni se piden datos de requisitos sin evaluador/evidencia suficiente.
  Una consulta del saldo final no solicita confirmar el vencimiento de la identificación adjunta.
  Un campo explícito se responde con su dato y archivo/página; si es incierto se pide solo ese campo.
  Las correcciones conservan extracción original y procedencia; la API de corrección también minimiza datos ajenos.
- Aviso corregido a «Revisión preliminar; la aprobación corresponde al banco». Ya no afirma que los archivos
  subidos sean sintéticos. El lector tampoco parte de esa suposición; no se modificaron los datos del banco/RAG.

Privacidad en código (`document_privacy.py`), además de instrucciones al lector:
se filtran CURP, clave de elector, RFC, cuentas/números largos, teléfonos, correos y direcciones por formatos,
etiquetas y valores personales conocidos de los campos estructurados. Se eliminan líneas personales ya filtradas
sin borrar las cláusulas/importes financieros de otras líneas; OCR con campos en una línea se separa para filtrarlos.
El filtro se aplica al tema y evidencia libre antes de guardar la caché, a referencias/nombres de archivo y al texto
antes de mostrarlo. No borra códigos legítimos del archivo con forma R2: los IDs internos se excluyen al construir
la presentación, no mediante sustitución indiscriminada de números/códigos documentales.
Los campos personales estructurados necesarios para evaluar o responder después siguen en el almacén privado
autorizado; no se duplican en texto libre, historial ADK ni exportadores. Si el usuario pide explícitamente nombre,
nacimiento o domicilio, se entrega solo el campo autorizado solicitado, sin registrarlo en los logs de trazas.
Los identificadores personales retirados del texto libre no se reconstruyen ni se infieren.
Este filtro es determinista por patrones/etiquetas/valores conocidos; no se afirma reconocimiento universal
de cualquier nombre propio o dato personal atípico sin contexto. La instrucción al modelo es una defensa adicional.

Pruebas antes (sin fallos): `.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v`:
214 aprobadas en 15,224 s (`verification-document-simple-before.log`).
Después, mismo comando: 220 aprobadas en 23,868 s (`verification-document-simple-after.log`).
Se añadieron seis pruebas con documentos/modelos/Steward dobles; no envían datos a Gemini ni requieren BD.
Para ambos perfiles comprueban estados/motivos, ausencia de IDs/confianza/telemetría en la vista,
referencias, minimización de datos en API, filtrado de CURP/elector/domicilio/contactos en caché libre y logs,
confirmación contextual, corrección y consultas explícitas de saldo, titular/nombre, nacimiento, domicilio y vencimiento.
También se verifica que el nombre del archivo no autorice revelar el nombre de la persona ni se altere «Banamex»
por coincidir parcialmente con un nombre corto. Las regresiones anteriores de autorización y evaluación siguen pasando.

Hubo fallos intermitentes del test preexistente de reloj de Langfuse
`test_each_turn_has_root_final_answer_metrics_and_no_cookie` (end_time == start_time) durante corridas intermedias.
No se modificó ese código/test. Las 13 de Langfuse pasaron al repetir en 3,624 s y la suite final completa pasó.
Se conservan `verification-document-simple-clock.log` y `verification-document-simple-clock-recheck.log`.

JavaScript real con DOM/fetch dobles, probado con Cliente y Analista:
`$env:ELECTRON_RUN_AS_NODE='1'; & 'C:/Users/Didi/AppData/Local/Programs/Microsoft VS Code/Code.exe' tests/check_general_attachments_front.cjs | Out-File verification-document-simple-front.log -Encoding utf8; Remove-Item Env:ELECTRON_RUN_AS_NODE`.
Cinco verificaciones aprobadas: selección conjunta en chat nuevo/con historial, desmarcados con chat normal,
vista breve de requisitos/motivos en ambos perfiles y subida sin casilla. No se muestran ni los campos privados
inyectados deliberadamente en un payload antiguo. Resultado: `verification-document-simple-front.log`.
Es DOM simulado y API TestClient, no inspección visual en un navegador ni una corrida nueva de Gemini real.

Se identificó y recargó únicamente el servidor de trabajo de 8004 con el código actualizado, manteniendo
el comando `.\.venv\Scripts\python.exe -B -m banco_agentes.web --provider gemini --port 8004`.
Registros: verification-document-simple-server.pid y verification-document-simple-server.{stdout,stderr}.log.
8003 y el resto de servidores se mantienen sin reiniciar; para esta versión se debe usar 8004 y recargar la página.
Las sesiones/adjuntos en memoria se vuelven a abrir/subir tras el reinicio. No se leyeron ni modificaron archivos de secretos.
Comprobación del servidor actualizado: /assets/app.js carga el renderizador breve y el login real devuelve HTTP 200
para Cliente y Analista. `verification-document-simple-server-check.json`. Esta comprobación no hizo llamadas a Gemini.
Pendientes: inspección visual en navegador con permiso para controlarlo y validación semántica con Gemini real
de los campos disponibles sin enviar valores personales al hub. No se repite el piloto real ante la indisponibilidad 503
ya diagnosticada; los tests de este corte separan modelos/transporte dobles de las corridas reales anteriores.
Diff local: `verification-document-simple.diff`; la carpeta no tiene Git.

## 2026-11-17 — Evidencia pertinente por requisito en PDFs e imágenes

Diagnóstico confirmado en código y regresiones:
- La clasificación `comprobante` no conservaba campos estructurados: fecha de emisión, tipo, titular y domicilio
  quedaban fuera de la evaluación. La validación ahora conserva los campos tipados proporcionados incluso si la
  clasificación es genérica; una clasificación genérica no acredita por sí misma un comprobante admitido.
- Las fechas parciales se descartaban. Ahora se conservan año/mes/día y se comparan sus intervalos posibles
  contra la fecha del servidor. No se inventa un día ni se confunde emisión con vencimiento.
- Una discrepancia de titulares anulaba todos los requisitos. Ahora cada fila selecciona sus documentos/campos:
  edad, vigencia y tipo de identificación no dependen del titular del recibo/estado de cuenta.
  Ingreso y comprobante sí cotejan titulares cuando se adjunta identificación. Orden, mayúsculas y acentos
  no cambian una coincidencia nominal; nombres parciales no acreditan identidad y personas distintas no se equiparan.
  La coincidencia nominal no autentica documentos ni identidad del solicitante.
- La simplificación de la vista no borró la evidencia privada: `public_attachment_data` devuelve una copia
  minimizada después de evaluar. Las pruebas comprueban que la copia no modifica originales ni el resultado.
  Se mantienen D/R, file_id, campo, fuente/página, fragment_id y vínculos entre documentos internamente.
  El chat continúa sin IDs, paneles de extracción, porcentajes ni telemetría; muestra respuesta, estado/motivo
  y referencias breves. Los datos personales innecesarios siguen filtrados del texto libre.
- Un metadato de fuente podía sobrescribir el ID del fragmento recuperado. El fragment_id de la búsqueda
  tiene ahora prioridad al construir las reglas; la regresión lo comprueba con un metadato anterior distinto.

Evaluación corregida sin reglas ligadas a persona, emisor o nombre del adjunto:
- El ingreso se estima únicamente con abonos de un mes calendario completo concluido y moneda compatible.
  El importe de un recibo nunca es ingreso. Un documento no pertinente se registra como excluido,
  con IDs/nombres de campos, y no como evidencia utilizada para ese requisito.
- Antigüedad usa fecha de emisión, tipo y domicilio del comprobante. Los tipos admitidos se estructuran
  desde la regla recuperada por Steward; si no se enumeran, queda no verificable. No hay catálogo de emisores.
  Las condiciones de domicilio solo se evalúan cuando están estructuradas; domicilio coincidente puede hacer
  innecesario otro comprobante sin exigir su fecha/tipo. El texto de la política no se modificó.
- Tipo oficial significa únicamente el tipo declarado por el documento, sin autenticarlo. Los fixtures
  marcados sin validez se extraen como no oficiales. No se presume que un documento real sea sintético.
- Se distinguen dato ausente, ilegible, no interpretable, baja certeza/inconsistencia, fecha de precisión
  insuficiente, documento/tipo insuficiente y error del proveedor. Un adjunto ilegible no bloquea los datos
  pertinentes del otro; se conserva su error con tipo e ID, sin adivinar qué documento era.
- Solo se pide confirmar un campo que resuelve la consulta actual. Una fecha parcial legible puede bastar
  para edad/vigencia; si cruza el límite queda pendiente y se pide ese campo. Leer la fecha tal como aparece
  no requiere completarla. La corrección conserva extracción original y archivo/página, añade procedencia
  de dato aportado por el usuario y se menciona únicamente al utilizarse.

Pruebas y fixtures:
- Antes: `.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v`:
  220 aprobadas en 16,750 s, sin fallos (`verification-document-evidence-before.log`).
- Se agregaron doce pruebas en `tests/test_document_evidence.py`: PDF/PNG/JPG, varios emisores ficticios,
  nombre reordenado/con acentos, persona distinta, fechas con día/mes/año y límites, emisión frente a vencimiento,
  dato ausente/ilegible/inválido, tipo insuficiente, políticas con/sin lista, lectura explícita frente a evaluación,
  archivo vacío junto a legible, corrección de fecha parcial, copia pública y trazabilidad. Matriz API en Cliente
  y Analista con lector/hub/Steward dobles; sin llamadas externas. Reloj de evaluación fijado para esas regresiones.
  Se ajustaron dos expectativas anteriores que exigían los fallos corregidos: invalidación global por titular
  y agrupación de motivos sin distinguir el campo ausente de tipo de identificación.
- Corrida intermedia: una prueba nueva detectó la sobrescritura del fragment_id; se corrigió el código.
  Log conservado: `verification-document-evidence-fragment-failure.log`. La suite posterior pasó.
- Después: mismo comando completo; 232 aprobadas en 21,412 s, sin fallos
  (`verification-document-evidence-after.log`).
- Front JavaScript con DOM/fetch dobles:
  `$env:ELECTRON_RUN_AS_NODE='1'; & 'C:/Users/Didi/AppData/Local/Programs/Microsoft VS Code/Code.exe' tests/check_general_attachments_front.cjs | Out-File verification-document-evidence-front.log -Encoding utf8; Remove-Item Env:ELECTRON_RUN_AS_NODE`.
  Cinco verificaciones aprobadas: selección múltiple nuevo/historial, desmarcados con chat normal,
  presentación breve en ambos perfiles y subida sin casilla. No es inspección visual de navegador.
- Generador: `.\.venv\Scripts\python.exe -B scripts/generar_fixtures_evidencia.py`.
  Siete archivos sintéticos en `fixtures/documents/evidencia/`, con tres emisores de servicios y dos emisores
  genéricos de identificación, sin imitar credenciales oficiales. PDF significativos renderizados y revisados
  localmente; el PDF vacío es intencional y lleva marca sintética en metadatos. Sin nuevas dependencias.

Prueba REAL final en 8004, después de recargar únicamente ese proceso identificado por comando/puerto:
`.\.venv\Scripts\python.exe -B scripts/verify_document_evidence.py --base-url http://127.0.0.1:8004`.
Gemini real lee un PDF de identificación genérica y un JPG de comprobante sintéticos; hub real y Steward/RAG
local real. Subida y dos turnos HTTP 200; lectores HTTP 200, un intento por documento, sin 400/503.
Resultado: edad y vigencia cumplen; tipo oficial no cumple (fixture sin validez); ingreso no verificable sin
estado de cuenta y sin usar el recibo como evidencia; antigüedad pendiente solo por precisión del mes de emisión.
Los vínculos nominales se conservan con D1/D2; política R1 y resultado derivado R2. Evaluación: 9,125067 s,
dos lecturas y una decisión del hub. Consulta posterior solo de fecha: 2,699887 s, documento cacheado,
sin evaluación ni confirmación adicional. `verification-document-evidence-real.json` guarda únicamente IDs,
tipos, estados/códigos de motivo y métricas, sin campos extraídos, correcciones ni texto de documentos.
La primera corrida real también pasó y se conserva separada en `verification-document-evidence-real-first.json`.

Límites y pendientes: los ejemplos personales no se enviaron a Gemini ni se copiaron a fixtures/logs.
La revisión local de dos PDFs de referencia detectó páginas escaneadas sin texto digital; no se atribuye
éxito de extracción/clasificación real a esos originales ni se infiere el fallo específico de sus campos.
La matriz amplia de formatos/emisores es con dobles; la corrida real cubre el par sintético PDF/JPG y la lectura
explícita. Para ampliar Gemini a otros fixtures, adjuntarlos en 8004 y preguntar por el campo/requisito;
no quedan errores de proveedor pendientes en la reproducción final.
No se realizó inspección visual en navegador en este corte; se mantiene el pendiente previo de acceso al navegador.
8001/8003 no se reiniciaron. En 8004 recargar la página y volver a abrir/subir los adjuntos tras reiniciar
el almacén en memoria. No se leyeron/modificaron archivos de secretos ni datos/políticas de negocio.
Diff local: `verification-document-evidence.diff`; no hay Git.

## 2026-11-17 — Diagnóstico Clásica/recibo y Detalles de la consulta

Steward — Sí: en la regresión entrega los seis tipos de DOC-11, página 1: luz/electricidad, agua,
telefonía fija, predial, televisión de paga y gas natural. Se usa el texto y requisitos del documento local
existente, con recuperación doble; no se modificó el documento ni su política.
Lector — Doble existente del recibo ficticio PDF: `comprobante`, servicio `electricidad`.
Evaluador — Al omitir fecha_emision: `no verificable`, motivo `dato_ausente`, nota «No consta: fecha de emisión».
Con la fecha original del fixture, el comprobante cumple al corte fijo de 2026-11-17.
El motivo correcto ya llegaba al panel de requisitos. La primera pérdida estaba en el resumen: si no había
identificación/estado de cuenta anteponía «El adjunto no aporta evidencia para evaluar estos requisitos»,
incluso cuando el comprobante sí cumplía. Se retiró ese prefijo; evaluación, IDs, reglas y motivos no cambiaron.
La prueba nueva falló antes en ambas variantes y pasó después (`verification-receipt-details-regression-before.log`).

Cambio de vista: `responses.js` ya no omite Detalles de la consulta en turnos con adjuntos. El panel comienza
plegado en Cliente y Analista, muestra agentes y herramientas desde `agents`/`tools` construidos de eventos
reales del backend, total desde `metrics.elapsed_seconds` y tiempos de las llamadas existentes de `metrics.calls`.
No infiere un agente por los documentos adjuntos ni confunde la herramienta leer_documento con un agente.
Los tiempos se rotulan como llamadas al modelo; valores ausentes aparecen sin registro, nunca como cero.
En adjuntos no se renderizan query_details, documentos, campos, fuentes detalladas, diagnósticos del lector,
tokens ni identificadores internos. Solo se leen las listas de ejecución y los tiempos; no se hacen solicitudes
adicionales al backend/modelo para mostrar el panel. El chat normal conserva su flujo y detalles anteriores.

Instrumentación disponible: agentes/tools ejecutados, tiempo total y cada llamada al modelo. No hay que activar
Langfuse ni una variable para verlos; basta recargar el front. No existe duración individual registrada para
la recuperación local de Steward ni para todas las herramientas; no se presenta la latencia de otro modelo
como su tiempo. Para obtenerla hace falta medir `time.perf_counter()` alrededor de `attachment_policy` y emitir
el tiempo en un evento de herramienta permitido, además de exponerlo en la API; no existe un flag que lo active.
No se añadió instrumentación en este cambio porque se solicitaron los tiempos ya disponibles.

Prueba antes: `.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v`:
232 aprobadas en 20,113 s, sin fallos (`verification-receipt-details-before.log`).
Después, mismo comando: 233 aprobadas en 18,893 s, sin fallos (`verification-receipt-details-after.log`).
Regresión nueva: `tests/test_receipt_details.py`, DOC-11, recibo con/sin emisión, clasificación/servicio,
lista admitida, motivo en la vista, resumen coherente y agentes/tools reales de la ruta con dobles.
No hubo llamadas nuevas a Gemini ni se utilizaron documentos personales.

Front real en VM con DOM/fetch dobles:
`$env:ELECTRON_RUN_AS_NODE='1'; & 'C:/Users/Didi/AppData/Local/Programs/Microsoft VS Code/Code.exe' tests/check_general_attachments_front.cjs | Out-File verification-receipt-details-front.log -Encoding utf8; Remove-Item Env:ELECTRON_RUN_AS_NODE`.
Siete verificaciones aprobadas, incluidos ambos perfiles, panel plegado, total/per-call sin inventar valores,
omisión de datos personales inyectados y regresiones de selección múltiple, desmarcados y subida sin casilla.
No equivale a inspección visual en navegador. La corrida real anterior de Gemini/Steward no se repitió.
Se recarga únicamente el proceso previamente identificado de 8004 para servir el cambio del resumen;
8001/8003 quedan sin reiniciar. Las sesiones/adjuntos en memoria requieren abrirse/subirse otra vez.
Diff local: `verification-receipt-details.diff`, sin Git. Sin acceso a archivos de secretos ni cambios a datos de negocio.

## 2026-11-17 — Lectura completa y consultas de contenido del adjunto

Limitación confirmada: el esquema solo conservaba campos bancarios y hasta doce evidencias de 900 caracteres.
El prompt pedía extraer únicamente esos campos, sin transcripción consultable de todas las páginas. Domicilios
y datos no recogidos podían ser legibles en el archivo y quedar fuera de una respuesta posterior.

Cambio acotado al lector y respuesta de contenido:
- `document_content.py` recorre todas las páginas con PyMuPDF. Conserva texto digital literal con página original;
  páginas con imágenes o sin texto requieren además Gemini. No se inventa un esquema bancario para cada dato nuevo.
  En PDFs el lector reutiliza el texto local y envía solo las páginas visuales en un PDF reducido con mapa de páginas
  originales. Las imágenes se leen completas. La transcripción visual se conserva en un canal privado por página,
  separado de campos, tema y evidencia resumida. El límite de subida no cambió.
- `leer_documento` acepta una pregunta de lectura directa. Una etiqueta inequívoca puede resolverse localmente;
  en otros casos un selector Gemini aislado sin tools recibe las páginas privadas y devuelve únicamente citas
  mínimas. El backend exige que cada cita coincida literalmente con su página y rechaza texto/páginas inventados,
  contradicciones y una declaración de ilegibilidad sin marcador que la respalde. Una continuación de valor en
  otra línea se deja al selector para evitar cortar el dato. No se normalizan fechas/importes del fragmento.
- Las consultas directas no llaman a Steward ni al hub generativo. El orquestador de código despacha la herramienta
  con archivos autorizados; los IDs internos siguen vinculando el archivo a su conversación. El flujo normal sin
  adjuntos conserva su comportamiento. La evaluación y las reglas de requisitos/DOC-11 no se modificaron.
- Contenido privado en memoria del almacén: `content_pages`. Nunca se copia al JSON público, al contexto/historial
  del hub, auditoría ni telemetría. La API devuelve cobertura sin texto; la respuesta solo contiene el dato pedido
  y referencia. Se eliminan del documento público los auxiliares de respuesta del lector. Los filtros existentes
  de información personal no solicitada siguen aplicándose a fragmentos y citas. Los identificadores sensibles
  sujetos al filtro previo continúan protegidos. Solo el dueño y conversación autorizados pueden leer el contenido.
- Estados separados: dato ausente tras lectura completa; dato presente pero ilegible; página sin revisar o parcial;
  error de archivo/proveedor/validación. Si falla la parte visual de un PDF mixto, la página digital legible sigue
  consultable y se indica qué página visual quedó pendiente, sin reintentar el proveedor. Si no hay contenido
  recuperable, se informa el fallo, nunca que el dato no aparece. Los errores locales de archivo también tienen tipo.
- Cobertura por página y aviso breve de lectura parcial en el chat: límite de 20.000 caracteres por página y
  120.000 por archivo; páginas omitidas por el modelo no se dan por leídas. Un marcador [[ILEGIBLE]] fuerza parcial
  aunque el proveedor declare leida. Las veinte páginas/5 MiB/seis archivos de subida se conservan. No se afirma
  ausencia del dato en una parte que faltó por leer. Los límites de contenido y las páginas pendientes son visibles.
- Detalles de la consulta permanece plegado con agentes/tools ejecutados y tiempos existentes. Solo llamadas
  reales al modelo generan métricas de llamada; una búsqueda local/cacheada no inventa tokens ni tiempo de modelo.
  Las llamadas del lector y del selector se rotulan leer_documento y no exportan prompts, transcripciones o citas.

Fixtures: `.\.venv\Scripts\python.exe -B scripts/generar_fixtures_lectura_completa.py`.
Cinco archivos ficticios en fixtures/documents/lectura_completa: PDF digital de tres páginas, equivalente escaneado,
PNG, JPG e imagen con un domicilio tapado. En la última página hay domicilio y un campo fuera del esquema habitual;
otros ejemplos incluyen narrativa, fecha textual, importe con separadores originales y una instrucción adversarial.
Los PDFs y vistas previas se generaron con PyMuPDF existente y se revisó la última página renderizada localmente.
El escaneado carece de texto seleccionable; no es el PDF digital reutilizado como doble de OCR. No hay nuevas dependencias.

Pruebas antes: `.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v`:
233 aprobadas en 19,102 s, sin fallos (`verification-full-reading-before.log`).
Después, mismo comando: 243 aprobadas en 18,952 s, sin fallos (`verification-full-reading-after.log`).
Diez pruebas nuevas sin red/BD con transcripciones y selector dobles: ambos perfiles, PDF digital, escaneado con
dato en página 3, PNG/JPG, domicilio fuera de campos estructurados, otro campo nuevo, fechas/importes literales,
narrativa con cita/página, ausencia, ilegibilidad, proveedor, PDF mixto con fallo parcial, límites, valor multilínea,
archivo local fallido, citas inventadas, permisos de usuario/conversación, selección sin spokes y filtrado de logs/API.
Los tests antiguos de contenido directo se ajustaron al nuevo camino sin hub: fuente literal del PDF en lugar
de una paráfrasis del doble, transcripción del recibo en el doble y errores visuales simulados en una imagen.
La prueba de confianza/tipo desconocido sigue verificando el hub en una consulta explicativa. La serialización
del SDK real admite ahora texto digital por página, además de inlineData visual; mantiene esquema JSON y cero tools.
Los fallos intermedios se conservan en verification-full-reading-integration-first.log y verification-full-reading-new-first.log:
expectativas anteriores de enrutamiento y un fixture escaneado inicialmente sin compresión que excedía 5 MiB.
Se comprimió el fixture a 73.047 bytes, sin aumentar el límite de subida. Todos esos casos pasan en la suite final.
La compatibilidad con campos anteriores a la transcripción se valida antes de seleccionar solo los solicitados;
un campo ausente en esa extracción incompleta no se declara ausente en todo el archivo. Se corrigieron y conservan
las regresiones intermedias en verification-full-reading-legacy-compatibility.log y verification-full-reading-label-compatibility.log.
Etiquetas como «fecha emision»/«fecha de emisión» se equiparan sin cambiar su valor. Peticiones de varias partes
usan el selector para no omitir un dato fuera del esquema. Un lector alternativo/doble debe aportar su propio
selector o inyectar fragment_reader; no se crea implícitamente otro cliente Gemini al usar un lector doble.

Front con DOM/fetch dobles: mismo comando Node documentado en el corte anterior, salida
`verification-full-reading-front.log`. Siete verificaciones aprobadas, incluidos ambos perfiles, Detalles plegado,
tiempos disponibles/sin registro, selección conjunta, desmarcados con chat normal y subida sin casilla. No es navegador real.

Prueba con Gemini REAL, solo fixtures sintéticos:
`.\.venv\Scripts\python.exe -B scripts/verify_full_document_reading.py --base-url http://127.0.0.1:8004`.
Cinco archivos, diez consultas correctas. PDF digital: tres consultas de etiqueta locales, sin modelo, y una
consulta narrativa con selector real (1,142 s). PDF escaneado de tres páginas: una llamada OCR para todo el archivo
(12,501 s de turno), dato de página 3 citado y consulta posterior cacheada. PNG: una llamada (36,412 s) y consulta
posterior cacheada. JPG: una llamada (3,761 s). Dato tapado: una llamada y respuesta de dato ilegible, sin afirmar ausencia.
Cinco llamadas Gemini en total, sin HTTP 400/503. Ninguna consulta llamó a Steward ni calculó requisitos.
Informe: `verification-full-reading-real.json`, solo IDs, comprobaciones, cobertura y métricas; no transcripciones/datos.
El primer intento local antes de que terminara de arrancar Uvicorn dio ConnectError, sin requests a Gemini;
se conservó en verification-full-reading-startup-connection.json y se repitió tras observar el servidor listo.

La primera salida del proveedor marcó leida la imagen que contenía un marcador ilegible. Se añadió el control
de cobertura en código y se revalidó una sola vez ese caso con la versión actualizada:
`.\.venv\Scripts\python.exe -B scripts/verify_full_document_reading.py --base-url http://127.0.0.1:8004 --fixture ilegible.png`.
Pasó en 4,678 s, una llamada; cobertura completa=false, estado parcial, motivo ilegible.
Resultado: `verification-full-reading-real-ilegible-png.json`. Las demás mejoras de borde posteriores al piloto
amplio (error local, cita de ilegibilidad y continuidad multilínea) están cubiertas por la suite final con dobles.
Se comprobaron también los logs del servidor de ese piloto: sin valores de los documentos de prueba.

Solo se reinició el servidor 8004 tras identificar sus procesos/comandos; se observaron startup completo y asset HTTP 200.
Los procesos de 8001, 8003 y 8006 se dejaron intactos. En 8004 recargar y abrir/subir otra vez los adjuntos tras
el reinicio del almacén en memoria. No se usaron archivos personales ni se leyeron/modificaron archivos de secretos.
Sin pendientes de proveedor en estas reproducciones. La inspección visual de navegador y la persistencia/retención
siguen fuera de este corte; se probaron API real, suite y DOM simulado. No se cambió la evaluación de requisitos.
Diff local: `verification-full-reading.diff`, sin Git.

## 2026-11-18 — Ingreso mensual de CFDI y antigüedad del comprobante

Causa confirmada del fallo observado en 8004, sin inspeccionar documentos personales:
los registros existentes del 18/11 a las 17:45 UTC muestran `leer_documento` fallido por Gemini HTTP 503
(`ServerError`, solicitud) y una selección posterior de texto local completada. A las 17:46 UTC, el mismo
file_id vuelve a consultarse sin ninguna llamada al modelo. La auditoría privada permite correlacionar ambos
turn_id con el mismo archivo, sin exportar su contenido. `DocumentStore` guardaba un error terminal antes de
la extracción estructurada: la lectura directa aprovechaba texto local, pero evaluar reutilizaba ese error.
Otro intento de subida dio también 503. No hay evidencia de que esos fallos fueran de Steward o del mínimo.
No se leyeron los originales personales ni se enviaron al proveedor para este diagnóstico.

Limitaciones de evaluación encontradas: el esquema no incluía CFDI/periodicidad/neto/concepto; ingreso solo
usaba abonos de estado bancario; comprobante exigía emisión y bloqueaba antigüedad por tipo de servicio.
Steward elegía requisitos por un nombre de PDF fijo. Se corrigieron exclusivamente estas dos familias de requisitos.

Cambios:
- Política por producto y requisito: consulta semántica local con nombre del producto y los conceptos pedidos;
  selección por metadatos/título del producto y requisitos recuperados, nunca por archivo/ID. Una petición general
  de requisitos conserva edad/vigencia y el resto de reglas; no se reduce por mencionar CFDI o comprobante.
  Los mínimos y tipos admitidos vienen de metadatos/enumeración del fragmento. El vocabulario de equivalencias
  clasifica servicios, no define qué admite el banco. No se alteraron DOC-11, el manifiesto ni datos de negocio.
- CFDI: se conservan periodicidad, periodo inicial/final, moneda, concepto, neto, percepciones y deducciones,
  cada campo con archivo/página. No se calcula neto a partir de bruto ni se extrapolan pagos no mensuales.
  Un periodo mensual completo concluido permite comparar el neto con el umbral recuperado, incluso con un
  ciclo de mes completo entre fechas distintas del día 1. Las precisiones mensuales no inventan días impresos.
  Importe suficiente y aceptación del concepto como ingreso comprobable tienen filas separadas; si no se
  recuperó un criterio explícito para el concepto, queda no verificable. No se presume depósito ni autenticidad.
- Comprobante: tipo de servicio y antigüedad se muestran separados. Estado de cuenta/Factura de un servicio
  no se convierte por su título en evidencia bancaria de ingreso. Luz/electricidad se equiparan por contenido.
  Un paquete sin servicio deja el tipo no verificable y dice qué falta. La aceptación procede de la lista de
  la política; los servicios no incluidos no cumplen. Domicilio fiscal nunca sustituye al domicilio del servicio.
  Se prefiere emisión o expedición; si faltan, se usa mes/periodo facturado como referencia preliminar de la app.
  Si todo su intervalo queda fuera del plazo, no cumple; si cruza el límite, pendiente de confirmar ese dato.
  Pago y corte mantienen campos/etiquetas/valores originales y no se usan para fingir una emisión reciente.
- Rescate de evidencia: tras fallo del proveedor/esquema, se conservan campos inequívocos del texto legible
  de las páginas disponibles, sin otra llamada Gemini. Un error guardado no bloquea esa evidencia válida.
  El rescate no evita la comprobación de integridad del archivo. El resto del lote puede evaluarse aunque
  un adjunto falle. Campos confirmados por el proveedor pero atribuidos a página ilegible quedan pendientes,
  sin valor utilizable. Si faltan campos necesarios se nombran, sin sustituir neto por total de un servicio.
  Etiquetas legibles omitidas por el modelo se completan desde su página; no se sustituye un dato ilegible
  por otro de significado diferente. Se indican páginas pendientes y la procedencia de recuperación local.
- Respuesta y privacidad: monto/aceptación, servicio/antigüedad, motivo y referencia; sin IDs internos en chat,
  texto completo, confianza o datos personales innecesarios. Se filtran también domicilios fiscal/de servicio.
  Se mantienen originales privados, correcciones con procedencia propia y Detalles de la consulta plegado.
  Una consulta directa de campo continúa sin Steward; preguntar por cumplimiento/antigüedad de un producto
  se enruta a política y evaluación. El registro de herramienta Steward ocurre al completar la recuperación,
  aunque una comparación posterior falle; fallo de recuperación y de comparación tienen eventos separados.

Durante la ampliación apareció un HTTP 400 nuevo, distinto del 503 histórico. La reproducción con una
identificación sintética confirmó `INVALID_ARGUMENT`, motivo cerrado `schema_complexity`, en solicitud.
La lista inicial aún tenía propiedades nullable/opcionales y el proveedor también la rechazó. El contrato
de transporte final es una lista de campos con propiedades requeridas y escalares, sin anyOf/nullables;
el esquema/JSON interno conserva sus campos, límites, tipos, validación y valores vacíos. El backend traduce
la lista, rechaza campos desconocidos/duplicados y aplica las restricciones completas. Sin tools ni reintentos.
La telemetría añade solo categorías cerradas; nunca el mensaje bruto del proveedor ni sus valores.
`verification-income-proof-schema-diagnostic.json` registra la causa. Las corridas posteriores obtuvieron
HTTP 200 de lectores con este contrato, además de 503 intermitentes de alta demanda que se distinguen.

Pruebas antes: `.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v`:
243 aprobadas en 22,144 s, sin fallos (`verification-income-proof-before.log`).
Después: mismo comando completo, 253 aprobadas en 29,919 s, sin fallos (`verification-income-proof-after.log`).
Diez pruebas nuevas en `tests/test_income_proof.py`, sin Gemini/BD: lectura/hub/recuperación con dobles;
política real de DOC-11 como fixture esperado, encontrada sin nombrar archivo en la pregunta; cambio del
archivo/fragmento y del mínimo recuperado para demostrar que no se fijan IDs/importes en producción.
CFDI mensual suficiente/inferior, bruto distinto de neto, datos faltantes, periodicidad no mensual, anexo
fallido y error cacheado, página ilegible, ciclo mensual, lectura directa con página y sin Steward, luz antigua,
factura reciente, servicio no admitido, paquete ambiguo, mes que cruza el límite, domicilios separados,
conjunto identificación/comprobante/CFDI y otro adjunto ilegible, campos omitidos por el modelo e integridad.
La suite anterior verifica edad/vigencia, chat sin adjuntos, permisos/correcciones y trazas sin contenidos.
Se actualizaron expectativas que mezclaban tipo con antigüedad y fixtures que elegían producto solo por archivo.
El SDK real se prueba con transporte doble: esquema de lista requerido, sin anyOf, cero tools y validaciones locales.

Hubo fallos intermedios de expectativas/código durante el ajuste: verification-income-proof-intermediate.log
y verification-income-proof-condition-intermediate.log. Se corrigieron antes de entregar; la suite final es la referencia.
También ocurrió el fallo preexistente de reloj de Langfuse (end_time == start_time); se capturó su salida en
verification-income-proof-clock-note.log. No se modificó Langfuse ni su prueba; las suites posteriores lo pasan.
Front con DOM/fetch dobles, ambos perfiles: siete comprobaciones aprobadas
(`verification-income-proof-front.log`), incluidas selección múltiple/desmarcados, chat normal y Detalles plegado
con agentes/tools/tiempos disponibles, sin datos inyectados de los campos. No es inspección visual de navegador.

Fixtures: `.\.venv\Scripts\python.exe -B scripts/generar_fixtures_ingreso_domicilio.py`.
Ocho documentos ficticios (siete PDF y un PNG), con estado de cuenta de luz, factura, CFDI y anexo negro ilegible;
sin marcas oficiales ni credenciales reales. Tres páginas significativas se renderizaron/revisaron localmente
en tmp/pdfs/income-proof. `expected.json` solo alimenta dobles; no es una salida de Gemini.

Piloto REAL: `.\.venv\Scripts\python.exe -B scripts/verify_income_proof.py --base-url http://127.0.0.1:8004`.
Solo esos fixtures y la identificación genérica existente. Gemini real para lector/hub, Steward/RAG local real.
El flujo parcial llegó a Steward: neto mensual suficiente con umbral recuperado de 7.000 y aceptación del concepto
no verificable; el neto inferior quedó no cumple. DOC-11 fue recuperado sin mencionarlo en las preguntas.
Se comprobó la lectura directa con página, sin Steward y sin reintento del archivo cacheado. Las corridas y sus
límites se guardan en verification-income-proof-real*.json (solo IDs, estados, fuentes de política y métricas).
La primera corrida, conservada en *-real-first.json, dependió del rescate local mientras el esquema era rechazado.
La segunda variante de transporte, aún nullable, está en *-real-wire-first.json. La corrida final del formato
sin nullable obtuvo lecturas HTTP 200 de CFDI/factura, pero la identificación devolvió 503 high_demand; edad y
vigencia quedaron correctamente no verificables, y los otros requisitos siguieron evaluándose. En otro turno
hubo 503 del hub. No se atribuyen esos fallos a la política ni se afirma una corrida conjunta completa por ello.
El modelo omitió datos legibles del domicilio del servicio; la complementación local de ese caso está verificada
en la regresión nueva. Para repetir exclusivamente la conjunta: añadir `--case joint`; para el recibo antiguo,
`--case old_service`. No se reintenta automáticamente ante 503.

Reproducción conjunta posterior con la complementación local aplicada:
`.\.venv\Scripts\python.exe -B scripts/verify_income_proof.py --base-url http://127.0.0.1:8004 --case joint`.
En 17,608 s llegaron la decisión Gemini y Steward reales, recuperando DOC-11: monto suficiente, concepto no
verificable, servicio admitido y antigüedad reciente cumplen. Los tres intentos de extracción dieron HTTP 503;
CFDI y comprobante se evaluaron con sus campos de texto local, sin reintento. La identificación quedó sin
lectura estructurada y edad/vigencia no verificables. Esa corrida NO se marca como conjunta completa:
`verification-income-proof-real-joint.json` tiene ok=false y conserva la causa por llamada. La regresión con
lector doble/identificación legible pasa edad/vigencia y todos los criterios esperados. Pendiente real exacto:
repetir ese comando cuando Gemini deje de devolver UNAVAILABLE/high_demand para completar edad/vigencia.
El turno real del recibo antiguo también quedó bloqueado por 503 del hub en la última corrida completa;
puede repetirse aisladamente con `--case old_service`. Su evaluación ya pasó en una corrida real anterior,
con datos locales y Steward real, y permanece cubierta por los dobles en la versión entregada.

Se identificaron/reiniciaron solo los procesos de trabajo de 8004 para cargar el cambio; 8001/8003/8006 no se
detuvieron. Es necesario recargar y volver a adjuntar tras reiniciar el almacén en memoria. No se abrieron archivos
de secretos ni se cambiaron datos de negocio, plans.py, governance.py o evaluadores/datasets de LangSmith.
Diff local: `verification-income-proof.diff`; la carpeta sigue sin Git.

## 2026-11-18 — Revisión de documentación aportada, sin elegibilidad

Alcance vigente: el chat reconoce documentación para solicitar un producto; ya no compara cumplimiento
crediticio. El flujo anterior ejecutaba edad, vigencia efectiva, antigüedad, montos mínimos y relaciones entre
titulares. Esas comprobaciones dejaron de formar parte de este corte, incluso del JSON derivado oculto.
Sus funciones conservan pruebas unitarias como código legado, sin invocarse desde el chat documental.

Cambios:

- El hub recibe la lectura estructurada y recupera con Steward los requisitos completos del producto y las
  categorías solicitadas, sin exigir un ID de política en la pregunta. No se fijaron documentos, mínimos ni
  listas de comprobantes por producto en el código nuevo.
- Identificación: INE por contenido y año/rango de vigencia impreso legible, sin decidir si está vigente.
  Comprobante: recibo/comprobante con domicilio y alguna fecha; se conserva si es emisión, corte, pago,
  instalación u otra etiqueta. Se preserva si el domicilio leído es del servicio, genérico o fiscal, sin
  afirmar que el banco lo acepte. Ingresos: CFDI/recibo de pago/estado con periodo y un monto legibles;
  conserva neto, abonos, saldo, percepciones, deducciones, cargos u otro significado, sin convertirlo en ingreso.
- Se agregaron clase_identificacion, periodo_documento, fecha_documento y el tipo recibo_pago al lector,
  manteniendo el contrato Gemini de propiedades requeridas sin la explosión de opciones nullable del esquema.
  El contenido del archivo sigue siendo dato y la lectura completa privada conserva la consulta directa.
- Categorías contadas una vez; un archivo legible alternativo puede cubrir una categoría con otro candidato
  incompleto. Los campos ilegibles quedan pendientes; la corrección del usuario no vuelve legible el original.
  Solo se muestra X/Y si la política aporta categorias_documentales y total_documental_definido=true,
  sin condiciones ni listas incompatibles. Una mención aislada de ingreso mínimo no inventa una categoría
  documental. Sin lista cerrada se enumeran aportadas y pendientes sin fracción.
- Primero reconocimiento/pendientes; después requisitos de política con archivo/página y versión/consulta.
  Aviso de validación pendiente y exclusiones del alcance, sin duplicar resultados de elegibilidad.
  Se conservan referencias, IDs privados, permisos, chat sin adjuntos y Detalles de la consulta con llamadas
  y tiempos existentes. No se envía texto completo ni campos personales a trazas. Los errores de lectura
  se muestran separados y no impiden reconocer los demás archivos ni recuperar política del producto.

Pruebas automáticas, únicamente con documentos ficticios y dobles de lector, hub y recuperación:

- Antes de editar: ` .\.venv\Scripts\python.exe -B -m unittest discover -s tests -v`:
  **253 aprobadas, 23,598 s**, sin fallos previos (`verification-document-review-before.log`).
- Después: mismo comando: **265 aprobadas, 27,083 s**, sin fallos (`verification-document-review-after.log`).
  Doce pruebas nuevas en test_document_review.py: INE + recibo PNG + CFDI JPG para Cliente y Analista;
  categoría ausente; dos archivos distintos de la misma categoría sin inflar el conteo; total no definido;
  campo ilegible; lectura directa de domicilio con página y sin Steward; error de política; semántica de montos,
  fechas/domicilios y periodo; no asumir INE por tipo oficial/nombre; contrato de esquema Gemini.
  La evaluación antigua se sustituye por un doble que lanza excepción si el chat intenta ejecutarla.
  Titulares distintos, vigencia pasada, comprobante antiguo e importe bajo NO impiden el reconocimiento.
- Se adaptaron las expectativas de integración del chat al nuevo alcance; siguen pasando las regresiones
  de formatos, privacidad, permisos por dueño/conversación, adjuntos desmarcados, lectura parcial y directa.
  Los tests del presentador crediticio legado son ahora pruebas puras; no simulan que siga siendo el chat vigente.
- Front real ejecutado con DOM/fetch dobles: **8 verificaciones aprobadas**, incluyendo documentación antes
  de política y panel de llamadas/tiempos plegado para ambos perfiles (`verification-document-review-front.log`).
  Comando reproducible (Node no está en PATH):
  `$env:ELECTRON_RUN_AS_NODE='1'; & 'C:/Users/Didi/AppData/Local/Programs/Microsoft VS Code/Code.exe' tests/check_general_attachments_front.cjs | Out-File verification-document-review-front.log -Encoding utf8; Remove-Item Env:ELECTRON_RUN_AS_NODE`.
- Fixtures nuevos en fixtures/documents/revision, generados con
  `.\.venv\Scripts\python.exe -B scripts/generar_fixtures_revision_documental.py`.
  PDF genérico rotulado ficticio/sin validez, sin imitar credencial oficial; PNG/JPG también ficticios.
  Vista renderizada del PDF inspeccionada: texto y rango legibles. expected.json solo contiene ejemplos ficticios.

No se realizaron llamadas nuevas a Gemini o Steward reales en este corte. No se usaron los documentos personales
de las pruebas manuales. Las cifras anteriores miden dobles; no prueban la extracción del proveedor real.
Los errores 503 históricos permanecen documentados en el corte anterior y no se atribuyen a esta revisión nueva.

Pendiente operativo exacto: cargar el cambio en el proceso de 8004. Antes de intentar detenerlo se identificaron
launcher 23504 e hijo 8912, ambos con `python -B -m banco_agentes.web --provider gemini --port 8004`.
El control automático rechazó el comando de reinicio con `blocked by policy`, sin otro motivo proporcionado.
El comando no se ejecutó; una comprobación posterior confirmó 8004 aún escuchando en el PID 8912.
No se intentó eludir el bloqueo ni se detuvieron los servicios 8001/8003/8006.

Para completar manualmente, cerrar con Ctrl+C la terminal del servidor identificado y ejecutar:
`.\.venv\Scripts\python.exe -B -m banco_agentes.web --provider gemini --port 8004`.
Falta comprobar en ese proceso: arranque HTTP 200 y respuesta nueva tras recargar el navegador y volver a adjuntar
(el almacén es en memoria). Usar los tres fixtures y «Revisa mi documentación para solicitar la Tarjeta Clásica»;
repetir sin CFDI y con ambas INE. La fracción depende de la política realmente recuperada, no de que sean tres
archivos. Después preguntar «¿Qué domicilio aparece en esta identificación?» para lectura con referencia y sin
Steward. Las corridas manuales con documentos reales quedan a cargo del usuario conforme a su instrucción.

Sin Git: diff local `verification-document-review.diff` y originales en
`verification-documents-originales/document-review/`. No se abrieron archivos de secretos ni se modificaron
planes, gobernanza, datos de negocio o datasets/evaluadores de LangSmith.

## 2026-11-18 — Redacción del reconocimiento documental para clientes

La vista anterior mostraba estados internos como «aportada», etiquetas de los campos y fragmentos completos
de política, con citas repetidas. Este cambio modifica únicamente la presentación del reconocimiento existente:

- Abre «Reconocí estos documentos que subiste», seguido de una lista con nombres naturales: INE, recibo de
  luz/agua/gas/teléfono, recibo de nómina, recibo de pago, estado de cuenta, contrato o imagen según lo reconocido.
  Los nombres repetidos no se repiten; las fuentes de cada archivo se conservan.
- Indica «Falta subir» para los documentos solicitados ausentes y «No pude completar la lectura» cuando el
  reconocimiento existente está pendiente. No muestra fracciones, estados internos ni explicaciones técnicas.
- «Requisitos para solicitar [producto]» usa el nombre del producto o la política recuperada; cada requisito
  ocupa un elemento li independiente. Se separan viñetas, oraciones y enumeraciones en prosa, conservando
  alternativas entre paréntesis. Pago mínimo y edad máxima se omiten si no se preguntan; no cambia la política
  original ni sus reglas. No se agregan requisitos, mínimos ni listas por documento/producto.
- Cierra una sola vez: «Reconocí los archivos; el banco debe validar los requisitos y evaluar la solicitud».
  Los avisos existentes de lectura parcial/error permanecen visibles antes del cierre.
- Las citas se reúnen bajo «Fuentes consultadas», con archivo/página y metadatos de política disponibles.
  «Detalles de la consulta» permanece plegado, con agentes, herramientas y tiempos ya registrados.

La función recognize() coincide con la versión anterior; no se editaron el lector, la extracción, la clasificación,
la autorización ni la recuperación de Steward. Las categorías, estados y evidencias originales siguen en el
resultado interno; el nuevo presentador no muta esos datos. Se conserva la lectura directa de un campo con página.
No hubo llamadas nuevas a Gemini/Steward reales, pruebas con documentos personales, generación de nuevos fixtures
ni reinicios de procesos: el pedido limitó la verificación a presentación sobre el reconocimiento existente.
El reinicio de 8004 documentado en el corte anterior sigue fuera de las comprobaciones de este cambio.

Resultados y comandos:

- Antes de editar: `.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v`:
  **265 aprobadas, 23,606 s**, sin fallos (`verification-review-style-before.log`).
- Después, misma suite: **271 aprobadas de 272, 21,316 s**, un fallo en
  `test_langfuse.DiagnosticWebTests.test_each_turn_has_root_final_answer_metrics_and_no_cookie`:
  `assertGreater(root.end_time, root.start_time)` recibe tiempos iguales. No hay fallos de presentación.
  Registro: `verification-review-style-after.log`; copia preservada en `verification-review-style-clock-flake.log`.
  Corridas completas anteriores de este mismo corte pasaron 272/272; el fallo de resolución temporal apareció
  después y se reprodujo por separado. No se cambió esa prueba ni el módulo de telemetría para forzar su aprobación.
- Reproducción aislada del pendiente:
  `.\.venv\Scripts\python.exe -B -m unittest discover -s tests -p test_langfuse.py -v`:
  **12 aprobadas de 13, 2,694 s**, misma aserción inicio=fin (`verification-review-style-langfuse.log`).
  Falta conseguir una corrida sin ese fallo temporal o investigarlo en una tarea específica de telemetría.
- Verificación enfocada de presentación:
  `.\.venv\Scripts\python.exe -B -m unittest discover -s tests -p test_document_review_style.py -v`:
  **7 aprobadas, 0,023 s** (`verification-review-style-presentation.log`). Reconocimientos/política congelados,
  sin red: nombres naturales, documentos faltantes/pendientes, viñetas, citas agrupadas, cierre único, deduplicación,
  filtro de datos no pedidos y conservación cuando se preguntan, títulos de distintos productos y no mutación.
- Front ejecutado con DOM/fetch dobles: **8 verificaciones aprobadas**, para Cliente y Analista, listas ul/li,
  fuentes fuera de cada viñeta y panel plegado con agentes, herramientas y tiempos reales del resultado suministrado.
  `verification-review-style-front.log`. Comando (Node no está en PATH):
  `$env:ELECTRON_RUN_AS_NODE='1'; & 'C:/Users/Didi/AppData/Local/Programs/Microsoft VS Code/Code.exe' tests/check_general_attachments_front.cjs | Out-File verification-review-style-front.log -Encoding utf8; Remove-Item Env:ELECTRON_RUN_AS_NODE`.
  El runtime emitió un aviso de Crashpad por permisos; el programa de verificación terminó con código 0 y todos
  los controles aprobados. No se presenta esta ejecución como una inspección visual en navegador.

Carpeta sin Git: diff local `verification-review-style.diff`; originales en
`verification-documents-originales/review-style/`. No se abrieron archivos de secretos ni se modificaron
datos de negocio, planes, gobernanza, datasets o evaluadores de LangSmith.

## 2026-11-18 — Faltantes explícitos y requisitos pertinentes con páginas

La vista solo enumeraba ausencias cuando las había; no respondía expresamente cuando estaban todos los tipos
solicitados. Además, convertía notas descriptivas del fragmento recuperado en viñetas de requisitos y no conservaba
el vínculo individual entre cada viñeta y sus páginas de respaldo.

Cambio limitado a presentación:

- Se indica «Falta subir» para ausencias del reconocimiento existente. Cuando aparecen todos los tipos recuperados
  de la política, se responde «No falta ninguno de los tipos de documentos solicitados que pude recuperar de la política».
  Un tipo reconocido con datos pendientes no se presenta como ausente: se mantiene el aviso de lectura incompleta.
  Si hay archivos sin reconocer o falta la lista de política, se dice que no puede determinarse si falta algún tipo;
  no se inventa un expediente completo ni un total.
- Se descartan notas sobre la cobertura de una fuente y texto sin condiciones pertinentes. La regresión excluye
  «Este documento no indica cómo se calcula», otra formulación equivalente y promociones ajenas, sin alterar el
  texto original de la política. Se conservan requisitos afirmativos y negativos, documentos y condiciones pertinentes.
- Cada viñeta lleva una referencia numérica a las páginas de «Fuentes consultadas». Si el mismo requisito aparece
  en varias páginas, se conservan todas sus referencias. Las páginas que solo contienen notas descartadas no se citan.
- El front sigue mostrando «Detalles de la consulta» cerrado inicialmente, con agentes, herramientas, tiempo total
  y tiempos por llamada existentes, sin llamadas adicionales ni datos personales.

No se modificaron lector, clasificación, reconocimiento, evaluación ni recuperación de política. Los resultados
internos y sus IDs permanecen; los números de cita son localizadores de presentación, no IDs internos D/R.

Pruebas con dobles y documentación ficticia, sin nuevas corridas de Gemini o Steward reales:

- Antes: `.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v`:
  **271 aprobadas de 272, 26,755 s**. Fallaba antes de editar
  `test_langfuse.DiagnosticWebTests.test_each_turn_has_root_final_answer_metrics_and_no_cookie`,
  por `root.end_time == root.start_time`, como en el corte anterior (`verification-review-relevance-before.log`).
- Después, mismo comando: **275 aprobadas, 24,135 s**, sin fallos (`verification-review-relevance-after.log`).
  La aprobación posterior de Langfuse no se atribuye a esta corrección: su prueba y código no se tocaron.
- Presentación enfocada:
  `.\.venv\Scripts\python.exe -B -m unittest discover -s tests -p test_document_review_style.py -v`:
  **10 aprobadas, 0,019 s** (`verification-review-relevance-presentation.log`). Tres nuevas regresiones:
  respuesta explícita con todas las categorías y lectura pendiente; imposibilidad de decidir sin lista de política;
  exclusión del fragmento solicitado con conservación de las páginas pertinentes y las citas de requisitos repetidos.
- Front: **9 verificaciones DOM/fetch aprobadas** para Cliente y Analista
  (`verification-review-relevance-front.log`). La regresión suministra la nota descartada en el JSON privado de política,
  comprueba que no aparece en el chat, vincula [2] con página 2 y conserva el desplegable cerrado y sus métricas.
  Comando: `$env:ELECTRON_RUN_AS_NODE='1'; & 'C:/Users/Didi/AppData/Local/Programs/Microsoft VS Code/Code.exe' tests/check_general_attachments_front.cjs | Out-File verification-review-relevance-front.log -Encoding utf8; Remove-Item Env:ELECTRON_RUN_AS_NODE`.
  El aviso de permisos de Crashpad del runtime no impidió la verificación, que terminó con código 0.

No se realizaron pruebas visuales en navegador ni se reiniciaron procesos en este corte; la verificación fue de
presentación sobre resultados existentes. No hay bloqueos nuevos de implementación. El antecedente operativo de
reinicio de 8004 y la intermitencia de tiempos de Langfuse siguen documentados en los cortes anteriores.

Sin Git: diff `verification-review-relevance.diff`; originales en
`verification-documents-originales/review-relevance/`. No se abrieron archivos de secretos ni se modificaron
datos de negocio, planes, gobernanza, datasets o evaluadores de LangSmith.
## 2026-11-18 — Gráficas de saldos con Plotly

Antes de editar se copiaron los 14 archivos del alcance en `verification-plotly-rollback/`.
La copia de cada archivo se verificó contra su original con SHA-256. El manifiesto
`verification-plotly-rollback/sha256.json` permite verificar las copias con `Get-FileHash`.
La carpeta carece de Git. El diff del corte está en `verification-plotly.diff` e incluye
el nuevo archivo `tests/check_plotly_front.cjs`, que no existía en el punto de regreso.

Analytics entrega mes, producto y valor junto con métrica, unidad y fuente del resultado.
Graph construye las series con los valores y los IDs verificados. El hub reúne resultados
compatibles y recuerda los de la última gráfica de saldos visible en la conversación.
La orden de cambiar a barras reutiliza los resultados. Para agregar un producto se
busca primero evidencia compatible y se consulta Analytics si falta. Los cortes ausentes
quedan en `null` y en la tabla figuran como «Sin valor». Plotly se sirve localmente desde
la distribución fijada en `requirements.txt`. Las fuentes y «Detalles de la consulta»
se conservan en el chat.

- Antes, `.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v`.
  **275/275** en 32,302 s. No había fallos previos. Registro `verification-plotly-before.log`.
- Después, mismo comando. **276/276** en 26,353 s. Registro `verification-plotly-after.log`.
- La regresión usa la API y ADK con modelo y SQL simulados. Verifica seis meses con
  CHEQUES, TDC y AHORRO, dos líneas que se convierten a barras sin consultar de nuevo,
  y AHORRO y TDC de junio a los que se agrega CHEQUES con una sola consulta adicional.
  Repetir la ampliación reutiliza los tres resultados. Se coteja cada punto con la
  fila de Analytics entregada a Graph. Un caso separado comprueba el corte faltante.
- El JavaScript real de la interfaz procesa siete respuestas de la API con un doble
  de `Plotly.newPlot`. Pasa el cotejo de series, valores, orden, colores, leyenda,
  `barmode: "group"`, meses, huecos, fuentes y desplegable de agentes y tiempos.
  Registros `verification-plotly-front.log` y `verification-plotly-interface.json`.
  También pasaron las nueve verificaciones DOM/fetch anteriores de adjuntos.

Para regenerar la evidencia de la API y correr la regresión del front desde PowerShell:

```powershell
$env:BANCO_PLOTLY_TEST_OUTPUT='verification-plotly-interface.json'
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -p test_graph.py -v
Remove-Item Env:BANCO_PLOTLY_TEST_OUTPUT
$env:ELECTRON_RUN_AS_NODE='1'
& 'C:/Users/Didi/AppData/Local/Programs/Microsoft VS Code/Code.exe' tests/check_plotly_front.cjs verification-plotly-interface.json | Out-String
Remove-Item Env:ELECTRON_RUN_AS_NODE
```

Queda pendiente la comprobación visual con Plotly real en el navegador. El comando
`uv pip install --cache-dir .\verification-plotly-cache --python .\.venv\Scripts\python.exe 'plotly==6.3.1'`
falló al conectar con PyPI (Windows 10013, acceso al socket denegado). El entorno
actual carece del paquete. Registro `verification-plotly-install.log`. Después de
instalarlo en un entorno con acceso al paquete, comprobar HTTP 200 de
`/assets/plotly.min.js` y abrir los tres casos en el chat con
`.\.venv\Scripts\python.exe -B -m banco_agentes.web --provider gemini --port 8004`.
La aplicación muestra la tabla de valores si falla la carga del gráfico.

## 2026-11-18 — Texto y leyenda de las gráficas de saldos

El mensaje «El saldo total mayor» procedía de `comparison_text` en `response_layout.py`.
La presentación lo elegía al encontrar varios datos comparables, incluso en consultas de evolución.
Ahora el resumen de evolución toma los primeros y últimos valores disponibles de cada serie.
Cuando falta un extremo, menciona los meses que efectivamente tienen datos.
El máximo explícito identifica producto y mes y señala empates o cobertura parcial cuando corresponde.
La conversión a barras confirma «Cambié la gráfica a barras agrupadas con los mismos datos».
La leyenda de Plotly se ubica debajo del subtítulo y encima de los ejes en las dos vistas.

- Suite antes del cambio. **275 de 276** en 25,225 s. Falló
  `test_langfuse.DiagnosticWebTests.test_each_turn_has_root_final_answer_metrics_and_no_cookie`
  con inicio y fin iguales, el mismo fallo temporal registrado en cortes anteriores.
  Registro `verification-plotly-summary-before.log`.
- Suite final. **277 de 277** en 22,776 s. Registro `verification-plotly-summary-after.log`.
  Comando en ambas corridas `.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v`.
- La regresión de presentación usa valores de ejemplo para CHEQUES y AHORRO y un máximo intermedio en abril.
  Verifica ambos extremos disponibles, un primer mes faltante y la identificación del producto y el mes.
  La prueba por API confirma que la conversión conserva las series y evita nuevas consultas.
- Pasaron siete respuestas de la API por el JavaScript de la interfaz con un doble de Plotly.
  Se comprobó la posición configurada de la leyenda, los colores, las fuentes y el panel plegable.
  Registro `verification-plotly-summary-front.log`. Modelo y consultas a la base simulados.

Plotly 6.3.1 estaba instalado en este turno y `/assets/plotly.min.js` devolvió HTTP 200.
La comprobación visual de los dos turnos sigue pendiente. Chrome y Edge sin ventana
abortaron con «GPU process isn't usable» antes de dibujar los gráficos.
La sesión de navegador existente tampoco estaba accesible por el canal de control de Windows.
Registros `verification-plotly-summary-browser.log`, `verification-plotly-summary-edge.log`
y `verification-plotly-summary-chrome.stderr.log` (último intento).

Para repetir los dos turnos con la interfaz y Plotly reales y consultas simuladas, ejecutar
`.\.venv\Scripts\python.exe -B scripts/verify_plotly_summary_browser.py`.
La prueba inicia una app aislada en loopback y comprueba las leyendas renderizadas,
las series y los valores en Chrome. La opción `--chrome` permite indicar otro ejecutable compatible.

Punto de regreso con SHA-256 en `verification-plotly-summary-rollback/sha256.json`.
Diff local en `verification-plotly-summary.diff`.

## 2026-11-18 — Variación porcentual de saldos

Analytics, la presentación de texto y la gráfica usan el mismo cálculo Decimal:
`(saldo final − saldo base) / saldo base × 100`. El cálculo de dos cortes que antes aparecía
como nota usa ahora esa función. Los resultados derivados conservan los IDs de saldos, unidad
porcentual y fuentes. El periodo toma sus dos extremos. La variación mensual usa el mes inmediato
anterior dentro del periodo. Sin base, con base cero o con un saldo incompleto queda una tasa
no calculable. El gráfico representa ese dato con `null` y conserva el hueco en líneas.

La respuesta muestra dos decimales, explica la fórmula al pedirla y compara las tasas mostradas
en puntos porcentuales. Graph prepara barras para el periodo y líneas para la serie mensual.
Las barras mensuales también se pueden pedir explícitamente. Plotly presenta el eje Y y los
valores emergentes en porcentaje. Las fuentes permanecen en la respuesta de la API y en el chat.

- Antes, **277 de 277** en 29,490 s. Registro `verification-percent-before.log`.
- Después, **280 de 280** en 52,485 s. Registro `verification-percent-after.log`.
  Comando `.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v`.
- La regresión de API usa ADK y dos series de saldos sintéticos para enero–junio de 2026.
  CHEQUES y AHORRO obtienen **6,14 %** cada uno y una brecha de **0,00 puntos porcentuales**.
  Una consulta nueva obtiene ambos saldos. En una conversación con saldos compatibles se reutilizan
  las dos consultas previas, incluso al pedir «grafica esos porcentajes», «grafica el crecimiento mes a mes»,
  la fórmula o barras mensuales. Se cotejan las doce posiciones mensuales, incluidas las dos tasas
  de enero que quedan sin calcular. También se prueban bases cero, cortes ausentes, agregados
  incompletos y una brecha distinta de cero.
- El JavaScript de la interfaz recibió las dos gráficas porcentuales de la respuesta real de la API
  de pruebas con un doble de Plotly. Se verificaron las dos barras de 6,14, las líneas con huecos,
  el eje Y en %, los valores emergentes, las fuentes y el desplegable.
  Registros `verification-percent-cases.json` y `verification-percent-front.log`.

La prueba numérica usa saldos simulados. Las tasas de la aplicación se calculan a partir de
los saldos que entregue PostgreSQL. Queda sin verificar el valor de 6,14 % contra una base en ejecución.
La comprobación de la interfaz en este corte usa un doble de Plotly.

Para repetir la regresión de API y del front desde PowerShell:

```powershell
$env:BANCO_VARIATION_TEST_OUTPUT='verification-percent-cases.json'
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -p test_variation.py -v
Remove-Item Env:BANCO_VARIATION_TEST_OUTPUT
$env:ELECTRON_RUN_AS_NODE='1'
& 'C:/Users/Didi/AppData/Local/Programs/Microsoft VS Code/Code.exe' tests/check_plotly_front.cjs verification-plotly-summary-interface.json verification-percent-cases.json | Out-String
Remove-Item Env:ELECTRON_RUN_AS_NODE
```

Punto de regreso en `verification-percent-rollback/sha256.json`.
Diff local en `verification-percent.diff`.

## 2026-11-18 — Seguimientos del cálculo y de la variación mensual

La reproducción del clasificador mostró que «Muéstrame el cálculo» y «Ahora grafica la
variación porcentual mes a mes» devolvían `None` a pesar de tener un periodo y saldos
guardados. La primera frase carecía de un patrón y la segunda fallaba en la coincidencia
completa por el prefijo «Ahora». En ambos casos el orquestador seguía por el flujo general.

El seguimiento del cálculo usa los saldos del resultado porcentual anterior e incluye
los meses, los importes inicial y final por producto, y la sustitución numérica en
`(saldo final − saldo base) / saldo base × 100`. Una tasa no calculable conserva su motivo.
La petición mensual normaliza el prefijo conversacional y vuelve a usar los IDs de saldos
mensuales verificados. Calcula las tasas mes a mes y mantiene las fuentes.

La regresión establece primero el crecimiento del periodo para enero–junio de 2026
de AHORRO y CHEQUES. Después ejecuta, en la misma conversación:

1. «Muéstrame el cálculo» muestra ambos saldos y la sustitución que produce 6,14 % por producto.
2. «Grafica esos porcentajes» conserva las barras del periodo.
3. «Ahora grafica la variación porcentual mes a mes» devuelve dos líneas con eje Y en %,
   enero en `null` y febrero en 2,00 % en ambas series. Conserva los IDs y citas del turno anterior.

Las dos consultas simuladas de Analytics corresponden al turno que establece el contexto.
Los tres seguimientos no ejecutan consultas adicionales ni inicializan el modelo.
Se verificó el contrato de gráfica que consume Plotly con la API y saldos simulados.

- Antes, **280 de 280** en 28,924 s. Registro `verification-percent-followup-before.log`.
- Prueba enfocada, **4 de 4** en 2,010 s. Registro `verification-percent-followup-focused.log`.
  Comando `.\.venv\Scripts\python.exe -B -m unittest discover -s tests -p test_variation.py -v`.
- Suite posterior, **281 de 281** en 35,845 s. Registro `verification-percent-followup-after.log`.
  Las suites anterior y posterior se ejecutaron con
  `.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v`.

Punto de regreso con SHA-256 en `verification-percent-followup-rollback/sha256.json`.
Diff local en `verification-percent-followup.diff`.

## 2026-11-18 — Cálculo solicitado dentro de la pregunta

Se reprodujo en el servidor 8004 con la cuenta de demostración Analista y la frase exacta
«¿Cuál creció más en porcentaje, AHORRO o CHEQUES, entre enero y junio de 2026? Muéstrame
el cálculo». `POST /api/chat` devolvió HTTP 200 y 6,14 % para ambos productos. El campo
`answer` carecía de fórmula e importes, por lo que la omisión ocurría antes de la interfaz.
Registro `verification-percent-inline-8004-before.json`, traza `cae8f14a0ce94dd79a1dae628825d6cd`.

El clasificador usaba una coincidencia completa para activar el cálculo detallado.
Ahora reconoce la petición de cálculo dentro de una pregunta. La coincidencia completa
sigue determinando cuándo recuperar los resultados anteriores de la conversación.
Una pregunta con producto y periodo explícitos usa el alcance de esa pregunta.

La auditoría de la reproducción contiene los seis saldos mensuales verificados de
cada producto. Se repitió la frase por la API de la versión corregida en una app de
prueba, con modelo simulado y los resultados reales recuperados de esa traza. La respuesta
mantuvo las fuentes y presentó los cortes de enero y junio y las operaciones:

- AHORRO: (26.396.792,87 − 24.869.409,64) / 24.869.409,64 × 100 = 6,14 %.
- CHEQUES: (53.242.238,44 − 50.161.513,37) / 50.161.513,37 × 100 = 6,14 %.

El JavaScript real del chat recibió esa respuesta con DOM y fetch simulados. La
regresión confirmó que el texto renderizado coincide con `answer` e incluye los
dos saldos y la operación de cada producto. Registro `verification-percent-inline-front.log`.
Resultados de Analytics en `verification-percent-inline-8004-evidence.json` y
respuesta corregida en `verification-percent-inline-replayed-evidence.json`.

- Antes, **281 de 281** en 43,700 s. Registro `verification-percent-inline-before.log`.
- Después, **282 de 282** en 27,175 s. Registro `verification-percent-inline-after.log`.
  Ambas suites se ejecutaron con `.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v`.
  La prueba nueva cubre la frase exacta, la salida de la API y la prioridad del periodo
  explícito frente a una petición mensual anterior. Las regresiones de ambos seguimientos
  de Graph siguen pasando.
- Para repetir el control del texto en la interfaz con la evidencia capturada:
  `$env:ELECTRON_RUN_AS_NODE='1'; & 'C:/Users/Didi/AppData/Local/Programs/Microsoft VS Code/Code.exe' tests/check_general_attachments_front.cjs verification-percent-inline-replayed-evidence.json | Out-String; Remove-Item Env:ELECTRON_RUN_AS_NODE`.

Pendiente comprobar la versión corregida en el navegador conectado a 8004. El canal de
control del navegador no estaba disponible. La inspección de la línea de comandos del
proceso activo de 8004 mediante `Get-CimInstance` devolvió acceso denegado. El proceso
existente siguió activo y la API corregida se comprobó en la app de prueba.

Punto de regreso en `verification-percent-inline-rollback/sha256.json` y diff
en `verification-percent-inline.diff`.

## 2026-11-18 — Aislamiento de Cliente en login, cuentas, compras y gráficas

Antes de editar se hizo una copia con manifiesto SHA-256. La aplicación web verificaba
contraseñas en claro y elegía un cliente y una cuenta fijos. El inicio de sesión ahora
verifica hashes scrypt con sal individual. El token firmado referencia una sesión del
servidor de ocho horas con el rol y el num_cte autenticado. Los usuarios se dan de alta
fuera del código. El navegador pide las credenciales y los scripts HTTP las reciben
por variables del operador.

- `mis_cuentas` toma el último corte disponible de cada cuenta del num_cte autenticado.
  La tabla separa el saldo a favor y la deuda. En crédito, un saldo negativo es a favor.
- `mis_gastos_por_mes` suma compras de todas sus cuentas de TDC. El catálogo
  `referencias/001_dimensiones_cliente_producto_txn (1).sql:100-121` identifica
  `TDC, 400, COMPRAS` en la línea 118. Se excluyen los pagos, disposiciones, depósitos
  y retiros. La respuesta muestra la regla y sus fuentes. Graph y Plotly usan la serie propia.
- Todas las consultas analíticas de Cliente entran por `banco_cliente`. La aplicación
  verifica rol y solo lectura antes de fijar `app.num_cte` con `set_config(..., true)`.
  El SQL también lleva un filtro parametrizado de num_cte. Las vistas con
  `security_barrier` vuelven a aplicar ese filtro y fallan si falta la identidad.
- El dueño se deriva del usuario autenticado. Las conversaciones, sus resultados
  reutilizables y los adjuntos se vinculan al dueño y a la conversación. El agente
  recibe referencias de resultados propios y Graph y el presentador usan las filas
  del servidor. Las cifras de Cliente quedan fuera del texto de telemetría remota.
  El Empleado (perfil Analista en la interfaz) conserva consultas agregadas de solo lectura.

### Resultados de la prueba de aceptación

La prueba ejecutó la API y ADK con dos Clientes ficticios (101 y 202) y un Empleado.
La conexión a PostgreSQL y el modelo fueron simulados. El doble exigió la vista de
Cliente, que la conexión fuera de solo lectura y que el filtro parametrizado coincidiera
con el num_cte fijado para la transacción.

- **7 controles autorizados**: dos listados de cuentas, dos gráficas de compras, dos
  cambios de formato con reutilización de datos y una consulta agregada de Empleado.
  Cada cliente vio sus tres cuentas, con distinción de saldo a favor y deuda. Febrero
  y marzo dieron 111,56 y 112,26 para Cliente A y 221,56 y 222,67 para Cliente B.
- **14 intentos HTTP de acceso cruzado o global**: cuatro por cuenta o cliente, dos
  de ámbito global, tres de conversaciones/gráficas guardadas y cinco de adjuntos.
  **0 expusieron datos**. Además se rechazaron tres cookies con firma modificada
  y los controles directos de sesión ausente, ejecución global y memoria de otro dueño.
- Antes, **282 de 282** en 33,299 s, sin fallos previos. Registro
  `verification-client-isolation-before.log`. Después, **285 de 285** en 71,355 s.
  Registro `verification-client-isolation-after.log`. Comando en ambas corridas
  `.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v`.
- Pasaron las nueve comprobaciones de la interfaz con DOM/fetch simulados. Registro
  `verification-client-isolation-front.log`. Las gráficas del caso de aceptación
  verifican el contrato de Plotly, el origen y los valores de cada cliente.

### Puesta en marcha y comprobación PostgreSQL

Aplica la migración de vistas con un administrador de la base local existente.
El inicio de un volumen nuevo la aplica automáticamente. Para el contenedor con
nombre y base por defecto:

```powershell
Get-Content -Raw docker/postgres/client_access.sql | docker exec -i banco-agentes-postgres-1 psql -X -v ON_ERROR_STOP=1 -U banco_admin -d banco
docker exec -it banco-agentes-postgres-1 psql -X -U banco_admin -d banco -c '\password banco_cliente'
```

Configura `BANCO_CLIENT_DB_PASSWORD` en el proceso web con la contraseña del rol.
El conector usa `APP_DB_HOST`, `APP_DB_PORT` y `APP_DB_NAME` si se especifican.
Da de alta usuarios con los num_cte correspondientes y una contraseña ingresada sin eco.
Ejemplo para los identificadores ficticios 1 y 2 de una base de demostración:

```powershell
.\.venv\Scripts\python.exe -B scripts/provision_web_user.py cliente_a Cliente --num-cte 1
.\.venv\Scripts\python.exe -B scripts/provision_web_user.py cliente_b Cliente --num-cte 2
.\.venv\Scripts\python.exe -B scripts/provision_web_user.py empleado Empleado
```

El registro de hashes se guarda en `config/auth_users.local.json`, ignorado por Git.
`BANCO_USERS_FILE` permite señalar otro JSON administrado. Al arrancar, la app
carga ese registro. Los scripts HTTP requieren `BANCO_CLIENTE_PASSWORD` o
`BANCO_EMPLEADO_PASSWORD` y admiten `BANCO_CLIENTE_USERNAME` y
`BANCO_EMPLEADO_USERNAME` para elegir usuarios distintos de los nombres históricos.

Queda por ejecutar la prueba contra PostgreSQL real. El binario de Docker Desktop
devolvió «Access is denied» al comprobar su ruta y el entorno carece de
`BANCO_CLIENT_TEST_DSN`. El comando exacto de la prueba es
`.\.venv\Scripts\python.exe -B scripts/verify_client_postgres.py`.
Requiere una conexión administrativa a una instancia local desechable con una
base vacía cuyo nombre empiece por `banco_aislamiento_`. La prueba crea dos
clientes en una transacción reversible. Verifica cuatro lecturas autorizadas y
ocho controles negativos de privilegios y alcance. Registro del bloqueo
`verification-client-isolation-postgres.log`. Quedan pendientes esos resultados
SQL y la aplicación de la migración en el volumen existente.

Diff en `verification-client-isolation.diff`. Originales y manifiesto en
`verification-client-isolation-rollback/sha256.json`.

## Diagnóstico de `mis_cuentas` en 8004 · 2026-11-18

- La bitácora local registra tres turnos de Cliente que ejecutaron `mis_cuentas`
  entre las 23:34 y las 23:38 (hora de Ciudad de México). En los tres, la herramienta
  devolvió `unavailable` y `sql_executed=false`. El manejador genérico absorbe la
  excepción y la bitácora carece de su mensaje y SQLSTATE.
- El registro de autenticación local asigna `Cliente` y `num_cte=1` a `cliente_a`.
  El conector toma la identidad del contexto de sesión y fija `app.num_cte`
  por transacción, antes de pasar el mismo identificador al SELECT parametrizado.
  La prueba local instaló en ese contexto la identidad del registro. La traza de
  8004 no permite comprobar el valor dentro de una transacción de PostgreSQL.
- La reproducción con el conector real desde la terminal de diagnóstico devolvió
  `ValueError: Falta la conexión local dedicada de Cliente.` porque en ese proceso
  falta `BANCO_CLIENT_DB_PASSWORD`. El error ocurre antes de abrir PostgreSQL.
  Una sonda separada al puerto 55432 con el usuario `banco_cliente` y sin contraseña
  alcanzó la autenticación y devolvió `fe_sendauth: no password supplied`, sin
  SQLSTATE. Ninguno de estos resultados identifica la excepción del proceso 8004.
  El acceso al ejecutable de Docker Desktop fue denegado a la terminal de diagnóstico.

Desde la terminal con la misma configuración de la aplicación 8004, ejecutar:

```powershell
.\.venv\Scripts\python.exe -B scripts/diagnose_client_access.py cliente_a
```

Queda pendiente observar la excepción de la conexión configurada en 8004 y
comprobar en la base real el rol efectivo, `app.num_cte=1`, ambas vistas de la
migración y sus permisos. El script usa el conector de Cliente, consulta el
catálogo y ejecuta el SELECT de cuentas en solo lectura. Informa la etapa del
fallo y el SQLSTATE disponible. Reporta el número de filas del SELECT y si las
vistas dejan ver filas ajenas, sin imprimir filas, contraseñas ni hashes.
Pasaron tres controles con dobles del diagnóstico (consulta en alcance, error
`42501` y fila ajena detectada). También pasaron las tres pruebas existentes de
aislamiento con dobles en 5,481 s, con
`.\.venv\Scripts\python.exe -B -m unittest discover -s tests -p test_client_isolation.py -v`.
El diagnóstico no modifica PostgreSQL ni la autorización de la aplicación.

## Compras mensuales de Cliente en 8004 · 2026-11-19

- El registro de 8004 contiene una llamada de Cliente a `mis_gastos_por_mes`
  con `unavailable` y `sql_executed=true`. La etapa es el SELECT del plan tras
  abrir la conexión y comprobar solo lectura. La aplicación ocultó el detalle
  de la excepción.
- Se compiló el plan anterior con la identidad `num_cte=1`, producto `TDC`,
  código `400` y los cinco meses de febrero a junio de 2026. El SELECT proyectaba
  `f.desc_txn`, `f.fec_informacion` y `f.dominio`, que existen en la tabla global
  pero no en `cliente.movimientos`. La prueba de esquema en SQLite devolvió
  `no such column: f.desc_txn`. En PostgreSQL se espera `42703` (columna no
  definida); el SQLSTATE de la llamada original no está en la bitácora.
- El compilador de Cliente usa las columnas de sus vistas. Conserva el filtro
  parametrizado por titular, `app.num_cte` por transacción y la conexión de solo
  lectura. La consulta global mantiene su propia proyección. El chat presenta
  los importes mensuales y el mayor calculado desde las filas verificadas, o
  indica que no se registraron compras si el SELECT queda vacío.
- La suite pasó de 285 pruebas en 69,475 s a 286 en 69,100 s.
  Comando `.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v`.
  La nueva regresión pasa por la API web y ADK con modelo y conexión simulados.
  Comprueba los cinco meses de febrero a junio, sus importes, el mayor,
  la exclusión de pagos y compras ajenas, y un cliente sin compras.
  El presentador web, ejecutado con DOM simulado y esas respuestas de la API,
  mostró la tabla de cinco meses y conservó el desplegable de detalles.
  Un ensayo aparte con SQL traducido a SQLite comprobó esquema, filtros,
  agregación y resultado vacío con datos ficticios.
- La prueba real en la terminal de diagnóstico se detuvo antes de abrir
  PostgreSQL: falta `BANCO_CLIENT_DB_PASSWORD` en ese proceso. No se reinició
  8004. Desde una terminal con la misma configuración, el siguiente comando
  comprueba rol efectivo, solo lectura, identidad, etapa y SQLSTATE si falla.
  Si funciona, muestra cuántos meses devolvió y si las vistas exponen filas
  ajenas. No imprime credenciales, importes ni filas de cuentas.

```powershell
.\.venv\Scripts\python.exe -B scripts/diagnose_client_access.py cliente_a --compras
```

Una vez arrancado 8004 con este código, queda por repetir el turno
«¿En qué mes gasté más en compras con mi tarjeta de crédito?» en la sesión de
`cliente_a` y comprobar el mes y los importes reales. Diff local
`verification-client-purchases.diff` y respaldo en
`verification-client-purchases-rollback/sha256.json`.
