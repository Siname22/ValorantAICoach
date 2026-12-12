# DEMO-02 — SiNaMe AI Coach Static Presentation & Interactive Synthetic Demo

**Status:** `DEMO-02 APROBADA TÉCNICAMENTE — PENDIENTE DE PUBLICACIÓN Y REVISIÓN LEGAL` (local static verification only; not deployed, not submitted to Riot Games).
**Branch:** `antigravity/riot-demo-02`
**Base Commit (`main`):** `0ef2ed9bdc6567ca2ab7bba0f088e710c3231b69` (Angular `22.3.3`)
**Genealogy / Selective Reuse:** Built directly on `main` (`0ef2ed9`, Angular `22.3.3`) with selective artifact recovery from frozen `codex/riot-demo-01` (`374d93d1c500391f967bb5da1158fff8563ef267`) — **no merge** between `main` and `codex/riot-demo-01`, and `codex/riot-demo-01` remains intact.

---

## 1. Architecture & Strict Isolation

DEMO-02 is a **100% static Angular 22.3.3 SPA** (`dist/siname-demo-02/browser`) backed solely by frozen offline JSON fixtures (`src/demo/demo-fixtures.v2.json`). It executes with **zero** FastAPI, PostgreSQL, HenrikDev, Riot API, Tracker, Gemini API, real authentication, JWTs, or external CDNs.

- **Zero modifications to core application source (`src/app/*`, `backend/*`, `agents/*`, `docker/nginx-spa.conf`, `package-lock.json`):**
  - `tsconfig.app.json` explicitly excludes `src/demo/**/*.ts` and `src/main.demo.ts`, ensuring `npm run build` (normal product) never bundles DEMO-02 code.
  - `tsconfig.demo.json` compiles `src/main.demo.ts` and `src/index.demo.html` (`output: index.html`) using `demoAppConfig`.
- **Fail-closed network & API isolation:**
  - `demoBlockAllHttpInterceptor` immediately rejects any outbound `HttpClient` request (including `/v1` and third-party domains).
  - `SyntheticDemoApiService` extends `ApiClientService` and only serves the two synthetic profiles (`DemoAgent#DEMO1`, `DemoRookie#DEMO2`), failing closed (`throwError`) on `chat`, `register`, `login`, `getMe`, `deleteMe`, `linkAccount`, `unlinkAccount`, `syncPlayer`, `uploadScoreboardFile`, `getMatchTimeline`, and live player lookup endpoints.
  - `DemoStateService` maintains ephemeral session state strictly in tab memory (`localStorage` and `sessionStorage` remain empty).
- **Skip-link isolation note (`DemoSkipLinkComponent`):**
  - The core `SkipLinkComponent` (`src/app/shared/ui/skip-link/skip-link.component.ts`) imports `I18N_ES` from `src/app/core/i18n/es.ts`, which contains `Mixwell#EU1 o TenZ#0001`. To avoid modifying `src/app/*` and prevent bundling real-player placeholder strings into `dist/siname-demo-02`, DEMO-02 uses `src/demo/demo-skip-link.component.ts` with identical focus/skip behavior and bilingual `EN`/`ES` support.

---

## 2. Reused vs. New Components & Files

### Reused from `main` (`0ef2ed9`) & `codex/riot-demo-01` (`374d93d`)
- **Fixtures & tokens/guards:** `src/demo/demo-fixtures.v2.json` (exact byte copy from `374d93d`), `src/demo/demo-mode.token.ts`, `src/demo/demo-network-block.interceptor.ts`.
- **Core UI & directives (unmodified in `src/app/`):** `ReportDetailComponent` (`src/app/features/reports/report-detail.component.ts`), `BentoCardComponent` (`src/app/shared/ui/bento-card/bento-card.component.ts`), `ScrollableTableDirective` (`src/app/shared/ui/scrollable-table.directive.ts`), `RouteFocusService` (`src/app/core/a11y/route-focus.service.ts`), `ApiClientService` / `api-models.ts`, `src/assets/siname-mark.svg`, and `src/styles/{tokens,fonts,styles}.css`.

