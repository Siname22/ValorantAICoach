# T05 — Persistencia, privacidad e integridad

Fecha: 2026-12-07. Base: `bdec29ba78dae31d5ac47e9b4d81ec5408f61876` (`codex/t04-report-presentation`). Rama: `codex/t05-persistence-integrity`, dependiente provisionalmente de PR #15. SHA final: consultar el commit de entrega de esta rama.

## Criterio del Plan Maestro

> Revisar cambios locales de persistencia, privacidad y progreso; migración y reinicio sin pérdida.

Aceptación literal: **«PostgreSQL de prueba: migración a head, reinicio, idempotencia y borrado sin afectar a otro usuario»**. Dependencias: T01 y T04. Presupuesto inicial: 4 horas.

## Inventario previo y procedencia

Se inspeccionaron las diferencias sin alterar la copia principal `ca32238` ni el worktree separado `backend-report-integrity` (`30f04d9`, 16 archivos modificados y cuatro no seguidos).

| Origen | Cambio | Clasificación | Decisión |
| --- | --- | --- | --- |
| T04 | `owner_user_id`, lectura por propietario y región, progresión v2 y migración `20261126_01` | Ya integrado en la base T05 | Conservar sin cambios |
| Copia principal | `DELETE /auth/me` y borrado en repositorio | Reutilizable con adaptación | Se implementó selectivamente; el código anterior no eliminaba informes del usuario sobre perfiles compartidos ni filas de partidas huérfanas |
| Copia principal | Pruebas SQLite de privacidad | Reutilizable con adaptación | Se creó prueba PostgreSQL nueva, sin copiar el archivo |
| Copia principal | `progress_events`, evaluador y migración de octubre | Pendiente de decisión | No pertenecen a la progresión v2 actual ni se incorporaron |
| Copia principal | Pseudonimización de detalles | Pendiente de decisión | Requiere validación de semántica y titularidad; no se incorporó |
| Copia principal | Cambios de staging, LoL y documentación ajena | Ajeno a T05 | Intactos |
| `backend-report-integrity` | Consulta de informes filtrada solo por jugador | Obsoleto frente a T04 | T04 exige también propietario y región |
| `backend-report-integrity` | Pruebas de informes y observaciones de agentes | Reutilizable como idea / ajeno al alcance | T04 ya cubre contrato v2; no se copió código ni se tocó el motor |

La copia principal mantenía también cambios sin confirmar en servicios, modelos y repositorio de persistencia; ninguno se atribuyó automáticamente a T05. Los dos árboles permanecen intactos.

## Modelo de datos y conservación efectiva

- `users`, vínculos e informes con `owner_user_id` son datos de usuario. El borrado elimina informes de ese propietario y sus vínculos; el token previo deja de ser válido porque cada solicitud vuelve a consultar al usuario.
- `players`, historial de partidas y snapshots se asocian a una identidad de juego, que puede estar vinculada a varias cuentas. Se elimina el perfil solo si no existe otro vínculo ni informe restante para él. Una partida se elimina cuando su historial ya no tiene usuarios asociados.
- `matches` son filas compartibles; `match_detail` puede contener datos de terceros. Los snapshots de detalle no tienen propietario explícito.
- Los informes anteriores a `owner_user_id` conservan propietario nulo. No se asignó titular retroactivamente ni se borraron por inferencia.
- La caché expira según `database_cache_ttl_seconds` y puede podarse. No se encontró una política implementada de eliminación periódica de informes, historial o partidas. La conservación tras desvinculación de los informes anteriores del usuario queda pendiente de una decisión de producto: actualmente permanecen accesibles para su propietario.

## Defectos reproducidos y correcciones

1. `DELETE /auth/me` devolvía 405. Se añadió el flujo autenticado de borrado y una transacción en el repositorio. Prueba PostgreSQL roja y luego verde.
2. Repetir una vinculación creaba dos filas. Se consulta el vínculo existente y se bloquea la fila del usuario durante la operación para serializar reintentos concurrentes en PostgreSQL. Prueba roja y luego verde. No se añadió una restricción única retroactiva que pudiera fallar ante duplicados históricos.
3. Borrar un perfil exclusivo dejaba su partida sin historial. La transacción elimina únicamente partidas candidatas sin ninguna asociación restante. La partida compartida de otro usuario permanece. Prueba roja y luego verde.
4. La caché de detalle de una partida exclusiva seguía disponible tras ese borrado. Se elimina su snapshot por clave cuando la partida ya no tiene historial. Prueba PostgreSQL roja y luego verde; registro adicional `docs/evidence/t05/2026-12-07T222031-a1e7108.md`.

No se modificaron las migraciones publicadas, el motor de coaching, el contrato de `schema_version=2`, `grounded_priorities`, el límite de dos prioridades, la procedencia, la regla K/D inferior a 0,90, los estados de abstención ni la progresión comparativa.

## PostgreSQL 16 y evidencia

Se creó exclusivamente para T05 el contenedor `vac-t05-pg-20261207` y el volumen `vac-t05-pg-20261207-data`, con puerto local `127.0.0.1:55455`. Se desactivaron los proveedores en las pruebas; solo se utilizaron identidades sintéticas. No se escribieron bases históricas.

