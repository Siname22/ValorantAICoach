# T11-D · Lectura agrupada de snapshots

15 de diciembre de 2026 · VAC-T11-D-DATA-ENGINE-SQL-OPTIMIZATION-001

**Resultado local.** Para 20 partidas calientes, 93 → 14 sentencias SQL (−84,95 %), 24 → 4 transacciones, mediana 179,59 → 30,09 ms, p95 214,79 → 36,07 ms. Cero llamadas simuladas en ambos casos. El motor de cuota, los modelos, las migraciones y las rutas HTTP permanecen intactos.

## Diagnóstico y cambio

Antes, cada lectura ejecutaba dos SET LOCAL, la autorización con bloqueo de la fila vinculada y una consulta por clave. Un manifiesto y N partidas requerían N+1 transacciones además de purga, grant y comprobación final. Para 20 partidas eso sumaba 48 sentencias de configuración, 44 SELECT y un DELETE. El camino incremental también consultaba por cada detalle y verificaba el token incluso para datos ya disponibles.

Ahora RiotSyncStore.read_cached obtiene el manifiesto y su prefijo de resúmenes bajo un mismo bloqueo de cuenta. La operación read_many reutiliza la lectura agrupada después de obtener el historial, con token en el camino incremental. SQLAlchemy parametriza IN sobre las claves de snapshot. Se consultan como máximo 20 identificadores, con longitud de 1 a 128, conservando el primer orden de aparición y excluyendo la clave reservada manifest. Una lista vacía se autoriza sin ejecutar IN. Ningún orden depende de la respuesta de PostgreSQL.

| Paso caliente con partidas | Antes para 20 | Después | Motivo |
|---|---:|---:|---|
| Purga | 3 | 3 | Dos SET LOCAL y DELETE de adquisiciones vencidas |
| Autorización inicial | 3 | 3 | Usuario activo y permiso del titular |
| Manifiesto y detalles | 84 | 5 | Dos SET LOCAL, autorización, manifiesto y lote |
| Revalidación independiente | 3 | 3 | Permiso vigente y plazo mínimo del lote |
| Total | 93 | 14 | Ocho SET LOCAL, cinco SELECT y un DELETE |

Se eliminaron 40 SET LOCAL, 20 SELECT de autorización repetidos y 19 SELECT de detalle. Se conservaron los límites por transacción de 2 s por sentencia y 500 ms de espera de bloqueo. Las lecturas FOR UPDATE bajaron de 23 a 3. Estas cifras cuentan sentencias de bloqueo solicitadas, no conflictos efectivos.

### Seguridad y vigencia

- El grant sigue exigiendo titular, cuenta, usuario activo, PUUID consentido, región válida, identidad de consentimiento y vigencia. Se compara de nuevo dentro de la lectura. Cada clave incorpora cuenta, PUUID, región, consentimiento, versión y elemento. Se filtra por cuenta, operación y vencimiento en SQL, y se comprueba la procedencia Riot en metadatos y modelo.
- PlayerMatch valida tipos estrictos. Se comprueban ID frente a clave, proveedor, timestamp y contadores de bajas, muertes y asistencias no negativos. Un detalle ausente, inválido o expirado no se entrega. La sincronización vuelve al historial y descarga solo lo necesario. Un manifiesto malformado, duplicado o insuficiente no se considera un acierto. Los errores SQL devuelven indisponibilidad. No se usa un proveedor alternativo.
- Se conserva un control de permiso independiente antes de entregar y se rechaza el lote si vence el plazo mínimo durante la operación. El camino incremental comprueba token y vencimiento al leer, antes de descargar un detalle ausente, al escribir y al confirmar. Revalida el permiso tras liberar el lease. Ninguna transacción abarca la red. Al cancelar se drena el trabajo SQL en curso.
- GET de datos almacenados valida cada fila antes de ordenar por timestamp, limita los resultados y conserva la revalidación final. Todavía carga candidatos vigentes de la cuenta en memoria. Optimizar ese listado mediante un índice de timestamp exigiría otro diseño y mediciones. La cifra de 14 corresponde a POST sync caliente.
- La revalidación es el último punto de autorización, sin atomicidad entre ese instante y la entrega HTTP. La purga física conserva su alcance global sobre adquisiciones vencidas y podría dominar el coste en una base grande. No se cambió su frecuencia ni la configuración del servidor.

