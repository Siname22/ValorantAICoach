# VAC-T08-PRODUCTION-READINESS-001

11 de diciembre de 2026 · Base `ef5040871e46daa39777233a784661c7bd913fc9`.

La referencia productiva mantiene cerradas las integraciones externas. La beta que
requiere consultas reales a HenrikDev queda pendiente de persistencia de cuota y de
un ensayo de recuperación con PostgreSQL. El perfil sintético de T08 se ejecuta
en un proyecto Compose independiente y con datos ficticios.

| OPS | Entrega |
| --- | --- |
| 001 | Puerta de activación cerrada en la composición del servicio FastAPI. |
| 002 | Lockfile npm v3 con los rangos existentes, `npm ci` en CI y los Dockerfiles Angular. |
| 003 | Backend con `uv sync --locked`. CI construye por digest y conserva los insumos exactos. |
| 004 | Exportador FastAPI sin lifespan, generación Angular sin fecha y comprobación de diferencias en CI. |
| 005 | Referencia Compose de una instancia y un worker, PostgreSQL privado y frontend detrás de TLS externo. |
| 006 | Procedimiento de backup, restauración y rollback. CI ejercita el recorrido sintético de reinicio y restauración. |
| 007 | Dimensionamiento inicial y criterios de revisión, pendientes de medición. |
| 008 | Regresión de la puerta, CI existente y recorrido integrado T08 en la rama de producción. |
| 009 | Esta guía, evidencias por SHA y revisión mediante PR en borrador. |

## OPS-001 · Condición de apertura de HenrikDev

El limitador de T06 registra intentos, tiempos de espera y concurrencia en memoria.
Una caída puede perder la reserva de una petición en vuelo o un `Retry-After` que
el proceso todavía no ha guardado. Un reinicio con una espera fija es insuficiente
cuando se desconoce el plazo original.

`create_player_service()` rechaza la activación aunque estén presentes
`HENRIK_ENABLED=true` y la clave. Compose declara `HENRIK_ENABLED=false` y la red
privada impide la salida del backend. La puerta requiere un cambio revisado de
código para abrirse. La prueba recrea el servicio con una clave sintética y verifica
que no se construye el proveedor. También comprueba un fallo de inicialización de
PostgreSQL simulado. Las pruebas de T06 y persistencia que necesitan HenrikDev
usan mocks en el proceso de test.

Para abrirla en otra misión, usar una reserva transaccional confirmada en PostgreSQL
antes de **cada** intento, incluidos reintentos y probes. Conservar reservas no
resueltas sin devolución de cuota y guardar `Retry-After` íntegro como vencimiento
absoluto. Si una caída impide conocer el resultado, o PostgreSQL falta o devuelve
estado inconsistente, mantener el bloqueo hasta reconciliación verificable. Probar
caídas antes y después de confirmar la reserva, con una petición en vuelo y al
recibir un 429, además de caída y recuperación de PostgreSQL. Mantener una sola
instancia, un worker y una clave de uso exclusivo. Esta entrega no acredita
reanudación automática ni la persistencia avanzada.

## Compilación y contrato

Usar Node 22, npm 10, Python 3.12 y uv 0.11.32. Desde la raíz:

```sh
uv sync --locked
APP_ENV=test JWT_SECRET_KEY=synthetic-openapi-contract-export-only \
  uv run --no-sync python -m scripts.export_openapi openapi.json
npm --prefix frontend/web ci
npm --prefix frontend/web run api:generate
git diff --exit-code -- frontend/web/src/app/core/api
npm --prefix frontend/web run build
```

La generación arranca desde `app.openapi()` sin levantar HTTP, ejecutar el
lifespan ni conectar proveedores. El JSON intermedio se excluye del repositorio.
Los modelos se generan desde el esquema y el cliente conserva una plantilla con
rutas y métodos explícitos. CI detecta diferencias en los dos archivos generados.

Para reproducir el build integrado, usar el mismo SHA, plataforma y las cinco
referencias `tag@sha256:…` guardadas como `base-images.env` en el artefacto de CI.
Pasar ese archivo a `docker compose --env-file base-images.env -f docker-compose.t08.yml
build backend frontend`. Cada ejecución de CI resuelve los tags de nuevo y registra
sus digests antes de compilar. El archivo de una ejecución anterior permite repetir
sus entradas. La igualdad bit a bit de las imágenes no se ha establecido.

## Configuración de referencia

Preparar `.env.production` fuera de Git con permisos de lectura restringidos. En
`VAC_BACKEND_IMAGE`, `VAC_FRONTEND_IMAGE` y `VAC_POSTGRES_IMAGE`, usar referencias
`repositorio@sha256:<digest>` aprobadas para la misma plataforma. Usar contraseña
PostgreSQL aleatoria hexadecimal para que pueda interpolarse en la URL y una clave
JWT aleatoria de 32 caracteres como mínimo. Configurar `VAC_CORS_ALLOWED_ORIGINS`
como un array JSON con el origen HTTPS exacto. Los valores se inyectan vía Compose.
El operador debe limitar el acceso al daemon y al archivo de variables.

