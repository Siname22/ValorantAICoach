# T06-A — Seguridad y privacidad del candidato integrado

Fecha: 2026-12-09.
Base apilada (`T07`): `8b665098ca53ae4b5fc88f46c15fd1762094a660` (`antigravity/t07-e2e-accessibility`).
Rama: `antigravity/t06-security`.
Worktree exclusivo: `D:/Programas/Repos_GitHub/ValorantAICoach-t06-security`.

## Criterio literal de aceptación de T06 (`docs/plans/2026-11-25-beta-diciembre.md`)

> Consolidar autorización/autenticación por objeto (no solo `game_name#tag`), sanitización de secretos/CORS/cabeceras, límites de entrada/rate limit básico y privacidad (borrado/minimización si falta de T05).

**Criterio literal:** **«Resultado ligado al commit; pruebas de dos usuarios; sin bloqueos críticos/altos confirmados pendientes; limitaciones registradas»**.

Dependencias declaradas en plan maestro: T02, T03 y T05 (además apilado sobre T07).
Alcance de esta entrega (**T06-A**): correcciones reproducidas de seguridad/privacidad en el candidato integrado y verificación sintética con dos usuarios; el diseño específico de control de consumo y concurrencia hacia HenrikDev queda reservado para **T06-B**.

---

## 1. Matriz de autorización por ruta

Cobertura completa de las 34 operaciones OpenAPI expuestas por `backend/main.py` (`31` rutas):

