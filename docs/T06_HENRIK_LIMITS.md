# T06-B — Protección de cuota y optimización de HenrikDev

Fecha: 2026-12-10.
Rama base (`T06-A`): `antigravity/t06-security` (`cead4b73139fb47b4d16afbcd97c5c932a3b018c`, PR borrador `#17`, CI run `48382255013`).
Rama: `antigravity/t06-henrik-limits`.
Worktree exclusivo: `D:/Programas/Repos_GitHub/ValorantAICoach-t06-henrik-limits`.
SHA final: consultar el commit `HEAD` publicado en `antigravity/t06-henrik-limits` y su evidencia CI asociada en `docs/evidence/t06/`.

> Nota documental: durante la verificación inicial se comprobó que `AGENTS.md` no existe en la raíz del repositorio (`antigravity/t06-security` ni copia principal); se aplicaron todas las reglas de aislamiento y las guías de `docs/T06_SECURITY.md`, `docs/T05_PERSISTENCE_INTEGRITY.md`, `docs/T07_E2E_ACCESSIBILITY.md` y el Plan Maestro.

---

## 1. Condiciones comerciales comunicadas por el proveedor

Registro basado en `VAC_T02_HENRIK_PROVIDER_CONFIRMATION.md`:

- **Enhanced Tier** recomendado por HenrikDev para la publicación inicial (`60–90 req/min`, hasta `90 req/min` sin coste para el escenario gratuito consultado).
- **Paid Tier 1**: `10 USD/mes` con incremento automático a `130 req/min`, **obligatorio** si se ofrece alguna suscripción de pago.
- **Basic Tier** inicial documentado públicamente: `30 req/min`.
- **Estado actual de la clave del proyecto:** la clave efectiva y su cuota real todavía **no están verificadas**. No se asume Enhanced activo, no se han contratado planes ni se han ejecutado llamadas reales contra `api.henrikdev.xyz`.

---

## 2. Arquitectura y diseño

### 2.1. Limitador global saliente (`backend/providers/henrik/rate_limit.py`)

- Interfaz `OutboundRateLimiter` (`Protocol`) desacoplada para permitir un adaptador compartido externo en fases futuras sin cambiar el cliente.
- Implementación `InMemoryHenrikRateLimiter`:
  - **Ventana temporal deslizante (`60.0 s`) + protección contra ráfagas (token bucket):** registra cada intento HTTP real aceptado en `_window: deque[float]` usando reloj monotónico (`time.monotonic`, inyectable en pruebas) y limita ráfagas iniciales mediante un cubo de capacidad `min(max(6, max_concurrency), rate_limit_per_minute)`.
  - **Concurrencia segura y cancelación limpia:** `asyncio.Lock` protege únicamente el cálculo del estado; **nunca** se ejecuta `await asyncio.sleep(...)` manteniendo el lock (cero espera activa, liberación garantizada ante `asyncio.CancelledError`).
  - **Espera acotada o rechazo controlado:** si el token estará disponible dentro de `DEFAULT_MAX_WAIT_SECONDS = 3.0 s` y dentro del `deadline` de la operación, la corrutina espera; si excede la espera máxima o existe enfriamiento activo, lanza `LocalRateLimitExceeded` antes de abrir conexión HTTP.
- **Coordinador compartido por proceso (`HenrikSharedCoordinator`):** todas las instancias de `HenrikProvider` y `HenrikHTTPClient` dentro del mismo proceso comparten la misma instancia de limitador, semáforo de concurrencia, periodo de enfriamiento `429` y métricas agregadas (salvo inyección explícita en pruebas aisladas).

### 2.2. Cliente HTTP y concurrencia (`backend/providers/henrik/client.py`, `provider.py`)

