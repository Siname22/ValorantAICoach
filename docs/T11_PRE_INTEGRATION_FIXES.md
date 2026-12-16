# T11-E · Correcciones previas a integración

## Actualización del 16 de diciembre · VAC-T11-F-FINAL-REMEDIATION-001

La [remediación final](T11_FINAL_REMEDIATION.md) recoge los cinco controles residuales y el procedimiento para reservas inciertas. La [matriz actual](T11_AUDIT_CLOSURE_MATRIX.md) conserva los 19 identificadores y separa el cierre técnico local de la autorización para integrar y operar.

El intento incierto se contabiliza sin reembolso durante la reconciliación autorizada. Los aumentos de cuota anunciados no elevan los techos locales. Los ajustes graduales de reloj se comprueban contra la referencia temporal. Las partidas completadas sin datos suficientes pasan a espera acotada tras tres intentos. El límite de Retry-After se comprueba antes del redondeo y la respuesta HTTP se valida de extremo a extremo.

Respecto al checkpoint de T11-E, se modificaron cuatro módulos Python, las pruebas de pila y los dos informes. Se añadió el informe T11-F. El inventario acumulado es de 60 rutas, las 58 enumeradas al final y los dos documentos enlazados arriba. Se mantiene la prohibición de activar Riot y de desplegar.

## Dictamen histórico del 16 de diciembre · VAC-T11-E-AUDIT-CLOSURE-001

**B. T11-E REQUIERE CORRECCIONES.** Se recuperó y leyó el informe original de Antigravity del 15 de diciembre. La [matriz de cierre](T11_AUDIT_CLOSURE_MATRIX.md) identifica 14 hallazgos resueltos, 4 parciales y 1 pendiente. Sustituye el bloqueo documental de la recuperación anterior. El original conserva sus conclusiones históricas.

Cuatro de los cinco P1 están resueltos. En AUD-P1-03 la cancelación del consumidor dispone de protección, pero una operación sin respuesta confirmada puede dejar la cuota bloqueada indefinidamente. Antes de recomendar integración se necesita demostrar recuperación segura para el siguiente usuario sin restituir saldo incierto. También quedan parciales AUD-P2-01, AUD-P2-02 y AUD-P3-08. AUD-P3-02 sigue pendiente cuando una partida no llega a ser resumible. AUD-P3-06 ya devuelve un error reintentable por caducidad y conserva los detalles nuevos.

Los 392 hashes de entrada coincidieron. En esta fase documental pasaron 167 regresiones ordinarias y una prueba de paginación PostgreSQL, además de compilación Python, Ruff y Black. Se contrastaron los registros integrales anteriores sin volver a ejecutar toda la misión. El inventario actual suma 59 rutas, las 58 que se detallan al final y la nueva matriz. No se recomienda integrar. La activación de Riot y la preparación para producción siguen cerradas.

16 de diciembre de 2026 · VAC-T11-E-RECOVERY-002 · SiNaMe AI Coach

Rama `codex/siname-data-engine`, base `a72ffbe7520bb7cca1f856d64d739f9c0361b7ba`. El trabajo inicial abarcaba 57 rutas. Las evidencias locales se citan respecto a `.t11-evidence/`. Todas las solicitudes de juego se simularon. Los resultados describen el candidato local.

## Reproducción del exceso de cuota

Ejecutar `python -m pytest -q tests/test_riot_quota_rules.py -k "renewed or smaller_delayed"`. El caso parametrizado usa aplicación y método por separado. El reloj parte de cero y las ventanas simultáneas admiten 4 solicitudes en 60 s y 8 en 600 s. Los tiempos se convierten a microsegundos. Cada respuesta es HTTP 200.

| Segundo | Acción y cabeceras | Resultado esperado |
|---|---|---|
| 0 | GET simulado de estado EU. Límite 4:60,8:600 y contador 2:60,2:600 | Una solicitud local y una externa |
| 50 | Mismo límite y contador 3:60,4:600 | Dos locales y una externa en la ventana corta. Dos externas en la larga |
| 50 | Serializar y restaurar el estado | Conservar ambos límites |
| 61 y 62 | Dos solicitudes sin cabeceras de cuota | Ambas admitidas |
| 63 | Intentar otra reserva | Denegada. La corta ya contiene tres locales y una externa |
| 110 y 111 | Sin cabeceras | Ambas admitidas tras vencer el límite corto observado a los 50 s |
| 112 y 650 | Intentar reservar de nuevo | Bloqueo por la ventana larga y posterior reapertura |

