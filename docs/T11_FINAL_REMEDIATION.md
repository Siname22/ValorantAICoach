# T11-F · Correcciones residuales del Data Engine

**VAC-T11-F-FINAL-REMEDIATION-001 · 16 de diciembre de 2026**

**A. T11-F COMPLETADA — CANDIDATO LISTO PARA REVISIÓN FINAL.** Se cerraron los cinco casos del prototipo local. La autorización de integración Git corresponde al propietario tras la revisión. Riot sigue desactivado y producción continúa bloqueada.

| Grupo | Resultado | Evidencia local |
|---|---:|---|
| Backend | 889 | `f-integral-tests.xml` |
| Integración, persistencia y reinicio | 35 | `f-integral-integration_tests.xml` |
| Rendimiento y plan SQL | 4 | `f-integral-sql.xml` |
| Karma | 127 | `f2-test.log` |
| Playwright, incluidos 12 análisis axe | 32 | `f2-e2e.log` |

Los XML de Python suman 928 casos, con cero errores, fallos y omisiones. La comparación por módulo, nombre y multiplicidad con los tres XML de T11-E conservó sus 915 casos y añadió 13. Backend e integración emitieron el aviso de obsolescencia de Starlette. PostgreSQL 16.16 se ejecutó en el contenedor dedicado, con bases y esquemas aislados. Las pruebas utilizaron transportes simulados y directorios temporales propios.

Base `codex/siname-data-engine` en `a72ffbe7520bb7cca1f856d64d739f9c0361b7ba`. Antes de editar coincidieron los 393 hashes del checkpoint `20261216-121151-4e5f33ec`. Se trabajó sobre los cinco casos abiertos de la [matriz](T11_AUDIT_CLOSURE_MATRIX.md). Se mantienen los resultados históricos de T11-E y el original de Antigravity.

## Coste SQL y variabilidad observada

Se compararon por tamaño, escenario y repetición los 260 registros de `final-sql.jsonl` y `f-integral-sql.jsonl`. Coinciden los seis contadores de sentencias, transacciones, llamadas, duplicados, aciertos y fallos de caché en cada registro. Se repitieron aparte los siete escenarios de 20 partidas en `f-repeat-sql.jsonl`, otras 140 muestras. Ningún envío duplicado en ambas series F.

La tabla muestra 20 partidas, con 20 mediciones por escenario y serie. Tiempos en milisegundos, mediana y p95 por rango más próximo (posición 19).

| Escenario | SQL / transacciones / llamadas | T11-E | T11-F integral | T11-F repetición |
|---|---|---|---|---|
| Frío | 171 / 49 / 22 | 449,39 / 514,27 | 586,50 / 1 027,99 | 516,97 / 617,19 |
| Caliente | 11 / 3 / 0 | 28,47 / 38,62 | 35,47 / 63,21 | 33,21 / 47,95 |
| Dos cuentas calientes | 22 / 6 / 0 | 29,49 / 38,74 | 38,72 / 78,68 | 33,17 / 56,79 |
| Cinco novedades | 67 / 19 / 7 | 174,56 / 194,78 | 220,59 / 383,21 | 191,27 / 241,58 |

**Riesgo para revisión.** En ambas corridas locales F las medianas superaron a las históricas de E. El tiempo mediano medido dentro de las sentencias en caliente también subió, de 11,86 ms a 15,60 y 14,18 ms. El contraste histórico no permite separar carga del entorno y coste del código. No se acredita equivalencia de latencia. Conviene contrastar ambas versiones bajo carga controlada antes de establecer objetivos de producción. La paginación con 500 filas adicionales devolvió cinco resultados en 26,62 ms, cargando diez objetos y 116 977 bytes de pico en tracemalloc (`f-repeat.log`). Al terminar quedaban cero esquemas de prueba T05 y T11 con sufijo UUID.

## AUD-P1-03 · Reservas de resultado incierto

La cancelación del consumidor sigue protegida en el transporte. Si una respuesta llega, el transporte termina la reserva y procesa sus cabeceras. Si el envío se descarta antes de llegar al transporte interno, se retira la reserva sin cargo. Ante una pérdida de conexión sin recibo, `pending` persiste y sigue cerrando el dominio incluso tras reiniciar. Ninguna petición de usuario puede reconciliarlo.