### Plan observado

EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) sobre los SELECT reales parametrizados, en otro esquema con un manifiesto, 20 detalles y 5.000 registros sintéticos de legado, tras ANALYZE. PostgreSQL eligió Index Scan por player_snapshots_pkey para el manifiesto (1 fila) e Index Scan por ix_player_snapshots_linked_account_id para el lote (20 filas). La clave primaria, el índice de cuenta y el de vencimiento ya existían. No se añadió índice. La distribución y las estadísticas pueden cambiar el plan. El contenido se reordena en memoria, sin ORDER BY en la consulta del lote.

## Protocolo y resultados

Mismo banco tests/benchmark_t11_sql.py antes y después, con PostgreSQL 16 en vac-t11-pg-test, mismo host, perfil, proveedor simulado, identificadores, historial y avances del reloj. Se descartaron dos rondas de calentamiento por tamaño. Hay 20 repeticiones por escenario, 13 escenarios y 260 registros por versión. La versión final pasa explícitamente el número de repetición al medidor y añade una prueba EXPLAIN independiente. No cambia la carga. Los datos se recrean en esquemas temporales con titulares sintéticos. Antes de cada ronda se vacían únicamente las adquisiciones del esquema de prueba, fuera de la medición. El segundo usuario se prepara fuera del tiempo de la pareja. No se usa red del proveedor.

Cada fila indica antes → después. La latencia es de pared en milisegundos mediante perf_counter_ns. p95 es la observación 19 de 20 ordenadas. No se calcula p99 con esta muestra. SQLAlchemy cuenta before/after_cursor_execute y begin, sin contabilizar BEGIN y COMMIT como sentencias del cursor. SQL ms es la suma media del tiempo de cursor, incluido el viaje al servidor. Sim ms mide las llamadas AsyncMock. Quedan fuera de esas dos columnas la espera del ejecutor, pool, commits, conversión y lógica de servicio. En concurrencia se solapan tiempos. Las parejas miden dos titulares independientes con los mismos IDs, dos tareas y un motor. Las métricas se suman por pareja y la latencia termina al completar ambas.