```sh
p() { docker compose --env-file .env.production -f docker-compose.production.yml "$@"; }
p config --quiet
```

### Identidad del cliente y HTTPS (FIX-001 / FIX-002)

La referencia requiere un proxy TLS Nginx en el host Linux. Usar como punto de
partida `docker/production/tls-edge.conf.example`: reemplaza X-Forwarded-For por
la dirección de la conexión pública y X-Forwarded-Proto por `https`. No añadir
cabeceras recibidas del navegador. Si existe otro balanceador/CDN, esta referencia
no es válida sin revisar explícitamente sus direcciones y la cadena de confianza.

El puerto del frontend sigue publicado solo en `127.0.0.1:18088`. Su red de entrada
es `172.30.81.0/24`, gateway `172.30.81.1`; el frontend privado es `172.30.80.10`.
Nginx solo acepta identidad desde ese gateway; sustituye X-Forwarded-For al enviar
al backend. FastAPI conserva el peer real con `--no-proxy-headers` y su limitador
confía exclusivamente en `172.30.80.10`. No activar también el parser Uvicorn ni
usar `*`, rangos indiscriminados o IP públicas como proxies. El backend y
PostgreSQL no publican puertos. Los usuarios autenticados mantienen sus buckets
por usuario; login/registro y anónimos usan IP independiente.

Antes de publicar: comprobar que las dos subredes no colisionan; confirmar en el
host definitivo que la conexión del proxy llega por `172.30.81.1`; impedir acceso
remoto al puerto 18088 y acceso de procesos/contenedores no confiables al host o a
estas redes. Un proceso local con acceso al loopback pertenece a la frontera de
confianza. Si Docker usa otra dirección de origen, adaptar las direcciones exactas
en Compose/Nginx y repetir `scripts/t08/check_proxy.py` con la topología real.
No abrir tráfico si dos clientes independientes siguen compartiendo límite.

Compose exige `VAC_HSTS_POLICY_FILE` (ruta al archivo revisado). Copiar y revisar
`docker/production/hsts-policy.conf.example`: `max-age=86400`, sin
`includeSubDomains` ni `preload`. Se emite para todos los recursos y errores que
atraviesan Nginx únicamente cuando el peer autorizado declara HTTPS; HTTP local
no lo emite. `ENABLE_HSTS=false` evita una política distinta en el salto HTTP
interno. La política debe revisarse junto con el dominio y los certificados. El
proxy TLS de ejemplo sustituye esa cabecera por la misma política, cubriendo
también sus propias respuestas de error. Revisar ambas configuraciones juntas;
no publicar con duraciones divergentes ni cabeceras duplicadas.

HSTS no protege por sí solo la primera visita HTTP. El borde redirige HTTP a
HTTPS; siguen pendientes la validación del certificado, redirección, cabeceras
(incluidas respuestas de error del borde) y dos clientes reales en el dominio
final. No activar preload ni cobertura de subdominios sin evaluación específica.

### Inicio y actualización sin escrituras concurrentes (FIX-003)

El responsable debe mantener un bloqueo operativo exclusivo de despliegue durante
toda la ventana: no permitir otro operador, CI, cron o contenedor de migración,
backup o escritura. Alembic y este procedimiento no implementan un cerrojo común
automático. Mantener el tráfico cerrado si no se puede garantizar esa exclusión.

1. En el borde, poner el sitio en mantenimiento y bloquear solicitudes nuevas
   (incluidas escrituras). No basta con detener el frontend: puede haber peticiones
   activas o procesos de fondo.
2. Drenar operaciones activas y confirmar que no quedan escrituras ni trabajos
   externos. Ejecutar `p stop -t 60 backend`; comprobar que se detuvo de forma
   limpia. Si el plazo termina por fuerza, investigar y recuperar antes de migrar.
3. Con backend detenido, iniciar PostgreSQL si es una instalación inicial y esperar
   a que esté healthy. En actualización, ejecutar y verificar el backup de abajo.
4. Aplicar `p run --rm --no-deps backend uv run --no-sync alembic upgrade head`.
5. Ejecutar `p run --rm --no-deps backend uv run --no-sync alembic current` y
   comparar con `alembic heads` de la misma imagen aprobada; no continuar si falla
   un comando o la revisión no coincide. No usar la imagen anterior para migrar.
6. Arrancar `p up -d backend frontend` con los digests aprobados. Comprobar
   `/v1/health/ready` y acceso sintético autorizado con el borde aún cerrado.
   Con proveedores apagados se espera `degraded` y PostgreSQL conectado.
7. Solo después de validar, reabrir tráfico y liberar el bloqueo operativo.

Si falla la migración o la comprobación, mantener cerrado el tráfico y detenido
el backend. Conservar evidencia y base afectada; aplicar la recuperación de abajo.
No ejecutar downgrades destructivos automáticos ni arrancar el código anterior
contra un esquema cuya compatibilidad no se ha verificado.

## Backup y rollback