Se añadió `RiotQuota.reconcile_uncertain(ticket, generation)` en `backend/providers/riot/quota.py` para mantenimiento administrativo fuera de línea. La transacción bloquea la fila, valida política, testigo y reloj y comprueba la generación y el ticket exactos. Rechaza una reserva con menos de 60 s de antigüedad, dos veces el plazo del transporte. La antigüedad por sí sola nunca resuelve la reserva.

Se carga el intento en el instante de reconciliación con `uncertain=true` y se conserva la historia previa. La espera global cubre desde ese momento la ventana más larga de toda la política. Se mantienen los déficits y las esperas más largas o indefinidas. El testigo se actualiza antes del commit por la vía habitual. Un segundo intento con la misma generación o un recibo que llegue tras el cierre no puede duplicar ni reembolsar el gasto. Los campos opcionales nuevos se omiten cuando están vacíos para mantener el resumen de integridad del formato anterior.

### Procedimiento para una persona autorizada

1. Confirmar el incidente y la autorización de mantenimiento. Detener y aislar a todos los emisores del dominio. Confirmar que no hay tareas vivas que puedan enviar o completar la solicitud. Los 60 s son una defensa adicional y no sustituyen esa comprobación.
2. Contrastar la política vigente, la hora, el ticket y la generación con la evidencia de continuidad. Si existe una respuesta auténtica aún correlacionable, aplicar el cierre ordinario con sus cabeceras completas. No reconstruir una respuesta ficticia.
3. Si no hay recibo y se ha podido descartar una restricción externa adicional, aplicar la operación interna una vez bajo autorización administrativa. Registrar responsable, motivo, generación, fecha y resultado en el expediente autorizado sin copiar identificadores personales ni credenciales. El control de identidad del operador corresponde al entorno de administración. No se añadió una ruta HTTP, tarea automática ni permiso para operar sobre un proveedor real.
4. Si hay un 429 de duración desconocida, una discrepancia de testigo, una restauración dudosa, un reloj no fiable, una política caducada o no se pueden detener los emisores, mantener el cierre. Escalar al responsable de continuidad. Nunca editar el JSON, recrear la fila ni sustituir el testigo para recuperar saldo.
5. Comprobar el evento incierto y la espera efectiva. Solo tras vencer todas las restricciones podrá concederse otra reserva bajo la política original. La transición permite recuperar disponibilidad sin poner los contadores a cero.

**Evidencia.** `test_t11f_uncertain_admin_recovery` simula un timeout en PostgreSQL y lee el estado desde otra instancia. Verifica rechazo temprano, generación incorrecta, cargo previo e incierto, testigo, rechazo de repetición y recibo tardío, denegación hasta un microsegundo antes de 600 s y admisión al vencer la espera. `test_t11f_uncertain_cannot_override_longer_hold` comprueba ticket erróneo y conservación de una espera de 1 200 s. El reloj de estos casos es sintético.

## AUD-P2-01 · Cambios de límites

`State._headers` exige las mismas duraciones y pares completos para aplicación y método. Una reducción por debajo de lo autorizado, una duración incompatible o una cabecera inválida cierran el ámbito hasta revisión. Una cifra superior no cambia la política. Se conserva la observación en el libro para aplicar una pausa local de un segundo solo al detectar un nuevo incremento anunciado. Repetir el mismo anuncio no prolonga la pausa. El umbral para agotar una ventana sigue siendo el local, incluso si el servidor anuncia una capacidad mayor. La pausa es una decisión conservadora del prototipo.

`test_t11f_increase_never_raises_local_budget` verifica por separado aplicación y método, dos ventanas, gasto externo y restauración del estado. `test_t11f_raised_limit_stable_and_then_lower` comprueba el primer segundo, la continuidad con el mismo anuncio y el cierre posterior ante una reducción. Se conservan las regresiones de cabeceras ausentes, tardías y contradictorias.

## AUD-P2-02 · Reloj

`database_time` sigue devolviendo la hora de PostgreSQL, sin adelantarla para liberar saldo. Un bloqueo local protege la referencia compartida. Tras comprobar el último instante durable y la tolerancia de un segundo frente a la referencia y el reloj de pared, solo se ajusta el ancla si la variación cabe en 500 partes por millón del intervalo monotónico observado. Es un umbral local para ajustes graduales. Una suspensión o un salto fuera de tolerancia requieren revisar la sincronización antes de reanudar.