| Escenario | SQL | Reducción | Tx | Media ms | Mediana ms | p95 ms | SQL ms | Sim ms | Llamadas | Aciertos / fallos |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Fría 5 | 85 → 69 | 18,82 % | 24 → 20 | 161,24 → 148,26 | 158,96 → 146,87 | 170,26 → 172,53 | 66,42 → 61,80 | 0,33 → 0,35 | 7 | 0 / 5 |
| Caliente 5 | 33 → 14 | 57,58 % | 9 → 4 | 58,56 → 28,36 | 57,20 → 27,85 | 71,19 → 36,12 | 24,85 → 12,19 | 0,00 → 0,00 | 0 | 5 / 0 |
| Dos titulares × 5 | 66 → 28 | 57,58 % | 18 → 8 | 62,80 → 30,17 | 60,73 → 28,76 | 76,56 → 37,21 | 56,22 → 26,81 | 0,00 → 0,00 | 0 | 10 / 0 |
| Fría 10 | 140 → 104 | 25,71 % | 39 → 30 | 277,85 → 244,38 | 273,52 → 236,98 | 303,43 → 283,09 | 116,17 → 103,16 | 0,60 → 0,66 | 12 | 0 / 10 |
| Caliente 10 | 53 → 14 | 73,58 % | 14 → 4 | 95,56 → 30,41 | 95,65 → 29,36 | 104,64 → 35,17 | 40,33 → 13,34 | 0,00 → 0,00 | 0 | 10 / 0 |
| Dos titulares × 10 | 106 → 28 | 73,58 % | 28 → 8 | 102,13 → 32,21 | 102,28 → 31,66 | 112,75 → 39,33 | 92,41 → 29,03 | 0,00 → 0,00 | 0 | 20 / 0 |
| Fría 20 | 250 → 174 | 30,40 % | 69 → 50 | 532,79 → 402,74 | 513,21 → 392,08 | 596,62 → 465,83 | 223,71 → 169,35 | 1,21 → 1,23 | 22 | 0 / 20 |
| Caliente 20 | 93 → 14 | 84,95 % | 24 → 4 | 182,25 → 31,13 | 179,59 → 30,09 | 214,79 → 36,07 | 78,40 → 13,60 | 0,00 → 0,00 | 0 | 20 / 0 |
| Dos titulares × 20 | 186 → 28 | 84,95 % | 48 → 8 | 194,27 → 34,43 | 183,31 → 31,28 | 203,82 → 47,25 | 178,74 → 30,91 | 0,00 → 0,00 | 0 | 40 / 0 |
| 20 con 0 nuevas | 171 → 35 | 79,53 % | 49 → 10 | 351,76 → 82,55 | 339,08 → 79,15 | 393,34 → 98,94 | 146,40 → 34,66 | 0,09 → 0,09 | 2 | 20 / 0 |
| 20 con 1 nuevas | 175 → 42 | 76,00 % | 50 → 12 | 365,24 → 95,52 | 355,18 → 94,52 | 433,79 → 106,69 | 151,99 → 39,70 | 0,14 → 0,15 | 3 | 19 / 1 |
| 20 con 3 nuevas | 183 → 56 | 69,40 % | 52 → 16 | 371,04 → 126,34 | 368,48 → 124,66 | 412,20 → 143,74 | 154,63 → 52,69 | 0,25 → 0,26 | 5 | 17 / 3 |
| 20 con 5 nuevas | 191 → 70 | 63,35 % | 54 → 20 | 394,37 → 157,89 | 386,62 → 157,54 | 476,54 → 176,20 | 164,41 → 66,04 | 0,34 → 0,36 | 7 | 15 / 5 |

Cada pareja de ejecuciones conservó el número de llamadas, el orden, los aciertos y los fallos de caché. Los 260 registros de cada versión suman 1.160 llamadas, 3.520 aciertos y 880 fallos de detalle. Se observaron cero errores, duplicaciones y errores de bloqueo o deadlock. No se midieron esperas internas que se resolvieron sin error. La columna de llamadas incluye shard e historial. Los fallos de caché son descargas de detalle, no fallos operativos.

La mediana caliente de 20 bajó un 83,25 %. La referencia previa de 160,24 ms era una observación aislada. El número de sentencias se repitió exactamente. La latencia varió entre rondas y no se aisló una causa única. El p95 frío de 5 subió de 170,26 a 172,53 ms, aun con menor mediana. En frío quedó una sentencia menos en la línea base que en T11-A porque el reloj de prueba conserva last_synced_at de la ronda de calentamiento. SQLAlchemy omite el UPDATE si el valor no cambia. El escenario incremental avanza el reloj 61 s antes de cada nueva lectura. Las mediciones no estiman tiempos de la API real.

## Pruebas y reproducción

La primera ejecución de tests/test_t11_batch.py sobre T11-C registró 12 fallos. El camino anterior emitía 17, 33, 53 y 93 sentencias respectivamente para 1, 5, 10 y 20 partidas. También se reprodujeron detalles con identidad, proveedor, estadísticas o estructura incorrectos y manifiestos no válidos. La nueva cobertura incluye listas vacías, duplicados, ausentes, expirados, titular distinto, pérdida de conexión, recuperación, lectura almacenada y cancelación con SQL en curso. Dos pruebas de instrumentación adicionales fallaron inicialmente en SQLite porque el dialecto entrecomilla key. Se corrigió el detector de la consulta IN y se repitieron los 22 casos en SQLite y los 65 de sincronización, consolidación y lote en PostgreSQL, todos superados.