- `HenrikHTTPClient(BaseHTTPClient)` separa explícitamente la **concurrencia máxima simultánea** (`asyncio.Semaphore(HENRIK_MAX_CONCURRENCY)`) del **límite temporal por minuto** (`OutboundRateLimiter`), entendiendo que un semáforo por sí solo no garantiza peticiones por minuto.
- **Liberación garantizada de recursos:** adquisición del semáforo acotada por el presupuesto restante (`asyncio.timeout(remaining)`) con `try ... finally: self._semaphore.release()` por cada intento HTTP, liberando el permiso antes de cualquier espera de backoff.
- **Presupuesto temporal total (`HENRIK_TOTAL_TIMEOUT_SECONDS = 12.0`):** calculado con un único `deadline` al inicio de `request()` sin reiniciarse en cada reintento. Cubre espera de semáforo, espera de limitador, petición HTTP (`httpx.Timeout` granular con `connect <= 3s`) y backoff de reintentos autorizados.
- **Deduplicación en vuelo (`single-flight`):** `HenrikProvider.get_account()` deduplica llamadas concurrentes para la misma tupla normalizada `(name.strip().casefold(), tag.strip().casefold())` usando `asyncio.shield` y contador de suscriptores (`_InFlightAccount`), cancelando la tarea subyacente únicamente cuando se cancela el último llamador (cero tareas huérfanas).
- **Aislamiento entre proveedores:** el limitador y el enfriamiento aplican únicamente a `HenrikHTTPClient` / `HenrikProvider`, sin alterar la política de `RiotHTTPClient` ni `TrackerHTTPClient`.

---

## 3. Configuración y límites internos elegidos

> **Advertencia:** los límites siguientes son **propuestas operativas internas** conservadoras, no garantías ni límites oficiales del proveedor.

| Variable | Tipo / Validación | Default T06-B | Propósito |
| --- | --- | :---: | --- |
| `HENRIK_RATE_LIMIT_PER_MINUTE` | `int` (`1 <= v <= 150`) | `24` | Límite local conservador (80 % sobre una cuota Basic de `>= 30`). |
| `HENRIK_MAX_CONCURRENCY` | `int` (`1 <= v <= 20`) | `4` | Máximo de peticiones HTTP simultáneas en vuelo hacia HenrikDev. |
| `HENRIK_TOTAL_TIMEOUT_SECONDS` | `float` (`0 < v <= 60.0`) | `12.0` | Presupuesto total por operación (cola + HTTP + reintentos). |
| `HENRIK_RETRIES` | `int` (`0 <= v <= 5`) | `1` | Reintentos acotados **solo** para `502`/`503`/`504` y red/timeout. |

- **Estado seguro por defecto en `.env.example` y `docker-compose.yml`:** `HENRIK_ENABLED=false` y `HENRIK_API_KEY=` vacío (cero credenciales en ejemplos) hasta acreditar la cuota mínima aplicable.
- **Cómo configurar tras confirmar Enhanced (`90 req/min`):** una vez confirmada la activación efectiva de Enhanced Tier, establecer explícitamente `HENRIK_RATE_LIMIT_PER_MINUTE=72` (margen del 80 % sobre `90`, o `<= 45` si la mayoría de consultas fueran *cache miss* `2×` hacia Riot) y `HENRIK_ENABLED=true` junto con la clave en gestor de secretos.

---

## 4. Tratamiento de HTTP 429, 503, `Retry-After` y `X-RateLimit-*`

- **Política de reintentos:**
  - **HTTP `429`: `0` reintentos automáticos** en HenrikDev (incluso si `HENRIK_RETRIES > 0`).
  - Reintentos acotados (`HENRIK_RETRIES`, default `1`): exclusivamente para `502`, `503`, `504`, `httpx.TimeoutException` y `httpx.NetworkError`, siempre verificando que el backoff cabe dentro de `HENRIK_TOTAL_TIMEOUT_SECONDS`. Todo intento HTTP real (inicial y reintento) se descuenta de la ventana de cuota y de `HenrikMetrics.requests_sent`.
- **Parseo de `Retry-After` (`parse_retry_after`):**
  - Soporta segundos (`float` finito `>= 0`) y fecha HTTP RFC 7231 (`parsedate_to_datetime` normalizada a UTC).
  - Valores inválidos (`NaN`, `inf`, negativos, fechas pasadas o texto no interpretable) y cabeceras ausentes activan el respaldo conservador `DEFAULT_RETRY_AFTER_SECONDS = 15.0 s`.
  - El candidato conserva el intervalo válido completo, incluidos 120 s y fechas HTTP futuras. Una demora entera fuera de la precisión del reloj cierra la salida hasta una revisión operativa. El presupuesto de una operación limita la espera del cliente.
