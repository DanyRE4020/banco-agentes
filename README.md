# Banca Inteligente

Prototipo académico del reto de arquitectura bancaria. Un chat en español permite consultar una base bancaria sintética, revisar documentación de referencia y convertir resultados verificados en gráficas e informes. El portal, la base, las cuentas de prueba y el índice documental se ejecutan en la computadora del evaluador.

| Perfil | Qué puede hacer |
| --- | --- |
| **Cliente** | Consultar sus propias cuentas, saldos y compras de tarjeta, agrupar períodos y graficar resultados propios. Consultar requisitos y revisar el inventario de adjuntos ficticios. |
| **Analista** | Consultar agregados, cierres y evolución, revisar reglas de calidad, usar el catálogo técnico, graficar y exportar PDF a partir de la evidencia autorizada de la conversación. Las vistas individuales autorizadas aplican DG‑01, enmascaramiento y auditoría. |

Los saldos cubren **enero a junio de 2026** y los movimientos **febrero a junio de 2026**. Los importes sintéticos pueden cambiar al crear otro volumen. Los conteos, el esquema y las ventanas de datos son reproducibles.

## 1. Qué instalar

| Requisito | Uso | Descarga oficial |
| --- | --- | --- |
| Git | Clonar el proyecto y comprobar el commit probado. | [Git](https://git-scm.com/downloads/) |
| Python 3.12 o 3.13 con `pip` y `venv` | Ejecutar el portal y las pruebas. Probado con Python 3.12.15 y 3.13.5. En Windows basta el último instalador disponible de cualquiera de las dos versiones. | [Python](https://www.python.org/downloads/) |
| Docker con Compose y contenedores Linux | Ejecutar PostgreSQL 17 con pgvector 0.8.7. Compose elige la imagen fijada en el repositorio. | [Docker Desktop](https://docs.docker.com/desktop/) · [Docker Compose](https://docs.docker.com/compose/) |
| Ollama local | Generar los embeddings del índice documental con `bge-m3:567m`. | [Ollama](https://ollama.com/download) |
| Navegador actual | Abrir el portal en loopback. | [Firefox](https://www.mozilla.org/firefox/new/) · [Chrome](https://www.google.com/chrome/) |
| **Clave propia de Gemini (obligatoria)** | El chat y la lectura de adjuntos usan Gemini por API. **Cada evaluador debe crear y usar su propia clave**; el repositorio no incluye ninguna. Se crea gratis con una cuenta de Google. | [Google AI Studio](https://aistudio.google.com/apikey) |

En Windows, instala Docker Desktop con el backend WSL 2 y abre Docker y Ollama antes de los pasos siguientes. Comprueba desde PowerShell que `git --version`, `python --version`, `docker compose version` y `ollama --version` funcionan. `python --version` debe mostrar 3.12 o 3.13. Si `python` no responde o abre Microsoft Store, usa el lanzador `py` en el paso 2: `py -3.13 -m venv .venv` (o `py -3.12`). La ruta de aceptación usa Windows x64, PowerShell y Docker Desktop con contenedores Linux.

## 2. Clonar e instalar

Clona el proyecto en una carpeta con **ruta corta**, por ejemplo `C:\proyectos`. En Windows, una dependencia contiene archivos con rutas muy largas y `pip install` falla con `OSError` si la ruta de la carpeta del clon supera unos 100 caracteres (es habitual dentro de OneDrive). Si no puedes usar una ruta corta, activa las rutas largas de Windows como se indica en [Solución de problemas](#solución-de-problemas).

```powershell
mkdir C:\proyectos -Force
cd C:\proyectos
git clone https://github.com/DanyRE4020/banco-agentes.git
cd banco-agentes
python -m venv .venv
$py = ".\.venv\Scripts\python.exe"
& $py -m pip install -r requirements.txt
& $py -m pip check
git rev-parse HEAD
```

Todos los comandos siguientes se ejecutan **desde la raíz del clon** (`C:\proyectos\banco-agentes`) y usan la variable `$py`. Si abres otra consola de PowerShell, entra de nuevo a esa carpeta y vuelve a definir `$py = ".\.venv\Scripts\python.exe"` antes de continuar.

En macOS o Linux, la ruta del intérprete del entorno es `.venv/bin/python`. Los comandos de Python y Compose son los mismos. Para las pruebas que cubren observabilidad y evaluación, instala también `requirements-diagnostics.txt` y `requirements-evaluation.txt`.

## 3. Generar la base sintética

Ejecuta estos comandos en la raíz del clon. Si `55433` está ocupado, elige otro puerto **antes** de crear la configuración.

```powershell
& $py scripts/preparar_entrega.py --project banca-inteligente --db-port 55433
docker compose --project-name banca-inteligente --env-file .banca-local.env config --quiet
docker compose --project-name banca-inteligente --env-file .banca-local.env up -d --wait --wait-timeout 300
docker compose --project-name banca-inteligente --env-file .banca-local.env exec -T postgres bash /project/postgres/verify.sh
& $py -m dotenv -f .banca-local.env run -- $py scripts/verificar_instalacion.py
```

`preparar_entrega.py` crea `.banca-local.env` con tres contraseñas aleatorias distintas y conserva el archivo en ejecuciones posteriores. Docker expone PostgreSQL solo en `127.0.0.1`. El proyecto `banca-inteligente` crea su propio volumen. Usa el mismo nombre en los comandos de Compose y en la configuración del clon.

### Orden exacto de inicialización

El [entrypoint de PostgreSQL](docker/postgres/init.sh) usa `psql -X` con `ON_ERROR_STOP=1` y ejecuta estos pasos en el primer arranque de un volumen vacío.

| Orden | Archivo o acción | Resultado |
| --- | --- | --- |
| 1 | Crear esquema `cfg` | Espacio para las tablas de hechos. |
| 2 | `referencias/001_dimensiones_cliente_producto_txn (1).sql` | `dim` con 5,000 clientes, 4 productos y 9 códigos de movimiento. |
| 3 | `referencias/002_generar_cuentas_y_saldos_enero_2026 (1).sql` | Cuentas y saldos de enero. |
| 4 | `referencias/003_generar_transacciones_y_saldos_feb_jun_2026 (1).sql` | Saldos de febrero a junio y movimientos. Totales de 120,000 saldos y 225,000 movimientos. |
| 5 | [`readonly.sql`](docker/postgres/readonly.sql) | `banco_lectura`, conexión del Analista con SELECT sobre `dim` y `cfg`. Revoca privilegios de escritura y acceso público. |
| 6 | [`docs.sql`](docker/postgres/docs.sql) | Esquema `docs`, extensión `vector`, tabla `docs.fragments` y acceso de lectura para recuperación. |
| 7 | [`client_access.sql`](docker/postgres/client_access.sql) | Rol `banco_cliente` y vistas `cliente.saldos`, `cliente.movimientos` con `security_barrier` y alcance por `app.num_cte`. |
| 8 | [`client_login.sql`](docker/postgres/client_login.sql) | Asigna al rol Cliente la contraseña de la configuración, si se proporcionó. |
| 9 | [`verify.sql`](docker/postgres/verify.sql) | Comprueba conteos, cobertura mensual y permisos. El contenedor queda listo para TCP. |

Con un volumen existente, PostgreSQL conserva los datos y omite el entrypoint. Para probar la instalación desde cero sin perder datos, usa otro clon, nombre de proyecto y puerto. En una base anterior ya inicializada, las migraciones de esquema `docs.sql` y `client_access.sql` pueden reaplicarse con el administrador. [Administración y recuperación](docs/operacion.md).

## 4. Preparar el corpus, crear usuarios y abrir el portal

1. Deja Ollama abierto y descarga el modelo de embeddings (unos 1.2 GB).

   ```powershell
   ollama pull bge-m3:567m
   ```

2. Indexa los 12 PDF académicos incluidos. El comando comprueba sus hashes contra el manifiesto, extrae páginas y secciones y almacena los embeddings y las citas en PostgreSQL. La verificación final busca `DOC-11` por similitud vectorial.

   ```powershell
   & $py -m dotenv -f .banca-local.env run -- $py -m banco_agentes.rag_ingest --report verification-rag-index.json
   & $py -m dotenv -f .banca-local.env run -- $py scripts/verificar_instalacion.py --rag
   ```

3. Crea los dos usuarios. El script pide la contraseña dos veces y no muestra lo que escribes. Usa una contraseña distinta para cada usuario, de **12 a 128 caracteres**; si es más corta, el script la rechaza y debes ejecutarlo otra vez. El registro local guarda hashes scrypt. El rol interno `Empleado` aparece como **Analista** en la interfaz. El cliente sintético `1` existe en la instalación de referencia.

   ```powershell
   & $py scripts/provision_web_user.py analista Empleado
   & $py scripts/provision_web_user.py cliente Cliente --num-cte 1
   ```

4. Configura **tu propia clave de Gemini**. Crea la clave en [Google AI Studio](https://aistudio.google.com/apikey), copia la plantilla a un archivo local `.env`, pega la clave después de `GOOGLE_API_KEY=` y guarda el archivo. El archivo `.env` está excluido de Git, así que tu clave no se sube al repositorio.

   ```powershell
   Copy-Item .env.example .env
   notepad .env
   ```

   En macOS o Linux, usa `cp .env.example .env` y edítalo con cualquier editor de texto.

5. Arranca el portal. La consola queda ocupada mientras el portal está activo; para detenerlo, pulsa `Ctrl+C` en esa consola.

   ```powershell
   & $py -m dotenv -f .banca-local.env run -- $py -m banco_agentes.web --provider gemini --port 8000
   ```

6. Visita [http://127.0.0.1:8000](http://127.0.0.1:8000) e inicia sesión con el usuario `analista` o `cliente` y la contraseña que elegiste en el paso 3. La conversación y la lectura de adjuntos usan Gemini; los embeddings del índice documental se generan localmente con Ollama.

### Variables principales

| Variables | Configuración |
| --- | --- |
| `COMPOSE_PROJECT_NAME`, `POSTGRES_PORT`, `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD` | Proyecto, puerto, base y credencial de administración para Docker. El generador las guarda en `.banca-local.env`. |
| `APP_DB_HOST`, `APP_DB_PORT`, `APP_DB_NAME`, `APP_DB_USER`, `APP_DB_PASSWORD` | Conexión de lectura de Analista. El host debe ser local. |
| `BANCO_CLIENT_DB_PASSWORD`, `BANCO_USERS_FILE` | Contraseña de `banco_cliente` y ubicación del registro local de usuarios web. |
| `BANCO_COMPOSE_ENV_FILE` | Archivo de Compose que usa la administración de RAG para localizar la instancia del clon. |
| `GOOGLE_API_KEY` | Clave propia de Gemini de cada evaluador. Se guarda en el `.env` local. |
| `BANCO_MODEL_PROVIDER`, `BANCO_HUB_MODEL`, `BANCO_SPOKES_MODEL` | Proveedor `gemini` y modelos del Hub y los spokes. La referencia del corte es `gemini-3.5-flash-lite`, que también es el valor predeterminado. |
| `BANCO_DOCUMENT_MODEL`, `BANCO_DOCUMENT_FALLBACK_MODEL` | Lector visual Gemini. Valores del corte en [documents.py](banco_agentes/documents.py). El texto de PDF digitales puede leerse localmente con PyMuPDF. |
| `BANCO_EMBED_BASE`, `BANCO_EMBED_MODEL`, `BANCO_RAG_MODE`, `BANCO_RAG_THRESHOLD`, `BANCO_RAG_TOP_K` | Embeddings en loopback con `bge-m3:567m`. Modos vectorial, híbrido y léxico. Para reproducir la instalación usa el modo vectorial predeterminado, umbral `0.55` y `top_k=5`. |

El corpus contiene resúmenes académicos y material ilustrativo cuya procedencia y fechas están en el [manifiesto](catalogo/bank_documents_manifest.json). El [glosario de tarjetas](catalogo/glosario_tarjetas.json) está incluido y cubre definiciones técnicas. Hay una ruta opcional para importar un Excel autorizado con comprobación de hash. [Corpus, citas y diccionario](docs/operacion.md#corpus-y-diccionario).

## Arquitectura

```mermaid
flowchart TD
    UI["Portal web · JavaScript y Plotly"] --> API["FastAPI · autenticación y conversación"]
    API --> Route{"Ruta del turno"}
    Route --> Hub["Hub · orquestador ADK"]
    Route --> Doc["Revisión de adjuntos · PyMuPDF y lector visual"]
    Route --> Export["Exportación Analista · evidencia guardada"]
    Hub --> Steward["Data Steward · AgentTool"]
    Hub --> Analytics["Data Analytics · AgentTool"]
    Hub --> Quality["Data Quality · AgentTool de Analista"]
    Hub --> Direct["FunctionTools · gráficas y explicación de permisos"]
    Steward --> Evidence["Catálogo, glosario y RAG"]
    Doc --> Evidence
    Route --> Evidence
    Evidence --> Embed["Ollama · embeddings"]
    Evidence --> DB[("PostgreSQL · dim, cfg, cliente, docs")]
    Analytics --> Plans["Validación y compilación de planes"]
    Quality --> Plans
    Plans --> DB
    Direct --> Layout["Presentación con fuentes"]
    DB --> Layout
    Doc --> Layout
    Layout --> UI
    Export --> Selector["Selector de evidencia · proveedor del chat"]
    Selector --> PDF["Redacción y renderizado local · PyMuPDF"]
    PDF --> UI
```

| Componente | Responsabilidad y herramientas |
| --- | --- |
| **Hub** | Google ADK `LlmAgent` que interpreta el alcance y delega con `AgentTool` y `FunctionTool`. Usa referentes verificados del chat para seguimientos. |
| **Data Steward** | Metadatos y definiciones con `buscar_catalogo`, `buscar_documentacion` y `consultar_reglas` según el perfil. La recuperación de políticas usa pgvector con citas de documento y página. |
| **Data Analytics** | Planes parametrizados con `consultar_datos`. En Cliente también usa `mis_cuentas` y `mis_gastos_por_mes`. En Analista, el Hub dispone de herramientas de cortes y evolución. PostgreSQL y Python calculan las cifras. |
| **Data Quality** | Spoke disponible para Analista. Usa `revisar_calidad` y reglas versionadas para evaluar datos en modo lectura. |
| **Graph y Governance** | Herramientas directas `preparar_grafica` y `explicar_politica_sesion`. El servidor aplica los permisos. Plotly muestra las gráficas generadas a partir de valores verificados. |
| **Adjuntos** | Subida con control de sesión y conversación. Extracción y reconocimiento documental con citas por página. Únicamente para archivos ficticios o de prueba. |
| **PDF** | Selecciona evidencia de la conversación, conserva el orden original y consolida hallazgos repetidos. Renderiza localmente, comprueba el dueño al descargar y reutiliza evidencia sin SQL nuevo. |

Bibliotecas principales del corte: Google ADK 1.39.1, LiteLLM 1.83.14, FastAPI 0.141.1, Uvicorn 0.54.0, psycopg 3.3.8, PyMuPDF 1.26.7 y Plotly 6.3.1. [Dependencias fijadas](requirements.txt).

## Ejemplos para el portal

| Perfil | Conversación de ejemplo |
| --- | --- |
| Cliente | «¿Cuáles son mis cuentas y cuál es el saldo a favor o la deuda de cada una al último corte?» Después: «Muéstrame lo anterior en una gráfica de barras». |
| Cliente | «¿Cuánto gasté con mi tarjeta de crédito por mes de febrero a junio de 2026?» Después: «Agrúpalo por trimestre». |
| Cliente | «¿Cuáles son los requisitos para solicitar la Tarjeta de Crédito Clásica?». Después adjunta la INE ficticia (`ine_ficticia.png`) y el CFDI de nómina (`cfdi_pago.jpg`) de [fixtures/documents/revision](fixtures/documents/revision/) y pregunta qué documentos se reconocieron y cuáles faltan. |
| Analista | «¿Qué significa `saldo_apertura` y cuál fue su total para AHORRO en abril de 2026?». Otra consulta técnica: «¿Cómo se calcula NCLAMTS?». |
| Analista | «Compara en una gráfica de barras agrupadas los saldos totales de CHEQUES, TDC y AHORRO por mes, de enero a junio de 2026». Después: «Hazme un PDF de esta gráfica». |
| Analista | En el mismo chat, pregunta cuántos clientes hay en el catálogo y qué producto creció más entre enero y junio. Luego pide «Genera un reporte ejecutivo en PDF sobre mi conversación». |

## Pruebas, LangSmith y Langfuse

```powershell
& $py -m pip install -r requirements-diagnostics.txt -r requirements-evaluation.txt
& $py -B -m unittest discover -s tests -v
```

La suite incluye flujos de permisos, protección de adjuntos, recuperación documental, seguimientos, selección de proveedor y regresiones del PDF. Para probar además PostgreSQL y RAG reales, ejecuta `scripts/verificar_instalacion.py --rag` como se indicó antes.

- **LangSmith**. El runner versionado ejecuta el CSV de 21 casos por HTTP local. Establece usuarios de prueba, conserva el commit, proveedor y corpus de cada corrida y elige un dataset nuevo al publicar. La exportación a LangSmith es opcional. [Comandos y mapeo de los criterios](docs/operacion.md#evaluación-con-langsmith).
- **Langfuse**. Es opcional y se activa mediante `--langfuse` con las tres variables de conexión. Usa un servidor local para la sesión de observabilidad. Las pruebas automatizadas verifican el filtrado con dobles de exportación. [Configuración y verificación](docs/operacion.md#observabilidad-con-langfuse).

## Estructura, seguridad y alcance

| Ruta | Contenido |
| --- | --- |
| [`banco_agentes/`](banco_agentes/) | API, sesión y permisos, agentes, prompts, RAG, lógica de datos, presentación y exportación. |
| [`referencias/`](referencias/) y [`docker/postgres/`](docker/postgres/) | SQL originales, migraciones, permisos, verificación y documentos académicos. |
| [`catalogo/`](catalogo/) | Catálogo técnico, glosario, políticas y manifiestos del corpus. |
| [`scripts/`](scripts/), [`tests/`](tests/) y [`fixtures/`](fixtures/) | Aprovisionamiento, comprobaciones, pruebas y ejemplos ficticios. |
| [`evaluacion_langsmith/`](evaluacion_langsmith/) y [`docs/`](docs/) | Rúbricas y documentación de operación. |

Los roles de datos son de solo lectura. Los modelos eligen herramientas y argumentos, y el backend valida los planes antes de ejecutar SQL parametrizado. La base y los embeddings permanecen locales. Con Gemini, las peticiones de inferencia pueden incluir la pregunta, resultados sintéticos o material de prueba según la ruta. Reserva el portal para datos simulados y evita adjuntar identificaciones, comprobantes o estados de cuenta reales.

**Implementado:** sesión por perfil, consultas y visualizaciones, calidad, RAG con citas, revisión de documentos ficticios y PDF ejecutivo para Analista. El PDF de una sola gráfica utiliza la gráfica en foco. La revisión documental explica el inventario y los faltantes. La validación de autenticidad y la decisión de crédito corresponden al banco.

**Limitaciones y trabajo futuro:** las sesiones y reportes se mantienen en memoria del proceso. La disponibilidad y latencia de Gemini dependen de la API y la cuota. El corpus académico tiene versiones y fechas de consulta. Quedan como trabajo futuro la persistencia de sesiones, el tratamiento de documentos reales con un régimen de privacidad adecuado, una calibración más amplia del RAG y una mayor cobertura de datos.

## Solución de problemas

| Síntoma | Qué comprobar |
| --- | --- |
| `pip install` falla con `OSError` y menciona *Long Path* | La ruta del clon es demasiado larga. Clona de nuevo en una carpeta corta como `C:\proyectos`, o activa las rutas largas desde PowerShell **como administrador** con `New-ItemProperty -Path "HKLM:\SYSTEM\CurrentControlSet\Control\FileSystem" -Name LongPathsEnabled -Value 1 -PropertyType DWORD -Force`, reinicia la consola y repite la instalación. |
| El portal no arranca y muestra «Falta GOOGLE_API_KEY» | Comprueba que existe el archivo `.env` en la raíz del clon y que la línea `GOOGLE_API_KEY=` contiene tu clave sin espacios ni comillas. |
| `provision_web_user.py` responde «La longitud o confirmación de contraseña es inválida» | La contraseña debe tener de 12 a 128 caracteres y escribirse igual las dos veces. Ejecuta el comando otra vez. |
| Compose informa que el puerto está ocupado | Verifica `POSTGRES_PORT` y `APP_DB_PORT` en la configuración de este clon. Usa un proyecto independiente para probar una base nueva. |
| El contenedor no llega a `healthy` | Comprueba que Docker Desktop esté abierto, que pueda montar el directorio y que el volumen corresponda a este proyecto. Consulta `docker compose --project-name banca-inteligente --env-file .banca-local.env logs postgres`. |
| «Catálogo desactualizado» en Windows | Comprueba `git ls-files --eol -- referencias`. Los tres SQL originales deben quedar con el LF indicado en `.gitattributes`. Conserva sus bytes y vuelve a clonar si el editor los convirtió. |
| Analista entra y Cliente no devuelve cuentas | Comprueba que el usuario web está asociado al cliente sintético correcto y que `scripts/verificar_instalacion.py` autentica a `banco_cliente` en el puerto del clon. |
| La búsqueda documental no devuelve fuentes | Verifica Ollama, el modelo `bge-m3:567m`, el volumen elegido y la salida de la ingesta. La verificación `--rag` comprueba el corpus completo de referencia. |
| Gemini devuelve 400 o 403 | La clave es inválida o no tiene acceso al modelo. Revisa la clave en Google AI Studio, corrige `.env` y reinicia el portal. |
| Gemini devuelve 402, 429 o 503 | Comprueba la cuota de tu clave y la disponibilidad del servicio. Espera unos minutos y repite el turno en un chat nuevo. |
| Tras reiniciar no salen chats o PDF previos | Abre una sesión nueva y ejecuta los turnos de nuevo. Los archivos descargados se conservan en el equipo del usuario. |

Para detener esta instancia y conservar el volumen, usa `docker compose --project-name banca-inteligente --env-file .banca-local.env down`.