- Base vacía `t05_test`: Alembic aplicó todas las revisiones hasta `20261126_01 (head)`; repetir `upgrade head` fue inocuo.
- Esquema anterior sintético `t05_legacy2`: se migró a `20261013_01`, se insertó un informe v1 y se actualizó a `head`. El informe sobrevivió con `owner_user_id IS NULL`.
- Reinicio de PostgreSQL: recuentos `(usuarios, vínculos, informes, historiales)` antes y después `13|14|11|6`; idénticos. Un ciclo nuevo de FastAPI recuperó informes v1/v2 por ID e historial. La progresión sin región recuperó ambos informes; la petición con región explícita devolvió 503 sin proveedor que la verificase, conforme al cierre seguro de T04.
- Dos usuarios: lectura cruzada de informe 404; región errónea 404; desvinculación de A conserva vínculo de B; borrado de A invalida su token, elimina sus informes y perfil exclusivo, conserva informe, perfil y partida compartidos de B. El test comprueba relaciones PostgreSQL.
- Reintentos: ingesta repetida de la misma partida y vinculación repetida no duplican filas. Los informes deliberadamente generados con ID nuevos permanecen independientes.
- Un primer intento de sembrar el esquema anterior falló por comillas del shell antes de insertar datos; se conservó como resultado fallido. La segunda ejecución usó una base nueva y pasó. La base fallida `t05_legacy` permanece dentro del volumen exclusivo, sin afectar a datos ajenos.

Las pruebas nuevas están en `tests/test_t05_postgres_integrity.py` y exigen `T05_TEST_DATABASE_URL` dirigido a la base local aislada. El registro de ejecución está en `docs/evidence/t05/2026-12-07T2216-bdec29b.md`.

## Resultado y límites

Backend: 571 pruebas superadas tras la última corrección; Ruff y Black completos pasan; OpenAPI incluye `DELETE /auth/me`; `git diff --check` pasa. Las pruebas frontend locales no se ejecutaron porque `npm` no está disponible en este entorno y no se modificó frontend. El primer commit `a1e7108` tuvo CI de `push` correcta, incluidos contenedores backend y frontend, Python 3.12/3.13 y almacenamiento PostgreSQL 16. PR apilada #16 en borrador; consultar la CI del SHA final por separado.

Quedan sin acreditar para una aceptación de privacidad general: titularidad y retención de informes históricos sin propietario, snapshots de detalle sin propietario, y autorización real para vincular una identidad de juego (T02/T06). El borrado sintético de dos usuarios sí cumple el criterio literal comprobado. No se afirma que la eliminación de toda información personal histórica esté resuelta.

**Dictamen provisional:** T05 requiere correcciones o decisión de política antes de considerarse aceptada para datos históricos reales; la ruta sintética PostgreSQL verificada queda disponible para un candidato integrado.

## VAC-T05-PRIVACY-001 — política técnica provisional (2026-12-08)

Base inicial `9f43489e2592ecc8ed313d74d872cc8b5b3f6577`. Esta sección describe restricciones técnicas, no una política legal de retención. La aprobación de plazos de conservación, eliminación definitiva y tratamiento de registros históricos corresponde al responsable del producto y a revisión jurídica. No se modificaron evidencias anteriores ni se consultaron datos reales.

### Comportamiento implementado y probado

- Informes v1/v2 con `owner_user_id` acreditado: lectura por ID, historial y progresión siguen filtrados por propietario. Un informe v1 propio permanece visible después de desvincular; el vínculo de juego y la sincronización de ese usuario cesan. La ruta de resumen usa las mismas lecturas autenticadas.
- Informes con `owner_user_id` nulo: no aparecen por ID ni en historial/progresión de A o B aunque coincidan Riot ID, región o UUID. No se infirió titularidad ni se borraron. El chat contextual no lee informes, pero su obtención de datos recientes requiere el control más amplio descrito abajo.
- Las nuevas llamadas a `PersistentPlayerService.generate_coaching_report` sin `user_id` fallan antes de consultar proveedores o guardar. La ruta autenticada pasa el usuario; `sync_all_tracked_accounts` pasa el propietario del vínculo. La importación histórica directa al repositorio sigue admitiendo registros antiguos nulos y no se añadió `NOT NULL` global.
- `GET /matches/{id}` y `/timeline` exigen sesión y una asociación verificable entre partida, historial de jugador y vínculo activo. Un detalle de caché aislado sin historial devuelve 404. Tras desvincular A, su lectura devuelve 404 y la de B sigue disponible si B conserva el vínculo. El parámetro opcional de orientación del timeline no concede acceso.
- `GET /players/{name}/{tag}/matches`, `POST .../reports` y `POST .../sync` exigen un vínculo activo del usuario con la identidad y región solicitadas. Un reintento de sincronización desvinculada se rechaza antes de recuperar partidas. Se conserva el borrado T05: informes y vínculos propios desaparecen, sesiones previas fallan y datos compartidos de B permanecen.

### Inventario en modo simulación y datos que permanecen

