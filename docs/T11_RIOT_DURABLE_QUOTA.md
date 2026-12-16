# T11-C · Cuota durable de Riot

15 de diciembre de 2026 · VAC-T11-C-RIOT-DURABLE-QUOTA-001

**Ámbito local.** Solo transporte simulado. La puerta de dependencias sigue cerrada y el cliente rechaza un transporte de red incluso si recibe una instancia de cuota. La migración no inserta políticas. No existe una configuración de cuota de producción ni un comando de reinicio de saldo.

## Flujo y responsabilidades

1. RiotDataEngine sigue validando consentimiento, propiedad y lease. Las ventanas se comparten entre titulares del mismo dominio de aplicación. El permiso de un jugador nunca concede presupuesto HTTP.
2. RiotProvider inyecta RiotQuota y el transporte en RiotHTTPClient. El bucle base revisa el cooldown de instancia antes de cada intento. ReservedTransport protege cada envío de HTTPX, también el acceso directo al AsyncClient. El único transporte interno admisible en esta fase es exactamente httpx.MockTransport. Las pruebas históricas de parseo sustituyen explícitamente la fábrica por un router respx aislado. Las pruebas T11-C recorren la reserva real.
3. classify verifica GET, HTTPS, host, puerto, ruta y región efectivos. Convierte la URL a una clave de cardinalidad limitada. Las operaciones de cuenta y shard usan clúster continental. Estado, historial y detalle usan shard VAL. Historial y detalle comparten servicio. Ninguna clave incluye usuario, PUUID, identificador de partida o URL.
4. RiotQuota.reserve(route) devuelve un ticket nuevo solo tras confirmar la transacción. Cada reintento vuelve a reservar. La cola asíncrona local serializa tareas de la misma instancia. Otros procesos compiten por la fila del dominio. Un intento pendiente impide admitir otro incluso cuando queda capacidad. No se mantiene ninguna transacción abierta durante HTTP.
5. RiotQuota.finish(ticket, status, headers) confirma el consumo y las restricciones al recibir las cabeceras, antes de leer o validar el cuerpo. No hay devolución de saldo por error, timeout o JSON inválido. Una respuesta 502 completada puede dar lugar a otro intento con ticket nuevo. Sin respuesta verificable el intento queda pendiente y bloquea el dominio. La cancelación de un hilo SQL no equivale a rollback. El hilo puede terminar más tarde sin que eso autorice otro envío.

## Modelo y decisión de persistencia

La revisión Alembic `20261215_01`, posterior a `20261214_01`, crea `riot_quota(domain, state)`. La clave primaria de 32 caracteres indexa el dominio opaco y es el único orden de bloqueo necesario. SQL comprueba longitud y nulabilidad. El contrato Pydantic estricto valida los tipos, el formato hexadecimal, las rutas, las ventanas positivas únicas, el orden temporal, los tickets, los ámbitos y las esperas.

A diferencia de las cinco tablas propuestas en T11-A, una fila contiene la política versionada con vencimiento, ventanas por ámbito, generación aleatoria, última hora observada, intento pendiente, eventos de consumo y cooldowns. Se puede verificar su integridad con un solo resumen. Es una elección conservadora para el volumen local. Cada mutación reescribe el documento y el trabajo crece con los eventos vigentes. Antes de escalar, comparar con un historial normalizado indexado por dominio, ámbito y tiempo manteniendo el cierre de recuperación.

El esquema funciona en SQLite para migraciones. La autoridad de ejecución exige PostgreSQL. Downgrade solo si la tabla está vacía, con bloqueo exclusivo en PostgreSQL. Un dominio existente, incluso sin consumo, impide descartar el registro. Las pruebas crean sus propias políticas, filas y testigos en esquemas temporales.

## Algoritmo e invariantes

- Se exige una política explícita para los cuatro ámbitos de una ruta admitida. El alcance global es una protección interna que debe configurarse de forma autorizada. No se deduce una cuota global oficial. No se asignan valores por defecto. Un cambio de política, revisión o vigencia cierra la admisión hasta reconciliar el historial.
- Con commit síncrono, espera de fila de 500 ms y sentencia de 2 s, SELECT FOR UPDATE obtiene la fila. Se comparan política y testigo. PostgreSQL aporta clock_timestamp en microsegundos UTC. Se contrasta con el reloj de pared y una referencia monotónica del proceso, con tolerancia local de un segundo. El retroceso respecto al estado confirmado bloquea la operación.
- Para cada ventana de duración W se cuentan los eventos en (ahora − W, ahora]. Un evento que alcanza exactamente W deja de contar. El instante registrado es la finalización, que conserva el consumo durante una ventana completa después del envío. La espera es el máximo de las ventanas agotadas. Una denegación no modifica ninguna ventana. Al admitir se eliminan eventos fuera del mayor horizonte y se persiste un único pendiente.
- Una demora de admisión superior a dos segundos o vigencia agotada tras confirmar impide enviar. El ticket pendiente bloquea el siguiente intento. Un ticket incorrecto o duplicado no puede cerrar la reserva. No se infiere que un intento incierto nunca salió.
- La operación guarda una generación nueva y escribe el SHA-256 canónico de la fila en un archivo externo preexistente con fsync antes del commit. Se comparte write_witness con HenrikDev y se conservan políticas y tablas separadas. Un fallo después de escribir y antes del commit puede bloquear por discrepancia. Esta pérdida de disponibilidad es intencionada.

