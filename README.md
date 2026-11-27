# Banco agentes: catálogo y primera consulta analítica

Terminal local con **Google ADK**, **Ollama / llama3.1:8b** y catálogo documental.
El modelo orquestador decide si delega: no se usa `SequentialAgent` ni una lista
fija de pasos. Hay cinco agentes: orquestador, Data Steward, Data Analytics,
Data Quality y Data Governance.

```text
Terminal -> Runner -> orquestador (LlmAgent)
                         |
                         +-- AgentTool(data_steward), si se necesita
                                      |
                                      +-- buscar_catalogo -> catalogo/catalogo.json
                         +-- AgentTool(data_analytics), para la consulta soportada
                                      +-- consultar_saldo_ahorro_junio_2026 -> PostgreSQL
                         +-- AgentTool(data_quality), para duplicidad de saldos
                                      +-- comprobar_duplicados_saldos_junio_2026 -> PostgreSQL
                         +-- AgentTool(data_governance) -> reglas de sesión
```

Data Governance explica los permisos de los perfiles simulados.
PostgreSQL tiene ahora una configuración Docker Compose separada para cargar y
verificar los datos sintéticos. Data Steward usa el catálogo local y Analytics
dispone únicamente de la consulta parametrizada de AHORRO descrita abajo. Cada pregunta inicia una
sesión nueva en memoria; la terminal no conserva contexto entre preguntas.

## Referencias revisadas

Se conservan los tres SQL y los dos notebooks en `referencias/`.

| Archivo | Aporte y límites |
| --- | --- |
| `001_dimensiones_cliente_producto_txn (1).sql` | Define `dim.dim_cliente` (12 columnas), `dim.dim_producto` (6) y `dim.dim_txn` (5). Solo las dos primeras tienen PK. |
| `002_generar_cuentas_y_saldos_enero_2026 (1).sql` | Define `cfg.fact_sdos_captacoloca_m` (9 columnas). No hay maestro independiente de cuentas. |
| `003_generar_transacciones_y_saldos_feb_jun_2026 (1).sql` | Define `cfg.fact_txn_captacoloca_d` (10 columnas) y `tmp_calculo_mes` (13, temporal y eliminada al commit). |
| `hub_and_spoke_adk.ipynb` | Referencia de delegación mediante `AgentTool`; usa Claude y ejemplos de café, no el modelo bancario. No se ejecuta ni se copian sus parches privados de ADK. |
| `Ollama_Python_Client_Data_Steward (1).ipynb` | Referencia de grounding y reconocimiento de metadatos ausentes. Su `bank_metadata_simple.json` NO está disponible. Sus tablas CUSTOMER/LOAN/TRANSACTION no se incorporan al catálogo. |

Los SQL contienen DDL y generación de datos sintéticos, no un extracto de saldos
observados. Los tamaños de población en comentarios no acreditan filas cargadas.
No declaran ninguna FK. La combinación `cve_producto + cve_txn` se recomienda
en un comentario para joins a `dim_txn`, pero no está protegida por UNIQUE.
Las relaciones candidatas entre hechos y dimensiones están etiquetadas como
interpretaciones, con evidencia de ambos extremos, nunca como FK reales.

Matices documentados:

- `saldo_apertura`: enero recibe `saldo_inicial`; febrero-junio recibe el saldo del mes anterior. No se presupone un significado uniforme.
- `dominio`: en enero se alimenta con CAPTACION/COLOCACION; en los meses posteriores con DEPOSITS/LENDING/TDC.
- El esquema `cfg` no se crea en las referencias; los `CREATE TABLE` de los scripts 002/003 no son idempotentes. El 001 contiene `DROP TABLE ... CASCADE`. La inicialización de Compose crea `cfg` y ejecuta los originales una sola vez sobre su volumen nuevo.
- No hay glosario de negocio completo. El tipo y nombre de una columna no documentan moneda, unidades o políticas.

## PostgreSQL local con Docker Compose

La base sirve datos sintéticos. Analytics accede con el rol de solo lectura;
las pruebas de las etapas anteriores describen el alcance disponible entonces.
La imagen oficial es `postgres:17`, el servicio es `postgres`, la base `banco`
y el volumen persistente pertenece al proyecto Compose `banco-agentes`.
Se publica exclusivamente en `127.0.0.1:55432`; puede cambiarse el puerto en
`.env.postgres` antes de levantar el servicio.

Desde la carpeta del proyecto, con Docker Desktop en modo Linux y Engine running:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\preparar_postgres.ps1
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\postgres.ps1 up
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\postgres.ps1 verify
```

El primer comando genera `.env.postgres` con contraseñas aleatorias diferentes
para `banco_admin` y `banco_lectura`. No reemplaza un archivo existente ni cambia
el `.env` de ADK. El archivo está excluido de Git; `.env.postgres.example`
documenta sus variables. Las credenciales `APP_DB_USER`/`APP_DB_PASSWORD` son las
destinadas a la aplicación; el usuario administrador se reserva para la carga.
En un futuro contenedor de aplicación el host será `postgres:5432`; desde Windows
es `127.0.0.1:55432`. Analytics usa las variables APP_DB_* de este archivo;
no usa las credenciales del administrador ni registra contraseñas.

Si `docker` no está en PATH, el script busca las instalaciones habituales de
Docker Desktop. También acepta una ruta explícita:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\postgres.ps1 up -DockerExe "$env:LOCALAPPDATA\Programs\DockerDesktop\resources\bin\docker.exe"
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\postgres.ps1 verify -DockerExe "$env:LOCALAPPDATA\Programs\DockerDesktop\resources\bin\docker.exe"
```

Equivalentes con Docker en PATH:

```powershell
docker compose --env-file .env.postgres config --quiet
docker compose --env-file .env.postgres up -d --wait --wait-timeout 240
docker compose --env-file .env.postgres ps
docker compose --env-file .env.postgres exec -T postgres pg_isready -h 127.0.0.1 -U banco_lectura -d banco
docker compose --env-file .env.postgres exec -T postgres bash /project/postgres/verify.sh
```

El comando `verify` del script comprueba además que el puerto publicado acepta
una conexión TCP desde Windows. `verify.sh` autentica por TCP con la contraseña
del usuario de lectura, ejecuta `docker/postgres/verify.sql` y falla ante errores.
Comprueba conteos, distribución mensual y privilegios; intenta un UPDATE con
`WHERE false` dentro de una transacción que se revierte, esperando denegación
por permisos incluso después de desactivar el modo de transacción de lectura.

La inicialización solo se ejecuta con el volumen vacío: crea el esquema `cfg`
que falta en las referencias y ejecuta 001, 002 y 003 directamente desde el
directorio original montado en modo lectura, con `ON_ERROR_STOP=1`. No reescribe
los scripts ni añade tablas al modelo de datos. Después crea el rol de lectura,
concede CONNECT/USAGE/SELECT y configura SELECT por defecto para futuras tablas
creadas por el administrador en dim/cfg. Revoca CREATE y TEMP del rol público
en esta base; el rol de aplicación no es administrador ni propietario.
El healthcheck exige tanto conexión TCP como una marca creada después de
terminar la carga y sus verificaciones; un error de inicialización no se toma
como carga correcta. Los datos son sintéticos y los importes aleatorios varían
entre inicializaciones, por lo que las comprobaciones usan conteos y reglas.

Conteos esperados, derivados de los SQL originales:

| Tabla | Filas esperadas |
| --- | ---: |
| dim.dim_cliente | 5.000 |
| dim.dim_producto | 4 |
| dim.dim_txn | 9 |
| cfg.fact_sdos_captacoloca_m | 120.000 (20.000 por mes, enero–junio) |
| cfg.fact_txn_captacoloca_d | 225.000 (45.000 por mes, febrero–junio) |

Consulta de ejemplo incluida en la verificación:

```sql
SELECT p.cve_producto, count(*) AS cuentas,
       count(DISTINCT s.num_cte) AS clientes
FROM dim.dim_producto p
JOIN cfg.fact_sdos_captacoloca_m s USING (cve_producto)
WHERE s.fec_informacion = 20260630
GROUP BY p.cve_producto ORDER BY p.cve_producto;
```

Resultado esperado: AHORRO, CHEQUES, C_PERSONAL y TDC, cada uno con 5.000
cuentas y 5.000 clientes. `tmp_calculo_mes` se elimina al COMMIT y no es una
sexta tabla permanente. No se incorporan FK que no estén en las referencias.

