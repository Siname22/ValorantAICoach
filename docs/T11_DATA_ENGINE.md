# T11 — SiNaMe Data Engine, candidato cerrado

Estado: consolidación local de T11-A, T11-C y T11-D. Riot sigue bloqueado por
`_RIOT_ACTIVATION_ALLOWED = False`. RSO, Economy Coach y la integración completa
con los consumidores no están terminados. No hubo activación, llamadas reales,
despliegue ni cambios en main.

## Arquitectura actual

`data_engine_router` exige autenticación local y obtiene `riot_engine` de
`PersistentPlayerService`. Sin almacenamiento persistente responde indisponibilidad.
`RiotDataEngine` coordina autorización, caché y descarga incremental;
`RiotSyncStore` realiza transacciones cortas sobre SQLPlayerStore. El proveedor Riot
es un transporte separado. No se mantiene una transacción SQL durante HTTP.

| Consumidor | Conexión actual | Integración compatible pendiente |
| --- | --- | --- |
| PlayerService | Sigue usando proveedores existentes; Henrik conserva precedencia en sus rutas | Añadir una interfaz de lectura con usuario, cuenta y consentimiento; no sustituir globalmente el proveedor. |
| PersistentPlayerService | Crea el motor, pero conserva caché y métodos anteriores | Inyectar un lector de adquisiciones verificadas en casos autorizados. |
| Informes | Continúan con generate_coaching_report y almacenamiento propio | Registrar procedencia/versión y consentimiento en informes derivados; invalidarlos al revocar según política acordada. |
| Progresión | Lee informes existentes | No mezclar series Henrik/Riot sin identificar proveedor y cobertura. |
| Vinculación | Resuelve nombre/tag; no demuestra propiedad RSO | El vínculo por sí solo no emite consentimiento Riot. |
| Autenticación | JWT y usuario activo en SQL | RSO complementa identidad de juego; no reemplaza autenticación local. |
| Borrado | Usuario → cuentas → snapshots mediante FK CASCADE | Validado en SQLite y PostgreSQL aislados. |
| Caché global | Sigue sirviendo consumidores anteriores | Los snapshots nuevos no alimentan MatchRecord ni historiales compartidos. |
| HenrikDev | Implementación y gate de activación preservados | Mantener sus reservas durables, witness y pruebas; no copiar su cuota por minuto para Riot. |

Por tanto, **Riot no es el proveedor principal de la aplicación**.

## Endpoints propios

| Método | Ruta | Comportamiento |
| --- | --- | --- |
| POST | /data-engine/accounts/{account_id}/sync?limit=1..20 | Sincroniza con consentimiento vigente; activación cerrada devuelve 503. |
| GET | /data-engine/accounts/{account_id}/matches?limit=1..20 | Lee resúmenes propios autorizados y no expirados. |
| DELETE | /data-engine/accounts/{account_id}/consent | Revoca y borra snapshots de la cuenta; 204. |

No hay endpoint para fabricar permisos ni declarar propiedad de un PUUID.
401 sin autenticación, 404 para propietario ajeno/consentimiento inválido, 422 para
límites fuera de rango. Las pruebas inyectan proveedores y permisos sintéticos.

## Persistencia y sincronización

La revisión Alembic `20261214_01` sucede a `20261212_01`; añade consentimiento y lease
a linked_player_accounts, y linked_account_id nullable con FK CASCADE e índice a
player_snapshots. No concede permisos ni reescribe snapshots anteriores. Downgrade
elimina deliberadamente los snapshots privados antes de quitar su aislamiento;
conserva los anteriores sin linked_account_id. No es una reversión sin pérdida de
datos privados. Idempotencia operativa significa repetir `upgrade head`, no ejecutar
manualmente dos veces la función upgrade.

Las claves incluyen cuenta, PUUID, región, identificador de consentimiento y versión
de contrato. Un consentimiento sustituido no reutiliza los snapshots del anterior.
El permiso vence y debe seguir perteneciendo a un usuario activo. Retención máxima
local: 30 días, acotada por vencimiento de consentimiento; no es una política Riot
afirmada. Manifiesto: 60 segundos; lease: 60 segundos.

