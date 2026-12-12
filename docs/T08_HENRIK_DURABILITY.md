# T08 · Recuperación de cuota de HenrikDev

12 de diciembre de 2026. Base `3ff06af8cf7c529de36229519a442fba77f63712`. Alcance de la adenda VAC-T08-HENRIK-DURABILITY-001 y OPS-001 de [preparación productiva](T08_PRODUCTION_READINESS.md).

La puerta de FastAPI continúa cerrada por código. No se han aprovisionado credenciales, almacenamiento operativo ni acceso de red. La migración `20261212_01` crea una tabla vacía. Una instalación nueva no tiene permiso de consumo. Solo las pruebas crean una cuota sintética.

## Qué se conserva

Una instancia, un worker y una clave exclusiva. La tabla `henrik_quota` admite una única fila. Guarda la generación aleatoria, el límite, las marcas UTC en microsegundos, créditos, reserva pendiente y vencimiento. No contiene la clave, su hash, jugadores, URLs, cuerpos ni cabeceras originales. El historial de la ventana está acotado por el límite configurado. No depende de la caché ni de la vida de las cuentas.

El limitador de T06 conserva el presupuesto y los controles en memoria. El transporte HTTP añade una segunda comprobación que persiste entre procesos. Solo el transporte simulado de pruebas puede funcionar sin registro durable. Una recuperación normal sigue este orden.

1. Bloquear la fila con SELECT FOR UPDATE, validar su estructura, hora de PostgreSQL, límite y huella independiente. Rechazar si hay una reserva abierta, un estado ausente o incompatible, o si PostgreSQL no responde.
2. Comprobar ventana de 60 segundos, créditos y bloqueo. Descontar antes de enviar. Persistir un identificador de intento. Solo se permite una reserva sin resolver. En concurrencia, los intentos adicionales se rechazan hasta confirmar el resultado del anterior.
3. En cada transición, escribir la nueva huella SHA-256 en un fichero ya existente, sincronizar con fsync y confirmar PostgreSQL con synchronous_commit activo. El envío solo ocurre después del commit de reserva. No se retiene una transacción durante la red. Una interrupción entre ambas escrituras puede sacrificar disponibilidad.
4. Al recibir las cabeceras, comprobar el identificador, desplazar el consumo al instante de respuesta de forma conservadora y persistir el vencimiento antes de leer el cuerpo. Un 429 no se reintenta. Cada reintento de 5xx y cada consulta de salud que sale a la red necesita una nueva reserva. Un timeout de resultado incierto conserva la reserva.
5. Se conserva Retry-After numérico o fecha HTTP como plazo absoluto. Un valor ambiguo o no representable deja un bloqueo indefinido. Sin cabecera se aplica la política T06 de 15 segundos para 429 o 60 segundos si remaining es cero. La unidad de reset no se adivina. El reinicio no reinicia créditos ni vencimientos.

## Recuperación operativa con la puerta cerrada

Antes de intervenir, detener escritores y migradores, mantener el tráfico externo cerrado y conservar el estado actual. No usar una llamada de salud real para averiguar si queda cuota.

| Situación | Acción segura |
| --- | --- |
| Reinicio normal o recuperación de PostgreSQL | Comprobar hora UTC fiable, esquema, límite y huella. Solo con datos coherentes, sin reservas pendientes y vencidos todos los plazos, el transporte puede volver a reservar. |
| Caída anterior a la confirmación | Sin envío. Si la huella ya avanzó y PostgreSQL revirtió, mantener cerrado. |
| Resultado incierto, incluso 429 recibido sin confirmar | No devolver crédito ni borrar la reserva. Exigir evidencia independiente del resultado del mismo intento. Sin evidencia, mantener cerrado indefinidamente. |
| Backup anterior al último consumo | La huella independiente rechaza la copia. Restaurar en aislamiento la última copia o recuperar WAL hasta el estado que coincida. Validar todas las tablas, reservas y vencimientos antes de considerar cualquier reapertura. |
| Huella perdida, reloj dudoso, estado corrupto o cambio de límite | Bloquear y escalar para reconciliación revisada. No fabricar la huella a partir del dump, vaciar la tabla ni aplicar una espera fija. |
| Rollback de esquema | La migración impide el downgrade con datos. Mantener el esquema y la puerta cerrada mientras se conserva el historial. |

El fichero previsto `/var/lib/coach-quota/henrik.sha256` debe estar en almacenamiento persistente independiente, de acceso exclusivo, fuera de la restauración de PostgreSQL. Son 64 bytes ASCII sin salto de línea. La huella detecta divergencias bajo ese supuesto. No protege contra la reversión simultánea de ambos soportes, manipulación privilegiada ni adelantos arbitrarios del reloj. Ante cualquiera de esas condiciones se requiere intervención con el servicio detenido. El aprovisionamiento inicial y la reconciliación manual requieren una decisión operativa posterior. No existe un endpoint de reinicio de cuota.

## Revisión de integración

- El transporte de red se construye internamente sin reintentos. Solo se admite inyectar el tipo exacto MockTransport en pruebas. La composición de producción no acepta un transporte por configuración.
- Una cancelación mientras se espera la reserva inicia la conciliación del intento que nunca llegó al transporte. Se conserva el gasto. Una caída, un fallo al conciliar o una cancelación tras iniciar el envío dejan bloqueado cualquier resultado desconocido.
- Una fecha HTTP válida ya vencida aplica el mínimo de un segundo. Las fechas inválidas mantienen el bloqueo. Se compara la hora de PostgreSQL con UTC del host y con UTC al iniciar el proceso más el tiempo monotónico transcurrido. Un desfase superior a un segundo bloquea la transición. Un salto común previo al arranque sigue requiriendo la verificación operativa de hora fiable.
- Los fallos de persistencia registran solo la fase y el transporte cuenta los rechazos por indisponibilidad en la métrica interna `quota_unavailable`. La respuesta conserva el 503 genérico.

## Evidencias y reproducción

- `uv sync --locked`, `uv run --no-sync pytest -q tests`, `uv run --no-sync ruff check .` y `uv run --no-sync black --check backend tests agents database integration_tests`.
- [Pruebas unitarias](../tests/test_henrik_durability.py) y [puerta de activación](../tests/test_t08_henrik_activation.py). Se conserva la cobertura anterior con transportes explícitamente simulados.
- [Pruebas PostgreSQL](../integration_tests/test_henrik_durability.py) en el servicio efímero PostgreSQL 16 del [workflow CI](../.github/workflows/ci.yml). Se crean bases de prueba UUID. La prueba que para el contenedor se reserva al servicio dedicado de GitHub Actions. Se comparan volcados lógicos de la tabla obtenidos mediante pg_dump, antes y después de un 429 de dos horas.
- El primer [control PostgreSQL](https://github.com/Siname22/ValorantAICoach/actions/runs/48990050357) pasó 23 casos de almacenamiento y T06, 9 de durabilidad y 7 T05. El [recorrido integrado](https://github.com/Siname22/ValorantAICoach/actions/runs/48990050384) verificó proxy, HSTS, reinicio y restauración. El candidato final añade pruebas de muerte tras confirmar el 429 y reanudación tras vencer el plazo. Los resultados del SHA definitivo se registran en la PR.
- Docker local no estaba disponible. Las pruebas reales de PostgreSQL, backup y restauración se ejecutan en CI. Los proveedores siempre son sintéticos. Ninguna prueba acredita uso real de HenrikDev.