| Ruta / Método | Auth (`Bearer`) | Identidad usuario | Identidad jugador (`name#tag`) | Región | Vínculo activo | Propietario informe | Datos compartidos | Tras desvinculación |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `GET /` | No (Pública) | N/A | N/A | N/A | N/A | N/A | Sin datos personales | Igual |
| `GET /health` | No (Pública) | N/A | N/A | N/A | N/A | N/A | Estado agregado; riesgo sondeado si Henrik activo (`T06-B/T08`) | Igual |
| `GET /health/live` | No (Pública) | N/A | N/A | N/A | N/A | N/A | Proceso local únicamente | Igual |
| `GET /health/ready` | No (Pública) | N/A | N/A | N/A | N/A | N/A | Conectividad BD y conteo proveedores | Igual |
| `POST /auth/register` | No (Pública) | Crea `user_id` | N/A | N/A | N/A | N/A | Unicidad email; contraseña `<= 128` bytes/chars | N/A |
| `POST /auth/login` | No (Pública) | Emite JWT `sub=user_id` | N/A | N/A | N/A | N/A | Límite específico `20/min`, ráfaga `10` | Token previo válido hasta revocación/borrado |
| `GET /auth/me` | Sí (`401`) | `CurrentUser` (`is_active`) | N/A | N/A | N/A | N/A | Solo usuario propio | `401` si cuenta borrada |
| `DELETE /auth/me` | Sí (`401`) | `CurrentUser` | Borra vínculos; purga `players`/`matches`/snapshots huérfanos | N/A | Elimina todos | Elimina `owner_user_id = me` | Conserva datos compartidos de otro usuario B | Token devuelve `401` inmediato |
| `GET /auth/me/accounts` | Sí (`401`) | `CurrentUser` | Lista vínculos propios | Sí | Propias | N/A | No expone vínculos de otros | Ya no lista vínculo borrado |
| `POST /auth/me/accounts` | Sí (`401`) | `CurrentUser` | Valida formato (`1..64`/`1..16`) | Literal `eu\|na\|ap\|kr\|br\|latam\|None` | Crea vínculo interno (sin RSO todavía) | N/A | Varios usuarios pueden vincular misma identidad | N/A |
| `DELETE /auth/me/accounts/{account_id}` | Sí (`401`) | `CurrentUser` | Comprueba `user_id` en borrado (`404` ajeno) | N/A | Elimina vínculo propio | Conserva informes propios previos | Conserva vínculo/datos de B | Acceso a lecturas compartidas cesa (`404`) |
| `GET /players/{name}/{tag}` | Sí (`401`) | `CurrentUser` | Sí (`Path`) | Query opcional `Region` | Exigido (`404`) | N/A | Perfil caché compartido si vínculo activo | `404` |
| `GET /players/{name}/{tag}/rank` | Sí (`401`) | `CurrentUser` | Sí | Query opcional `Region` | Exigido (`404`) | N/A | Rango caché compartido si vínculo activo | `404` |
| `GET /players/{name}/{tag}/matches` | Sí (`401`) | `CurrentUser` | Sí | Query opcional `Region` | Exigido (`404`) | N/A | Resúmenes compartidos si vínculo activo | `404` |
| `GET /players/{name}/{tag}/stats` | Sí (`401`) | `CurrentUser` | Sí | No (None) | Exigido (`404`) | N/A | Caché compartida si vínculo activo | `404` |
| `GET /players/{name}/{tag}/overview` | Sí (`401`) | `CurrentUser` | Sí | Query opcional `Region` | Exigido (`404`) | N/A | Caché compartida si vínculo activo | `404` |
| `POST /players/{name}/{tag}/reports` | Sí (`401`) | `CurrentUser` | Sí | Query opcional `Region` | Exigido (`404`) | Guarda `owner_user_id = me` | Informe aislado por propietario + región | `404` |
| `GET /players/{name}/{tag}/reports` | Sí (`401`) | `CurrentUser` | Sí | Query opcional `Region` | No bloquea historial propio | Filtra estrictamente `owner_user_id = me` | Informes de B e históricos `NULL` ocultos (`count: 0`) | Informes propios siguen legibles |
| `GET /players/{name}/{tag}/reports/{report_id}` | Sí (`401`) | `CurrentUser` | Sí | Query opcional `Region` | No bloquea informe propio | Exigido `owner_user_id == me` (`404` ajeno/nulo) | Informes de B inaccesibles (`404`) | Informe propio sigue legible |
| `DELETE /players/{name}/{tag}/cache` | Sí (`401`) | `CurrentUser` | Sí | No | Exigido (`404`) salvo `is_admin` | N/A | Invalida caché jugador autorizado | `404` (salvo admin) |
| `GET /players/{name}/{tag}/progression` | Sí (`401`) | `CurrentUser` | Sí | Query opcional `Region` | Controla `include_recent_matches=linked` | Filtra informes `owner_user_id = me` | Sin informes de B; sin partidas recientes si desvinculado | Progresión solo con informes propios (`total_matches_analyzed: 0`) |
| `POST /players/{name}/{tag}/sync` | Sí (`401`) | `CurrentUser` | Sí | Query opcional `Region` | Exigido (`404`) | Guarda informe con `owner_user_id = me` | No expone datos de B | `404` |
| `GET /players/{name}/{tag}/timeline-analytics` | Sí (`401`) | `CurrentUser` | Sí | Query opcional `Region` | Exigido (`404`) | N/A | Agregados de partidas compartidas si vínculo activo | `404` |
| `GET /players/{name}/{tag}/counter-picks` | Sí (`401`) | `CurrentUser` | Sí | Query opcional `Region` | Exigido (`404`) | N/A | Maestría histórica solo con vínculo activo | `404` |
| `POST /players/{name}/{tag}/scoreboard` | Sí (`401`) | `CurrentUser` | Sí | No | Exigido (`404`) antes de visión | Si guarda, historial del perfil | Solo usuarios vinculados al perfil destino | `404` |
| `GET /matches/{match_id}` | Sí (`401`) | `CurrentUser` | Derivada de vínculo + historial | Derivada de vínculo | Exigido vía historial (`404`) | N/A | Terceros no vinculados seudonomizados (`Jugador X#---`) | `404` |
| `GET /matches/{match_id}/timeline` | Sí (`401`) | `CurrentUser` | `player` query es solo perspectiva | Derivada de vínculo | Exigido vía historial (`404`) | N/A | Terceros seudonomizados en lectura y almacenamiento | `404` |
| `POST /coach/chat` | Sí (`401`) | `CurrentUser` | `request.player` opcional | Obligatoria si `player` (`region`) | Exigido (`404`) si `player` presente | No lee informes | Envía solo rango y métricas K/D/A a Gemini (sin Riot ID/PUUID) | `404` si incluye `player` |
| `POST /vision/scoreboard/analyze` | Sí (`401`) | `CurrentUser` | Opcional (`save_to_history`) | No | Exigido (`404`) si `save_to_history=true` | N/A | Rechaza guardar en jugador ajeno (`404`) antes de IA | `404` si `save_to_history=true` sobre perfil desvinculado |
| `POST /vision/scoreboard/upload` | Sí (`401`) | `CurrentUser` | Opcional (`save_to_history`) | No | Exigido (`404`) si `save_to_history=true` | N/A | Igual + validación MIME, tamaño (`<=10 MiB`), cabecera PNG/JPEG/WebP | `404` si `save_to_history=true` |
| `POST /recommendations/composition/synergy` | No (Pública) | N/A | Sin jugador | N/A | N/A | N/A | Cálculo estático puro de agentes/mapa | Igual |
| `POST /recommendations/counter-picks` | No (Pública) | N/A | Sin jugador | N/A | N/A | N/A | Cálculo estático puro de agentes/mapa | Igual |
| `POST /system/cache/prune` | Sí (`401`/`403`) | `require_admin` | N/A | N/A | N/A | N/A | Solo administradores (`is_admin` / `AUTH_ADMIN_EMAILS`) | `401`/`403` |
| `POST /system/coaching/sync-tracked` | Sí (`401`/`403`) | `require_admin` | N/A | N/A | N/A | Preserva `owner_user_id` de cada vínculo | Solo administradores (`403` usuario estándar) | `401`/`403` |

