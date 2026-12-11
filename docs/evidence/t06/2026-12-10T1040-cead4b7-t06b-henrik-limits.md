# Evidencia T06-B — Protección de cuota y optimización de HenrikDev

Fecha local: 2026-12-10 10:40 CET (`2026-12-10T10:40:00+01:00`).
Base (`T06-A`): `cead4b73139fb47b4d16afbcd97c5c932a3b018c` (`antigravity/t06-security`, PR borrador `#17`, CI `48382255013` 6/6 jobs OK).
Rama: `antigravity/t06-henrik-limits`.
Worktree exclusivo: `D:/Programas/Repos_GitHub/ValorantAICoach-t06-henrik-limits`.
Entorno local: Windows, Python `3.12.13` (`.venv` vía `uv sync --locked`), Node portátil `v22.14.0` en directorio temporal fuera del repo (`scratch/`), Google Chrome local (`CHROME_BIN`) y Playwright Chromium. Cero llamadas reales a HenrikDev/Gemini/Riot/Tracker, cero datos personales reales, cero credenciales en archivos.

## 1. Herdr e integridad previa

- `%LOCALAPPDATA%/Programs/herdr-core/hc.exe` (`hc 0.1.23`): comprobado en inicio de sesión; `hc server status` devolvió `unavailable` (`os error 2`). Sin instalar, reparar ni lanzar instancias de Codex (< 1 min invertido).
- `AGENTS.md`: no encontrado en `ValorantAICoach-t06-security` ni en la copia principal.
- Docker Desktop local: `docker info` sin daemon activo en Windows; la integración PostgreSQL 16 se valida mediante el job `PostgreSQL 16 storage` en GitHub Actions CI tras el `push`.

## 2. Medición offline con `httpx.MockTransport` (Antes vs. Después)

- Flujo `get_recent_matches(..., region="eu", limit=5)`:
  - **Antes (código base `cead4b7`):** `2 × get_account` (`_verified_account_region` + `_henrik_region`) + `1 × stored-matches` = **3 peticiones HTTP** en frío.
  - **Después (`antigravity/t06-henrik-limits`):** `1 × get_account` + `1 × stored-matches` = **2 peticiones HTTP** en frío; **0 peticiones HTTP** en caché caliente (`<= 300 s`).
- Flujo `generate_coaching_report(..., region="eu", limit=5)` tras lectura caliente: **0 peticiones HTTP** adicionales; contrato `schema_version=2` preservado.
- Concurrencia en `HenrikProvider.get_account()`: **3** llamadas concurrentes coalescidas en **1** petición HTTP (`single_flight`); cancelación de 1 caller no aborta a los demás ni deja tareas huérfanas.

## 3. Verificaciones locales ejecutadas tras las últimas ediciones de código

| Control | Comando / Alcance | Resultado |
| --- | --- | --- |
| Suite focalizada T06-B (23 escenarios) | `uv run --no-sync pytest -q tests/test_t06_henrik_limits.py` | **22 passed** (`1.86 s`, `RC=0`) |
| Suite backend completa (con Node en `PATH`) | `uv run --no-sync pytest -q tests` | **603 passed, 7 skipped** (`test_t05_postgres_integrity.py` requiere `T05_TEST_DATABASE_URL`, `RC=0`) |
| Linter backend | `uv run --no-sync ruff check .` | **All checks passed** (`RC=0`) |
| Formato backend | `uv run --no-sync black --workers 1 --check backend tests agents database integration_tests` | **154 files would be left unchanged** (`RC=0`) |
| Contrato OpenAPI | Inspección de `backend.main.app.openapi()` | **31 paths**, sin `/metrics` público, **26 ops Bearer**, `429` en rutas de jugador (`RC=0`) |
| Linter frontend | `npm.cmd run lint` (`frontend/web`) | **0 errores** (`RC=0`) |
| Pruebas unitarias Angular | `npm.cmd run test` (`Karma ChromeHeadless`) | **110/110 SUCCESS** (`109` previas + `1` nueva `429`/`503` en `SummaryComponent`, `RC=0`) |
| Build producción Angular | `npm.cmd run build` | **Correcto** (`11.297 s`, `RC=0`) |
| Playwright E2E + axe WCAG 2.2 AA | `npm.cmd run e2e -- --reporter=list` (sin `http_proxy`/`https_proxy`, `Desktop Chrome` + `Mobile Chrome`) | **26 passed** (`29.5 s`, `0` violaciones axe, `RC=0`) |
| Higiene Git | `git diff --check` | **0 errores** (`RC=0`) |

## 4. PostgreSQL 16 e integración CI

- En local, los 7 tests de `tests/test_t05_postgres_integrity.py` fueron omitidos porque exigen `T05_TEST_DATABASE_URL` apuntando a la instancia aislada `127.0.0.1:55455` y Docker Desktop local no estuvo operativo.
- Se deja constancia expresa de que `.github/workflows/ci.yml` (`PostgreSQL 16 storage`) ejecuta `integration_tests/test_postgres_storage.py` e `integration_tests/test_t06_postgres_security.py` sobre `postgres:16-alpine`, y **no** ejecuta `tests/test_t05_postgres_integrity.py`.
- La verificación CI del commit final publicado en `origin/antigravity/t06-henrik-limits` (Python 3.12/3.13, `PostgreSQL 16 storage`, contenedores y `Frontend Web CI & E2E`) se registra tras el `push`.