Antes del cambio, ambas variantes fallaron en el segundo 63 con `DID NOT RAISE Exhausted` (`recovery-red.log`). El estado solo renovaba el vencimiento cuando aumentaba la diferencia entre el contador y los envíos propios. Al rotar el consumo externo, una diferencia igual podía pertenecer a otra solicitud. Desaparecía la restricción a los 60 s aunque se hubiera observado a los 50 s.

Ahora cada ámbito y duración guarda pares de cantidad externa y vencimiento. Se conserva el máximo de los límites inferiores aún vigentes, sin sumar observaciones solapadas. Una observación igual renueva la protección. Una menor conserva su vencimiento sin borrar ni prolongar artificialmente el importe superior. El cálculo de espera contempla también cuándo sale un envío local. El formato anterior de un solo par sigue siendo válido y el contenido forma parte del resumen de integridad del libro de cuota.

El segundo caso entrega a los 50 s una respuesta iniciada a los 45 s, reduce el déficit de tres a dos y después comunica un contador antiguo de uno. Comprueba el bloqueo a los 52 y 63 s y el aprovechamiento de plazas a los 61, 62 y 110 s. Los casos de valores incompletos, duplicados, límites incompatibles y 429 se cubren en las pruebas de reglas, transporte y PostgreSQL. Un contador ausente no borra evidencia. El gasto externo posterior a la última respuesta observable sigue siendo desconocido.

## Evidencia histórica de VAC-T11-E-RECOVERY-002

La búsqueda en documentación, registros de T11 y archivos ZIP previos a las fases A, C, D y E no localizó una matriz original T11 de Antigravity. Las referencias históricas de otros hitos no permiten adjudicar identificadores ni prioridades P1, P2 o P3. La tabla recoge hallazgos verificables del proyecto. La correspondencia con esa auditoría queda sin acreditar.

| Evidencia inicial | Causa | Corrección y comprobación |
|---|---|---|
| Cuatro casos Alembic en `e-full2.log` | La migración 20261215_02 intentaba consumir filas de una ejecución offline | El árbol recibido ya usaba UPDATE por dialecto. Se conserva el escape de porcentajes de ConfigParser. Se prueban las URL simples y codificadas, el SQL offline y la migración con gasto y reserva vivos |
| Health en `e-full2.log` y `test_stack` | El doble asíncrono no representaba la consulta local y la comprobación podía consumir cuota | El árbol recibido usa salud local. El flujo integrado exige cero envíos al consultar salud |
| Ámbitos y minimización en `e-full2.log` | El caso de NA usaba el cliente EU con una URL absoluta | Se mantienen clientes regionales distintos con libro compartido. Se comprueba que la persistencia no contiene identificadores privados |
| Tres presupuestos de reintento 429 en `e-full2.log` | Se esperaba conservar el cuerpo remoto en la excepción | Se comprueba cuerpo ausente, espera y ausencia de reintentos por 429. Se prueban fecha HTTP, segundos, datos ambiguos y enfriamiento durable |
| Dos casos T06 y uno de timeline en `e-full2.log` | Las pruebas suponían que un detalle global legado autorizaba lectura | El árbol recibido exige 404 y mantiene las comprobaciones del algoritmo sobre información sintética autorizada. Se cubren dos usuarios, revocación, borrado y terceros |
| `test_bad_stats` fallaba con true, cadena numérica y decimal integral | El modelo convertía tipos antes de validar | Se validan enteros exactos no negativos antes del modelo en bajas, muertes, asistencias, puntuación y rondas. Se mantienen los ceros omitidos válidos. Veinte combinaciones de regresión |
| `e-red.log` y `e-bound.log` | La validación de ruta no vinculaba el cliente HTTP sin intermediarios al host configurado | Se conservan las restricciones de esquema, ruta y región. El transporte verifica los dos hosts configurados y la cabecera Host antes de gastar. Se rechazan NA desde EU y Host contradictorio |
| `e-red.log` sobre cancelación y procesos | Cancelar durante la reserva, envío o cierre podía dejar intentos pendientes o provocar denegaciones concurrentes | Se conserva la finalización protegida, la retirada sin envío y la espera acotada. Las pruebas comparan tickets, envíos y eventos, con dos y cuatro procesos y reinicio |
| `test_no_global`, `test_no_delete`, `test_page` y `test_prune_volume` | Acceso genérico y limpieza durante operaciones ordinarias, lecturas sin paginación acotada | Se separan los resúmenes por vínculo, se limita la poda a lotes de 500 y se pagina por fecha y clave. Se comprueban 50 000 caducados y hasta diez objetos cargados para devolver cinco |
| Ruff, Black y `e-e2e.log` | Importaciones, cierres sobre variables de bucle, formato y dependencias nativas ausentes | Se fijan los valores del reloj simulado, se normaliza el formato y se instala el lockfile con opcionales Linux en un directorio limpio |