> **Nota crítica sobre verificación de identidad Riot:** `has_active_link` comprueba el **vínculo interno** registrado por el usuario en `linked_player_accounts`. La verificación criptográfica de titularidad real de cuenta Riot permanece **pendiente de RSO (T02/producción)** y constituye una limitación registrada.

---

## 2. Resumen de amenazas y hallazgos reproducidos (ROJO -> corrección mínima -> VERDE)

Todos los defectos siguientes se reprodujeron con pruebas automatizadas rojas sobre `8b66509` antes de aplicar el parche (`scratch/t06-red-backend.log`, `11 failed`):

| ID | Área | Gravedad | Hallazgo reproducido en base `8b66509` | Corrección mínima aplicada | Verificación verde |
| --- | --- | --- | --- | --- | --- |
| `SEC-001-A` | `player_router.py` | **Crítico** | `GET /players/{name}/{tag}`, `GET .../rank` y `DELETE .../cache` no exigían sesión (`401`) ni vínculo activo (`404`), permitiendo enumeración, fuga de caché compartida y borrado de caché ajena. | Inyectar `CurrentUser` y `_require_active_link` (en `DELETE .../cache`, permitir también `is_admin_user`). | `test_sec001_player_profile_rank_counterpicks_cache_require_auth_and_active_link`, `test_t06_two_user_postgresql_isolation...` |
| `SEC-001-B` | `synergy_router.py` | **Alto** | `GET /players/{name}/{tag}/counter-picks` carecía de autenticación, validación de `Path`/`Region` y comprobación de vínculo activo; además registraba el Riot ID completo en un `logger.warning`. | Añadir `get_current_user`, `GameName`/`TagLine`/`Region`, `has_active_link` (`404`), propagar `region` y omitir Riot ID del log. | `test_sec001_player_profile_rank_counterpicks_cache_require_auth_and_active_link` |
| `SEC-001-C` | `vision_router.py` | **Alto** | `POST /players/{name}/{tag}/scoreboard`, `/vision/scoreboard/analyze` y `/vision/scoreboard/upload` permitían analizar e ingerir partidas con `save_to_history=true` en el historial de cualquier jugador no vinculado. | Comprobar `has_active_link` antes de invocar `ScoreboardVisionService` cuando `require_link=True` o `save_to_history=True`. | `test_sec001_vision_ingest_requires_active_link_for_target_player` |
| `SEC-002-A` | Angular (`account.component.ts`, `auth.guard.ts`, `matches`, `vision`) | **Medio** | `AuthGuard` no limpiaba un JWT caducado al redirigir; `returnUrl` aceptaba rutas potencialmente externas; `ActivePlayerService` y componentes mantenían datos en memoria entre sesiones; `auth_schemas.py` admitía regiones libres y contraseñas sin `max_length`. | `clearToken()` en JWT expirado, `isSafeReturnUrl()`, limpieza de `ActivePlayerService` en login/logout/delete, `effect()` reactivo en `Matches`/`Vision`, `max_length=128` y `Region` literal en Pydantic. | Karma `109/109`, Playwright `26/26`, `test_sec002_register_login_and_link_validate_password_length_and_region` |
| `SEC-003-A` | Angular UI (`account.component.ts`, `api-client.service.ts`) | **Medio** | Ausencia de interfaz para invocar `DELETE /auth/me` desde gestión de cuenta (documentado en T07). | Flujo **«Zona de peligro — Eliminar cuenta»** con confirmación explícita (`checkbox`), explicación veraz del alcance de borrado, cancelación, estado de carga, errores (`503`/`401`), cierre de sesión y redirección a `/cuenta`. | `account.component.spec.ts`, `t06-security-account.spec.ts` (Desktop & Mobile + axe `0` violaciones) |
| `SEC-004-A` | `chat_router.py` | **Alto** | El contexto enviado a Gemini incluía `{profile.game_name}#{profile.tag_line}` y región sin ser necesario para aconsejar rendimiento. | Eliminar Riot ID y región del `context` en `chat_router.py`; conservar únicamente rango y métricas K/D/A + mapa/resultado. Contrato v2 intacto. | `test_sec004_chat_context_omits_riot_id_and_requires_active_link` (gateway simulado) |
| `SEC-005-A` | `repository.py`, `match_router.py`, `player_service.py` | **Alto** | `match_detail` almacenaba y exponía `gameName`, `tagLine` y `partyId` de co-jugadores terceros no vinculados tanto en BD como en `GET /matches/{id}` y `/timeline`. | Implementar `sanitize_match_detail`: elimina `partyId` y seudonomiza terceros en guardado (`SQLPlayerStore.put`) y por solicitante en lectura (`match_router.py`), preservando identidades consentidas del solicitante. | `test_sec005_match_detail_storage_and_reads_pseudonymize_third_parties`, PostgreSQL test |
| `SEC-006-A` | `vision_service.py`, `vision_router.py` | **Medio** | Validación basada solo en cabecera `Content-Type` y tamaño tras leer archivo completo en memoria; `image_base64` sin cota de caracteres ni validación estructural PNG/JPEG/WebP; `UploadFile` sin `close()` garantizado. | Lectura acotada `MAX_IMAGE_SIZE_BYTES + 1` (`413`), `MAX_IMAGE_BASE64_CHARS`, validación estructural pura stdlib de PNG (`IHDR`..`IEND`), JPEG (`SOI`..`EOI`) y WebP (`RIFF/WEBP`), `finally: await file.close()`. | `test_sec006_image_validation_enforces_structural_format_and_size_bounds` |
| `SEC-007-A` | `client.py`, `auth_router.py`, `config.py`, `main.py`, `security.py` | **Medio** | `httpx` INFO registraba URLs completas de proveedores; `auth_router` y `client.py` incluían detalles de identidad/excepción; `CORS` permitía wildcard `*` y usaba `allow_methods=["*"]`; faltaba `Cache-Control: no-store` en auth y `Expose-Headers: Retry-After`. | Redactar URL/excepción en `BaseHTTPClient`, silenciar INFO en `httpx`/`httpcore`, limpiar logs en `auth_router`, prohibir `*` en CORS fuera de dev/test, listas explícitas de métodos/cabeceras CORS, `no-store` en `/auth/*` y peticiones con `Authorization`. | `test_sec007_provider_logs_and_security_headers_cors_are_hardened` |
| `SEC-008-A` | `security.py` (`ContentLengthLimitMiddleware`) | **Medio** | Cuerpos HTTP con `Transfer-Encoding: chunked` sin cabecera `Content-Length` eludían el límite de tamaño de body; valores inválidos devolvían comportamiento inconsistente. | Convertir `ContentLengthLimitMiddleware` en middleware ASGI puro que rechaza `Content-Length` inválido (`400`) y acumula bytes recibidos del stream rechazando con `413` si supera `max_content_length`. | `test_sec008_content_length_middleware_rejects_invalid_and_unbounded_streams` |
| `SEC-008-B` | `rate_limit.py` | **Alto** | `_buckets` crecía sin límite bajo IP spoofing o tráfico alto; usuarios autenticados tras mismo NAT/proxy compartían cubo IP; faltaba límite reforzado en `/auth/login` y `/auth/register`. | Acotar `_buckets` (`max_buckets=10000`), aislar tráfico autenticado por `user:<sub>` tras verificar firma JWT (tokens manipulados siguen en `ip:<ip>`), cubo estricto auth (`20/min`, `burst=10`) y ruta sanitizada en log 429. | `test_sec008_rate_limiter_isolates_authenticated_users_and_limits_auth` |

