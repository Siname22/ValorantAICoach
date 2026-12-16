# T11-A · Validación del candidato SiNaMe Data Engine

15 de diciembre de 2026 · VAC-T11-FINAL-CONSOLIDATION-001 · **GO condicionado** para continuar en local. Activación externa bloqueada.

## Alcance e integridad

Rama `codex/siname-data-engine`, HEAD `a72ffbe7520bb7cca1f856d64d739f9c0361b7ba`. El manifiesto de las 11:26 coincidió en 374 hashes, índice, estado y worktrees. Copia local de las 23 rutas iniciales comprobada por CRC en `.t11-evidence/pre-final-112600.zip`. Un solo escritor. Sin cambios de dependencias, credenciales, despliegue o Git publicado.

[Arquitectura y ciclo de vida](T11_DATA_ENGINE.md) · [Matriz de Riot](T11_RIOT_CONTRACT_MATRIX.md)

## Resultados reproducibles

Python 3.12.13, SQLAlchemy con psycopg 3.3.4, PostgreSQL 16.16 en `vac-t11-pg-test`, único puerto publicado 127.0.0.1:55432. Se verificaron pg_isready, usuario vac_test y base vac_t11_test. Las fixtures originales exigían otros puertos. Ahora validan driver, host, puerto y base, rechazan parámetros externos, crean un esquema aleatorio por prueba y lo retiran al terminar. Mantienen los destinos históricos para CI. Emplear solo la URL local autorizada en la sesión, sin registrarla.

```powershell
# Desde la raíz, con T05_TEST_DATABASE_URL ya inyectada en el proceso
$env:T11_TEST_DATABASE_URL = $env:T05_TEST_DATABASE_URL
$env:VAC_NODE_DOCKER = "1"
$env:T11_BENCHMARK_OUTPUT = Join-Path $PWD (".t11-evidence/" + [guid]::NewGuid() + ".jsonl")
New-Item -ItemType Directory -Force .t11-evidence
.venv/Scripts/python -m pytest -q --basetemp (".t11-" + [guid]::NewGuid())
.venv/Scripts/python -m pytest -q tests/test_t05_postgres_integrity.py tests/test_data_engine.py tests/test_t11_consolidation.py
.venv/Scripts/ruff check --no-cache .
.venv/Scripts/python -m black --check --workers 1 backend tests agents database integration_tests
git diff --check
```

| Ejecución | Pasan | Fallan | Omitidas | Avisos |
|---|---:|---:|---:|---:|
| Regresión completa, 73,30 s | 702 | 0 | 0 | 1 |
| Subconjunto PostgreSQL repetido, 27,39 s | 50 | 0 | 0 | 1 |

Los 50 casos (7 T05 y 43 del candidato) y el caso Node están incluidos en la regresión. El aviso corresponde a la deprecación de httpx en Starlette TestClient. El recuento previo 667/8 procede del handoff y no representa toda la colección encontrada. Una repetición intermedia en el sandbox falló al acceder al directorio temporal de pytest en Windows. La repetición completa del subconjunto con acceso local terminó correctamente. Ruff, Black (168 archivos) y diff --check pasaron.

- Migración desde base hasta head, downgrade a 20261212_01, reaplicación 20261214_01 y segundo upgrade head. Se eliminó el snapshot privado, se conservó el legado y no se concedió consentimiento. El downgrade es destructivo para datos privados.
- Dos procesos sincronizados por barrera compitieron por un lease. Solo uno obtuvo el token. La expiración permite tomar otro y el antiguo no puede escribir ni liberar el nuevo. Se probaron revocación durante lectura, descarga y liberación, cancelación durante SQL, eliminación en cascada, aislamiento, caducidad y recuperación.
- Se acotaron las esperas por transacción del almacén Riot. Una fila bloqueada causó indisponibilidad antes de transporte y la sincronización funcionó tras soltarla. Un pg_sleep de 4 s provocó 57014 con límite de 2 s y revirtió un cambio de consentimiento. El límite de bloqueo es 500 ms. Son decisiones locales. No cubren espera de pool o caída de red.
- El cliente revalida el bloqueo en cada intento, incluido el posterior a un 502. Un 503 con Retry-After aplaza nuevos intentos. Los 429 ambiguos cierran la instancia. Se reforzó la lectura por cuenta y operación y se rechazó el identificador reservado manifest para evitar colisión con la clave de control.
- Node 22.24.0, imagen node:22-alpine sin red. El caso test_api_generator ejecutó generate-api.mjs sobre OpenAPI sintético y verificó firmas y región opcional. Solo usa módulos nativos. npm 10.9.9 disponible, sin instalaciones. Con OpenAPI real local de HEAD y candidato se conservaron las 31 rutas y 49 esquemas anteriores, se añadieron 3 rutas HTTPBearer y RiotSyncResult. El generador produjo el mismo cliente y 11 líneas adicionales de modelos. Falta integrar los métodos T11 en Angular. No se ejecutó una compilación Angular.

