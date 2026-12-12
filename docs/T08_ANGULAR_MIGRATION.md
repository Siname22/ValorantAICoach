# T08 · Migración de Angular 19 a 22

12 de diciembre de 2026 · Rama `codex/t08-angular22-migration` · Base main tras la fusión externa de #21. El árbol de la base coincide con 9ddd9168fb65724b861f9a2dc2c24f900e0159d7. [CI de la base](https://github.com/Siname22/ValorantAICoach/actions/runs/48980908097).

## Puntos de control locales

| Angular | SHA | CLI y build | TypeScript | CDK directo | Paquetes con avisos | GHSA únicos | Karma | Playwright con axe |
| --- | --- | --- | --- | --- | ---: | ---: | ---: | ---: |
| 19.2.25 | 03a393e1f3628f93307b0f188270b94bfb4fd57e | 19.2.27 | 5.7.3 | 19.2.19 | 53 | 90 | 121 | 26 |
| 20.3.36 | f03987d2a3476b96d00078f2eb4714afe4151031 | 20.3.43 | 5.9.3 | 20.2.14 | 27 | 41 | 121 | 26 |
| 21.2.27 | 47f93cca49b69f6298c02474ec67b974b9dcefe2 | 21.2.33 | 5.9.3 | 21.2.14 | 30 | 41 | 121 | 26 |
| 22.3.3 | 5690c747675c0fcd78fc23486bd4f959adc1c4fe | 22.3.1 | 6.0.3 | retirado | 6 | 1 | 121 | 26 |

Inicio a las 14:41:24 de Madrid. Primer salto verificado en 10 min 9 s, sin bloqueo que justificara detener la secuencia. Hasta el commit de código de Angular 22 transcurrieron 28 min 37 s. La documentación y CI remota son posteriores. Herdr no estaba operativo al consultar ayuda y estado. Trabajo individual en un worktree exclusivo, sin instalar ni reparar Herdr.

## Reproducción