`test_t11f_slow_clock_slew` acumula 1,5 s en cinco intervalos de 1 000 s a 300 ppm y rechaza una regresión posterior. `test_drift`, `test_system_clock_jump` y `test_database_clock_regression` mantienen los rechazos históricos.

## AUD-P3-02 · Detalles que no se pueden resumir

Una partida todavía en curso sigue disponible para el siguiente intento. Las respuestas no confirmadas, identidades ajenas y estadísticas inválidas no se convierten en resultados válidos. Para una partida completada con lista vacía o con datos insuficientes del titular, el motor guarda solo un contador en la clave privada del detalle. No persiste la plantilla de jugadores. Los dos primeros fallos permiten recuperación inmediata. Al tercero, se aplaza la descarga durante 15 minutos desde el fallo, como máximo hasta la caducidad del consentimiento. El aplazamiento es temporal porque no hay una señal oficial de que el dato nunca vaya a existir.

Si todas las ausencias están aplazadas, se puede servir el lote parcial durante los 60 s del manifiesto sin consultar al proveedor. Se conserva `status=partial`, el número de partidas incompletas y los resúmenes válidos. No se adelanta `last_synced_at`. El marcador no aparece en las páginas de partidas ni en la caché genérica. La lectura y la escritura mantienen titular, consentimiento y token de exclusión. Al caducar el manifiesto se actualiza el historial sin pedir de nuevo los detalles aplazados. Al vencer el marcador se reintenta el detalle. La revocación elimina también estos datos.

`test_t11f_deferred_partial` comprueba tres intentos, consulta caliente, renovación de historial a los 61 s y recuperación de solo una partida. `test_t11f_partial_is_scoped_and_revoked` cubre acceso ajeno, lectura genérica, revocación y fecha de sincronización. `test_t11f_live_match_never_deferred` verifica cuatro consultas de una partida en curso. Se conserva el caso histórico de recuperación al tercer intento.

## AUD-P3-08 · Retry-After HTTP

`PlayerService._ceil_retry_after` acepta valores positivos finitos que al redondearse caben en un entero positivo de 31 bits. El límite se comprueba antes del redondeo. Si no cabe, se mantiene HTTP 429 con el mensaje habitual y se omiten cabecera y campo JSON opcionales. Se conserva el bloqueo interno. La respuesta nunca promete una espera truncada inferior a la debida.

`test_t11f_http_retry_after` recorre FastAPI, el motor y la cuota en PostgreSQL con transporte simulado. Verifica `1e308`, `2147483648`, `2147483647.5` y `2`. El tercer caso emitía `2147483648` antes del ajuste. El valor ordinario conserva cabecera y campo JSON. Cada caso acredita exactamente un envío y una reserva siguiente denegada. La gestión de artefactos queda separada de esta corrección. Se mantienen todas las evidencias y copias anteriores.

## Reproducción local

Los registros se encuentran en `.t11-evidence/`. Con el PostgreSQL 16 de pruebas y su URL aislada configurada, ejecutar `python -m pytest -q tests/test_t11e_stack.py -k t11f`. Los registros `f-red.log` y `f-guards-red.log` recogen seis fallos iniciales y otro fallo al exigir rechazo temprano. `f-targeted.log` acredita 13 casos superados. El segundo grupo de regresiones SQLite de `f-lite.xml` acredita 50 casos. Los subconjuntos no se suman a la suite integral.

La instalación web se hizo en un directorio Linux limpio del contenedor Node 22 con `npm ci --include=optional` después de comprobar que el entorno previo no tenía ESLint disponible. Se usó Chromium local y datos sintéticos. Los registros `f2-lint.log`, `f2-build.log`, `f2-test.log` y `f2-e2e.log` recogen ESLint, compilación de producción, 127 casos Karma y 32 Playwright. Estos últimos incluyen 12 comprobaciones axe en escritorio y móvil. El aviso de tipo de módulo de ESLint no interrumpió la ejecución.

Dos exportaciones independientes de OpenAPI (`f-api1.json` y `f-api2.json`) coinciden en SHA-256 `65b57b83d6accf083f795b565a003a460b1f7916aeba3d100e452a930342bf48`. Se compararon los dos archivos TypeScript regenerados con Prettier, normalizando finales de línea. No cambió el contrato de 34 rutas y 50 esquemas. Ruff, Black sobre 181 archivos y `git diff --check` pasaron. Alembic mantiene una cabeza `20261215_02`.