En la base **sintética** `t05_privacy`, una consulta agregada de solo lectura contó: 4 informes sin propietario, 9 snapshots de detalle sin `player_id`, 3 snapshots de detalle sin historial de partida y 3 detalles de partida sin historial. La base incluye varias ejecuciones y fallos de pruebas; estos números no representan una base real. La consulta solo seleccionó `count(*)` y categorías, sin devolver contenido. Para cualquier base histórica real, primero se requiere autorización y una decisión de política; no se ejecutó ni se propone una purga automática.

Después de desvincular permanecen los informes explícitamente propios y los datos compartidos necesarios para otros vínculos; puede permanecer material histórico sin titular acreditado. Después de borrar una cuenta permanecen los registros compartidos de B y los históricos ambiguos que no pueden atribuirse al usuario eliminado. No se afirma eliminación completa de toda información personal histórica.

### Bloqueo estructural y decisiones pendientes

Se reprodujo que, antes de proteger la ruta de resúmenes, `GET /players/{name}/{tag}/matches` devolvía 200 sin sesión para una caché sintética válida. Esa ruta y las de detalle quedan protegidas en esta entrega. **Persisten otras rutas de datos que pueden iniciar consultas sin comprobar un vínculo activo**: perfil, rango, estadísticas, overview, análisis táctico, recomendaciones personalizadas y contexto de `/coach/chat`; además, progresión puede solicitar partidas recientes aunque la lectura de informes sea propia. Completar la autorización uniforme de estas superficies requiere definir el alcance del producto, la identidad autorizada y los contratos frontend; excede la corrección puntual de T05 y se registra como riesgo bloqueante para T02/T06. Una coincidencia de nombre y tag en un vínculo local no acredita autorización oficial de Riot.

La política definitiva debe decidir retención de informes propios después de desvincular, tratamiento de cachés y detalles históricos sin relación comprobable, eliminación de datos compartidos y respuesta a solicitudes de supresión. La corrección no asigna propietarios históricos ni fija plazos.

**Dictamen tras PRIVACY-001: T05 REQUIERE CORRECCIONES BLOQUEANTES** por las rutas de adquisición de datos aún sin control uniforme de vínculo. El criterio literal PostgreSQL de T05 permanece verificado con datos sintéticos; no equivale a aceptación general de privacidad.

Verificación de esta entrega: `pytest -q tests` — 574 superadas y un aviso de dependencia; pruebas Angular en Chrome Headless — 102 superadas; `pnpm build` correcto; Ruff, Black, OpenAPI y `git diff --check` correctos. La primera ejecución backend mostró cuatro fallos de pruebas que asumían acceso público a partidas; se ajustaron sus fixtures y la ejecución final pasó. El primer CI del commit `f37763e` detectó una prueba de integración PostgreSQL que generaba un informe sin vincular su cuenta sintética; el fixture se actualizó y las 22 pruebas de integración pasaron en PostgreSQL 16 local. Los resultados nuevos están en `docs/evidence/t05/2026-12-08T0039-9f43489-privacy-final.md` y `docs/evidence/t05/2026-12-08T0043-f37763e-ci.md`.

## Cierre técnico de T05 (2026-12-09 — Antigravity, base `d5d0941`)

Sobre `d5d0941` se cerró el acceso sin vínculo activo en las rutas derivadas de partidas y contexto de coaching (`GET /players/{name}/{tag}/stats`, `/overview`, `/timeline-analytics`, `POST /coach/chat` con `player`, y obtención de partidas recientes en `/progression` cuando la cuenta está desvinculada, manteniendo legibles los informes v1/v2 propios).

- **Verificación en PostgreSQL 16 aislado (`127.0.0.1:55455`, bases sintéticas `t05_test` y `t05_privacy`):** RED probado en worktree desacoplado sobre `d5d0941` (`1 failed, 6 passed`); GREEN tras el parche: `tests` **575 superadas** (1 omitida por `Node` fuera de `PATH` por defecto), `integration_tests/test_postgres_storage.py` **22 superadas**, migraciones Alembic idempotentes hasta `20261126_01 (head)`, reinicio de PostgreSQL con recuentos idénticos `(20|11|16|4)`, Ruff, Black (148 archivos), OpenAPI y `git diff --check` correctos. Evidencia detallada en `docs/evidence/t05/2026-12-09T1137-d5d0941-antigravity.md`.
- **Puerta de decisión (Caso B):** T05 cumple técnicamente los criterios de persistencia, aislamiento multiusuario, borrado, desvinculación, informes históricos y cierre de rutas de partidas con datos sintéticos. Permanecen fuera de T05, como decisiones externas o alcance T06: la política jurídica definitiva y plazos de retención, la verificación oficial de identidad mediante RSO/Riot, la seudonimización de co-jugadores (`PRIVACY-DETAIL-001`), la minimización de contexto en LLM (`PRIVACY-CHAT-001`) y la revisión de autorización sobre `GET /players/{name}/{tag}`, `/rank`, `/counter-picks` y `DELETE /cache` (preservados aquí por compatibilidad con el smoke test CI y el contrato actual del buscador).
