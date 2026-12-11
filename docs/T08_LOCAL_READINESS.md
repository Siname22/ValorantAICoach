# T08 — Preparación local del producto consolidado

VAC-T08-LOCAL-READINESS-001, 11/12/2026. Main verificado:
`bc8664352417de2963be89ea722770aa2eee7097`. CI postmerge 48743146665: 6/6 correctos.

## Estado provisional

Docker Desktop arrancó y construyó backend, pero después devolvió `read-only file system`
en la construcción Angular y creación del volumen exclusivo. C: informa 0 bytes libres.
No se modificó WSL ni se borraron volúmenes o datos ajenos. El recorrido local quedó
bloqueado antes de crear PostgreSQL. Herdr CLI está disponible y su servidor unavailable.

El worktree se creó inicialmente bajo C:/.codex/worktrees y se trasladó exclusivamente
a `D:/Programas/Repos_GitHub/ValorantAICoach-t08-local-readiness` por falta de espacio.
La copia original T08 se conserva inactiva; Git registra la ubicación D:. No se editaron
los archivos de la copia principal ni los otros worktrees.

Se ejecuta la alternativa autorizada de CI aislada. El resultado se añadirá al cierre.
No acredita T04 con datos reales ni beta pública. No hay despliegue, merge ni nueva PR.

## Arquitectura

Compose exclusivo, red interna sin salida externa, puertos 127.0.0.1:18088 (Angular/Nginx),
18008 (FastAPI) y 55458 (PostgreSQL 16), volumen exclusivo. Un worker, sin autorestart.
Credenciales sintéticas; Riot, Henrik, Tracker deshabilitados y claves vacías, Gemini vacío.
El proveedor sintético solo entra mediante el constructor existente del servicio persistente.
Se conservan Argon2/JWT, rutas, permisos, motor v2 y SQL reales. No hay autenticación simulada.
El módulo de pruebas rechaza producción y no está incluido en la imagen productiva.

## Reproducción

Desde un checkout exclusivo, puertos libres y base nueva:

```powershell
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
