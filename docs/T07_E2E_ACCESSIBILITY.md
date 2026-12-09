# T07 — CI Frontend, E2E y accesibilidad

Fecha: 2026-12-09. Base apilada: `fad53aa61dd02e479a5ae6e2c4aedfb6ae087d2c` (`codex/t05-persistence-integrity`). Rama: `antigravity/t07-e2e-accessibility`. Worktree exclusivo: `D:/Programas/Repos_GitHub/ValorantAICoach-t07-e2e-accessibility`.

## Criterio del Plan Maestro (`docs/plans/2026-11-25-beta-diciembre.md`)

> Completar CI con build/tests Angular y E2E del recorrido; Chrome y accesibilidad básica.

Aceptación literal: **«Registro/login, perfil, historial, informe y reapertura pasan; expirar sesión y simular 429/503 muestra estados correctos»**. Dependencias: T03 y T04 (base T05 verificada técnicamente en `fad53aa`). Presupuesto: 5 horas.

## Incorporación selectiva desde `DEMO-01` (`374d93d`)

Se inspeccionó el diff de `codex/riot-demo-01` (`374d93d`) antes de portar únicamente correcciones compartidas de accesibilidad y diseño adaptable:

- `frontend/web/src/app/shared/ui/scrollable-table.directive.ts`, aplicado en `summary.component.ts` y `matches.component.ts` junto con el aviso visual en `styles.css` (`[data-scrollable="true"]::before`), para exponer `tabindex="0"` y `role="region"` únicamente cuando la tabla desborda horizontalmente.
- Navegación lateral adaptable en `sidebar.component.ts` (`<= 900px`, columna y rejilla fluida).
- Rejilla `minmax(min(100%, 300px), 1fr)` y contraste activo `.econ-tab-btn.active` en `summary.component.ts`.
- Favicon local SVG `frontend/web/src/assets/siname-mark.svg` enlazado desde `index.html`.
- Correcciones de accesibilidad QA-09 y hallazgos reales detectados por `axe-core`:
  - `bento-card.component.ts`: omite `aria-labelledby` cuando no hay `title` ni `customId`.
  - `chat.component.ts`: añade `role="group"` al contenedor `.starters`.
  - `summary.component.ts` y `vision.component.ts`: desanida `#scoreboard-file-upload` fuera del `<button>` y añade `aria-label` + `tabindex="-1"` a ambos `<input type="file">`, eliminando violaciones `label` y `nested-interactive`.
  - `route-focus.service.ts`: conserva `a.skip-link` como primer foco por teclado en la carga inicial sin robar el `Tab` inicial hacia `<h1>`, manteniendo el foco en `<h1>` al cambiar entre rutas internas.

**Exclusión estricta:** no se incorporaron `SyntheticDemoApiService`, `index.demo.html`, `playwright.demo.config.ts` ni la omisión de autenticación de la demo.

## Manejo explícito de HTTP 429 y 503 y cobertura E2E controlada

- `matches.component.ts` y `reports.component.ts` distinguen explícitamente `status === 429` (límite de solicitudes alcanzado) y `status === 503` (servicio temporalmente no disponible) sin rellenar tablas ni informes con datos ficticios; se añadieron pruebas unitarias en `matches.component.spec.ts` y `reports.component.spec.ts`.
- `frontend/web/tests/t07-core-journey.spec.ts` y `frontend/web/tests/a11y.spec.ts` (con fixtures en `t07-fixtures.ts`) ejecutan 100 % con respuestas sintéticas controladas mediante `page.route('**/v1/**', ...)` y un bloqueo estricto que aborta cualquier petición fuera de `127.0.0.1`/`localhost` (cero llamadas a proveedores reales):
  - Registro sintético, inicio de sesión (JWT sintético en `sessionStorage`), vinculación de `SyntheticAce#T07`, selección/búsqueda en `/resumen`, historial en `/partidas` (incluido desplazamiento por teclado `Tab` + `ArrowRight` en móvil), generación de informe v2 y lectura de evidencias (`43/48`, `combat.low_kd`, procedencia), progresión, reapertura tras recarga y desvinculación (`DELETE /auth/me/accounts/{id}`).
  - Errores HTTP 429 y 503 simulados en partidas e informes.
  - Sesión expirada: redirección a `/cuenta?returnUrl=%2Finformes` tanto ante HTTP 401 (`errorInterceptor`) como ante JWT caducado (`authGuard`).
  - Auditoría WCAG 2.2 AA (`wcag2a`, `wcag2aa`, `wcag21aa`, `wcag22aa`) con `@axe-core/playwright` en `/resumen`, `/partidas`, `/informes`, `/coach`, `/marcador` y `/cuenta`, verificación de enlace de salto por teclado (`Tab` -> `Enter`), tamaño mínimo `44x44px` de botones primarios, favicon SVG HTTP 200 y ausencia de desbordamiento horizontal en Chrome de escritorio (`1366x768`) y móvil (`Pixel 5`).

## Ausencia documentada de interfaz de borrado de cuenta (`DELETE /auth/me`)

- El endpoint autenticado `DELETE /auth/me` existe y está verificado en backend y PostgreSQL 16 en T05 (`fad53aa`).
- Sin embargo, `frontend/web/src/app/features/account/account.component.ts` únicamente expone actualmente la desvinculación de cuentas Riot (`DELETE /auth/me/accounts/{id}`), cierre de sesión y formulario de vinculación; **no existe todavía botón o confirmación de borrado de cuenta en la UI**.
- **Relación con T07 y T06:** el criterio literal de T07 (registro/login, perfil, historial, informe, reapertura, sesión expirada y 429/503) queda verificado junto con la desvinculación en UI. No se añadió un rediseño ni una nueva interfaz destructiva fuera del alcance de T07; la adición del flujo visual de borrado definitivo (`DELETE /auth/me` con confirmación explícita) queda registrada como tarea pendiente de UI/privacidad para T06/post-T07.

## CI y evidencia

- `.github/workflows/ci.yml`: añade `'antigravity/**'` a `push.branches` y el trabajo `frontend-web-ci` (`Frontend Web CI & E2E`: `npm install`, `npm run lint`, `npm run test`, `npm run build`, `npx playwright install chromium`, `npm run e2e`).
- Evidencia local detallada: `docs/evidence/t07/2026-12-09T1155-fad53aa-e2e.md`.