## Ejecución y límites

PostgreSQL 16.16 en loopback, contenedor de pruebas dedicado, esquemas y bases desechables. Se usaron directorios temporales únicos. El primer intento omitió PG_CONTAINER y usó una ruta relativa para el perfil SQL. Se corrigieron ambos parámetros. Se ejecutaron por separado `tests`, `integration_tests` y `tests/benchmark_t11_sql.py` para evitar la colisión del nombre test_henrik_durability y solapamientos con los reinicios.

Node 22 Alpine con `npm ci --include=optional` en Linux, sin copiar node_modules de Windows. ESLint y compilación de producción correctos. Karma registró 127 éxitos. Playwright registró 32 éxitos en escritorio y móvil, incluidos 12 análisis axe sobre seis rutas sin infracciones detectadas. Se utilizó Chromium 159 del contenedor con el aislamiento interno del navegador desactivado para el proceso root. Los registros son `final-eslint.log`, `final-build.log`, `final-karma.log` y `final-web.log`.

Dos exportaciones independientes de OpenAPI dieron 34 rutas, 50 esquemas y SHA-256 `65b57b83d6accf083f795b565a003a460b1f7916aeba3d100e452a930342bf48`. Los dos archivos TypeScript regenerados y formateados coinciden al normalizar los finales de línea. Alembic tiene una única cabeza 20261215_02. Ruff y Black pasaron sobre backend, tests, agents, database e integration_tests (181 archivos para Black). Git solo avisó de conversión de finales de línea.


## Resultado de la recuperación

El registro inicial e-full2.log contenía 826 aciertos y 12 fallos. El cruce por clase y nombre de los XML confirmó que los 838 casos permanecen en la suite y que los doce fallos pasan. La primera corrida de recuperación detectó el host sin vincular y la ausencia del parámetro del contenedor. Los informes finales final-tests.xml, final-integration_tests.xml y final-sql.xml acreditan respectivamente 876, 35 y 4 pruebas superadas. Total de 915, sin fallos, errores ni omisiones. Los dos primeros grupos emiten el mismo aviso de obsolescencia de Starlette.

La suite incluye 67 reglas de cuota, 24 casos de cuota PostgreSQL, 3 de cuota base, 58 de T11-E, 22 de lectura agrupada y 8 de configuración Alembic. Estos subconjuntos ya están incluidos en el total. La integración prueba la persistencia tras reiniciar PostgreSQL y el cierre ante restauración de un estado anterior.

## Coste SQL

Datos de d-after.jsonl, e-sql.jsonl y final-sql.jsonl. Cada perfil contiene 260 muestras tras el calentamiento, 20 por combinación, con lotes de 5, 10 y 20. La tabla muestra 20 partidas. Los tiempos son mediana y p95 en milisegundos, con el p95 en la posición 19 de 20. Las columnas SQL y transacciones comparan T11-D con la recuperación.

| Escenario | SQL | Transacciones | Llamadas finales | T11-D ms | T11-E previa ms | Recuperación ms |
|---|---|---|---:|---|---|---|
| Frío | 174 → 171 | 50 → 49 | 22 | 392,08 / 465,83 | 370,01 / 475,31 | 449,39 / 514,27 |
| Caliente | 14 → 11 | 4 → 3 | 0 | 30,09 / 36,07 | 25,04 / 40,89 | 28,47 / 38,62 |
| Dos cuentas calientes | 28 → 22 | 8 → 6 | 0 | 31,28 / 47,25 | 25,21 / 37,88 | 29,49 / 38,74 |
| Cinco novedades | 70 → 67 | 20 → 19 | 7 | 157,54 / 176,20 | 142,37 / 184,94 | 174,56 / 194,78 |