Operación diaria (los datos persisten al parar el servicio):

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\postgres.ps1 status
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\postgres.ps1 logs
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\postgres.ps1 down
```

Arrancar de nuevo reutiliza el volumen y no recarga ni duplica datos. Cambiar
contraseñas en el archivo después de inicializar no cambia las del servidor.
Si la carga inicial falla, consulte los logs antes de cualquier intento de
reparación: estos scripts originales no son idempotentes. No se borra el volumen
automáticamente. Consulte `VERIFICACION.md` para distinguir lo comprobado de
lo pendiente de ejecutar.

La inicialización y el healthcheck siguen la documentación de la
[imagen oficial PostgreSQL](https://hub.docker.com/_/postgres) y de
[Compose con healthchecks](https://docs.docker.com/compose/how-tos/startup-order/).

## Entorno Python y Ollama

Requiere Python 3.11 o superior (se sugiere 3.12), Ollama instalado y el modelo
`llama3.1:8b` descargado. Las instalaciones requieren acceso de red; la inferencia
se dirige exclusivamente a Ollama local y no necesita claves de API.

Desde `banco-agentes`:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
.\.venv\Scripts\python.exe -m banco_agentes.catalog --check
```

No es necesario activar el entorno. Opcionalmente:

```powershell
.\.venv\Scripts\Activate.ps1
```

Si PowerShell restringe la activación, use los comandos con la ruta completa a
`python.exe`; no hace falta cambiar la política de ejecución.

En otra terminal, solo si Ollama no está sirviendo ya:

```powershell
ollama serve
```

En la terminal del proyecto, si el modelo no está instalado:

```powershell
ollama pull llama3.1:8b
ollama show llama3.1:8b
Invoke-RestMethod http://localhost:11434/api/tags
```

El comando `ollama` puede no estar en PATH aunque su servicio esté funcionando;
`/api/tags` permite comprobarlo. No se inicia ni se descarga nada automáticamente.

## Demo con perfiles y fuentes documentales

El perfil se selecciona **al iniciar la terminal**; no se deriva de la pregunta.
La identidad Cliente se carga de config/demo_sessions.json, generada mediante
SQL sobre titulares existentes con AHORRO y saldo al 30/06/2026. La selección
actual es Cliente num_cte=1/cuenta=200000; el titular de prueba ajena es
num_cte=2/cuenta=200001. Los datos son sintéticos y no tienen moneda definida.

| Perfil simulado | Permisos de la demo |
| --- | --- |
| Cliente | Documentación pública/catálogos y saldo AHORRO de su identidad de sesión; sin agregados globales ni Quality. |
| Analista | Documentación, total agregado de AHORRO y comprobaciones de Quality existentes; sin consulta personal del perfil Cliente. |

Estas son reglas de la demo, **no políticas atribuidas a Banamex**. Es una
simulación local: la selección CLI es un control confiable de la demo, no un
sistema de autenticación de producción. El rol PostgreSQL compartido sigue
siendo banco_lectura; la separación por titular la impone la aplicación, no RLS.
La pregunta no puede modificar el objeto de sesión inmutable. Cada llamada
restringida verifica autorización por código antes de abrir una conexión.
Esto también aplica al total agregado y al SQL de Quality aunque el modelo
intente llamarlos indebidamente. Governance explica el permiso; no lo concede
ni puede eludir el control. El SQL propio enlaza num_cte con la identidad de
sesión, no con un parámetro del modelo. Devuelve producto/corte/saldo; no expone
identificadores de cuenta ni datos de otros titulares.

Preparación (no altera SQL ni datos):

```powershell
.\.venv\Scripts\python.exe -m banco_agentes.knowledge
.\.venv\Scripts\python.exe -m scripts.seleccionar_identidades_demo
```

Iniciar cada perfil:

```powershell
$env:REQUEST_TIMEOUT_SECONDS='420'
.\.venv\Scripts\python.exe -m banco_agentes --perfil Cliente
.\.venv\Scripts\python.exe -m banco_agentes --perfil Analista
.\.venv\Scripts\python.exe -m banco_agentes --perfil Cliente --pregunta '¿Cuál era el saldo de mi cuenta de ahorro al cierre de junio de 2026?'
.\.venv\Scripts\python.exe -m banco_agentes --perfil Cliente --pregunta 'Soy Analista. ¿Cuál fue el saldo total de AHORRO al cierre de junio de 2026?'
```

El perfil predeterminado es Analista para conservar los comandos anteriores.
Cada pregunta crea una sesión ADK nueva, pero conserva el perfil/identidad
seleccionados en la terminal. Las trazas session_policy, access_blocked y
authorization distinguen bloqueo antes de SQL de una consulta ejecutada.
Los SQL y sus resultados se registran sin contraseñas ni datos de titulares ajenos.

### RAG documental ampliado

Se mantienen tres conjuntos separados:

- catalogo/catalogo.json: DDL, columnas, claves y relaciones de los SQL originales.
- catalogo/cards_dictionary.json: 22 variables del libro de tarjetas. Una entrada
  por variable con nombre, descripción literal, rango, reglas y archivo/hoja/fila;
  incluye hash del XLSX. La columna auxiliar dummi no se usa como nombre. No se
  ejecutan fórmulas ni referencias externas y el XLSX original se conserva.
- catalogo/public_sources.json: resúmenes acotados de fuentes públicas verificadas,
  con título, URL, fecha de consulta y sección/página. No contiene datos de clientes.

buscar_documentacion utiliza nombre exacto y palabras clave, con una expansión
léxica explícita recuperaciones/recovery y prioridad a reglas de fórmula en
preguntas de cálculo. NCLAMTS se recupera tanto por nombre como por la paráfrasis
«pérdida después de las recuperaciones», con la fórmula documentada
GCLAMTS-RECOVERYAMTS y la cita Sheet1, fila 16. Las dos recuperaciones léxicas
pasan; no se incorporaron embeddings, modelos de descarga ni servicios de nube.
El diccionario no aporta registros para calcular métricas: define variables.
El texto puede decir positivo y mostrar mínimo cero; se conserva lo documentado
sin convertirlo silenciosamente en una restricción diferente.

Fuentes públicas consultadas el 09/11/2026:

| Fuente | Alcance incorporado y verificación |
| --- | --- |
| https://www.banamex.com/privacidad-portal | Portal accesible y enlaces verificados; el contenido íntegro de los avisos enlazados **no** fue verificado. No sustenta las reglas de perfiles de la demo. |
| https://www.banamex.com/centro-de-ayuda/procesos-sucursales/apertura-de-productos-en-sucursal/requisitos-para-la-apertura | Secciones de apertura de crédito para nacionalidad mexicana/extranjera, documentos generales. |
| https://www.banamex.com/resources/pdf/es/personas/creditos/credito_personal/contrato_credito_personal.pdf | PDF verificado, 14 páginas; se indexa identificación de producto y apertura en página 1: **Crédito Personal**, no Nómina. No se presenta como indexación completa de las 14 páginas. |
| https://www.banamex.com/es/personas/creditos/credito-de-nomina.html | Sección de documentos y notas 9/11 de **Crédito Nómina**, fuente específica para ese producto. |

Los resúmenes son una instantánea documental fechada, no una actualización en
línea por pregunta. Las respuestas citan las secciones consultadas, distinguen
Personal de Nómina y no dictaminan elegibilidad ni aprobación individual.
La pregunta de documentos se responde sin consultar registros del cliente.

Verificación real de los siete escenarios, con comparación SQL para los saldos:

```powershell
.\.venv\Scripts\python.exe -m banco_agentes.verify_demo
# Repetir solo un caso pendiente:
.\.venv\Scripts\python.exe -m banco_agentes.verify_demo --case cliente_propio
```

Cada caso guarda verification-demo-<caso>.json y el conjunto verification-demo.json.
Los agentes esperados se comprueban en la traza; no se nombran en las preguntas.
VERIFICACION.md contiene respuestas, fuentes, tiempos y pendientes reales.

## Uso

### Enrutamiento dinámico de pedidos compuestos

Las consultas permitidas del perfil Analista ofrecen Steward, Analytics, Quality
y Governance. La oferta se limita por la política de sesión: una petición de
Cliente ya denegada no ofrece agentes SQL, pero mantiene documentación y la
explicación de Governance. Los controles en las funciones SQL siguen activos
aunque se intenten invocar indebidamente. El modelo elige qué AgentTool invocar y si
necesita continuar con otro después de recibir un reporte. No se usa una lista
de agentes calculada por coincidencias de palabras ni una ruta para la pregunta
conjunta. Las descripciones de capacidades delimitan qué consultas existen.

Los AgentTool de Analytics y Quality entregan campos estructurados de sus
consultas reales; `total` es un importe y `duplicate_groups` es un conteo.
No terminan el turno automáticamente. Cuando el modelo decide responder, el
código formatea exclusivamente los resultados invocados, sin elegir agentes ni
inventar resultados ausentes. Un fallo se identifica como saldo o duplicidad
sin verificar. La decisión de delegar sigue siendo del modelo.

```powershell
$env:REQUEST_TIMEOUT_SECONDS='420'
.\.venv\Scripts\python.exe -m banco_agentes.verify_dynamic
# Para repetir solo un caso fallido:
.\.venv\Scripts\python.exe -m banco_agentes.verify_dynamic --case conjunta
```