La revocación se sincroniza mediante eventos entre la lectura del lote y la comprobación final. Se ensayan revocación, sustitución y expiración del consentimiento y expiración de detalle. También se verifican un token antiguo al recuperar y al guardar el manifiesto, la desconexión de la conexión del test y la exclusión de leases entre procesos. Las pruebas anteriores de cancelación y revocación interceptan ahora read_cached, que sustituye a la última lectura individual.

Evidencia local en .t11-evidence/d-before.jsonl, d-after.jsonl, d-plan.log, d-full.xml, d-full.jsonl, d-red.log, d-sqlite2.log y d-green2.log. Para repetir la comparación usar copias desechables independientes del código. Reconstruir la anterior con un archivo de Git del HEAD inicial y las 37 rutas del ZIP de entrada, añadir únicamente tests/benchmark_t11_sql.py de T11-D y ejecutar el mismo perfil en ambas copias. No restaurar el ZIP encima del candidato final. Usar el entorno virtual existente, PostgreSQL aislado y las dos variables de conexión del proceso apuntando a vac_test en 127.0.0.1:55432/vac_t11_test con postgresql+psycopg. No guardar la URL en Git.

```powershell
docker exec vac-t11-pg-test pg_isready -U vac_test -d vac_t11_test
$env:VAC_NODE_DOCKER = "1"
New-Item -ItemType Directory -Force .t11-evidence
$id = [guid]::NewGuid().ToString()
$env:T11_SQL_OUTPUT = Join-Path $PWD ".t11-evidence/$id.jsonl"
.venv/Scripts/python -m pytest -q tests/benchmark_t11_sql.py::test_sql_profile --basetemp ".t11-$id-bench"
# Solo en la copia optimizada
.venv/Scripts/python -m pytest -q -s tests/benchmark_t11_sql.py::test_batch_plan --basetemp ".t11-$id-plan"
$env:T11_QUOTA_OUTPUT = Join-Path $PWD ".t11-evidence/$id-quota.jsonl"
.venv/Scripts/python -m pytest -q --basetemp ".t11-$id" --junitxml ".t11-evidence/$id.xml"
.venv/Scripts/ruff check --no-cache .
.venv/Scripts/python -m black --check --workers 1 backend tests agents database integration_tests
.venv/Scripts/python -m alembic heads
git diff --check
```

### Regresión acumulada

GO técnico local para T11-D. Pytest completó 815 casos en 172,00 s, sin fallos, errores ni omisiones y con el aviso previo de deprecación de Starlette TestClient. Se incluyen 96 casos sobre PostgreSQL (7 T05, 23 del motor, 20 de consolidación, 22 de lectura agrupada y 24 de cuota). Los 91 casos de cuota están incluidos en el total, con 24 compartidos con el recuento PostgreSQL. Las cargas de cuota volvieron a registrar 832 envíos simulados y 833 rechazos, cero excesos y duplicados. Se conservaron los hashes de los módulos y pruebas de cuota. Pasaron 9 casos de autenticación, 15 de seguridad T06, migraciones y generador Node en Docker sin red. Ruff y git diff --check correctos. Black verificó 176 archivos. Head único Alembic 20261215_01. OpenAPI idéntico al de T11-C (34 rutas y 50 esquemas). Activación Riot y RSO cerradas.

## Integración propuesta

Se recomienda una PR coherente con revisión por bloques y commits internos independientes sujetos a autorización. Las tres fases comparten modelos, fixtures, el proveedor y las pruebas del motor. El candidato base aún no está publicado. Varias PR encadenadas permitirían revisar menos líneas cada vez, pero crearían estados intermedios sin la protección de cuota o con tests ligados al método anterior. Si el equipo exige PR pequeñas, apilarlas A → C → D sin integrar aisladamente ni abrir la puerta de activación. En ambos casos revisar el contenido completo de los archivos nuevos además del diff de Git.

Orden de revisión: primero migraciones y restricciones, después propiedad y revocación, sincronización y transporte, reserva y testigo, por último SQL agrupado, contratos y resultados. Confirmar que 20261214_01 precede a 20261215_01 y que un downgrade con registro durable falla de forma segura. Probar reintentos y rollback, no habilitar el proveedor por configuración y comparar OpenAPI. La revisión técnica independiente es la siguiente misión. No se prepararon commits, PR, push ni merge.

