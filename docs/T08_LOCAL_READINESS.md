# T08 — Preparación local del producto consolidado

VAC-T08-LOCAL-READINESS-001, 11/12/2026. Main verificado:
`bc8664352417de2963be89ea722770aa2eee7097`. CI postmerge 48743146665: 6/6 correctos.

## Entorno y recuperación del bloqueo local

Docker Desktop 4.100.1 / Engine 29.9.3 arrancó inicialmente, pero C: quedó sin espacio
 y Docker devolvió `read-only file system`. Se preservaron esos fallos; no se reparó
WSL ni se borraron volúmenes o datos ajenos. Tras los cambios externos comunicados por
el usuario, C: mostraba 76 GB libres y Docker volvió a crear recursos. Una capa backend
cacheada no contenía appuser; la reconstrucción sin caché resolvió ese fallo local.

El worktree se creó bajo C:/.codex/worktrees y se reubicó por falta de espacio en
`D:/Programas/Repos_GitHub/ValorantAICoach-t08-local-readiness`. Git registra D:;
la copia T08 antigua permanece inactiva. No se editaron archivos de otros worktrees.

Chrome local 150.0.7871.115 arrancó y realizó el recorrido. Herdr CLI respondió,
pero `hc server status` devolvió unavailable; comprobación menor de diez minutos,
sin reparación ni revisores auxiliares. La misión conserva un único escritor.

## Arquitectura ejecutada

Angular production/Nginx -> FastAPI/Uvicorn (un worker) -> PostgreSQL 16.16.
Proveedores reales deshabilitados y claves vacías. Únicamente el proveedor de datos
es un doble inyectado por el constructor existente del servicio persistente. Argon2,
JWT, rutas, permisos, generación v2 y SQL son reales. No hay autenticación simulada.
El módulo rechaza producción y no está incluido en la imagen productiva.

Solo frontend publica `127.0.0.1:18088`; está unido a la red del navegador y a la interna.
Backend y PostgreSQL se mantienen exclusivamente en `internal: true`, sin salida a
Internet. Los puertos declarados 18008/55458 no se publican efectivamente bajo esa red
en el Docker comprobado; administrarlos mediante `docker compose exec`. Este fue el
motivo del primer fallo CI: todos los contenedores estaban sanos, pero frontend también
estaba exclusivamente en la red interna. Se corrigió el Compose de pruebas, no la app.
No se abrió ningún puerto público. La restauración se consulta desde la red interna.

Volúmenes exclusivos por COMPOSE_PROJECT_NAME, sin bases históricas. Las repeticiones
conservan sus volúmenes y usan un proyecto/base nuevos. Sin autorestart ni reload.

## Reproducción

Desde un checkout exclusivo, puertos libres y base nueva:

```powershell
$env:COMPOSE_PROJECT_NAME = 'vac-t08-NUEVA-FECHA-HORA'
docker compose -f docker-compose.t08.yml build backend
docker compose -f docker-compose.t08.yml build frontend
docker compose -f docker-compose.t08.yml up -d postgres
docker compose -f docker-compose.t08.yml run --rm backend uv run --no-sync alembic upgrade head
docker compose -f docker-compose.t08.yml run --rm backend uv run --no-sync alembic upgrade head
docker compose -f docker-compose.t08.yml up -d backend frontend
# Instalar dependencias del runner: npm install desde frontend/web.
$env:T08_EVIDENCE_DIR = 'docs/evidence/t08/NUEVA-FECHA-HORA-SHA'
node scripts/t08/journey.mjs
```

No repetir sobre una base existente ni usar volúmenes históricos. Conservar el volumen
T08 al terminar con `docker compose -f docker-compose.t08.yml down` (sin -v).

## Seguridad operativa de HenrikDev (evaluación, sin activar)

Estado obligatorio: `HENRIK_ENABLED=false`, clave ausente. El coordinador actual
pierde ventana, tokens y Retry-After al morir el proceso. Backoff de reinicio por sí
solo NO garantiza reactivación segura: un Retry-After válido puede superar 60 s.