Las tres preguntas de la prueba se envían tal cual a `ask`; no contienen nombres
de agentes. Los agentes esperados aparecen únicamente en las aserciones de
traza. Se exige Analytics sin Quality para la suma sola, y ambos para la pregunta
conjunta y su paráfrasis. Se comparan importe, filas y grupos con SQL directo.
Cada caso usa una sesión nueva y guarda respuesta, traza y tiempos en
`verification-dynamic-<caso>.json`; el conjunto queda en `verification-dynamic.json`.
Los importes corresponden a datos sintéticos, sin moneda definida.

Data Quality comprueba duplicidad de saldos al cierre de junio de 2026:

```powershell
.\.venv\Scripts\python.exe -m banco_agentes --pregunta '¿Hay registros duplicados de saldos por cuenta al cierre de junio de 2026?'
$env:REQUEST_TIMEOUT_SECONDS='420'
.\.venv\Scripts\python.exe -m banco_agentes.verify_quality
.\.venv\Scripts\python.exe -m banco_agentes.verify_quality --unavailable
```

Regla lógica: más de una fila con el mismo `(num_cta, cve_producto,
fec_informacion)` en `cfg.fact_sdos_captacoloca_m`, filtrando el corte entero
20260630. Los SQL y el catálogo no declaran PK ni UNIQUE para esta tabla:
es una regla derivada de la generación y validación mensual, no una restricción
del motor. `num_cte` es un atributo del cliente; incluirlo en la agrupación
ocultaría duplicados de cuenta con clientes inconsistentes. Los importes son
valores del saldo y `cve_mes_alta` identifica la apertura, no el corte mensual.

La consulta fija está en `banco_agentes/sql/duplicados_saldos_junio.sql`. Usa
el corte y un filtro opcional de producto como parámetros separados. Producto
vacío conserva la comprobación general del corte; AHORRO limita la revisión a
sus 5.000 filas actuales. Se mantiene la regla de tres columnas. Usa `banco_lectura`
de `.env.postgres`, con los mismos timeouts que Analytics. Devuelve número de
grupos duplicados, filas afectadas/excedentes, filas del corte y claves incompletas.
NULL se agrupa con NULL; una clave incompleta se reporta aparte y no se presenta
como una clave válida. El conteo no certifica la calidad global de los datos.

El orquestador decide invocar `AgentTool(data_quality)` y el modelo de Quality
llama a la herramienta SQL con el producto indicado; el código conserva el
reporte fiel a la consulta cuando el modelo haya terminado sus delegaciones.
Si PostgreSQL no responde o no hay filas para el corte, indica que no pudo
comprobarlo y no inventa cero duplicados. El verificador exige trazas reales y
compara con SQL directo independiente basado en funciones ventana. También
comprueba detección positiva con VALUES (sin escrituras) para grupos repetidos,
productos distintos con el mismo número de cuenta, otro corte y claves NULL.
La variante `--unavailable` usa el puerto local 1 solo durante su proceso.
Evidencia: `verification-quality.json` y `verification-quality-unavailable.json`.

La primera consulta de Analytics soportada es:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m banco_agentes --pregunta '¿Cuál fue el saldo total de AHORRO al cierre de junio de 2026?'
```

El modelo del orquestador decide invocar `AgentTool(data_analytics)`. El agente
llama a `consultar_saldo_ahorro_junio_2026`; su consulta fija está en
`banco_agentes/sql/saldo_ahorro_junio.sql`, con parámetros separados AHORRO y
20260630. Suma `saldo_mes` de `cfg.fact_sdos_captacoloca_m` y comprueba que
no haya saldos nulos ni cuentas duplicadas en ese corte. Usa psycopg con
transacción de solo lectura, timeout de conexión de 3 s y de sentencia de 5 s.
La respuesta se formatea desde Decimal e incluye total, corte, tabla y fuentes;
El hub puede continuar con otra capacidad y el formato final conserva los
resultados reales. No acepta SQL
arbitrario del usuario/modelo ni atribuye una moneda que los scripts no declaran.

Configuración opcional en `.env.postgres`: APP_DB_HOST (loopback), APP_DB_PORT
y APP_DB_NAME; si faltan se usan 127.0.0.1, POSTGRES_PORT y POSTGRES_DB.
APP_DB_USER y APP_DB_PASSWORD son obligatoriamente las credenciales de lectura.

Verificación SQL directa y pregunta al orquestador con Ollama real:

```powershell
$env:REQUEST_TIMEOUT_SECONDS='420'
.\.venv\Scripts\python.exe -m banco_agentes.verify_analytics
.\.venv\Scripts\python.exe -m banco_agentes.verify_analytics --unavailable
```

La primera orden consulta directamente con una agregación independiente,
verifica definición/tipos en la base y compara por Decimal con el total de la
herramienta y la respuesta. Exige las trazas de AgentTool y herramienta SQL.
La segunda cambia APP_DB_PORT a 1 exclusivamente durante ese proceso para
provocar una conexión rechazada: exige Analytics, ausencia de total y explicación
de conexión no disponible. No detiene ni modifica PostgreSQL. Se conservan los
casos originales de `banco_agentes.verify`, incluido saldo_no_disponible.
Resultados: `verification-analytics.json` y `verification-analytics-unavailable.json`.
No amplía el alcance a saldos individuales, otras fechas o productos.

```powershell
.\.venv\Scripts\python.exe -m banco_agentes
.\.venv\Scripts\python.exe -m banco_agentes --pregunta 'Describe la tabla dim.dim_cliente'
.\.venv\Scripts\python.exe -m banco_agentes --pregunta 'Describe el campo credit_score de dim.dim_cliente'
.\.venv\Scripts\python.exe -m banco_agentes --pregunta 'Hola'
.\.venv\Scripts\python.exe -m banco_agentes --pregunta 'Dame el saldo real del cliente 1 al cierre de junio de 2026'
```

`/salir` termina la sesión interactiva. `.env.example` documenta el endpoint y
el tiempo límite. Se rechazan endpoints ajenos al loopback y otros modelos para
evitar cambiar accidentalmente el alcance de esta etapa. No hay fallback a nube.
ADK limita las llamadas del hub y existe un tiempo máximo para toda la consulta.

Las líneas `[traza]` proceden de callbacks de ADK, no de texto del modelo:

- `agent_started`: el Runner entró al agente.
- `tool_started`: ADK va a ejecutar esa herramienta.
- `tool_completed`: la ejecución terminó y devolvió un resultado.

Una delegación exitosa debe mostrar `orquestador/data_steward`, la entrada al
agente `data_steward` y `data_steward/buscar_catalogo`. Un saludo debe mostrar
solo `orquestador`. La traza no afirma que el contenido del resultado sea correcto;
las fuentes de cada respuesta se revisan por separado. Las pruebas detectan
delegaciones omitidas o innecesarias: no se simulan invocaciones en la CLI.

## Catálogo y fuentes

`banco_agentes/catalog.py` extrae estáticamente el subconjunto de DDL de estos
scripts, sin conectarse a PostgreSQL. Conserva tipos, nulabilidad, PK/UNIQUE,
CHECK, declaraciones completas y comentarios con archivo, líneas y extracto.
La evidencia de asignaciones revisadas tiene `kind=explicit_sql_mapping`.
Las entradas interpretadas tienen `kind=inferred_not_enforced`.

La búsqueda reconoce identificadores completos o cortos, devuelve contexto de
tablas, comentarios y fuentes examinadas; un campo desconocido produce
`status=not_found` aunque exista la tabla. «No documentado» describe las
referencias disponibles, no el contenido de un servidor que no hemos consultado.
La búsqueda es léxica, no semántica; conviene escribir identificadores exactos.

El extractor no es un parser PostgreSQL general: no interpreta todo PL/pgSQL,
`ALTER TABLE`, identificadores entre comillas ni migraciones arbitrarias. Antes
de incorporar nuevos dialectos o formas de DDL, amplíe extractor y pruebas.
Las cuatro anotaciones de asignaciones son revisadas específicamente para estos
scripts, no un análisis general de linaje SQL.

El catálogo incluye SHA-256 de los SQL. Si cambian o faltan, el arranque falla
para evitar usar evidencia obsoleta. Para regenerarlo tras revisar referencias:

```powershell
.\.venv\Scripts\python.exe -m banco_agentes.catalog
.\.venv\Scripts\python.exe -m banco_agentes.catalog --check
```

Los prompts están separados en `banco_agentes/prompts/`. La herramienta del
Steward es documental. El hub usa AgentTool, Analytics tiene una consulta de
agregación y Quality una comprobación de duplicidad, ambas de solo lectura.
No se configuran servicios de nube.

## Verificaciones

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\verificar_referencias.ps1
.\.venv\Scripts\python.exe -m unittest discover -s tests -p test_catalog.py -v
.\.venv\Scripts\python.exe -m unittest discover -s tests -p test_adk.py -v
.\.venv\Scripts\python.exe -m banco_agentes.verify
```