### New DEMO-02 Files
- **Config & entrypoint:** `frontend/web/tsconfig.demo.json`, `frontend/web/src/index.demo.html`, `frontend/web/src/main.demo.ts`, `frontend/web/src/demo/demo.config.ts`, `frontend/web/src/demo/demo.routes.ts`, `frontend/web/src/demo/demo.styles.css`, with `configurations.demo.optimization.styles.inlineCritical = false` in `frontend/web/angular.json` (`P1-01` fix so global CSS loads without inline `<script>` under strict `script-src 'self'` CSP).
- **Services, adapters & shell:** `frontend/web/src/demo/demo-lang.service.ts` (default `en` for Riot DevRel review, instant `es` toggle), `frontend/web/src/demo/demo-state.service.ts`, `frontend/web/src/demo/demo-skip-link.component.ts`, `frontend/web/src/demo/demo-root.component.ts` (wraps `.synthetic-strip` in `<aside>` landmark; `P2-05`), `frontend/web/src/demo/demo-report-view.component.ts` (faithful `EN` presentation adapter preserving v2 fixtures and reusing `ReportDetailComponent` in `ES`; `P2-01`), `frontend/web/src/demo/demo-scrollable-table.directive.ts` (bilingual `EN`/`ES` scrollable-table aria-labels; `P2-04`).
- **Pages:** `landing-page.component.ts` (`/`), `demo-shell.component.ts`, `demo-intro.component.ts` (`/demo`), `demo-link.component.ts` (`/demo/vinculo`), `demo-profile.component.ts` (`/demo/perfil`), `demo-matches.component.ts` (`/demo/partidas`), `demo-reports.component.ts` (`/demo/informes`), `demo-progression.component.ts` (`/demo/progresion`), `demo-final.component.ts` (`/demo/final`), `privacy-page.component.ts` (`/privacy`), `terms-page.component.ts` (`/terms`).
- **Hosting / verification support:** `docker/nginx-demo-02.conf`, `frontend/web/scripts/serve-demo-02.mjs`.
- **Tests:** `frontend/web/src/demo/demo-02.spec.ts`, `frontend/web/playwright.demo.config.ts`, `frontend/web/tests/demo-02.spec.ts`.

---

## 3. Implemented Routes & Legal / Verification Policy

| Route | Purpose | Data Source / Status |
| :--- | :--- | :--- |
| `/` | Public presentation landing page (`SiNaMe AI Coach`, deterministic v2 explanation, live sample `ReportDetailComponent` preview, honest capability matrix, data handling, prepared `#contact` placeholders). | Static + `DemoAgent#DEMO1` fixture |
| `/demo` | Guided entry without sign-up/login; contrasts production Auth vs. in-memory static demo. | Ephemeral memory |
| `/demo/vinculo` | Planned Riot Sign On (`RSO` OAuth 2.0 / OIDC + PKCE + `state`) opt-in diagram, explicitly marked pending Riot approval. | Informational |
| `/demo/perfil` | Closed selector between `DemoAgent#DEMO1` (`eu`, 5 Competitive) and `DemoRookie#DEMO2` (`na`, 0 matches). | Fixtures |
| `/demo/partidas` | 5 synthetic Competitive matches (`synthetic-match-01`..`05`) with outcome filter and `ScrollableTableDirective`, or empty state for `DemoRookie#DEMO2`. | Fixtures |
| `/demo/informes` | Precomputed v2 report (`combat.low_kd`, `43/48 = 0.8958 < 0.90`, 5-match provenance, practice drill, `economy_status: insufficient_data`, `role_status: not_evaluable`), in-memory reopen by ID, and `no_matches_available` abstention on Profile B. | `ReportDetailComponent` + Fixtures |
| `/demo/progresion` | Single-window `overall_trend: insufficient_data` + disjoint-window and telemetry boundary explanations. | Fixtures |
| `/demo/final` | Ephemeral session reset + explanation of real production `DELETE /auth/me` and Riot GDPR deletion propagation. | Ephemeral memory |
| `/privacy`, `/terms` | Draft V2 notices adapted for static demo vs. future product, with visible **"DRAFT PENDING LEGAL REVIEW"** banner and `[OWNER_TO_COMPLETE: ...]` placeholders preserved. | Draft V2 |
| `/riot.txt` | **Not provisioned with any fake token.** Both `docker/nginx-demo-02.conf` (`location = /riot.txt { try_files $uri =404; }`) and `scripts/serve-demo-02.mjs` serve `text/plain` without SPA fallback (`404 text/plain` until Riot issues the official token). | Reserved (`404 text/plain`) |