No hubo llamadas duplicadas en las 260 muestras finales. El coste en sentencias y transacciones se mantuvo frente a la fase E anterior. Las medianas de esta ejecución fueron mayores que las de E previa en los cuatro escenarios y el p95 caliente superó al de T11-D. Las mediciones locales no aíslan el efecto de la carga del equipo. No se acredita una mejora general de latencia.

## Dictamen histórico de recuperación, sustituido por la actualización inicial

**C. T11-E BLOQUEADA — CAUSAS IDENTIFICADAS.** Las comprobaciones ejecutables pasan. Falta la matriz original de Antigravity para verificar la cobertura completa por prioridad. El siguiente paso es recuperar ese artefacto de proyecto, cruzar sus identificadores con esta evidencia y resolver cualquier diferencia antes de aceptar la misión. No se autoriza integración ni activación de Riot. Siguen pendientes RSO, autorización de producción y políticas verificadas. El testigo de integridad se limita a un host. La simulación y los análisis automáticos de accesibilidad no certifican el comportamiento del proveedor ni toda la conformidad WCAG.

## Inventario del checkpoint 20261216-103822-f9751967

30 rutas modificadas y 28 nuevas, incluido este informe. El índice permanece vacío de cambios. Las evidencias ignoradas por Git se conservan localmente.

~~~text
 M .github/workflows/ci.yml
 M .gitignore
 M backend/app/dependencies/provider_deps.py
 M backend/app/services/player_service.py
 M backend/app/storage/models.py
 M backend/app/storage/player_service.py
 M backend/app/storage/repository.py
 M backend/main.py
 M backend/providers/base/client.py
 M backend/providers/henrik/durability.py
 M backend/providers/riot/client.py
 M backend/providers/riot/config.py
 M backend/providers/riot/provider.py
 M frontend/web/src/app/core/api/api-client.service.ts
 M frontend/web/src/app/core/api/api-models.ts
 M integration_tests/test_henrik_durability.py
 M integration_tests/test_postgres_storage.py
 M integration_tests/test_t06_postgres_security.py
 M tests/conftest.py
 M tests/test_api_generator.py
 M tests/test_persistence.py
 M tests/test_player_api.py
 M tests/test_player_service.py
 M tests/test_riot_provider.py
 M tests/test_riot_retry_after.py
 M tests/test_system_api.py
 M tests/test_t05_postgres_integrity.py
 M tests/test_t06_henrik_limits.py
 M tests/test_t06_security.py
 M tests/test_timeline_service.py
?? backend/app/api/data_engine_router.py
?? backend/app/services/riot_data_engine.py
?? backend/app/storage/riot_sync.py
?? backend/providers/base/quota_storage.py
?? backend/providers/riot/quota.py
?? database/migrations/versions/20261214_01_riot_scoped_snapshots.py
?? database/migrations/versions/20261215_01_riot_quota.py
?? database/migrations/versions/20261215_02_snapshot_page.py
?? docs/T11_DATA_ENGINE.md
?? docs/T11_DATA_ENGINE_SQL_OPTIMIZATION.md
?? docs/T11_DATA_ENGINE_VALIDATION.md
?? docs/T11_PRE_INTEGRATION_FIXES.md
?? docs/T11_RIOT_CONTRACT_MATRIX.md
?? docs/T11_RIOT_DURABLE_QUOTA.md
?? integration_tests/test_t05_restart.py
?? tests/benchmark_t11_sql.py
?? tests/isolated_postgres.py
?? tests/mandatory_postgres.py
?? tests/test_data_engine.py
?? tests/test_data_engine_api.py
?? tests/test_riot_quota.py
?? tests/test_riot_quota_postgres.py
?? tests/test_riot_quota_rules.py
?? tests/test_riot_sync_contract.py
?? tests/test_t11_batch.py
?? tests/test_t11_consolidation.py
?? tests/test_t11e.py
?? tests/test_t11e_stack.py
~~~