Ensayar exclusivamente con la instancia sintética en esta misión. Completar
primero el mantenimiento y la parada del backend. Mantener exclusión operativa
de migradores, escritores, CI y otros operadores desde el inicio de pg_dump hasta
terminar la restauración de verificación y los metadatos. La instancia de
verificación tampoco puede recibir escrituras ni migraciones. Extraer Alembic del
dump restaurado garantiza la correspondencia aunque la base original cambie
posteriormente. Si falta alembic_version o falla cualquier paso, no etiquetar el
backup como válido; conservarlo y conservar los errores para diagnóstico. Usar un destino de backups con
permisos restringidos y espacio suficiente. Guardar junto al backup su checksum,
SHA de la aplicación, imágenes por digest y revisión de Alembic. Este ejemplo
usa una shell POSIX, redirección binaria desde el cliente Docker y un directorio
nuevo para cada backup.

```sh
set -eu
umask 077
backup="backup-$(date -u +%Y%m%dT%H%M%SZ)"
mkdir "$backup"
p exec -T postgres pg_dump -U valorant -d valorant_ai_coach -Fc > "$backup/database.dump.partial"
mv "$backup/database.dump.partial" "$backup/database.dump"
(cd "$backup" && sha256sum database.dump > SHA256SUMS)
# No consultar la base viva para etiquetar el dump: restaurarlo primero.
# q apunta a un proyecto PostgreSQL 16 AISLADO, sin backend y con volumen nuevo.
# Definir q() y preparar permisos/credenciales según ese entorno antes de continuar.
q exec -T postgres createdb -U valorant backup_verify
q exec -T postgres pg_restore -U valorant -d backup_verify \
  --exit-on-error --single-transaction < "$backup/database.dump"
q exec -T postgres psql -XAt -v ON_ERROR_STOP=1 -U valorant -d backup_verify \
  -c 'SELECT version_num FROM alembic_version ORDER BY version_num' > "$backup/alembic.txt.partial"
test -s "$backup/alembic.txt.partial"
mv "$backup/alembic.txt.partial" "$backup/alembic.txt"
(cd "$backup" && sha256sum database.dump alembic.txt > SHA256SUMS)
```

Verificar el checksum antes de copiar a almacenamiento externo cifrado y antes
de cualquier restauración. Restaurar en una base **nueva**, dentro de un PostgreSQL
aislado del mismo major. Usar `pg_restore --exit-on-error --single-transaction`
y abortar si falla cualquier paso. Comparar revisión Alembic, recuentos, integridad
y acceso a informes de sus propietarios. El recorrido T08 automatiza la comparación
de tablas y la comprobación de acceso cruzado denegado con datos sintéticos.

Para rollback, detener nuevas escrituras durante la ventana y conservar intacta
la base actual. Si la revisión Alembic es compatible, recuperar los digests
previos, recrear los servicios y repetir las comprobaciones. Si no es compatible,
recuperar la copia previa en una instancia aislada y conmutar a ella tras verificar
sus datos. Acordar la pérdida de escrituras posteriores al backup antes de
conmutar. Conservar también el destino anterior para poder volver a él. El uso
normal de este procedimiento no requiere eliminar volúmenes ni ejecutar un
downgrade destructivo.

## Dimensionamiento inicial

Para un piloto privado ligero, probar una máquina Linux de 2 vCPU, 4 GiB de RAM y
40 GiB SSD con backend, nginx y PostgreSQL. Es una hipótesis de partida. Medir
memoria pico, CPU, latencia p95 por ruta, espacio y crecimiento real de la base,
frecuencia de 429 y duración de restauración. Como objetivo inicial para el
piloto, probar RPO de 24 h y RTO de 2 h con restauración cronometrada. Revisar
recursos cuando haya presión sostenida o al proyectar que la base y sus backups
alcancen el 70 % del espacio. El presupuesto de alojamiento queda pendiente de
mediciones y selección de proveedor.

## Evidencias y límites

- El worktree exclusivo vive en C: porque el entorno denegó escritura en D:.
  Se creó a partir de un bundle de solo lectura de la rama base.
- `hc --help` funciona. `hc server status` informó que el núcleo de Windows era
  inaccesible, así que la ejecución continuó sin Herdr.
- Docker Compose validó ambos perfiles localmente. El motor Linux local y WSL
  carecían de acceso desde esta sesión. El build Docker y el ensayo de restauración
  corresponden al workflow integrado de GitHub Actions.
- El lockfile se obtuvo con npm 10.9.2 desde una copia local de la caché npm. No
  cambiaron los rangos de dependencias de `package.json`.
- Los jobs y sus artefactos se consultan por el SHA exacto publicado. El artefacto
  `t08-integrated-*` recoge el SHA, bases por digest, imágenes y salida del recorrido.
- Backend local: 615 pruebas correctas y 7 omitidas por falta de PostgreSQL
  aislado. La verificación focalizada posterior de la puerta y el generador
  pasó sus 3 casos. Ruff y Black pasaron sobre el código de la misión.
- Angular local: `npm ci` offline, lint y build de producción correctos. La
  exportación OpenAPI dio el mismo SHA-256 en modos desarrollo y test.