Solución mínima operativa sin Redis ni servicios nuevos: arranque siempre deshabilitado,
clave no presente en configuración persistente, sin reinicio automático de una ejecución
habilitada. Un supervisor de despliegue deberá volver a la configuración deshabilitada
tras cualquier salida; esto NO está implementado ni verificado para alojamiento futuro.
Hasta disponer de ese control, no habilitar el proveedor con autorestart.

| Situación | Actuación exigida |
| --- | --- |
| Reinicio planificado | Cerrar admisión, esperar peticiones en vuelo, guardar vencimiento UTC conocido y última petición, detener; siguiente arranque deshabilitado. |
| Enfriamiento conocido | Esperar el máximo de la ventana local desde la última petición y Retry-After completo, más margen por reloj. Verificar que la clave no tiene otro consumidor. |
| Reinicio inesperado | Se pierde el estado: clasificar enfriamiento como desconocido salvo evidencia durable íntegra. Arrancar sin clave y deshabilitado. |
| Enfriamiento desconocido | Fail-closed indefinido. No asumir que esperar 60 s restaura una cuota desconocida ni enviar peticiones de sondeo. |
| Activación manual | Requiere evidencia externa autorizada del estado de cuota, clave exclusiva, una instancia/un worker y control de reinicio probado. Registrar responsable y momento. |
| Estado incompleto/reloj dudoso | Mantener deshabilitado. Un registro manual anterior al último HTTP no permite inferir enfriamiento seguro. |

No se implementó un limitador distribuido, una persistencia de cuota ni una autorización
que sobreviva al reinicio. Alternativa futura: guardar estado durable en PostgreSQL con
admisión transaccional y cierre ante errores, pero exige diseño/pruebas específicas y
no forma parte de esta preparación. Hoy la garantía segura es NO activar Henrik.

## Requisitos verificables antes de alojamiento público

| Requisito | Comprobación de aceptación pendiente |
| --- | --- |
| Instancia/worker/clave | Una réplica, `--workers 1`, sin reload, clave exclusiva sin consumidores paralelos; ensayo de caída con proveedor cerrado. |
| Secretos | Gestor de secretos, JWT aleatorio >=32 bytes, permisos mínimos, rotación y revocación probadas; nada en Angular, repositorio o logs. |
| HTTPS | Certificado y renovación, redirección HTTP->HTTPS, recorrido por dominio definitivo. |
| CORS | Lista exacta de orígenes HTTPS; permitido/rechazado y preflight probados. |
| HSTS | `ENABLE_HSTS=true` solo tras validar TLS y alcance de subdominios. |
| Proxy | CIDR/IP exactos en `RATE_LIMIT_TRUSTED_PROXIES`; Uvicorn y proxy con confianza coherente, spoofing rechazado. |
| Diagnóstico | `/health`, `/health/ready`, docs/OpenAPI y rutas administrativas restringidos según política; admin mínimo (`ADMIN_EMAILS`, nombre real de variable). |
| Liveness | `/health/live` sin dependencias externas; no usar `/health` como sonda pública. |
| Readiness | BD conectada y migrada, distinguir modo sin proveedor de aptitud para usuarios; comprobar caída de BD y recuperación. |
| Backup | RPO/RTO, horario, cifrado, permisos, retención y copia fuera del host definidos; alertar fallos. |
| Restauración | Restaurar en base nueva, comparar tablas/informes/propietarios y hacer recorrido; falta validación de infraestructura productiva. |
| Rollback | Imagen anterior por digest, compatibilidad de esquema y backup previo; no ejecutar downgrade destructivo automáticamente. Probar reversión con proveedor cerrado. |
| Almacenamiento | Cuota/alertas de disco, rotación de logs, crecimiento y retención de informes/caché definidos; alertas antes de saturar. |
| Logs | Desactivar access logs de URLs con identidad o sanitizar en proxy y backend; ocultar JWT, claves, cuerpos y PII; controlar acceso y retención. |
| Permisos de producto | Autorizaciones de datos y aceptación real T04 siguen pendientes; esta misión no implementa RSO ni declara beta pública. |

