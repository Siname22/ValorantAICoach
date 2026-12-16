# T11-H · Integración del Data Engine

16 de diciembre de 2026 · [PR #26 en borrador](https://github.com/Siname22/ValorantAICoach/pull/26) · `codex/siname-data-engine` → `main`

**Recomendación** — Solicitar autorización de merge una vez verdes los controles de la punta de la PR. Mantener Riot y producción desactivados. La revisión técnica local T11-G cerró 5 P1, 6 P2 y 8 P3 con observaciones. No equivale a aprobación de GitHub. No se registraron revisiones ni aprobación de Sourcery al publicar el candidato.

## Trazabilidad

- Base y ancestro común verificados en remoto `a72ffbe7520bb7cca1f856d64d739f9c0361b7ba`. Sin divergencia ni conflictos detectados.
- Checkpoint `20261216-130054-4765384a` verificado sobre 394 archivos. Un solo escritor. Copia externa verificada de las 60 rutas y archivo separado de evidencias.
- SHA publicado del candidato técnico `fdcffec87e749969420984166c8511f3a27a0187`. Este informe se incorpora después para registrar la URL y los resultados. La [lista de commits](https://github.com/Siname22/ValorantAICoach/pull/26/commits) identifica la punta vigente.
- De 30 modificaciones y 30 altas quedaron 29 modificaciones y 30 altas efectivas. El blob de `api-client.service.ts` coincidía con HEAD tras normalizar CRLF. El informe añade una ruta documental.

| Commit | Rutas | Contenido |
| --- | ---: | --- |
| `72979bc` | 1 | Exclusión de temporales |
| `6cc7f5c` | 4 | Modelos y tres migraciones |
| `492515e` | 7 | Reserva de cuota, transporte y testigo compartido |
| `ee10ab8` | 9 | API, sincronización, almacenamiento, aislamiento y contrato Angular |
| `219afd3` | 30 | Pruebas, rendimiento y CI obligatoria |
| `fdcffec` | 8 | Arquitectura, contrato, optimización y cierre de auditoría |

Inventario exacto reproducible con `git diff --name-status a72ffbe fdcffec`. Véanse la [matriz de cierre](T11_AUDIT_CLOSURE_MATRIX.md) y la [remediación final](T11_FINAL_REMEDIATION.md).

## Verificación del candidato

[Push](https://github.com/Siname22/ValorantAICoach/actions/runs/49805057079) y [PR](https://github.com/Siname22/ValorantAICoach/actions/runs/49805154737) superaron sus seis jobs cada uno, incluidos los dos contenedores. Consultar [Checks](https://github.com/Siname22/ValorantAICoach/pull/26/checks) para cambios posteriores.

| Prueba | Resultado |
| --- | --- |
| Python local con PostgreSQL 16.16 | 889 backend, 35 integración y 4 rendimiento. Sin fallos ni omisiones. Los 928 identificadores coinciden con T11-F. Aviso de obsolescencia de Starlette TestClient. |
| Python 3.12 y 3.13 en Actions | 834 pasaron y 55 se omitieron por versión sin PostgreSQL. Un control local reprodujo las 55 omisiones y se comprobó cada identificador como PASSED en el job dedicado. |
| PostgreSQL 16 en Actions | 23 de almacenamiento y seguridad, 11 Henrik, 7 T05, 1 reinicio T05 con usuario comprobado antes y después y 160 en seis módulos T11. Sin omisiones en estas etapas. No sumar casos repetidos a los 889. |
| Web | ESLint, build Angular, 127 Karma y 32 Playwright. Axe cubre seis rutas en escritorio y móvil más el flujo de cuenta en ambos perfiles. |
| Contrato y calidad | Ruff, Black sobre 181 archivos, Alembic con una sola cabeza y SQL offline, doble generación TypeScript y `git diff --check` correctos. OpenAPI produjo 34 rutas y 50 esquemas en dos exportaciones con SHA-256 `65b57b83d6accf083f795b565a003a460b1f7916aeba3d100e452a930342bf48`. |

En 260 muestras SQL no hubo duplicados. Para 20 partidas en caliente se mantienen 11 sentencias, 3 transacciones y 0 llamadas externas frente a 14, 4 y 0 en T11-D. Mediana y p95 de 41,36 y 64,00 ms frente a 33,08 y 48,95 ms en T11-G. Repetir bajo carga controlada antes de fijar un objetivo de latencia. De 1.665 solicitudes simuladas se admitieron y enviaron 832 y se rechazaron 833, sin excesos ni duplicados.

## Migraciones y reversión

Desde `20261212_01`, aplicar `20261214_01` para consentimiento, vínculo y snapshots privados, `20261215_01` para el registro durable vacío y `20261215_02` para fecha e índice de paginación. El índice puede bloquear escrituras durante su creación.

Mientras la PR siga abierta basta cerrarla para descartar la integración. Tras una eventual fusión, revertir el cambio en otra PR. Si existe gasto, conservar el registro y revertir solo la aplicación. La migración bloquea el borrado de un registro no vacío. Con registro vacío y respaldo verificado, bajar a `20261212_01` elimina los snapshots vinculados para evitar exponerlos como legados.

## Límites operativos

`_RIOT_ACTIVATION_ALLOWED = False`. La entrega exige propietario, consentimiento vigente y generación válida del bloqueo. Se minimizan los datos y se conserva el gasto incierto. En modo persistente, detalle y cronología heredados devuelven 404. La comprobación de salud es local.

Siguen pendientes aprobación de Riot, OAuth/RSO, retención, DTO y cuotas asignadas, continuidad multi-host, reconciliación administrativa con control de acceso y consumidores finales. Solo se admite un intento pendiente por dominio. Revisar saltos de reloj superiores a un segundo. Ninguna prueba habilita llamadas reales ni despliegue.
