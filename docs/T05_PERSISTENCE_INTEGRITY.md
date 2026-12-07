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
