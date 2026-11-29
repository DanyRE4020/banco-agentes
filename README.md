# Banca Inteligente

Prototipo escolar del Reto Banamex. El portal FastAPI usa Google ADK y PostgreSQL 17 con pgvector. El Hub llama directamente a las herramientas de Graph y Governance. Analytics, Data Quality y Data Steward conservan sus agentes. La exportación ejecutiva en PDF se despacha en código y toma sus cifras, gráficos y citas de resultados verificados de la conversación.

## PostgreSQL en Windows

Requiere Python 3.12 y Docker Desktop en modo Linux. En un clon para pruebas, usa un proyecto Compose y un puerto propios para conservar los servicios existentes.

```powershell
$env:COMPOSE_PROJECT_NAME = 'banco-agentes-prueba'
$env:POSTGRES_PORT = '55433'
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\preparar_postgres.ps1
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\postgres.ps1 up
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\postgres.ps1 verify
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

En un volumen nuevo, Compose carga los datos sintéticos de enero a junio de 2026. Los importes se generan de nuevo. Para comparar cifras con otro entorno, usa los mismos datos o una copia local de su base sintética.

Habilita el rol de Cliente con el administrador local. Usa el nombre de base y el administrador configurados en Compose si elegiste otros.

```powershell
docker compose --env-file .env.postgres exec postgres psql -U banco_admin -d banco
```

Dentro de psql ejecuta \i /project/postgres/client_access.sql y \password banco_cliente. Usa una contraseña local distinta para cada rol.

## Credenciales y modelos

Configura APP_DB_HOST (127.0.0.1), APP_DB_PORT (el puerto publicado por Compose), APP_DB_NAME (banco) y APP_DB_USER (banco_lectura) en el entorno del portal. Suministra APP_DB_PASSWORD con la contraseña del rol de lectura, BANCO_CLIENT_DB_PASSWORD con la del rol de Cliente y GOOGLE_API_KEY con tu propia clave de Gemini. Carga esos valores mediante el gestor local de secretos o mediante entrada oculta en la misma consola. Por ejemplo, este comando configura un valor sin escribirlo en el historial de PowerShell.

```powershell
$env:APP_DB_PASSWORD = [System.Net.NetworkCredential]::new('', (Read-Host 'Contraseña de lectura PostgreSQL' -AsSecureString)).Password
$env:BANCO_CLIENT_DB_PASSWORD = [System.Net.NetworkCredential]::new('', (Read-Host 'Contraseña de Cliente PostgreSQL' -AsSecureString)).Password
$env:GOOGLE_API_KEY = [System.Net.NetworkCredential]::new('', (Read-Host 'Clave Gemini' -AsSecureString)).Password

$env:APP_DB_HOST = '127.0.0.1'
$env:APP_DB_PORT = $env:POSTGRES_PORT
$env:APP_DB_NAME = 'banco'
$env:APP_DB_USER = 'banco_lectura'
$env:BANCO_USERS_FILE = Join-Path $PWD 'config\auth_users.local.json'
$env:BANCO_HUB_MODEL = 'gemini-3.5-flash-lite'
$env:BANCO_SPOKES_MODEL = 'gemini-3.5-flash-lite'
```

El registro de usuarios guarda hashes. Crea un Empleado y, para probar el aislamiento, dos usuarios de tipo Cliente asociados a números de cliente sintéticos distintos de tu base. El script pide las contraseñas sin mostrarlas.

```powershell
.\.venv\Scripts\python.exe scripts\provision_web_user.py analista_local Empleado
$numCliente = Read-Host 'Número de cliente sintético'
.\.venv\Scripts\python.exe scripts\provision_web_user.py cliente_local Cliente --num-cte $numCliente
.\.venv\Scripts\python.exe -m banco_agentes.web --provider gemini --port 8015
```

Abre http://127.0.0.1:8015/ e inicia sesión. El arranque registra el modelo efectivo del Hub y de los spokes. Guarda claves, registros de usuarios, archivos de sesión y salidas de diagnóstico en almacenamiento local.

## Corpus y citas

Los PDF académicos incluidos en referencias/bank_documents se validan con el manifiesto en catalogo/bank_documents_manifest.json. La configuración de referencia para los embeddings locales es bge-m3:567m en Ollama. Con ese modelo instalado, aplica la migración e indexa el corpus en tu instancia local.

```powershell
$env:BANCO_EMBED_MODEL = 'bge-m3:567m'
New-Item -ItemType Directory -Path output -Force | Out-Null
.\.venv\Scripts\python.exe scripts\rag_admin.py migrate
.\.venv\Scripts\python.exe -m banco_agentes.rag_ingest --report output/indice-rag.json
```

Las citas del corpus identifican el archivo, página, sección y versión. El catálogo público incluido en `catalogo/public_sources.json` conserva los enlaces a sus fuentes originales.

## Dependencias locales del diccionario de tarjetas

El corpus académico, el catálogo SQL, las consultas de saldos y movimientos, Data Quality, las gráficas, los adjuntos y los PDF ejecutivos funcionan con sus servicios locales habituales sin el Excel de tarjetas. El lector de adjuntos sigue requiriendo el modelo configurado para archivos visuales y la recuperación del corpus requiere pgvector y embeddings.

La búsqueda léxica `buscar_documentacion` necesita ambos archivos locales. Esto incluye las definiciones de tarjetas, como NCLAMTS, y las preguntas sobre documentación pública cuando se resuelven por esa ruta. Data Steward puede usar el corpus académico por separado.

1. Coloca tu copia autorizada y sin modificaciones en `referencias/Base Cards para TEC - Diccionario de Variables (1).xlsx`.
2. Genera `catalogo/cards_dictionary.json` desde ese mismo Excel. Si ya tienes ambos archivos de una instalación local, puedes copiar el par y comprobar el hash antes de arrancar.

```powershell
.\.venv\Scripts\python.exe -m banco_agentes.knowledge
$excel = 'referencias\Base Cards para TEC - Diccionario de Variables (1).xlsx'
$catalogo = Get-Content -LiteralPath 'catalogo\cards_dictionary.json' -Raw -Encoding UTF8 | ConvertFrom-Json
$hash = (Get-FileHash -LiteralPath $excel -Algorithm SHA256).Hash
if ($hash -ne $catalogo.source_sha256) { throw 'El Excel y el catálogo no corresponden a la misma versión' }
```

El importador guarda el SHA-256, la hoja y la fila de origen. La búsqueda vuelve a calcular el hash y rechaza un par inconsistente. Si cambias el Excel por otra versión autorizada, vuelve a generar el JSON. Ambos archivos están ignorados por Git. La suite completa requiere ese par local para las pruebas de búsqueda léxica.

Los archivos de `fixtures/documents` son ejemplos ficticios. La suite usa dobles para el modelo.

```powershell
.\.venv\Scripts\python.exe -B -m unittest discover -s tests
```