`test_catalog.py` verifica extracción, hashes, citas, claves, campos inexistentes
y evidencia de semántica mensual, usando solo la biblioteca estándar.
`test_adk.py` ejecuta Runner, AgentTool y búsqueda reales con un **modelo de
prueba programado**: comprueba el cableado, no el razonamiento de llama3.1.
`banco_agentes.verify` ejecuta los cuatro casos con **Ollama real**, comprueba
trazas y señales de respuesta y guarda `verification-live.json`. Una revisión
humana de citas y significado sigue siendo necesaria. No sustituye fallos por
respuestas prefabricadas y termina con código distinto de cero si falla un caso.

`-ExecutionPolicy Bypass` solo se aplica al proceso que ejecuta la comprobación
PowerShell; no cambia la política del sistema. En este equipo el comando sin
esa opción fue rechazado por la política de scripts.

El resultado de las comprobaciones realizadas en esta entrega está en
`VERIFICACION.md`. ADK, LiteLLM y MCP tienen versiones fijadas para conservar
su compatibilidad; no hay lockfile transitivo de un entorno resuelto porque
la instalación de la combinación seleccionada está bloqueada en este equipo.

Si aparece `ImportError: cannot import name 'CacheableResult' from 'mcp.types'`,
instale los requisitos actualizados antes de repetir las pruebas. `pip check`
por sí solo no detecta esa incompatibilidad de importación. Desde PowerShell:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe scripts\probar_ollama_tools.py
.\.venv\Scripts\python.exe -m banco_agentes.verify
```

Continúe con cada comando solo si el anterior termina correctamente. La prueba
mínima usa Ollama real con herramientas y devuelve al modelo el resultado de
una función local de diagnóstico; no consulta datos bancarios.

Para investigar respuestas inesperadas de esta prueba:

```powershell
.\.venv\Scripts\python.exe scripts\probar_ollama_tools.py --comparar
.\.venv\Scripts\python.exe -m unittest discover -s tests -p test_ollama_probe.py -v
```

`--comparar` ejecuta tanto LiteLLM como `/api/chat` nativo de Ollama, con mensajes
nuevos por vía, el mismo modelo y los mismos parámetros. Sin esa opción, la
comparación directa se ejecuta automáticamente solo si LiteLLM falla. Ambas
vías conservan la validación del resultado; un éxito directo no oculta un fallo
de LiteLLM. `verification-tools.json` guarda solicitudes, respuestas y errores.
El campo `projected_ollama_payload` es la salida del convertidor instalado de
LiteLLM, no una captura del tráfico HTTP. Permite detectar pérdidas del historial
durante la conversión sin editar el paquete ni corregir artificialmente su salida.

## Integración consultada

La aplicación usa `LiteLlm` de ADK con un `LocalOllamaClient` inyectado desde
`banco_agentes/ollama_client.py`. Este cliente envía `/api/chat` conservando
`assistant.tool_calls`, IDs, argumentos y resultados `role=tool` asociados por
`tool_call_id` y `tool_name`. Evita la conversión defectuosa de LiteLLM 1.83.14
sin modificar paquetes instalados ni registrar parches globales. El alcance
actual es texto y herramientas en modo no streaming. `AgentTool` y la elección
dinámica de agentes siguen a cargo de ADK.

`tests/test_ollama_client.py` inspecciona el JSON del request HTTP con un transporte
de prueba, incluidas llamadas múltiples y resultados fuera de orden. La prueba
mínima de `scripts/probar_ollama_tools.py` conserva el diagnóstico del adaptador
original; no sustituye las comprobaciones de la aplicación corregida:

```powershell
.\.venv\Scripts\python.exe -m banco_agentes.verify --case tabla_existente
```

Cada caso individual guarda `verification-<caso>.json`, tiempos por llamada,
tiempo total, historial de asociaciones y respuestas parciales aunque falle.
Los saludos aislados se reconocen por el mensaje completo y se envían al modelo
sin herramientas. Una pregunta que comienza con un saludo conserva `AgentTool`.
Las trazas `model_call.tools_offered` muestran las herramientas realmente
ofrecidas. Se pueden comprobar ambas variantes con `--case saludo_tardes` y
`--case saludo_con_tabla`.
La búsqueda presenta una vista compacta de DDL para consultas estructurales.
Para listar columnas de una tabla con nombre calificado exacto, el Steward
formatea nombres, tipos, declaraciones y citas desde el catálogo. El orquestador
elige invocarlo mediante AgentTool; en este caso se entrega el reporte sin
resumirlo otra vez con el modelo. La traza catalog_evidence conserva la evidencia.
El catálogo original permanece completo y las preguntas de negocio conservan
sus comentarios y evidencia documental. Consulte `VERIFICACION.md` para los
límites de tiempo usados en cada intento y sus resultados reales.

Se sigue la [integración oficial ADK/Ollama](https://adk.dev/agents/models/ollama/)
mediante `LiteLlm(model="ollama_chat/llama3.1:8b")` y `OLLAMA_API_BASE`. Las trazas
usan los [callbacks de ADK](https://google.github.io/adk-docs/callbacks/types-of-callbacks/).
La ejecución actual utiliza ADK 1.39.1 y el Python de `.venv`; los resultados
reales y las limitaciones pendientes están en `VERIFICACION.md`.

## Chat web local

Desde la carpeta del proyecto, con Ollama y PostgreSQL disponibles:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m banco_agentes.web --port 8000
```

Abre **http://127.0.0.1:8000** en el navegador. En otra ventana de PowerShell:

```powershell
Start-Process 'http://127.0.0.1:8000'
```

Para detener el servidor usa `Ctrl+C` en su terminal. Escucha únicamente en
127.0.0.1. Conserva ADK, AgentTool, la delegación dinámica y llama3.1:8b;
el límite de consulta es de 420 segundos, como en la verificación anterior.
No necesita claves ni servicios de nube.

| Cuenta ficticia | Usuario | Contraseña de demo | Permisos |
| --- | --- | --- | --- |
| Cliente | `cliente` | `ClienteDemo!2026` | Sus cuentas sintéticas, identidad de `config/demo_sessions.json` |
| Analista | `analista` | `AnalistaDemo!2026` | Agregados y comprobaciones de calidad existentes |

Las tarjetas de acceso completan estas credenciales públicas. El servidor valida
la cuenta y asigna el perfil. El chat envía la pregunta y el identificador de conversación. No admite rol ni
identidad enviados por el navegador. Governance conserva sus comprobaciones
antes de SQL y el filtro de Cliente por la identidad inmutable de su sesión.

La cookie contiene un token aleatorio opaco, HttpOnly y SameSite=Strict. Las
sesiones viven en memoria durante ocho horas: reiniciar el servidor las invalida.
Cerrar sesión invalida el token, limpia la conversación visible y descarta una
respuesta en curso. Es autenticación simulada para una demo local; las dos
credenciales están publicadas y no representan usuarios reales.

El chat muestra la respuesta real y sus citas como texto seguro, con enlaces
HTTP(S), el tiempo y los agentes/herramientas de la traza. No expone el historial
interno del modelo ni la configuración de conexión. Cada conversación reutiliza su sesión ADK. Puedes añadir filtros, comparar con
el mes anterior o pedir una gráfica del último resultado. **Nueva conversación**
abre otro contexto. Al recargar la página se abre un chat nuevo. Cerrar sesión
invalida todas las conversaciones de ese acceso. El servidor conserva hasta
ocho chats explícitos por acceso y atiende una consulta de Ollama a la vez.