Node portátil 22.23.5 y npm 10.9.9. La CLI 22 admite Node ^22.22.3, ^24.15.0 o >=26.0.0 y npm ^6.11.0, ^7.5.6 o >=8.0.0. El proyecto limita la última familia a 26.x. Se fijó la misma versión de Node en Actions, Compose T08 y ambas imágenes de compilación. [Compatibilidad](https://angular.dev/reference/versions) y [ng update](https://angular.dev/cli/update).

Desde frontend/web se ejecutó en cada punto, con Chrome local y PLAYWRIGHT_CHANNEL=chrome, la siguiente serie de controles independientes.

```sh
npm ci --no-fund --no-audit --prefer-offline
npm audit --json
npm ls --all --json
npm run lint
npm run format:check
npm test
npm run build
npm run e2e -- --workers=3 --reporter=line
```

Instalación limpia, árbol de dependencias, ESLint, producción y ambas suites pasaron en los cuatro puntos. El audit completo devuelve 1 por hallazgos. Prettier es un control adicional fallido en 48, 48, 48 y 39 archivos respectivamente en Windows. No se reformateó el proyecto. Los lockfiles versionados en cada SHA conservan las resoluciones completas. [Evidencias por versión](evidence/t08/2026-12-12-angular/) con peers, auditorías, recuentos y casos de navegador. Se conservan localmente los logs originales en .t08-tmp.

## Migraciones y correcciones

En cada salto se ejecutó `ng update` con CI=true y versiones estables explícitas de core, common, compiler, compiler-cli, animations, forms, router, platform-browser, platform-browser-dynamic, CLI, CDK, angular-eslint y TypeScript. Sin force, legacy-peer-deps ni overrides.

1. En 20 la primera resolución mezcló majors. Se fijó el grupo completo. Se preservaron convenciones de nombres mediante schematics y se cambiaron tres llamadas de flushEffects a TestBed.tick en chat, conservando las aserciones.
2. En 21 se renovaron metadatos de npm tras ETARGET con prefer-online. Se retiraron lib explícito y CommonModule innecesario en cuenta y resumen. Se mantuvieron Karma y zone.js.
3. En 22 openapi-typescript 7.13 exigía TypeScript 5. Se retiró tras comprobar que el generador propio no lo usa. Se permitió el árbol modificado solo para continuar ng update tras esa retirada. La migración añadió withXhr en la aplicación y pruebas e istanbul-lib-instrument para Karma. Se descartó la supresión de diagnósticos y se retiró alwaysStrict, cubierto por strict.
4. Se sustituyó @angular-devkit/build-angular por @angular/build en application, dev-server y karma. El arranque standalone, TestBed, builder de Karma con platform-browser/testing, configuración, imports y peers permitieron retirar CDK, platform-browser-dynamic y animations directos. Animations 22.3.3 sigue resuelto como peer opcional. Se conservan provideZoneChangeDetection, zone.js 0.15.1, RxJS 7.8.2, Karma 6.4.4, Playwright 1.65.2 y axe-core 4.14.1. Playwright fija PORT=4200 sin duplicar el argumento del script start.
5. Se mantuvieron la SPA y Nginx. CI repite la generación y propaga fallos del control de proxy aunque se guarde su salida con tee. No se tocaron backend, contratos, guards ni interceptores.

Los paquetes directos son estables. El lockfile incluye versiones preliminares transitivas seleccionadas por herramientas estables (gensync, @jridgewell/gen-mapping, get-tsconfig y variantes WASM opcionales de @emnapi). No se forzaron sustituciones incompatibles. npm también advierte sobre obsolescencia de ESLint 9, animations, glob y rimraf.

## Seguridad

[Comparación de cada GHSA y CVE](evidence/t08/2026-12-12-angular/advisories.tsv). El guion indica ausencia en ese audit. La base tenía 3 críticos, 52 altos, 31 moderados y 4 bajos únicos. Desaparecen 89 de 90, incluidos los siete CVE originales de Angular y los cuatro adicionales del inventario. Piscina pasa de 4.8.0 a 5.3.2. tar y websocket-driver salen del árbol. El aviso nuevo GHSA-qxr8-q827-836c de 20 y 21 desaparece en 22.

| Ocho pendientes del grupo E | Resultado en 22 |
| --- | --- |
| glob GHSA-3g3m-2fjr-6pw4 | Ya ausente desde 20 |
| minimatch GHSA-g3hv-75wg-m249 y GHSA-c859-jr93-m5j4 | Ausentes desde 22 |
| serialize-javascript GHSA-5c6j-r48x-rmvq, GHSA-qj8w-gfj5-8c6v y GHSA-m5mm-p8h7-m29v | Ausentes desde 20 |
| [Terser GHSA-6jpm-p5cq-9q44](https://github.com/advisories/GHSA-6jpm-p5cq-9q44) | Persistía con 5.51.2. El peer opcional de Vite permite 5.51.4. npm update terser --package-lock-only cambió solo esa versión. Se repitió la batería completa. |
| [glob GHSA-c6wh-w8c3-cv3g](https://github.com/advisories/GHSA-c6wh-w8c3-cv3g) | Moderado abierto en 7.2.3 vía Karma y rimraf. El fallo afecta a patrones ignore absolutos con llaves en cwd o root. No se identificó esa combinación en la ejecución verificada. Pendiente para otros entornos. La corrección 14.0.6 queda fuera del rango de Karma. |

Las otras cinco entradas moderadas son propagaciones a rimraf, Karma, karma-jasmine, karma-jasmine-html-reporter y @angular/build. Seguir las actualizaciones de Karma. `npm audit --omit=dev --json` devuelve cero. El riesgo observado se limita a herramientas de prueba. Este control no demuestra ausencia universal de vulnerabilidades.

## Matriz de aceptación

| Área | Comprobación |
| --- | --- |
| HTTP y cuenta | XHR explícito, autenticación, registro, inicio, región y perfil, expiración, respuestas tardías, desvinculación y borrado en las suites existentes |
| Contrato | Desde raíz, uv sync --locked --no-dev y uv run --no-sync python -m scripts.export_openapi openapi.json. Dos npm run api:generate desde frontend/web con git diff --exit-code después de cada una. Sin diferencias en 49 modelos ni cliente, incluida precedencia de email, tipos, errores y DELETE /auth/me |
| Producto | Historial, informe v2, evidencias, progresión, chat, 429/503 simulados, teclado y navegación móvil. axe en escritorio y móvil |
| Integración remota | Consultar Checks de la PR y ejecución T08 del SHA publicado para Python 3.12/3.13, Ruff, Black, PostgreSQL 16, T05/T06, Compose, contenedores, migraciones, proxy, HSTS, backup, restauración y bloqueo de HenrikDev. Estos resultados no se infieren de los tests locales |
| Fuera de alcance | Aceptación real de T04, RSO, permisos Riot y cuota durable de HenrikDev pendientes. Sin llamadas reales, despliegue ni autorización de merge. La beta pública sigue pendiente |

La omisión de Sourcery no equivale a aprobación.