## Validación posterior de T11-D

[Comparación reproducible e inventario](T11_DATA_ENGINE_SQL_OPTIMIZATION.md).
En caliente para 20 partidas se midieron 14 sentencias y 4 transacciones, con
mediana de 30,09 ms y cero llamadas simuladas. La regresión acumulada pasó
815 casos sin fallos ni omisiones. Los datos siguientes conservan la línea base
histórica de T11-A.

## Eficiencia observada en T11-A

Una ejecución por fila con AsyncMock, reloj de caducidad simulado y tiempo real perf_counter. Incluye PostgreSQL local y planificación de tareas, sin latencia de Riot. Evidencia local en `.t11-evidence/finalrun.jsonl`. Aciertos y fallos cuentan resúmenes reutilizados y detalles solicitados. Las llamadas incluyen shard e historial. Evitadas es la diferencia frente al modelo frío N+2, no otra medición de red. SQL incluye SET LOCAL. Duplicados por cuenta y partida y errores inesperados fueron cero en todas las filas.

| Escenario | Llamadas | Aciertos | Fallos | Evitadas | SQL | ms |
|---|---:|---:|---:|---:|---:|---:|
| Fría 5 | 7 | 0 | 5 | 0 | 86 | 139,257 |
| Inmediata 5 | 0 | 5 | 0 | 7 | 33 | 48,022 |
| Fría 10 | 12 | 0 | 10 | 0 | 141 | 233,026 |
| Inmediata 10 | 0 | 10 | 0 | 12 | 53 | 83,319 |
| Fría 20 | 22 | 0 | 20 | 0 | 251 | 398,018 |
| Inmediata 20 | 0 | 20 | 0 | 22 | 93 | 160,235 |
| Manifiesto vencido 20 | 2 | 20 | 0 | 20 | 171 | 269,948 |
| 1 nueva de 20 | 3 | 19 | 1 | 19 | 175 | 267,230 |
| 3 nuevas de 20 | 5 | 17 | 3 | 17 | 183 | 281,268 |
| 5 nuevas de 20 | 7 | 15 | 5 | 15 | 191 | 301,745 |
| Cinco consultas calientes de 20 | 0 | 100 | 0 | 110 | 465 | 665,713 |
| Motor recreado, 20 | 0 | 20 | 0 | 22 | 93 | 131,412 |

Tras avanzar 61 s se observó 2+k para k detalles nuevos. El manifiesto caliente evitó todo transporte pero el coste SQL sigue creciendo con N. Agrupar lecturas manteniendo la validación final merece una prueba separada.

| Dos titulares, 2 partidas cada uno | Llamadas | Aciertos | Fallos | Interrupciones esperadas | ms |
|---|---:|---:|---:|---:|---:|
| Sin interrupción | 8 | 0 | 4 | 0 | 128,959 |
| Revocación | 7 | 0 | 3 | 1 | 140,857 |
| Cancelación | 7 | 0 | 3 | 1 | 128,603 |
| Consentimiento vencido | 7 | 0 | 3 | 1 | 150,532 |

En cada interrupción se dejó de enviar un detalle frente a los ocho envíos normales. El primer titular no dejó snapshots ni lease y el segundo recuperó sus dos resúmenes. El transporte ya iniciado se contabiliza. No se deduplica entre propietarios.

## T11-C · Diseño original de T11-A