---

## 3. Detalle por áreas SEC-001 .. SEC-008

### SEC-001 — Autorización por objeto y dos usuarios
- Verificada simétricamente entre dos usuarios sintéticos (`User A` con `Shared#T06` + `OnlyA#T06` y `User B` con `Shared#T06` + `OnlyB#T06`):
  - Acceso sin token: `401` en todas las rutas privadas.
  - Acceso cruzado de B sobre rutas `OnlyA` (y de A sobre `OnlyB`): `404` sin invocar proveedores ni IA.
  - Rutas orientadas a propietario (`GET /players/.../reports`, `GET /players/.../progression`): devuelven `200` filtradas estrictamente a `owner_user_id == caller` (resultado vacío `{reports: [], count: 0}` / `0` partidas y `0` informes sin exponer datos de A).
  - Tras desvinculación de A en `Shared#T06`: A conserva lectura de sus informes propios (`rep_a_shared`), pero recibe `404` en perfil, rango, partidas, historial de partida compartida, timeline y chat; B conserva intacto su acceso y sus informes.

### SEC-002 y SEC-003 — Sesiones y borrado de cuenta desde Angular
- **Backend / sesiones:** JWT validado con `sub` y existencia/estado activo del usuario en BD; tokens manipulados, caducados o pertenecientes a un usuario eliminado vía `DELETE /auth/me` devuelven `401`.
- **Frontend Angular (`frontend/web/src/app/features/account/account.component.ts`):**
  - Añadido panel **«Zona de peligro — Eliminar cuenta»** con apertura controlada, texto veraz del alcance exacto (elimina credenciales, vínculos, informes de coaching asociados y cachés exclusivas; los registros compartidos con otros usuarios o históricos sin titular permanecen), casilla obligatoria de confirmación irreversible, botón de cancelación, estado de carga (`Eliminando cuenta...`), gestión de errores `503`/`401`/genéricos y cierre de sesión + limpieza de `sessionStorage` + `ActivePlayerService.clear()` + redirección a `/cuenta`.
  - **Distinción explícita de pruebas:**
    - Las pruebas Playwright (`frontend/web/tests/t06-security-account.spec.ts`) verifican el flujo UI completo, limpieza de `sessionStorage`, cancelación, manejo de `503` y accesibilidad WCAG 2.2 AA con respuestas sintéticas interceptadas (`page.route('**/v1/**')`, **simuladas**, 0 llamadas externas).
    - El borrado real en BD, cascada transaccional, invalidación inmediata del JWT y preservación de datos de `User B` se verifican contra **SQLite real** (`tests/test_t06_security.py`) y **PostgreSQL 16 real aislado** (`integration_tests/test_t06_postgres_security.py`).