- **Enfriamiento compartido:** un `429` activa `_cooldown_until` en el coordinador compartido de proceso; cualquier petición posterior (de cualquier usuario o instancia `HenrikProvider` del proceso) falla rápido localmente con `HenrikRateLimitError(status_code=429, retry_after=...)` sin tocar la red hasta expirar el periodo.
- **Cabeceras `X-RateLimit-*` (`HENRIK-003`):**
  - Se parsean únicamente enteros no negativos (`X-RateLimit-Limit`, `X-RateLimit-Remaining`, `X-RateLimit-Reset`) para métricas sanitizadas agregadas (`last_ratelimit_*`).
  - **No** se inventan unidades ni semántica de `X-RateLimit-Reset`, **no** se aumenta automáticamente la cuota local ni se incrementa el bucket por cabeceras altas, y la ausencia de cabeceras mantiene intacto el límite local conservador. Si `X-RateLimit-Remaining == 0`, se suspende la salida durante el `Retry-After` válido o, en su ausencia, una ventana local completa de 60 s.
- **Distinción `429` vs `503` y propagación FastAPI / Angular:**
  - `PlayerService._verified_account_region()` y `_raise_failure()` distinguen `RateLimitError` (`PlayerServiceRateLimitError` -> HTTP `429` con cabecera `Retry-After` y JSON `{"detail", "retry_after"}`) de timeouts/caídas upstream (`PlayerServiceUnavailableError` -> HTTP `503`).
  - `get_complete_player_profile()`, `get_player_overview()`, `get_player_progression()` y `sync_player_coaching()` propagan `PlayerServiceRateLimitError` en lugar de degradar el agotamiento de cuota en informes o historiales vacíos.
  - Angular (`api-error.util.ts`, `SummaryComponent`, `MatchesComponent`, `ReportsComponent`) distingue `429` (mostrando segundos de `retry_after` / `Retry-After` si existen), `503` y `404` sin limpiar `activePlayer` ni mostrar `notFound` ante `429`/`503`.

---

## 5. Eliminación de duplicación, caché y health checks

### 5.1. `get_account()` duplicado y caché existente (`HENRIK-005`)

- **Causa corregida:** en `PlayerService._get_recent_matches_with_source()`, cuando `region` estaba presente se ejecutaba `_verified_account_region(...)` (llamada 1 a `henrik.get_account`) descartando el resultado, y luego `_henrik_region(...)` (llamada 2 redundante a `henrik.get_account`). Ahora se reutiliza `verified_account.region` dentro de la misma operación lógica.
- **Seguridad preservada:** se mantienen intactas la validación de región *fail-closed* (`_verified_account_region`), la comprobación de `puuid`, la autorización JWT (`CurrentUser`), el vínculo activo (`_require_active_link`) y la separación de claves de caché por región, `limit` e identidad.
- **Alcance reducido de caché:** se conserva la caché existente en `PersistentPlayerService` / `SQLPlayerStore` con TTL de `300 s`. No se implementaron TTL de `1800 s`, ni unificación global por `limit`, ni nuevas tablas, ni Redis, ni colas.
- **Medición offline con `httpx.MockTransport` (`test_16_17_18_20_cache_expiry_region_and_duplicate_get_account_measured`):**
  - `get_recent_matches(..., region="eu", limit=5)` en frío: **medido `2` peticiones HTTP** (`1× account` + `1× stored-matches`) frente a **`3` peticiones** antes del cambio (`2× account` + `1× stored-matches`, reducción medida de 1 llamada por consulta en frío).
  - Segunda lectura en caliente (`<= 300 s`): **medido `0` peticiones HTTP**.
  - `generate_coaching_report(..., region="eu", limit=5)` tras lectura caliente: **medido `0` peticiones HTTP** (contrato `schema_version=2` intacto).
  - `get_account()` concurrente (3 corrutinas simultáneas): **medido `1` petición HTTP** mediante single-flight.

### 5.2. Health checks (`HENRIK-006`)

- `/health/live`: `0` llamadas a proveedores externos (liveness pura).
- `/health/ready`: `0` llamadas a proveedores externos (conectividad BD y conteo de proveedores configurados).
- `/health` (`HenrikProvider.health_check()`): usa `self.client.get(...)` (respetando limitador y semáforo), aplica caché en memoria de `60 s` y, si existe enfriamiento `429` activo, devuelve `ProviderStatus.DEGRADED` con **0 peticiones HTTP**.