## Texto para la memoria académica

El motor de adquisición presentaba un patrón de consultas N+1 al revalidar el acceso y recuperar cada resumen en una transacción independiente. La recuperación parametrizada agrupó los datos de una misma cuenta y conservó una comprobación final independiente de la autorización. En un ensayo local con PostgreSQL y transporte simulado, la consulta caliente de veinte partidas pasó de 93 a 14 sentencias. La mediana de veinte observaciones descendió de 179,59 a 30,09 ms, sin llamadas al proveedor. Las pruebas de concurrencia cubrieron titulares distintos, revocación y cancelación. Los resultados describen el entorno estudiado y no permiten inferir el rendimiento de una integración real con Riot.

## Inventario acumulado

Rama codex/siname-data-engine, HEAD a72ffbe7520bb7cca1f856d64d739f9c0361b7ba. T11-C coincidió con el checkpoint 20261215-130707-0f8a3a23 en 383 hashes, índice y estado. Copia recuperable local .t11-evidence/pre-t11d-130707.zip con 37 entradas verificadas por CRC. De 18 modificados y 19 sin seguimiento se pasó a 18 y 22. Las letras indican fases con cambios comprobados por ruta frente a los checkpoints de A y C. Cada ruta se enumera una vez según su responsabilidad principal. La implementación D de SQL se reparte entre el almacén, el servicio y sus pruebas.

### 1. Modelos y migraciones

- A · `database/migrations/versions/20261214_01_riot_scoped_snapshots.py`
- A, C · `backend/app/storage/models.py`
- C · `database/migrations/versions/20261215_01_riot_quota.py`

### 2. Persistencia

- A · `backend/app/storage/player_service.py`

### 3. Consentimiento y control de activación

- A · `backend/app/dependencies/provider_deps.py`
- A, D · `backend/app/storage/riot_sync.py`

### 4. Sincronización incremental

- A, D · `backend/app/services/riot_data_engine.py`

### 5. Proveedor Riot

- A · `backend/providers/riot/config.py`
- A, C · `backend/providers/riot/provider.py`

### 6. Transporte

- A · `backend/providers/base/client.py`
- A, C · `backend/providers/riot/client.py`

### 7. Cuota durable

- C · `backend/providers/base/quota_storage.py`
- C · `backend/providers/henrik/durability.py`
- C · `backend/providers/riot/quota.py`

### 8. Optimización SQL

- D · `tests/benchmark_t11_sql.py`
- D · `tests/test_t11_batch.py`

### 9. Endpoints

- A · `backend/app/api/data_engine_router.py`
- A · `backend/main.py`

### 10. Pruebas y aislamiento

- A · `.gitignore`
- A · `tests/isolated_postgres.py`
- A · `tests/test_api_generator.py`
- A · `tests/test_data_engine.py`
- A · `tests/test_data_engine_api.py`
- A · `tests/test_t05_postgres_integrity.py`
- A, C · `tests/test_persistence.py`
- A, C · `tests/test_riot_provider.py`
- A, C · `tests/test_riot_retry_after.py`
- A, C · `tests/test_riot_sync_contract.py`
- A, C · `tests/test_system_api.py`
- A, D · `tests/test_t11_consolidation.py`
- C · `tests/conftest.py`
- C · `tests/test_riot_quota.py`
- C · `tests/test_riot_quota_postgres.py`
- C · `tests/test_riot_quota_rules.py`
- C · `tests/test_t06_henrik_limits.py`

### 11. Documentación

- A, C · `docs/T11_RIOT_CONTRACT_MATRIX.md`
- A, C, D · `docs/T11_DATA_ENGINE.md`
- A, C, D · `docs/T11_DATA_ENGINE_VALIDATION.md`
- C, D · `docs/T11_RIOT_DURABLE_QUOTA.md`
- D · `docs/T11_DATA_ENGINE_SQL_OPTIMIZATION.md`