---

## 4. Local Reproduction Commands

From `frontend/web` (using Node `>=22.22.3`, e.g., local Node `v22.23.5` + npm `10.9.9`):

```powershell
npm ci
npm run lint
npm test
npm run build
npm run build:demo
npm run serve:demo:dist   # serves dist/siname-demo-02/browser at http://127.0.0.1:4205/
npm run e2e:demo          # runs Playwright + axe-core + 7-viewport + network-zero checks
```

*(If a local HTTP proxy environment variable such as `http_proxy` is active on Windows, unset `http_proxy`/`https_proxy` or set `NO_PROXY=127.0.0.1,localhost` before running Playwright.)*

---

## 5. Verification Results Observed (`VAC-RIOT-DEMO-02-FIX-001`)

- **ESLint (`npm run lint`):** `0` errors.
- **Unit tests (`npm test`, Karma + ChromeHeadless):** `126 of 126 SUCCESS` (`2.844 secs / 2.478 secs`).
- **Normal production build (`npm run build`):** Succeeded (`dist/valorant-ai-coach-web`); bundle audit confirmed `Normal demo-leak: 0` (`DemoAgent`, `DemoRookie`, `DEMO-02`, `DEMO_MODE`, `SyntheticDemoApiService`).
- **Static demo build (`npm run build:demo`):** Succeeded (`dist/siname-demo-02`, initial total `341.25 kB` raw / `90.61 kB` transfer, global CSS `styles-TXRR4OZN.css` `9.82 kB`, no Beasties inline script); bundle audit confirmed `Demo forbidden: 0`.
- **Playwright E2E + CSP + `axe-core` (`npm run e2e:demo` against built `dist/siname-demo-02/browser` on `http://127.0.0.1:4205` with exact `nginx-demo-02.conf` CSP headers replicated in `scripts/serve-demo-02.mjs`):** **`3 passed (1.4m)`**:
  1. **CSP & EN walkthrough (`24.7s`):** Verified `Content-Security-Policy` (`script-src 'self'`, `connect-src 'none'`), `0` inline `<script>` tags, active global stylesheet (`media` !== `print`, `cssRules > 10`), computed theme colors (`body` `rgb(11, 13, 18)`, `.demo-btn--primary` `rgb(198, 255, 61)` / `rgb(11, 13, 18)`), `/riot.txt` `404 text/plain` without HTML fallback, `H1` before `H2` on all 10 routes (`P2-02`), `localStorage.length === 0`, `sessionStorage.length === 0`, favicon `200 OK`, `0` external requests, `0` `/v1/` requests, `0` WebSockets, `0` console/page errors, plus 6 new CSP screenshots (`demo-02-screenshots-fix-001/`).
  2. **Responsive & reduced motion (`26.3s`):** Verified `<= 0` px horizontal overflow across all **7 viewports** (`320`, `360`, `390`, `768`, `1024`, `1366`, `1920` px), non-sticky mobile topbar, `EN` mobile scrollable table `aria-label` & `::before` hint (`P2-04`), keyboard `ArrowRight` scroll at `390` px, and `prefers-reduced-motion: reduce` (`<= 0.001s`).
  3. **`axe-core` (`wcag2a`, `wcag2aa`, `wcag21aa`, `wcag22aa`, `best-practice`) (`31.9s`):** `0` violations (including `region` on `.synthetic-strip`, `P2-05`) across `/`, `/demo`, `/demo/partidas`, `/demo/informes`, `/demo/progresion`, `/privacy`, and `/terms` at both `1366×768` and `390×844`. *Note: passing automated checks does not constitute a formal third-party WCAG certification.*