---

## 6. Métricas y logs sin PII

- `HenrikMetrics` registra únicamente contadores agregados y etiquetas de baja cardinalidad (`operation`: `account`, `stored_matches`, `mmr`, `status`, `other`): `requests_sent`, `cache_hits`, `rejected_by_quota`, `responses_429`, `timeouts`, `retries`, `active_concurrency`, `max_observed_concurrency`, `cooldown_activations` y últimos `X-RateLimit-*` numéricos sanitizados.
- `HenrikHTTPClient._log_henrik_request()` registra únicamente método, `operation`, `status_code` y `duration_ms`; nunca API keys, JWT, Riot IDs, URLs personales ni cuerpos de informes.
- No se ha añadido ningún endpoint público `/metrics`.

---

## 7. Restricciones de despliegue y requisitos para T08

> [!IMPORTANT]
> **RESTRICCIÓN OBLIGATORIA DE DESPLIEGUE:**  
> `InMemoryHenrikRateLimiter` y `HenrikSharedCoordinator` **solo** pueden controlar todas las solicitudes salientes hacia `HENRIK_API_KEY` cuando existe:
> 1. **Una única instancia backend**,
> 2. **Un único worker** (`uvicorn --workers 1`, sin `WEB_CONCURRENCY > 1`), y
> 3. **Ningún otro consumidor independiente** compartiendo la misma API key fuera de este presupuesto.
> Este limitador en memoria **no garantiza una cuota global distribuida**.

- **Efecto del reinicio del proceso:** reiniciar el backend borra el estado de ventana deslizante, tokens y enfriamiento `429` en memoria (`reset_shared_henrik_state()` en pruebas). Como mitigación parcial conservadora, el arranque inicia con capacidad de ráfaga acotada (`6` tokens) y tasa sostenida `24 req/min`, pero un bucle rápido de reinicios tras un `429` seguiría perdiendo el enfriamiento en memoria.
- **Requisitos pendientes para T08:**
  1. Mantener `uvicorn` con 1 instancia y 1 worker mientras el limitador sea en memoria.
  2. Restringir `/health` y `/health/ready` en el proxy inverso / ingress para evitar sondeos públicos no autorizados (dirigir sondas externas de liveness a `/health/live`).
  3. Configurar backoff de reinicio de contenedores para mitigar la pérdida de enfriamiento en memoria ante reinicios repetidos.
  4. Mantener `HENRIK_ENABLED=false` hasta confirmar el tier efectivo de la clave y ajustar `HENRIK_RATE_LIMIT_PER_MINUTE` acorde (`24` para Basic `>= 30`; `72` solo tras confirmar Enhanced `90`).

---

## 8. Pruebas, regresiones, riesgos y trabajo aplazado

- **Suite focalizada offline (`tests/test_t06_henrik_limits.py`):** 22 funciones de prueba con `httpx.MockTransport` / `respx`, `FakeClock` inyectable y SQLite temporal cubriendo los 23 escenarios obligatorios más validación de configuración y reinicio.
- **Regresión backend, PostgreSQL y Frontend:** detalladas con comandos y resultados exactos en la evidencia independiente `docs/evidence/t06/`.
  - **Distinción explícita de suites PostgreSQL:** el job CI `PostgreSQL 16 storage` ejecuta `integration_tests/test_postgres_storage.py` e `integration_tests/test_t06_postgres_security.py` sobre `postgres:16-alpine`; la suite original `tests/test_t05_postgres_integrity.py` (7 pruebas) requiere `T05_TEST_DATABASE_URL` hacia la instancia dedicada local (`127.0.0.1:55455`), no se ejecuta en CI ni se equipara a `integration_tests/`.
- **Riesgos y trabajo aplazado:**
  - Fragmentación de caché `matches` por `limit` (`5`/`10`/`15`/`20`) y TTL específico de `1800 s` para `henrik_account`: aplazados intencionadamente para evitar cambios amplios de almacenamiento en T06-B.
  - Limitador distribuido (PostgreSQL o Redis): fuera de alcance hasta escalar a múltiples workers o réplicas.
  - Autorización oficial Riot Production Key / RSO y verificación real de la clave HenrikDev: pendientes de trámite externo y T08.