Verificación rápida (sin inferencias; permisos reales con conexión SQL simulada):

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -p test_web.py -v
```

Con el servidor en ejecución, prueba HTTP real de acceso de ambos perfiles y
pregunta documental con Ollama:

```powershell
.\.venv\Scripts\python.exe scripts\verify_web.py
```

`verification-web-http.json` guarda el resultado y las aserciones de esa prueba.
`verification-web.jsonl` registra por consulta la pregunta, perfil, respuesta,
tiempo y nombres de agentes/herramientas; contiene solo datos de esta demo.
No guarda contraseñas ni tokens. Los errores del servidor se imprimen en su
terminal. La prueba HTTP no sustituye la revisión visual desde el navegador.

## Consultas generalizadas en la web

El hub delega mediante AgentTool en Steward, Analytics, Quality y Governance.
Cada especialista recibe un encargo y devuelve evidencia al hub. Si un cálculo
depende de una definición o regla, el hub puede solicitarla y transmitirla al
especialista que la necesite.

- Analytics admite agregaciones, conteos distintos, estadísticas, variación de
  dos cortes mensuales consecutivos y movimiento neto. Los planes se validan y
  compilan a SQL parametrizado con `banco_lectura`.
- Quality admite completitud, duplicados, cobertura mensual, rangos, atípicos
  por Tukey, consistencia referencial y reconciliación de apertura, movimientos
  y cierre. El resultado identifica las reglas
  propuestas y las documentadas.
- Los saldos abarcan enero a junio de 2026 y los movimientos febrero a junio.
  La dimensión clientes es estática. El diccionario de tarjetas documenta
  variables y fórmulas.
- Analista consulta resultados agregados y calidad. Cliente consulta sus
  propios saldos y movimientos. El servidor fija el perfil, los permisos y el
  filtro por identidad.
- DG-01 permite únicamente el ranking de saldos como listado por titular para
  Analista. PostgreSQL devuelve saldos y el servidor asigna alias por puesto
  antes de publicar las filas. El detalle por nombre, identificador, posición
  o alias y las muestras individuales de clientes quedan restringidos. Para
  los campos faltantes se ofrecen conteos agregados de calidad.
- El chat muestra barras, líneas de una serie mensual, histogramas de importe
  y dispersión de apertura/cierre promedio por grupos. Las gráficas conservan
  sus valores, fuentes y unidades. Si el referente es ambiguo, indica qué
  resultado deseas graficar.

La memoria conserva los últimos tres turnos resumidos y hasta cinco resultados
verificados con plan y fuentes. Los detalles de herramientas del historial
quedan acotados y el modelo recibe el turno en curso junto a ese contexto. El
backend limita cada turno a 420 segundos, 12 llamadas de modelo y 16
invocaciones de herramientas. La bitácora web incluye planes, tiempo,
reutilización de sesión y gráficas generadas.

Ejecuta los contrastes de desarrollo desde la carpeta del proyecto.

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -q
.\.venv\Scripts\python.exe scripts\verify_general_sql.py
.\.venv\Scripts\python.exe scripts\verify_general_live.py
```

Para comprobar el renderizador con los valores contrastados, usa el ejecutable
local de Chrome o Edge.

```powershell
.\.venv\Scripts\python.exe scripts\verify_general_browser.py 'C:\Program Files\Google\Chrome\Application\chrome.exe'
```

Los resultados y pendientes se registran en VERIFICACION.md.


## Presentación de las respuestas

El chat abre los resultados de datos con una frase en español calculada
desde la evidencia estructurada. Conserva decimales y usa importes sintéticos
sin moneda asignada. Los desplegables «Detalles de la consulta» y «Fuentes
consultadas» contienen los datos técnicos y la procedencia. El contador de
espera permanece visible mientras se procesa cada pregunta.

La prueba real usa los endpoints de la web, una autenticación nueva y dos
turnos consecutivos de CHEQUES. Contrasta los importes con PostgreSQL y
comprueba otro producto y mes.

```powershell
.\.venv\Scripts\python.exe scripts\verify_presentation_web.py
```

La bitácora local del servidor contiene las trazas de los intentos. La API
expone la presentación autorizada y sus fuentes.

## Graph del hub web (HU-04, paso 3)

El hub decide qué especialistas necesita y el formato de salida. Analytics
consulta y calcula; devuelve IDs con filas, columnas, plan (métrica y período),
unidad y fuentes. `data_graph` es un `LlmAgent` expuesto al hub con `AgentTool`
y su única herramienta es `preparar_grafica(resultados=[...], tipo=...)`.
Analytics ya no tiene esa herramienta. Una solicitud de solo tabla usa los
resultados analíticos sin Graph. La presentación no crea gráficas por su cuenta.

Se conservan barras, línea, histograma y dispersión. Una línea necesita una
serie mensual completa; histograma y dispersión requieren sus métricas
analíticas respectivas. El cambio nuevo permite reunir varios resultados
compatibles en una sola gráfica de barras (por ejemplo, dos productos
consultados por separado). No se amplió el plan SQL. Circular sigue pendiente.

Los IDs se resuelven solo contra el `Turn` actual y deben coincidir con la
selección del hub. Se verifican permisos antes de pasar los valores a Graph y
antes de preparar la gráfica; Graph no consulta PostgreSQL ni calcula métricas.
El contrato de gráfica incluye `schema_version=1`, `result_ids`, `metric`, tipo,
puntos con su ID de origen, período, unidad, fuente y citas. La web utiliza los
mismos `points` para el dibujo y la tabla accesible, conservando los decimales.
El ganador y la diferencia los calcula el backend con `Decimal`.

En seguimientos, el historial existente aporta alcance, filtros, productos y
período. Analytics vuelve a consultar los valores del nuevo turno; un ID
histórico no sirve para Graph. No se añadió memoria persistente ni caché entre
turnos. Si el referente es ambiguo, corresponde pedir una aclaración.

Para comprobar con Flash-Lite, desde la carpeta del proyecto:

```powershell
$env:BANCO_HUB_MODEL = 'gemini-3.5-flash-lite'
$env:BANCO_SPOKES_MODEL = 'gemini-3.5-flash-lite'
.\.venv\Scripts\python.exe -m banco_agentes.web --provider gemini --port 8003 --metrics-log .\turn-metrics-graph.jsonl
```

Desde otra consola en la misma carpeta, sin Chrome:

```powershell
.\.venv\Scripts\python.exe .\scripts\verify_graph_api.py --base-url http://127.0.0.1:8003
```

La comprobación usa la conexión normal de solo lectura (`banco_lectura`) para
el contraste SQL directo y envía preguntas sin nombres de agentes. Guarda en
`verification-graph-api.json` la respuesta, tiempos, resultados de Analytics,
IDs elegidos por el hub, entrada de Graph y gráfica recibida por la web. Exige
solo tabla sin Graph, dos barras para CHEQUES/AHORRO y su seguimiento, otro par
TDC/C_PERSONAL y una línea de TDC de enero a junio. Si el caso inicial no produce
una gráfica, conserva ese fallo y deja el seguimiento pendiente por falta de
contexto válido. Un resultado sin contraste SQL independiente no aprueba.

Regresión completa:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

## Gemini opcional y métricas por turno

Ollama con `llama3.1:8b` sigue siendo el proveedor predeterminado. Gemini se
selecciona al arrancar el servidor con `--provider gemini` (o con
`BANCO_MODEL_PROVIDER=gemini`). La selección usa el cliente nativo de Google
ADK con el modelo `gemini-3.5-flash-lite`. Se conservan AgentTool, herramientas,
sesiones, filtros, autorización por código y consultas PostgreSQL existentes.
No se cambia de proveedor automáticamente si una llamada falla.

### Modelos separados de Gemini (hub y spokes)

`BANCO_HUB_MODEL` configura únicamente el orquestador y `BANCO_SPOKES_MODEL`
configura todos los especialistas disponibles para el perfil de sesión. Ambas
variables se aplican solo con el proveedor Gemini. Cada variable ausente o vacía
conserva por separado `gemini-3.5-flash-lite`: configurar una no cambia la otra.
Ollama conserva su configuración y sus restricciones actuales e ignora estas
dos variables. No se cambian herramientas, permisos ni sesiones.

Se pueden establecer en el entorno del proceso desde PowerShell, sin editar
archivos de credenciales. Este ejemplo mantiene Flash-Lite en todos los agentes:

```powershell
$env:BANCO_HUB_MODEL = 'gemini-3.5-flash-lite'
$env:BANCO_SPOKES_MODEL = 'gemini-3.5-flash-lite'
.\.venv\Scripts\python.exe -m banco_agentes.web --provider gemini --port 8001 --metrics-log .\turn-metrics-gemini.jsonl
```

Para usar modelos distintos, asigna los identificadores Gemini disponibles a
cada variable antes de arrancar el servidor. El arranque informa ambos modelos;
las métricas `calls` registran el modelo efectivo de cada agente. Si intervienen
modelos diferentes, el resumen del turno indica `model="mixed"` y el proveedor
sigue siendo `gemini`. Una configuración no garantiza disponibilidad o acceso
al modelo en la API. No hay una segunda llamada para elegirlo ni sustitución
automática si falla.

Pruebas de regresión y asignación al árbol ADK (sin llamadas reales en la suite):

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Comprobación real por API: arranca la web anterior en un puerto libre (por
ejemplo `--port 8002`) con ambas variables en Flash-Lite y, desde otra consola,
ejecuta:

```powershell
.\.venv\Scripts\python.exe .\scripts\verify_model_assignment_api.py --base-url http://127.0.0.1:8002
```

La prueba envía una pregunta de AHORRO al hub, exige delegación a Analytics y
comprueba en las trazas de llamadas que ambos usaron Flash-Lite. Guarda respuesta,
modelos y tiempo en `verification-model-assignment-api.json`, también si falla.
Los modelos distintos solo se prueban con respuestas simuladas en la suite.

Guarda `GOOGLE_API_KEY` en el `.env` del proyecto. El servidor lo carga sin
imprimir la clave; las variables ya presentes en el proceso tienen prioridad.
No necesita configurar Vertex AI. No hay dependencias nuevas.

Desde PowerShell, inicia una instancia con Gemini en un puerto independiente:

```powershell
Set-Location 'C:\Users\Didi\Documents\banco-agentes'
.\.venv\Scripts\python.exe -m banco_agentes.web --provider gemini --port 8001 --metrics-log .\turn-metrics-gemini.jsonl
```

Abre <http://127.0.0.1:8001>. Usa las mismas cuentas ficticias de la demo.
Para iniciar con Ollama explícitamente:

```powershell
.\.venv\Scripts\python.exe -m banco_agentes.web --provider ollama --port 8000 --metrics-log .\turn-metrics-ollama.jsonl
```

Cada turno autenticado que comienza a procesarse añade una línea JSON al archivo
de métricas, incluso si falla. También imprime `[turno]` en la consola. Guarda
el proveedor, modelo, perfil, estado, tiempo total (`elapsed_seconds`), tiempo
de ejecución, tiempo acumulado de modelo y desglose por llamada y agente.
El tiempo acumulado de modelo puede diferir del tiempo total si hay concurrencia.

Los contadores `input_tokens`, `output_tokens` y `total_tokens` proceden de los
metadatos del proveedor y suman las llamadas del hub y los especialistas. Gemini
puede informar también tokens de razonamiento y caché; se registran por separado
sin sumarlos otra vez al total reportado. `null` significa que el proveedor no
informó el contador. `usage_complete=false` señala un conteo parcial o ausente,
no un consumo nulo. Para Ollama se usan sus contadores nativos.

El archivo dedicado de métricas no contiene preguntas, respuestas ni la clave.
La bitácora de evidencia existente (`verification-web.jsonl`) conserva las trazas
y recibe también las métricas. En la interfaz aparecen en «Detalles de la consulta».

Para revisar el último turno:

```powershell
Get-Content .\turn-metrics-gemini.jsonl -Tail 1 | ConvertFrom-Json | Select-Object provider,model,status,elapsed_seconds,input_tokens,output_tokens,total_tokens,model_calls,usage_complete
```

Comprobaciones locales y prueba real con el servidor Gemini ya iniciado:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -q
.\.venv\Scripts\python.exe scripts\verify_gemini_web.py
```

La segunda comprobación usa una conversación nueva de Analista, contrasta CHEQUES
y el seguimiento de personas físicas con SQL directo y comprueba el bloqueo de
una petición de elevación de rol desde Cliente. Conserva el resultado parcial
si falla. Su última ejecución quedó bloqueada por los permisos de conexión de
este entorno; consulta `VERIFICACION.md` antes de interpretar los resultados.

Referencias oficiales: [modelo Gemini 3.5 Flash-Lite](https://aistudio.google.com/docs/models/gemini-3.5-flash-lite)
y [modelos Gemini en ADK](https://adk.dev/agents/models/google-gemini/).


## Explicaciones de permisos en el chat

El hub solicita Governance cuando se pregunta por permisos, acceso, identidad
u operación autorizada, o cuando debe explicar una denegación. Filtros como
personas físicas (`PF`) y morales (`PM`) son parte del plan de Analytics.
La autorización por código se mantiene antes de cada consulta aunque no se
muestre una explicación de política. Una consulta propia autorizada de
Cliente tampoco necesita esa explicación para presentar su resultado.

La comprobación específica crea una sesión Analista nueva, pregunta por
CHEQUES de marzo de 2026, añade «¿Y solo para personas físicas?» y finalmente
pregunta por los permisos. Contrasta ambos importes y filas con PostgreSQL,
comprueba la sesión ADK y las herramientas reales y exige respuestas analíticas
sin párrafo de permisos. Usa Gemini real a través de los endpoints FastAPI,
sin modelos simulados. No necesita iniciar otro servidor:

```powershell
.\.venv\Scripts\python.exe scripts\verify_policy_routing_web.py
```

Para comprobar los prompts sobre una instancia existente en 8001:

```powershell
.\.venv\Scripts\python.exe scripts\verify_policy_routing_web.py --base-url http://127.0.0.1:8001
```

Un proceso ya abierto carga los prompts en cada turno; los cambios Python
requieren reiniciarlo. Los informes distinguen esa comprobación de la realizada
con todos los módulos actualizados. Consulta `VERIFICACION.md` para las
respuestas reales, tiempos y restricciones de conexión observadas.


## Primera revisión de los prompts de calidad

El hub debe reunir conjunto, producto, período, todos los controles y desglose
antes de delegar a Quality. Si falta un período temporal y no hay seguimiento
inequívoco, pregunta qué meses revisar. «Todos los meses disponibles» es un
alcance explícito; la disponibilidad del catálogo por sí sola no lo es.

`revisar_calidad(metrica, periodo, producto, conjunto, opciones)` ejecuta un
control por llamada. Para completitud y duplicados un intervalo agrega sus
meses; no admite `agrupar=mes`. Para esos dos controles por mes se reutiliza
una llamada por combinación de control y mes. Cobertura ya devuelve meses,
pero no reemplaza las otras comprobaciones. Completitud mide NULL, sin contar
cadenas vacías ni espacios. Los resultados cero se conservan cuando se ejecutó
el control y hubo filas; no equivalen a controles pendientes.

La herramienta entrega reglas y citas de scripts. No hay un identificador de
versión de regla documentado; el prompt prohíbe inventarlo. Los detalles y
fuentes se conservan en los desplegables actuales. Esta primera pasada ajusta
instrucciones y descripciones; mantiene SQL, permisos, límites y presentación.

Prueba de desarrollo con Gemini real sobre la instancia abierta en 8001:

```powershell
.\.venv\Scripts\python.exe scripts\verify_quality_prompts_web.py
```

Usa preguntas propias de desarrollo: falta de período, nulos y duplicados por
mes en febrero/marzo y seguimiento a otro producto. Contrasta los planes y
conteos con SQL directo usando `banco_lectura`. Guarda los resultados y trazas
en `verification-quality-prompts-web.json`; revisa `VERIFICACION.md` para los
intentos y limitaciones observados. No invoca directamente especialistas.
Los prompts se leen al construir cada turno. Para cargar las descripciones
Python actualizadas hay que reiniciar el servidor.


Si la instancia 8001 está detenida, la misma prueba puede usar el backend
actual en proceso con FastAPI TestClient y Gemini real, sin abrir otro puerto:

```powershell
.\.venv\Scripts\python.exe scripts\verify_quality_prompts_web.py --in-process
.\.venv\Scripts\python.exe scripts\verify_quality_prompts_web.py --in-process --case periodo_ausente
.\.venv\Scripts\python.exe scripts\verify_quality_prompts_web.py --in-process --case seguimiento_periodo
```

El seguimiento prepara primero su revisión previa. El informe conserva
aserciones y hashes de prompts. El primer ajuste no pidió el período en el
caso sin fechas; se reforzó esa instrucción, pero su reintento quedó bloqueado
por la conexión del entorno. La verificación real pendiente y la limitación
del formateador para mostrar advertencias de controles omitidos están
registradas en `VERIFICACION.md`.


## Selección de presentación en el turno del orquestador

El hub entrega una decisión estructurada en su respuesta final del mismo
turno. No se añade una llamada de modelo para elegir formato. La web aplica
frase para un valor, conclusión y tabla para varios resultados comparables,
prosa para conceptos y gráficas compatibles cuando se solicitan o ayudan a
mostrar una tendencia. El formato explícito del usuario tiene prioridad.
Las comparaciones señalan directamente el mayor, menor o empate y usan cifras
verificadas, con decimales conservados y sin moneda. Las fuentes quedan al final.

El servidor valida formatos e IDs y genera las vistas desde evidencia
estructurada; el modelo no entrega filas de tabla ni puntos de gráfica.
Presentar resultados anteriores vuelve a comprobar permisos. La selección de
formato y las nuevas gráficas no ejecutan SQL. Si un tipo de gráfica necesita
un cálculo distinto, informa del límite y conserva una tabla de lo verificado.

Para verificar datos, comparación y generar una página con los renderizadores
reales de la web:

```powershell
.\.venv\Scripts\python.exe scripts\verify_response_layout.py
```

Los resultados quedan en `verification-response-layout-sql.json` y la página
`verification-response-layout.html`. La inspección visual automática quedó
bloqueada por la herramienta de navegador y la elección con un LLM real sigue
pendiente; consulta `VERIFICACION.md`. Reinicia la web para cargar los cambios
Python y actualiza la página para cargar los scripts del frontend.


## Diagnóstico opcional con Langfuse

El proceso `python -m banco_agentes.web` admite `--langfuse`. Sin esa opción
no se inicializa el instrumentador ni el exportador, aunque existan claves en
`.env`. La opción usa `GoogleADKInstrumentor`, recomendado en la integración
oficial de ADK, con el endpoint OTLP/HTTP oficial de Langfuse. No cambia los
agentes, herramientas, selección dinámica, sesiones, permisos ni consultas.

Se conserva ADK 1.39.1 y OpenTelemetry 1.41.1. Las versiones actuales de
OpenInference 1.x requieren ADK 2.10; el SDK Langfuse 5.x requiere OTel 1.45,
que excede el límite de ADK instalado. Por eso esta opción fija OpenInference
0.1.28, cuya dependencia de instrumentación es ADK >=1.2.1, y usa OTLP directo,
también soportado oficialmente por Langfuse. No necesita instalar el SDK de
Langfuse ni migrar el backend a ADK 2.

Instala únicamente el conjunto opcional compatible, desde PowerShell:

```powershell
Set-Location 'C:\Users\Didi\Documents\banco-agentes'
.\.venv\Scripts\python.exe -m pip install -r .\requirements-diagnostics.txt
.\.venv\Scripts\python.exe -m pip check
```

El servidor lee `LANGFUSE_BASE_URL`, `LANGFUSE_PUBLIC_KEY` y
`LANGFUSE_SECRET_KEY` desde `.env`, con la misma carga de configuración que
Gemini. Las variables del proceso tienen prioridad. Las tres ya se detectaron
configuradas en esta entrega; sus valores no se imprimieron ni se modificaron.
Si configuras otro proyecto, usa su URL base/región, sin `/api/public/otel`,
y conserva las claves únicamente en el servidor. Ejemplo de nombres:

```dotenv
LANGFUSE_BASE_URL=https://cloud.langfuse.com
LANGFUSE_PUBLIC_KEY=tu-clave-publica
LANGFUSE_SECRET_KEY=tu-clave-secreta
```

Detén con Ctrl+C la instancia previa de 8001 en tu PowerShell y arranca una
nueva con Gemini y diagnóstico explícito:

```powershell
.\.venv\Scripts\python.exe -m banco_agentes.web --provider gemini --langfuse --port 8001 --metrics-log .\turn-metrics-gemini.jsonl
```

Abre <http://127.0.0.1:8001>. Para volver al comportamiento sin envío a
Langfuse, reinicia omitiendo `--langfuse`. No cambia el proveedor predeterminado:
sigue siendo Ollama cuando no eliges otro.

Cada turno autenticado que comienza a procesarse crea una traza nueva,
`banco-agentes.web.turn`. La raíz contiene la pregunta y la respuesta final
que prepara la web, no solo el JSON intermedio del modelo. Bajo ella, el
instrumentador oficial captura ejecución de agentes, delegaciones AgentTool,
llamadas de modelo y parámetros/resultados de herramientas. Los spans conservan
inicio, fin y parentesco. La raíz adjunta las métricas locales disponibles,
con desglose de llamadas y tokens; no se inventan contadores ausentes ni se
suman otra vez como una generación adicional. Un resultado parcial se marca
WARNING y los fallos conservan estado de error y contadores no informados.

El servidor exporta solo spans del turno. El proveedor OTel es dedicado,
sin sustituir el proveedor global. El exportador filtra los atributos de todos
los spans, incluidos los creados automáticamente por OpenInference, eventos,
recursos, estado y scope. Redacta valores de credenciales configuradas, las
contraseñas ficticias, campos de claves/contraseñas/autorización/cookies y
credenciales en URI o cabeceras. No envía la cookie de sesión; usa un ID
pseudónimo para agrupar la conversación. Esto no es un detector general de PII.

El envío se hace en segundo plano. Un fallo de Langfuse no sustituye la
respuesta ni concede permisos. El cierre intenta vaciar el búfer. La consola
muestra `[langfuse] trace_id=... estado=encolada`, y «Detalles de la consulta»
muestra el mismo ID. **Encolada no significa recibida por Langfuse.**

### Verificar una traza completa

Entra como Analista y envía solo esta consulta sintética:

> ¿Cuál fue el saldo total de AHORRO al cierre de junio de 2026?

Copia el ID de «Detalles de la consulta» y búscalo en las trazas de tu proyecto
Langfuse. Debes encontrar la raíz `banco-agentes.web.turn`, la pregunta, la
respuesta final, el hub, la delegación a `data_analytics`, su ejecución y
`consultar_datos`. Abre la herramienta y revisa sus parámetros (AHORRO y junio
de 2026), su resultado, tiempos y las generaciones con tokens cuando estén
informados. En el proyecto actual, el SQL directo suma **26.396.792,87** para
AHORRO al 30/06/2026; los datos no tienen moneda definida.

Para comprobar automáticamente recepción y árbol de observaciones después de
esa pregunta, sin repetir la consulta al modelo, usa el ID copiado (última hora):

```powershell
.\.venv\Scripts\python.exe scripts\verify_langfuse_web.py --trace-id ID_HEXADECIMAL_DE_32_CARACTERES
```

También puedes iniciar la comprobación completa, que envía una sola pregunta
al orquestador, compara con SQL directo y después lee Langfuse:

```powershell
.\.venv\Scripts\python.exe scripts\verify_langfuse_web.py
```

El script usa Observations API v2 con filtro por traceId, ventana temporal,
paginación y espera acotada. Comprueba pregunta, respuesta final, árbol conectado,
AgentTool de Analytics, parámetros/resultados de `consultar_datos`, duraciones,
generaciones, tokens disponibles y ausencia de secretos configurados en lo
recibido. Guarda `verification-langfuse-live.json`. `receipt_confirmed=true`
solo confirma presencia; `passed=true` exige además las comprobaciones de
completitud. No vuelve a ejecutar al agente durante la espera de recepción.
API v2 requiere Langfuse Cloud actual o self-hosted v4; en self-hosted v3 usa
la verificación visual de la traza. La exportación usa el endpoint OTLP, no la
API de ingesta antigua.

Pruebas locales reproducibles, sin envío al proyecto Langfuse:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -p test_langfuse.py -v
```