El Compose general es de desarrollo: publica puertos sin dirección loopback, usa reload,
restart unless-stopped y no activa persistencia por defecto. No se usa directamente como
configuración de producción. T08 añade su Compose separado y no modifica aquel.

## Reproducibilidad y alcance

- Python: `uv.lock` conservado, imagen usa instalación frozen; no actualización masiva.
- Frontend: sigue sin lockfile versionado. Antes de T08 pública, generar y revisar un
  lockfile con Node/npm fijados, usar npm ci y ejecutar CI; no afirmar builds idénticos hoy.
- Docker: tags móviles siguen presentes. Registrar digests de la ejecución ayuda a
  identificarla, pero para reproducción estricta se deben fijar bases e imágenes finales.
- OpenAPI: diferencias textuales ya conocidas. Antes de T08, fijar versión y opciones del
  generador y separar diferencias semánticas de formato; no regenerar masivamente aquí.
- Estas pruebas son sintéticas y no sustituyen pruebas con datos autorizados ni requisitos
  de alojamiento, costes, permisos o infraestructura productiva.

## Integridad y cambios externos durante la sesión

Antes de la interrupción, los 16 worktrees comparados mantenían HEAD y listas de estado
idénticos. Después del mensaje del usuario «se han hecho algunos cambios», doce rutas
anteriores ya no existen y Git solo lista cinco worktrees (incluido T08). La copia
principal, backend-report-integrity, académico y vac-herdr-protocol conservan HEAD y
listas de estado. No puede afirmarse integridad final de rutas ya ausentes; su retirada
es externa a esta misión. Estas comparaciones no son hashes de todo el contenido.

No se editaron backend, Angular, agentes, migraciones, lockfiles ni Dockerfiles del producto.
Cambios técnicos: Compose de prueba, doble exclusivo, recorrido Playwright, consulta de
restauración y workflow CI separado. Publicación solo en codex/t08-local-readiness.

## Resultado final del recorrido local

**PREPARACIÓN LOCAL VERIFICADA — T08 PÚBLICA PENDIENTE.**

Código de aplicación: main `bc8664352417de2963be89ea722770aa2eee7097` sin cambios.
Arnés publicado: `89153f5069f7ceac46431902e3dd966c23d74a1c`; la ejecución local final
incluye una espera adicional de liveness, registrada en `harness-delta.patch` y en
el commit documental final. CI del arnés publicado también completó el recorrido.

Evidencia local final: `docs/evidence/t08/2026-12-11T1413-89153f5-local-retry/`.
La etiqueta del directorio identifica la tanda; las fechas reales están en los informes.
Ejecución final aproximadamente 14:12–14:15 CET. Captura Alpha revisada visualmente.

| Paso | Resultado local |
| --- | --- |
| 1 Registro | A y B creados mediante Angular y PostgreSQL real (201). |
| 2 Login | Contraseñas Argon2 y JWT real, sin override de auth. |
| 3 Vínculo | Alpha y Bravo vinculados mediante UI. |
| 4 Región | EU seleccionada y verificada contra el doble. |
| 5 Partidas | Tres por usuario; seis filas en BD antes de borrar. |
| 6 Informe v2 | Dos informes reales del motor, schema_version=2. |
| 7 Prioridad | combat.low_kd por 43/48, procedencia de tres partidas. |
| 8 Ejercicio | No vacío, contrastado con el texto visible. |
| 9 Reapertura | Abrir por ID y recargar conserva el informe. |
| 10 Reinicio backend | Proceso reiniciado con Docker Compose. |
| 11 Recuperación | Payload completo idéntico tras reinicio y visible en Angular. |
| 12 Sin datos | Informe con cero partidas y cero prioridades. |
| 13 HTTP 429 | Error originado en el doble, propagado por FastAPI y visible en Angular. |
| 14 HTTP 503 | Igual, sin convertirlo en datos vacíos. |
| 15 Expiración | JWT con firma válida y exp vencido: API 401 y redirección Angular. |
| 16 Desvínculo | UI elimina vínculo de Alpha; nueva adquisición devuelve 404. |
| 17 Borrado | UI elimina A; JWT previo 401 y reporte B idéntico. |
| Dos usuarios | Lectura cruzada de informes 404 en ambos sentidos. |
| Tráfico externo | Cero solicitudes externas del navegador; backend sin ruta de salida (TEST-NET devuelve ENETUNREACH). |