### SEC-004 y SEC-005 — Minimización en Gemini y detalles de partida
- **Gemini (`chat_router.py`):** probado con `ChatService` + gateway simulado verificando que el `system_prompt` saliente contiene rango y métricas (`K/D/A`), pero **no** contiene `game_name`, `tag_line`, `puuid` ni región. No se ejecutó ninguna llamada real a Gemini.
- **Detalles de partida (`sanitize_match_detail`):**
  - **Nota técnica y jurídica:** constituye **seudonimización y minimización técnica**, no anonimización legal definitiva (los PUUID internos permiten correlación de partida). No se modificó el esquema de tablas ni se borraron bases históricas reales ni se inventaron plazos legales de retención.

### SEC-006 — Archivos y visión
- Comprobado con PNG, JPEG y WebP sintéticos de 1×1 y cargas corruptas/truncadas/tamaño excesivo:
  - Límites `MAX_IMAGE_SIZE_BYTES = 10 MiB`, `MAX_IMAGE_BASE64_CHARS`, validación de bytes mágicos y estructura interna de chunks/marcadores sin librerías nativas inseguras ni escritura en rutas arbitrarias en disco. `UploadFile` cerrado siempre en `finally`.

### SEC-007 y SEC-008 — Configuración, secretos, límites y comprobaciones pendientes para T08
- `.env.example` documenta las variables de endurecimiento para despliegue sin introducir secretos reales.
- **Comprobaciones obligatorias diferidas a T08 (producción / infraestructura):**
  1. Fijar `APP_ENV=production` y un `JWT_SECRET_KEY` aleatorio de >= 32 bytes en gestor de secretos.
  2. Configurar `CORS_ALLOWED_ORIGINS` exclusivamente con el dominio HTTPS final y activar `ENABLE_HSTS=true` bajo TLS terminado en proxy inverso.
  3. Definir `RATE_LIMIT_TRUSTED_PROXIES` exactamente a la IP/CIDR del proxy inverso real.
  4. Restringir `/health` y `/health/ready` en proxy/ingress para no exponer sondeos de proveedores a tráfico público (`T06-B`).
  5. Configurar `AUTH_ADMIN_EMAILS` mínimo y verificar arranque no-root del contenedor y política real de retención/privacidad antes de beta pública.