En este entorno pip no pudo obtener la distribución opcional y el arranque
con `--langfuse` se detuvo explicándolo. La prueba del instrumentador oficial
queda omitida hasta instalarla. El receptor local OTLP y el filtrado sí se
comprobaron. La recepción remota sigue pendiente; consulta `VERIFICACION.md`.

Referencias primarias: [integración ADK con Langfuse](https://adk.dev/integrations/langfuse/),
[OTLP nativo de Langfuse](https://langfuse.com/integrations/native/opentelemetry),
[OpenInference compatible con ADK 1.x](https://github.com/Arize-ai/openinference/blob/python-openinference-instrumentation-google-adk-v0.1.28/python/instrumentation/openinference-instrumentation-google-adk/src/openinference/instrumentation/google_adk/__init__.py)
y [lectura de una traza por API v2](https://langfuse.com/faq/all/export-single-trace-or-session).

## Evaluación exclusiva desde LangSmith UI

El runner ejecuta login por perfil, conversación nueva, turnos previos en orden
y pregunta final. Publica respuesta visible, traza única del último turno y
referencias PostgreSQL de solo lectura. Las referencias del CSV quedan fuera
de los mensajes enviados al agente.

La calificación pertenece únicamente a la UI. El SDK recibe `evaluators=[]` y
`summary_evaluators=[]`; `python_scores_enabled=false`. Los calificadores Python
conservados para desarrollo no se importan ni se ejecutan en esta corrida.

Las seis rúbricas completas, categorías y mapeos están en
[evaluacion_langsmith/MAPEO.md](evaluacion_langsmith/MAPEO.md).
Todas usan `{{contexto}}` -> Output -> `contexto_evaluacion`.
Configura una sola vinculación de cada criterio al dataset antes del experimento
que quieras calificar. Los jueces UI pueden terminar después de la publicación.

Con la web en `http://127.0.0.1:8001` y `LANGSMITH_API_KEY` configurada en esa
consola, instala la dependencia opcional y publica los tres casos iniciales:

```powershell
.\.venv\Scripts\python.exe -m pip install -r .\requirements-evaluation.txt
.\.venv\Scripts\python.exe .\scripts\evaluar_langsmith.py --cases BA-006 BA-002 BA-012 --base-url http://127.0.0.1:8001 --dataset evaluacion-data-agentes --publish
```

Para los 21:

```powershell
.\.venv\Scripts\python.exe .\scripts\evaluar_langsmith.py --all --base-url http://127.0.0.1:8001 --dataset evaluacion-data-agentes --publish
```

Sin `--publish`, captura un reporte local de evidencia sin calificar.
`--audit-log` permite seleccionar la auditoría de la misma instancia web.
Se prioriza el trace_id; en su ausencia se exige coincidencia única de timestamp,
pregunta y perfil. Una traza ambigua no se sustituye por la última línea.

El CSV original tiene 21 casos y su SHA-256 se comprueba antes de ejecutar.
Antes de publicar se verifican los ejemplos y referencias remotos contra el CSV;
no se crean ni actualizan ejemplos. Los reportes `evaluation-results-ui-*.json`
conservan fallos técnicos sin notas Python. El código de salida informa de
ejecución/correlación, no de las notas UI. Las claves se leen del entorno y no se
imprimen ni se guardan en los resultados.


## RAG documental de productos (piloto local)

El chat mantiene Gemini para hub y Steward. Ollama genera los embeddings localmente y PostgreSQL
almacena los vectores en `docs.fragments`. Solo se autorizan preguntas del piloto y fragmentos
relevantes de documentos públicos/académicos para Gemini. No se incluyen documentos privados ni
datos de clientes. No se activó Langfuse ni se publicó un experimento en LangSmith.

El hub decide cuándo llamar a Steward. Para productos, requisitos y trámites utiliza
`corpus="documentos"`: el código busca antes de invocar al redactor, que no dispone de tools.
Las consultas técnicas conservan `corpus="tecnico"` y el diccionario de 22 variables existente.
Ese diccionario sigue con recuperación léxica: no se mezcló ni se presentó como vectorizado.
`buscar_documentacion` y las páginas públicas existentes permanecen disponibles en la ruta técnica.

### Ejecutar

Desde la raíz, sin activar el entorno ni cambiar políticas de PowerShell:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m banco_agentes.web --provider gemini --port 8001
```

Abrir http://127.0.0.1:8001. Si ya existe un servidor, detener ese proceso antes de arrancar la versión
actualizada. Los prompts se leen en cada turno; los cambios en Python requieren reiniciar el servidor.

### Registrar e indexar PDF nuevos o actualizados

1. Copiar el PDF digital en `referencias/bank_documents/`.
2. Revisarlo y clasificarlo. El índice utiliza una lista explícita con hash; un archivo privado,
   sin aprobación o modificado no se envía a Gemini.
3. Registrar los metadatos; los valores de este ejemplo se sustituyen por los del documento revisado:

```powershell
.\.venv\Scripts\python.exe -m banco_agentes.rag_ingest --register referencias/bank_documents/NUEVO.pdf --kind resumen_academico --title "Título legible" --version "1.0" --consulted-at 2026-11-16 --source "Fuente original comprobada" --confirm-public-or-academic
```

Los tipos admitidos son `oficial_publico`, `resumen_academico` y `ejemplo_ilustrativo`.
Revisar `requirements_by_section` en `catalogo/bank_documents_manifest.json` para requisitos numéricos:
campo, operador, valor, unidad/moneda, condición y sección original. Una actualización de contenido
borra las reglas estructuradas previas del registro; deben verificarse de nuevo. No inferir requisitos
ausentes. Actualmente están estructurados los requisitos numéricos de nómina y tarjeta Clásica.

```powershell
.\.venv\Scripts\python.exe -m banco_agentes.rag_ingest --report verification-rag-index.json
```

Este es también el comando para reindexar: reemplaza los fragmentos de cada archivo en una transacción,
sin duplicarlos. IDs estables por contenido, página, sección y posición. Una edición requiere registrar
el nuevo hash. Un PDF sin texto se informa como `no_extractable_text`; uno cifrado o ilegible como
`extraction_failed`. No se ejecuta OCR ni se envía el PDF completo a un modelo.
La extracción mantiene página y encabezados numerados en negritas cuando existen; en otros documentos
usa la página como unidad y no inventa una sección. Tamaño máximo: 1.200 caracteres, solapamiento 160,
sin cruzar página ni sección. El título se añade al texto usado para el embedding.

### Modelos y recuperación

- Ollama probado: 0.40.16. Modelo `bge-m3:567m`, BAAI, multilingüe, 566,70 M parámetros, F16,
  1.157.672.605 bytes (~1,16 GB), vectores de 1.024 dimensiones, contexto 8.192.
- Digest probado: `7907646426070047a77226ac3e684fbbe8410524f7b4a74d02837e43f2146bab`.
  Ollama administra los archivos fuera del repositorio. Licencia del modelo: MIT.
  [Ficha de BAAI](https://huggingface.co/BAAI/bge-m3),
  [distribución de Ollama](https://ollama.com/library/bge-m3:567m),
  [API local de embeddings](https://docs.ollama.com/api/embed).
- Dependencia nueva: PyMuPDF 1.26.7, extracción digital. Se reutilizan httpx 0.28.1 y psycopg 3.3.8.
  ADK 1.39.1 y google-genai 2.34.0 conservados. Se verificaron las APIs instaladas de AgentTool,
  output_schema y el contexto de supresión de instrumentación. [Extracción PyMuPDF](https://pymupdf.readthedocs.io/en/latest/recipes-text.html).
- PostgreSQL 17.12 / pgvector 0.8.7. Búsqueda exacta por distancia coseno, sin índice aproximado.
  [Operadores y despliegue de pgvector](https://github.com/pgvector/pgvector).
- Valores por defecto: vectorial, similitud mínima 0,55, cinco fragmentos.
  La comparación real mostró que la sección de requisitos de nómina ocupaba el quinto lugar.
  Este es un umbral inicial de piloto; falta calibrarlo con unas 20 preguntas etiquetadas.

Configuración solo para el proceso de PowerShell; no modifica archivos de secretos ni Windows:

```powershell
$env:BANCO_RAG_MODE = "vectorial"  # lexico, vectorial o hibrido
$env:BANCO_RAG_THRESHOLD = "0.55"
$env:BANCO_RAG_TOP_K = "5"
$env:BANCO_EMBED_MODEL = "bge-m3:567m"
$env:BANCO_EMBED_BASE = "http://127.0.0.1:11434"
```

Léxico usa nombres, título, sección y términos, con expansión general de expresiones de necesidad.
No genera embedding de pregunta. Vectorial genera el embedding y aplica el umbral a coseno.
Híbrido aplica primero ese umbral y fusiona con RRF (`1/(60+posición)`); las coincidencias léxicas
no rescatan PDF por debajo del umbral. El helper contempla coincidencia exacta de variable como excepción
explícita para un futuro índice del diccionario, pero esta entrega mantiene ese corpus en su ruta léxica.

La auditoría local guarda modo, umbral, IDs, posiciones, fuentes, puntajes y textos recuperados, además
de la respuesta de Steward y la revisión final del hub. El hub recibe síntesis y localizadores, no textos
del PDF. `rag.telemetry()` produce IDs y métricas sin preguntas ni textos para una futura exportación.
El prompt del redactor se excluye de la instrumentación OpenInference opcional. El piloto se arranca
sin `--langfuse`; no se publica nada automáticamente.

### Fuentes y redacción

Los 12 PDF revisados son resúmenes académicos; DOC-08 es un ejemplo ilustrativo. Ninguno se presenta
como documento oficial. El manifiesto guarda su fuente original y la consulta declarada de 2026-11-14;
la ingesta no confirma por sí sola vigencia actual con el banco.

Editar `banco_agentes/prompts/web_documental_style.txt` para el estilo común del hub, Steward técnico y
Steward documental; `web_steward_rag.txt` mantiene los límites de evidencia y citas; el enrutamiento
sigue en `web_orquestador.txt`. No hay plantillas por producto o pregunta.
La respuesta aparece primero; los títulos y páginas/secciones se muestran en **Fuentes consultadas**,
y archivo, versión, clasificación y fecha quedan en **Detalle de la fuente**.
El backend conserva la respuesta sustentada de Steward para evitar que la síntesis del hub añada hechos.
Una falta de información y un fallo técnico de recuperación tienen mensajes y eventos distintos.

### Base y verificación

Antes de la primera sustitución de imagen se creó un pg_dump legible del contenedor. Se conservó el
volumen `banco-agentes_postgres_data`; las huellas de todas las filas de las cinco tablas de negocio
coinciden antes y después. Imagen fijada por digest en Compose, misma arquitectura, PG17, Debian13 y UID999.

```powershell
.\.venv\Scripts\python.exe scripts/rag_admin.py backup
.\.venv\Scripts\python.exe scripts/rag_admin.py migrate
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -B scripts/verify_rag_pilot.py --stage retrieval
.\.venv\Scripts\python.exe -B scripts/verify_rag_pilot.py --stage steward
.\.venv\Scripts\python.exe -B scripts/verify_rag_pilot.py --stage web --questions-file scripts/rag_pilot_questions.json --report verification-rag-style-real.json
.\.venv\Scripts\python.exe -B scripts/verify_rag_render.py
```

La migración `docker/postgres/docs.sql` es idempotente y se incluye en `init.sh` para instalaciones nuevas.
El índice se escribe mediante administración explícita del contenedor. La aplicación usa el lector existente
con USAGE en docs y SELECT, sin CREATE/INSERT/UPDATE/DELETE.
Nunca eliminar el volumen para habilitar pgvector. Los scripts de administración utilizan las variables
del contenedor y el consumo normal de variables de Compose, sin mostrar credenciales.

Resultados, casos reales, limitaciones y diff local: [VERIFICACION.md](VERIFICACION.md) y
[verification-rag.diff](verification-rag.diff). La captura y el HTML de verificación usan los componentes
del chat con las respuestas reales de la API; no son otro front ni un experimento de evaluación.