## Backup y restauración

`pg_dump -Fc` de t08_local; `createdb t08_restore`; `pg_restore --exit-on-error`.
Ocho tablas comparadas con recuento y digest de todas las filas serializadas ordenadas:
users 2, players 2, linked_player_accounts 2, coaching_reports 2, matches 6,
player_match_history 6, player_snapshots 10 y alembic_version 1. Coinciden origen y destino.

Un segundo FastAPI contra t08_restore recupera ambos informes completos, conserva sus
propietarios y rechaza el acceso cruzado. La prueba restaura también constraints con
pg_restore, pero no sustituye un ensayo de infraestructura productiva. Tras borrar A,
la base original conserva un usuario y un informe; la restaurada conserva el snapshot.

Dump sintético local: `.t08-tmp/t08-1413.dump` (excluido de Git); hash SHA256 en evidencia.
Volumen final: `vac-t08-local-20261211-1413_t08_data`. Volúmenes de intentos anteriores
conservados. No se utilizaron ni borraron volúmenes históricos ajenos.

## CI y verificaciones

- Main postmerge: [48743146665](https://github.com/Siname22/ValorantAICoach/actions/runs/48743146665), 6/6 correctos.
- CI general del arnés 89153f5: [48789654011](https://github.com/Siname22/ValorantAICoach/actions/runs/48789654011), success.
- Recorrido integrado/restore del mismo SHA: [48789653897](https://github.com/Siname22/ValorantAICoach/actions/runs/48789653897), success.
- Ruff, Black en scripts/t08, sintaxis Node y diff --check: correctos.
- Alembic head aplicado dos veces sin nuevas migraciones; readiness connected/ready.
- Fixture rechazado explícitamente con APP_ENV=production en contenedor.

## Incidencias demostradas y límites

No se demostró un nuevo defecto funcional del producto. Fallos de preparación resueltos:
falta de espacio/FS Docker de solo lectura (cambio externo); caché backend incompleta
(rebuild sin caché); puertos no publicados en red exclusivamente interna (red frontend);
workflow inicialmente vacío por falta de disco (restaurado); selectores de prueba exactos
sobre texto con etiqueta y retorno tras login (ajuste del arnés); carrera de arranque 502
(espera de liveness). Se conservaron las evidencias fallidas sin presentarlas como pases.

Henrik permanece desactivado; no se ha resuelto por código la persistencia de su cuota.
La restricción fail-closed descrita es obligatoria antes de una activación futura.
Lockfile frontend, digests Docker y normalización OpenAPI siguen pendientes de T08 pública.

## Tiempo, coste y siguiente paso

Trabajo activo aproximado: 45–55 minutos en dos bloques; intervalo de pared superior a
cuatro horas por la pausa y los cambios externos del entorno. No se dispone de cronómetro
continuo que separe con exactitud espera, ejecución y pausa del usuario.

Sin contrataciones ni llamadas a proveedores/IA. Gasto directo adicional contratado: 0 €.
Se usaron recursos locales y GitHub Actions existentes; no se verificó facturación de
Actions ni se atribuye coste cero al uso del asistente.

Siguiente paso: conservar este entorno reproducible y cerrar los requisitos operativos
anteriores, permisos/datos reales y aceptación T04 antes de decidir T08 pública. No hay
hosting, dominio, despliegue, RSO, merge ni aceptación de beta pública en esta misión.