La purga física existente de SQLPlayerStore cubre snapshots vencidos y se conecta al
worker configurado y endpoint administrativo. La consolidación añade purga de
adquisiciones al obtener un grant, incluyendo cuentas con permiso ya vencido.
Sin tráfico ni worker habilitado, la caducidad impide lectura pero el borrado físico
espera mantenimiento. Sustituir consentimiento a mano no borra físicamente datos
anteriores hasta caducidad: el futuro callback debe borrarlos transaccionalmente.

Se descarga secuencialmente. El manifiesto caliente evita transporte; al vencer se
consulta shard e historial y solo se descargan IDs ausentes. Las partidas parciales
no cierran manifiesto; las completas ya guardadas se reutilizan al reintentar.
T11-C mantiene un único intento pendiente por dominio en el transporte simulado.

El lock local agrupa sincronizaciones de una cuenta en el mismo motor. El lease SQL
excluye procesos independientes; token y expiración impiden escribir/liberar un lease
nuevo desde un trabajo antiguo. Bajo cancelación se espera a que termine el hilo SQL
antes de liberar. El token se genera antes del claim para poder limpiarlo incluso si
la cancelación sucede mientras SQL confirma la adquisición. Fallos de limpieza no
ocultan la cancelación original; el lease restante vence.

Todas las respuestas revalidan consentimiento después de leer; la sincronización
también lo hace después de liberar el lease. Esa comprobación es el punto de
autorización final. No se promete revocar bytes que ya se enviaron ni atomicidad
entre commit SQL y entrega HTTP. El presupuesto de adquisición es 30 s; drenar SQL
y limpiar puede excederlo. RiotSyncStore limita cada sentencia PostgreSQL a 2 s
y la espera de bloqueo a 500 ms mediante SET LOCAL. Se verificó recuperación bajo
bloqueo. Siguen pendientes presupuestos de pool y fallos de red.

## Cuota Riot en T11-C

[Riot Durable Quota](T11_RIOT_DURABLE_QUOTA.md) protege el transporte de pruebas
con una reserva PostgreSQL por intento, varias ventanas, cooldowns persistentes
y un testigo de continuidad. Un único pendiente por dominio limita la concurrencia.
La activación de dependencias sigue cerrada. El cliente solo acepta transporte
simulado con cuota y no existe aprovisionamiento real. Las pruebas históricas de
parseo usan un router simulado separado. No se conectó Riot a consumidores reales.

## Rendimiento y límites

[T11-D](T11_DATA_ENGINE_SQL_OPTIMIZATION.md) agrupa el manifiesto y hasta
20 detalles en una transacción de lectura autorizada. Mantiene una transacción
independiente para revalidar el consentimiento y la expiración mínima. El camino
incremental consulta los IDs en bloque bajo el lease y verifica el token antes de
cada descarga y escritura. Las filas ausentes, caducadas o incoherentes no se
reutilizan. GET valida antes de ordenar los candidatos almacenados por cuenta.

En PostgreSQL, el camino caliente de 20 pasó de 93 a 14 sentencias SQL con
cero llamadas simuladas. El historial de cuotas de T11-C no participa en una
lectura caliente. No se modificaron sus reservas ni el transporte.

## Anexo académico reutilizable

Se ha consolidado un subsistema de adquisición incremental independiente de los
consumidores existentes. El trabajo separa identidad, autorización, transporte y
persistencia, limita el almacenamiento al resumen individual e introduce exclusión
mediante lease para procesos múltiples. La auditoría contrastó el DTO vigente con
la documentación oficial y conservó la validación regional, que sí está documentada.

Las correcciones de esta fase abordan carreras de revocación durante lectura y
limpieza, cancelaciones de tareas mientras SQL continúa en un hilo y selección de
historial sin asumir orden de respuesta. Las pruebas sintéticas permiten reproducir
esas condiciones sin usar datos de jugadores. La validación incluye PostgreSQL real
aislado y mediciones de consultas y tiempo local. Estos resultados no acreditan
latencia de la API real, autorización de Riot ni funcionamiento RSO de producción.
El trabajo pendiente incluye aprovisionamiento autorizado, callback oficial y conexión
de informes/progresión con el nuevo contrato de consentimiento.