## Cabeceras y recuperación

El [portal oficial](https://developer.riotgames.com/docs/portal) distingue aplicación, método y servicio por región. Exige detener los envíos durante Retry-After tras un 429 y contempla 429 sin X-Rate-Limit-Type. La [matriz](T11_RIOT_CONTRACT_MATRIX.md) separa estos hechos de las decisiones siguientes.

- Un 429 no se reintenta dentro de la operación. application, method y service restringen el ámbito correspondiente. Si falta el tipo o resulta desconocido, se bloquea el dominio. Un 503 con Retry-After también bloquea el dominio. La espera local de instancia puede restringir más de una ruta.
- El registro acepta segundos enteros decimales dentro del rango de representación implementado, con mínimo local de un segundo. Ausencia en 429, formato ambiguo, fecha HTTP o valor extremo dejan el ámbito cerrado sin plazo. El cliente de instancia puede interpretar una fecha HTTP, pero nunca puede saltarse el registro persistente.
- Las parejas límite y contador de aplicación y método se interpretan provisionalmente como listas cantidad:segundos. Una pareja incompleta, repetida, inválida o distinta de la política cierra el ámbito. Un contador saturado o superior a lo contabilizado bloquea durante la ventana entera. Un valor menor no borra consumo. La ausencia de ambas cabeceras conserva las protecciones existentes.
- Tras un fallo transitorio de conexión anterior a la reserva, volver a validar fila, política, reloj y testigo. Si hay pendiente, restauración divergente, pérdida del testigo o bloqueo ambiguo, detener los trabajadores, aislar la identidad de cuota y conservar las evidencias. Conciliar las reservas y los plazos con una fuente autorizada antes de cualquier reaprovisionamiento supervisado. No copiar el hash desde una base restaurada, borrar la fila, cambiar de dominio ni reiniciar para recuperar saldo.
- La garantía presupone un solo PostgreSQL autoritativo y un testigo independiente y común a todos los escritores del dominio. No cubre restaurar simultáneamente ambas copias al mismo punto, una partición con dos primarios, manipulación privilegiada o un salto sincronizado de todos los relojes tras un reinicio. El archivo local sirve para procesos del mismo host. Antes de operar en varios hosts hace falta almacenamiento de continuidad compartido y verificado, además de vincular de forma exclusiva la credencial al dominio. No se observa el consumo ajeno de servicios compartidos.

## Evidencias y reproducción

Desde la raíz, configurar T11_TEST_DATABASE_URL y T05_TEST_DATABASE_URL en el proceso con el mismo destino autorizado de pruebas. SQLAlchemy postgresql+psycopg, vac_test en 127.0.0.1:55432/vac_t11_test, contenedor vac-t11-pg-test. No usar ninguna base operativa. El entorno de esta ejecución fue Windows, Python 3.12.13 y Docker Desktop.

```powershell
docker exec vac-t11-pg-test pg_isready -U vac_test -d vac_t11_test
$env:VAC_NODE_DOCKER = "1"
New-Item -ItemType Directory -Force .t11-evidence
$id = [guid]::NewGuid().ToString()
$env:T11_QUOTA_OUTPUT = Join-Path $PWD ".t11-evidence/$id.jsonl"
.venv/Scripts/python -m pytest -q --basetemp ".t11-$id" --junitxml ".t11-evidence/$id.xml"
.venv/Scripts/ruff check --no-cache .
.venv/Scripts/python -m black --check --workers 1 backend tests agents database integration_tests
git diff --check
```

Para repetir solo T11-C seleccionar tests/test_riot_quota.py, tests/test_riot_quota_rules.py y tests/test_riot_quota_postgres.py. Emplear un archivo JSONL nuevo por ejecución. Los casos con PostgreSQL requieren la variable de conexión. El modo Docker de Node usa la imagen local sin red.

### Resultado de la regresión

793 pruebas superadas en 170,02 s, 0 fallidas, 0 omitidas y 1 aviso de deprecación de Starlette TestClient. De ellas, 91 corresponden a T11-C (3 de contrato y migración, 64 de reglas y 24 sobre PostgreSQL). Los 74 casos PostgreSQL incluyen además los 7 de T05, 23 del motor y 20 de consolidación. Pasaron las 9 pruebas de autenticación y 15 de seguridad T06, el generador Node 22.24.0 aislado y la regresión de Henrik. OpenAPI local idéntico al de T11-A, con 34 rutas y 50 esquemas. Ruff, Black sobre 174 archivos y git diff --check correctos. Head único Alembic 20261215_01.

El ciclo inicial de pytest reprodujo dos fallos en tests/test_riot_quota.py antes de corregirlos. Se permitía llegar al transporte sin cuota y faltaba la tabla. El siguiente lote de contrato pasó 118 casos. La prueba de frontera se amplió al incorporar el motor. Seis estados incoherentes fueron aceptados antes de introducir validación cruzada. Tras corregirlo pasaron los 64 casos de reglas. Los resultados completos están en .t11-evidence/c-full1.log y c-full1.xml.

Se ejecutaron tres procesos spawn sincronizados por barrera para la última plaza, con una única admisión. Un trabajador terminó abruptamente tras confirmar y otro proceso rechazó la reserva siguiente. Otro escenario conservó el 429 tras reiniciar. Se cerró deliberadamente una conexión psycopg y se retuvo una fila hasta agotar la espera. En ambos casos hubo cero envíos durante el fallo y se verificó la recuperación. Se simularon una respuesta sin confirmación final y una restauración de la fila anterior conservando el testigo. No se restauró el servidor completo ni se probó una conmutación entre máquinas.

### Carga medida

Una tarea por usuario lógico y una operación por tarea, un proceso, un dominio por escenario, hasta ocho operaciones dentro del semáforo y un envío simultáneo por dominio. Se midió desde la entrada al semáforo adquirido hasta la decisión final, incluida la cola del dominio y la confirmación de los aceptados. La espera exterior al semáforo queda excluida. El rendimiento incluye todo el lote. Mediana y percentiles por rango superior en milisegundos, p99 solo desde 100 muestras. Una ejecución por tamaño en la regresión final, sin extrapolar a tráfico externo.

La ventana sintética de 60 s permitía la mitad entera del número de usuarios, la de 600 s el doble de esa capacidad, en los cuatro ámbitos. No son valores asignados por Riot.

| Usuarios | Admitidas | Rechazadas | Envíos | Exceso | p50 | p95 | p99 | Decisiones/s | Envíos/s |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 5 | 2 | 3 | 2 | 0 | 135,385 | 152,850 | — | 32,31 | 12,92 |
| 10 | 5 | 5 | 5 | 0 | 207,914 | 263,493 | — | 35,43 | 17,72 |
| 50 | 25 | 25 | 25 | 0 | 203,532 | 351,984 | — | 39,16 | 19,58 |
| 100 | 50 | 50 | 50 | 0 | 207,270 | 367,412 | 375,221 | 38,56 | 19,28 |
| 500 | 250 | 250 | 250 | 0 | 212,158 | 455,503 | 495,506 | 32,66 | 16,33 |
| 1.000 | 500 | 500 | 500 | 0 | 298,823 | 536,953 | 640,927 | 27,64 | 13,82 |

En .t11-evidence/c-full1.jsonl se registraron 1.665 decisiones, 832 aceptaciones, 833 rechazos por agotamiento y 832 envíos. Cada escenario comprobó igualdad entre capacidad, admitidos, identificadores únicos enviados y eventos persistidos. Cero excesos, duplicados, esperas SQL agotadas, fallos de persistencia, deadlocks o resultados inciertos en las cargas. No se midieron esperas internas de PostgreSQL que acabaran sin error. Las pruebas de fallo inducido se contabilizan aparte.

RiotQuota.metrics agrupa contadores por instancia y tiempos acumulados en nanosegundos para reserva, finalización y cola. Distingue agotamiento, cooldown, pendiente, continuidad, fallos de persistencia y errores SQL. No usa nombres de usuario, identificadores de dominio, rutas libres o tickets como etiquetas. El registro durable conserva la trazabilidad temporal mínima. Los contadores del proceso se pierden al reiniciar.

## Propuesta original de T11-D y revisión Git

La [validación posterior de T11-D](T11_DATA_ENGINE_SQL_OPTIMIZATION.md) documenta
la ejecución de esta propuesta. Se conservaron las 91 pruebas de cuota y no hubo
cambios en su implementación. Las mediciones de esta sección corresponden a T11-C.

La lectura caliente de 20 partidas volvió a producir 93 sentencias SQL y 0 envíos en 206,339 ms (.t11-evidence/c-engine.jsonl). Desglose del camino actual con manifiesto válido:

- Purga y grant, 3 + 3 sentencias.
- Manifiesto y 20 resúmenes, 21 × 4 sentencias. Cada lectura ejecuta dos SET LOCAL, autoriza la cuenta y recupera una clave.
- Revalidación final, 3 sentencias.

Propuesta sin implementar: conservar la purga, agrupar autorización, manifiesto y SELECT de los resúmenes por IN en una transacción corta, reordenar por manifiesto y conservar la revalidación independiente al final. Verificar operación, FK, usuario, PUUID, región, versión, consentimiento y vencimiento de cada registro. Si falta uno, volver al camino incremental con su lease y fencing sin devolver datos parciales como completos. Comparar SQL, p50 y p95 para 5, 10 y 20, con revocación entre lectura y retorno, expiración y sustitución del consentimiento. No se modificó la sincronización en esta fase.

Para revisar, comparar primero HEAD con el ZIP de entrada de T11-C y luego las rutas coincidentes del ZIP con el candidato actual. Incorporar en la revisión los archivos sin seguimiento. Separar lógicamente esquema y testigo compartido, algoritmo y transporte, pruebas y documentación. Evitar integrar una migración sin modelo ni un cliente sin su puerta de cierre. Revisar especialmente el helper compartido de Henrik y el downgrade. Antes de integrar repetir la suite en CI con PostgreSQL y Node disponibles, revisar el diff preparado y pedir autorización de Git. No hay commit ni publicación.

## Memoria académica

El subsistema centraliza en PostgreSQL el presupuesto compartido por los usuarios de una aplicación. Cada intento se contabiliza de forma atómica en varias ventanas temporales. Un testigo independiente permite detectar la restauración aislada de una versión anterior. Los ensayos locales con 1.665 operaciones lógicas registraron 832 envíos simulados y ningún exceso sobre la capacidad de cada escenario. La exclusión de intentos pendientes limita el rendimiento y favorece la conservación del presupuesto ante fallos. La validez experimental se restringe a un host, políticas sintéticas y transporte simulado. La aprobación de Riot, la verificación de identidad, la administración de políticas y la continuidad entre máquinas siguen pendientes.

## Inventario por fase

Rama codex/siname-data-engine, HEAD a72ffbe7520bb7cca1f856d64d739f9c0361b7ba. Entrada de 15 modificados y 12 sin seguimiento, salida de 18 y 19. Copia local de las 27 rutas en .t11-evidence/pre-t11c-114326.zip. El checkpoint inicial coincidió en 376 hashes y metadatos Git.

### Pendientes de T11-A sin cambios en T11-C

- `.gitignore`
- `backend/app/dependencies/provider_deps.py`
- `backend/app/storage/player_service.py`
- `backend/main.py`
- `backend/providers/base/client.py`
- `backend/providers/riot/config.py`
- `tests/test_api_generator.py`
- `tests/test_t05_postgres_integrity.py`
- `backend/app/api/data_engine_router.py`
- `backend/app/services/riot_data_engine.py`
- `backend/app/storage/riot_sync.py`
- `database/migrations/versions/20261214_01_riot_scoped_snapshots.py`
- `tests/isolated_postgres.py`
- `tests/test_data_engine.py`
- `tests/test_data_engine_api.py`
- `tests/test_t11_consolidation.py`

### Pendientes de T11-A ampliados en T11-C

- `backend/app/storage/models.py`
- `backend/providers/riot/client.py`
- `backend/providers/riot/provider.py`
- `tests/test_persistence.py`
- `tests/test_riot_provider.py`
- `tests/test_riot_retry_after.py`
- `tests/test_system_api.py`
- `docs/T11_DATA_ENGINE.md`
- `docs/T11_DATA_ENGINE_VALIDATION.md`
- `docs/T11_RIOT_CONTRACT_MATRIX.md`
- `tests/test_riot_sync_contract.py`

### Rutas añadidas al conjunto pendiente en T11-C

- `backend/providers/henrik/durability.py`
- `tests/conftest.py`
- `tests/test_t06_henrik_limits.py`
- `backend/providers/base/quota_storage.py`
- `backend/providers/riot/quota.py`
- `database/migrations/versions/20261215_01_riot_quota.py`
- `docs/T11_RIOT_DURABLE_QUOTA.md`
- `tests/test_riot_quota.py`
- `tests/test_riot_quota_postgres.py`
- `tests/test_riot_quota_rules.py`