- **`git diff --check`:** Clean (exit code `0`).
- **Docker / live Nginx limitation:** Docker Desktop daemon (`//./pipe/dockerDesktopLinuxEngine`) was not running in this Windows environment, so live Nginx container serving was not tested; equivalent HTTP security/CSP headers were verified in `scripts/serve-demo-02.mjs` + Chrome/Playwright.
- **Herdr (`%LOCALAPPDATA%/Programs/herdr-core/hc.exe` v0.1.23):** Reported `unavailable (os error 2)`; not installed or repaired per directive.

---

## 6. Riot Developer Portal Walkthrough Video Script (~3 Minutes, English)

1. **0:00 – 0:25 · Landing Page (`/`):**
   *"Hello Riot Developer Relations team. This is SiNaMe AI Coach, an independent post-match coaching and performance-reflection web application for VALORANT players—never real-time in-game assistance, live overlays, or opponent scouting. Today's walkthrough runs on our static pre-approval presentation build using strictly fictional synthetic data, zero live Riot or third-party API calls, and zero LLM calls in reports."*
2. **0:25 – 0:50 · Guided Entry & Planned RSO (`/demo` → `/demo/vinculo`):**
   *"In production, players register and link only their own account through Riot Sign On OAuth 2.0 / OIDC with PKCE and explicit opt-in. Because RSO credentials depend on Production Key approval, Step 2 shows this flow honestly as pending—never faked as connected."*
3. **0:50 – 1:25 · Synthetic Profile & Match Sample (`/demo/perfil` → `/demo/partidas`):**
   *"Selecting our first fictional profile, DemoAgent#DEMO1, displays five synthetic Competitive matches. Before analysis, the deterministic selector filters out non-competitive modes, remakes, 0/0/0 scorelines, and invalid timestamps without checking wins or K/D."*
4. **1:25 – 2:10 · Frozen v2 Report, Evidence & Drill (`/demo/informes`):**
   *"Loading the precomputed v2 report—exported offline from our Python OrchestratorAgent—shows exact integer totals of 43 kills over 48 deaths (0.8958, below 0.90 before rounding), triggering the single priority combat.low_kd out of a strict two-priority cap, full per-match provenance, explicit telemetry limitations, a between-match practice drill, and ephemeral in-memory reopen by ID."*
5. **2:10 – 2:35 · Abstention Case & Progression Limits (`DemoRookie#DEMO2` & `/demo/progresion`):**
   *"Switching to DemoRookie#DEMO2 clears session state and demonstrates honest abstention: zero matches available triggers no_matches_available with zero invented priorities. Likewise, single-window progression intentionally stays insufficient_data, and economy or role metrics abstain whenever round telemetry is absent."*
6. **2:35 – 3:00 · Privacy, Terms, Reset & Riot Independence (`/demo/final`, `/privacy`, `/terms`):**
   *"Resetting clears ephemeral tab memory, while in the live product DELETE /auth/me performs cascading deletion alongside future Riot GDPR propagation. Draft Privacy and Terms pages remain clearly labeled pending owner completion and legal review, `/riot.txt` awaits an official portal token, and our Riot Games non-endorsement notice remains visible across every page. Thank you."*

---

## 7. Pending Owner Requirements Before Public Hosting / Riot Submission

1. Confirm final brand (`SiNaMe AI Coach`) and purchase a domain free of Riot/VALORANT trademarks.
2. Fill all `[OWNER_TO_COMPLETE: ...]` placeholders in Privacy Policy and Terms of Service drafts (entity/owner, postal address, emails, jurisdiction, hosting region, and 5 retention policies) and complete qualified legal review.
3. Approve hosting budget and deploy the static bundle (`dist/siname-demo-02/browser`) behind HTTPS using `docker/nginx-demo-02.conf` (or equivalent static host rule ensuring `/riot.txt` returns `text/plain` without SPA fallback).
4. Provision `/riot.txt` exclusively with the exact verification token issued by the Riot Developer Portal, record the ~3-minute walkthrough video, and manually submit the Product Registration and VALORANT Production API Key application.