---

## 4. PostgreSQL 16 aislado

- **Limitación local de entorno:** en esta sesión Windows no interactiva el motor local de Docker Desktop (`//./pipe/dockerDesktopLinuxEngine`, distro WSL `docker-desktop` detenida) no estuvo disponible, por lo que no se creó contenedor local y **no** se tocó el contenedor histórico de T05 (`vac-t05-pg-20261207`).
- **Verificación ejecutada:**
  1. Se implementó `integration_tests/test_t06_postgres_security.py` sobre una base UUID aislada de **PostgreSQL 16** (`postgres:16-alpine` en el trabajo `PostgreSQL 16 storage` de GitHub Actions CI ligado al commit final), comprobando migración limpia e idempotente a `head`, dos usuarios (`Shared`, `OnlyA`, `OnlyB`), BOLA cruzado, minimización en BD/lectura/chat, desvinculación de A, `DELETE /auth/me`, rechazo `401` posterior y conservación íntegra de filas de `User B`.
  2. Se añadió además la prueba paritaria local SQLite (`test_sec001_to_sec005_two_user_end_to_end_isolation_unlink_and_delete` en `tests/test_t06_security.py`) ejecutando exactamente las mismas aserciones en local antes del `push`.

---

## 5. Backlog reservado para T06-B y limitaciones registradas

### Trabajo reservado estrictamente para T06-B
Queda **pendiente** y fuera de T06-A según especificación (`VAC_T06_HENRIK_OPTIMIZATION_SPEC.md` y §14):
1. Limitador global saliente hacia HenrikDev.
2. Control de concurrencia (`Semaphore` / límites simultáneos) hacia HenrikDev.
3. Respeto de cabecera `Retry-After` en cliente proveedor.
4. Lectura y adaptación a cabeceras `X-RateLimit-*`.
5. Presupuesto total de timeout en encadenamiento de llamadas.
6. Deduplicación de llamadas repetidas `get_account()`.
7. Política de caché de perfiles/partidas (**sin** incorporar automáticamente un TTL de `1800` segundos sin validación).
8. Métricas internas agregadas (**sin** exponer endpoint `/metrics` público).
9. Restricción explícita de despliegue a una instancia y un worker mientras el estado sea en memoria (`sin Redis ni colas`).

> **Regla de seguridad para T06-B:** ninguna optimización o caché de HenrikDev podrá debilitar la comprobación de región ni la autorización por vínculo activo.

### Limitaciones y riesgos externos
- **Pendiente de RSO / Riot Production Key:** el vínculo interno `linked_player_accounts` no prueba titularidad oficial ante Riot sin OAuth RSO.
- **Informes históricos previos (`owner_user_id IS NULL`) y política legal de retención:** pendientes de decisión de producto/jurídica; no se asignan dueños retroactivos ni se purgan datos históricos reales.
- **Límites externos HenrikDev:** sin T06-B ni plan Enhanced Tier existe riesgo de `429` saliente ante ráfagas concurrentes de usuarios reales.
- **Aceptación de T04:** PR #15 continúa pendiente de aceptación real independiente.

**Dictamen T06-A:** **T06-A VERIFICADA TÉCNICAMENTE — T06-B PENDIENTE.**
