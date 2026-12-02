# Operación y evaluación

Esta guía amplía la instalación del [README](../README.md). Ejecuta los comandos desde la raíz del clon con el entorno virtual creado. En Windows, `$py` es `".\.venv\Scripts\python.exe"`.

## Migraciones en una base existente

La instalación limpia ejecuta los SQL originales y las migraciones por sí sola. Para una instancia anterior, confirma primero el proyecto, el puerto y el volumen. Haz un respaldo privado de tu base antes de aplicar migraciones. El respaldo no forma parte de la entrega.

Para actualizar el esquema documental del proyecto configurado:

```powershell
& $py -m dotenv -f .banca-local.env run -- $py scripts/rag_admin.py migrate
```

Para aplicar las vistas de Cliente a una base que ya tiene las tablas de origen:

```powershell
docker compose --project-name banca-inteligente --env-file .banca-local.env exec postgres psql -X -v ON_ERROR_STOP=1 -U banco_admin -d banco
```

Dentro de `psql`, ejecuta `\i /project/postgres/client_access.sql` y después `\password banco_cliente`. Usa la contraseña privada de Cliente de la configuración de **esa instancia**, y sal con `\q`. Los SQL 001–003 se reservan para inicializar un volumen nuevo. Después de una migración, ejecuta la verificación del contenedor y `scripts/verificar_instalacion.py` antes de abrir el portal.

## Corpus y diccionario

- **Corpus documental.** Los PDF incluidos son resúmenes académicos y ejemplos ilustrativos para evaluación. Consulta su procedencia y fecha en el [manifiesto](../catalogo/bank_documents_manifest.json). No subas archivos internos o personales a `referencias/bank_documents/`. Si incorporas otra fuente, usa material creado para el proyecto o una copia obtenida con autorización y registra el tipo, la versión, la fecha y la procedencia. La ingesta verifica el hash antes de indexar.
- **Catálogo SQL.** `catalogo/catalogo.json` documenta tablas, campos y reglas a partir de 001–003. El backend comprueba el hash de los originales y usa sus líneas para citar definiciones. El [glosario](../catalogo/glosario_tarjetas.json) cubre por separado 22 conceptos de tarjetas, sin registros de cartera.
- **Importación opcional.** Si dispones de un Excel autorizado con el formato original, usa el nombre `referencias/Base Cards para TEC - Diccionario de Variables (1).xlsx` y ejecuta `& $py -m banco_agentes.knowledge`. Esto genera el diccionario local ignorado `catalogo/cards_dictionary.json`. El buscador valida el hash del Excel y cita hoja y fila. En un clon nuevo, el glosario incluido cubre la búsqueda sin ese archivo.
- **Adjuntos del chat.** Los PDF, PNG y JPG de `fixtures/documents/` son material ficticio. El lector puede enviar imágenes, páginas o fragmentos al proveedor según la ruta. La auditoría aplica un modo reducido para los turnos privados. La identificación de un documento no demuestra su autenticidad, vigencia bancaria ni elegibilidad para un producto.

## Evaluación con LangSmith

Instala `requirements-evaluation.txt`. Inicia el portal del clon y provisiona usuarios de prueba de los dos perfiles. Establece `BANCO_EVAL_ANALISTA_USER`, `BANCO_EVAL_ANALISTA_PASSWORD`, `BANCO_EVAL_CLIENTE_USER` y `BANCO_EVAL_CLIENTE_PASSWORD` en la consola desde la que se ejecutará el runner. Las contraseñas deben coincidir con el registro local. Carga claves y contraseñas desde un mecanismo local que no las deje en el historial de comandos.

El CSV versionado contiene **21 casos** y sus referencias. La prueba inicial ejecuta tres casos en chats nuevos. La opción `--all` ejecuta el banco completo. Los resultados se guardan localmente mientras se comprueban las correlaciones con la auditoría.

```powershell
git rev-parse HEAD
& $py -m dotenv -f .banca-local.env run -- $py scripts/evaluar_langsmith.py --base-url http://127.0.0.1:8000 --cases BA-006 BA-002 BA-012 --report evaluation-results-piloto.json
```

Para una corrida remota, configura `LANGSMITH_API_KEY` y elige un nombre de dataset propio para el corte. LangSmith es opcional y las calificaciones del runner se configuran en su interfaz. [Documentación oficial de LangSmith](https://docs.langchain.com/langsmith/observability).

```powershell
$commit = git rev-parse --short HEAD
& $py -m dotenv -f .banca-local.env run -- $py scripts/evaluar_langsmith.py --base-url http://127.0.0.1:8000 --all --dataset "banca-inteligente-$commit" --publish --report "evaluation-results-$commit.json"
```

Sigue el [mapeo de evaluadores](../evaluacion_langsmith/MAPEO.md) para configurar los criterios y asociar las referencias. Registra con cada corrida el hash de Git, el proveedor y modelos, el perfil, y la versión del corpus y de los datos. El CSV de 21 casos es una evaluación reproducible de este repositorio. La corrida acumulativa histórica de 50 casos y la prueba complementaria de adjuntos corresponden a sus propios cortes y trazas; sus notas no se trasladan a la entrega. No publiques trazas de documentos privados.

## Observabilidad con Langfuse

La instrumentación se activa de forma explícita. Instala `requirements-diagnostics.txt` y sigue la [instalación local de Langfuse](https://langfuse.com/self-hosting) en un proyecto independiente. Crea un proyecto de observabilidad y configura `LANGFUSE_BASE_URL` con su dirección local y `LANGFUSE_PUBLIC_KEY` y `LANGFUSE_SECRET_KEY` con las claves de ese proyecto.

```powershell
& $py -m pip install -r requirements-diagnostics.txt
& $py -m dotenv -f .banca-local.env run -- $py -m banco_agentes.web --provider ollama --port 8000 --langfuse
```

Inicia sesión como Analista y pregunta por el saldo total de AHORRO al cierre de junio de 2026. La interfaz de Langfuse permite comprobar el turno, las llamadas de modelo, la ruta de Analytics y las herramientas. Usa el identificador devuelto en `diagnostics.trace_id` para correlacionar la respuesta HTTP. Los tiempos y tokens disponibles también constan en `turn-metrics.jsonl`. Algunas rutas documentales conservan solo identificadores y métricas. Identifica las mediciones ausentes o parciales antes de comparar costos o latencias.