La [implementación y validación posterior](T11_RIOT_DURABLE_QUOTA.md) utiliza una fila por dominio y un único pendiente. La regresión de T11-C pasó 793 pruebas, incluidas 74 sobre PostgreSQL y 91 específicas de cuota con solapamiento de 24 casos. El diseño siguiente documenta el punto de partida.

1. Introducir RiotQuota.reserve(scope, attempt_id), finish(ticket, status, headers) y close_unknown(ticket). Scope contiene dominio opaco de credencial, ruta regional efectiva, servicio y plantilla de método. Ningún PUUID, URL con identificadores, secreto ni cuerpo. Un adaptador asíncrono debe invocarlo inmediatamente antes de cada envío físico, también tras errores de red. Una admisión previa al bucle no basta.
2. Migración posterior a 20261214_01 con tablas riot_quota_policy (origen autorizado, versión y vigencia), riot_quota_scope (clave única por ámbito, generación, último reloj, bloqueo hasta fecha o indefinido), riot_quota_window (ámbito, duración, capacidad autorizada), riot_quota_attempt (UUID único, generación, estado, instante de reserva y resolución) y asociación intento-ventana indexada por ventana y tiempo. Inicializar cerrado sin asignaciones. Prohibir downgrade operativo con reservas vivas y exigir reconciliación antes de reabrir.
3. En una transacción PostgreSQL con commit síncrono, bloquear filas en orden global, región, servicio y método. Aplicar todas las ventanas simultáneas autorizadas. El ámbito global coordina el cierre común y solo impone capacidad numérica cuando esté asignada. Usar clock_timestamp tras bloquear, contrastar con observación previa y referencia monotónica. Rechazar configuración incompleta, deriva excesiva, estado ausente, timeout o error de commit. No deducir valores de ejemplos del portal. Contabilizar pendientes y consumos en todas las ventanas. Si alguna falla, revertir todo. Confirmar antes de HTTP y no mantener locks durante la red.
4. Cada retry consume otra reserva. Un ticket es de un solo uso, con generación y plazo de despacho. Nunca reenviar automáticamente un ticket incierto. Conservar su coste y bloquear ante resultados ambiguos hasta reconciliar. Al resolver, impedir que una respuesta tardía acorte un bloqueo. Para 429 aplicar el máximo del plazo vigente y Retry-After en segundos al ámbito identificado. Si falta ámbito, ampliar el cierre. Si falta duración válida, cierre indefinido. No reintentar el 429. Tratar 503 con espera como indisponibilidad. Las cabeceras solo pueden restringir la política verificada. Un cierre no puede retirar tráfico en vuelo.
5. Reutilizar de Henrik DurableQuota la transacción corta, validación de reloj, retirada de tareas canceladas y testigo externo de generación escrito antes del commit. Diseñar un testigo compartido por dominio y serializado entre procesos. Ante restore, inconsistencia o reinicio con intentos pendientes, cerrar hasta verificar la continuidad. No reutilizar la fila singleton, el RPM ni el fichero local como coordinador distribuido. La cuota de servicio compartida con terceros no es observable íntegramente.
6. Medir reservas, denegaciones, saturación por ventana, 429 por ámbito, pendientes, retrasos SQL y cierres. Correlacionar por UUID opaco. Probar dos procesos y regiones, métodos solapados, última plaza, rollback, crash antes y después del envío, cancelación, restart, restore, reloj regresivo, caída SQL, cabeceras contradictorias y 429 concurrente con backoff. Criterio de aceptación sin red externa, cero envíos sin reserva confirmada y cero reaperturas por pérdida de estado.

## Texto para la memoria académica

El prototipo implementa una adquisición incremental que separa autorización local, transporte y persistencia por cuenta. La evaluación con PostgreSQL y un proveedor simulado verificó el aislamiento entre titulares, la recuperación de bloqueos y la reducción de solicitudes al reutilizar datos. Para veinte partidas, las llamadas pasaron de veintidós en frío a cero en la consulta inmediata y a dos al caducar el manifiesto sin novedades. La persistencia mantuvo un coste de lectura significativo. En T11-C se verificó la cuota durable con transporte simulado. Quedan pendientes la identidad verificada por RSO y la conexión con los consumidores de informes. Los resultados no acreditan el rendimiento de Riot ni autorización para operar en producción.
