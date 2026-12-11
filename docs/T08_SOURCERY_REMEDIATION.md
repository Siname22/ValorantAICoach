# VAC-T08-SOURCERY-FIX-001

11 de diciembre de 2026. Alcance: las 14 conversaciones de [PR #20](https://github.com/Siname22/ValorantAICoach/pull/20), sin auditoría general, nuevas funciones, proveedores reales ni despliegue.

## Identidad y estado inicial

- PR #20 fusionada por su propietario a las 20:45:29 UTC.
- Main/base verificada: `9acc13b0c9a1bb2743658f590e359226b1d547a8`.
- Head revisado originalmente: `5278b889acca472615a5d8f8d177b91c8164e641`.
- [CI posterior al merge](https://github.com/Siname22/ValorantAICoach/actions/runs/48872151509): correcta, seis controles. El workflow integrado anterior no se dispara por push a main; no atribuirle una ejecución posterior al merge.
- Rama exclusiva: `codex/t08-sourcery-fixes`, worktree `D:/Programas/Repos_GitHub/ValorantAICoach-t08-sourcery-fixes`.
- SHA de implementación: `b2c4c58e6037da60b19088074d1262b27afce3cc`. Candidato funcional verificado: `4ddeb07ee7ead04e44ac9565a4fbf1b559ba466c`. El commit de cierre solo añade este registro documental; su SHA y sus controles se consultan en PR #21, sin repetir la integración de #20.
- Herdr: ayuda y estado consultados; sin instalación, reparación ni auxiliares. Codex es el único escritor.

## Matriz individual

La columna SHA se refiere al SHA de implementación registrado arriba. «Corregido en candidato» no significa que la corrección ya esté en main. No se descarta la revisión fallida original. Los 14 hilos se respondieron con evidencia y quedaron resueltos en GitHub el 11 de diciembre, a las 23:06 de Madrid. GitHub permitió resolverlos pese a estar fusionada #20. La corrección sigue en el candidato, no en main.

| Hilo GraphQL / comentario | Hallazgo | Aplicabilidad / gravedad original | Corrección o justificación | Prueba | SHA | Estado del candidato |
| --- | --- | --- | --- | --- | --- | --- |
| `PRRT_kwDOTfEf787DE5Kd` / [4893505390](https://github.com/Siname22/ValorantAICoach/pull/20#discussion_r4893505390) | Buckets compartidos | Sí / media | IP frontend fija, Nginx solo confía en gateway del proxy TLS, sobrescribe XFF; backend solo confía en frontend y conserva peer real | `check_proxy.py`, `test_rate_limit.py` | Implementación | Corregido; validar host final |
| `PRRT_kwDOTfEf787DE5Ki` / [4893505402](https://github.com/Siname22/ValorantAICoach/pull/20#discussion_r4893505402) | HSTS | Sí / media | Archivo de política obligatorio; HSTS condicionado a HTTPS del peer autorizado, sin subdominios/preload | `check_proxy.py`: HTTPS declarado, HTTP, peer no autorizado | Implementación | Corregido en referencia; HTTPS real pendiente |
| `PRRT_kwDOTfEf787DE5Ko` / [4893505411](https://github.com/Siname22/ValorantAICoach/pull/20#discussion_r4893505411) | Migración con backend vivo | Sí / media | Mantenimiento, drenaje, parada, backup, migración, revisión, arranque, readiness, reapertura; fallo mantiene cerrado | Guía operativa y parada explícita en recorrido T08 | Implementación | Corregido en candidato |
| `PRRT_kwDOTfEf787DE5Kq` / [4893505416](https://github.com/Siname22/ValorantAICoach/pull/20#discussion_r4893505416) | Revisión distinta del dump | Sí / media | Exclusión de escritores/migradores; extraer revisión de restauración del dump, no de base viva | `backup-alembic.txt`, comparación de tablas del recorrido | Implementación | Corregido en candidato |
| `PRRT_kwDOTfEf787DE5Kt` / [4893505421](https://github.com/Siname22/ValorantAICoach/pull/20#discussion_r4893505421) | Precedencia login | Sí / media | Email antes de alias username, en ambos generadores; vacío/incorrecto se valida en servidor sin cambiar identidad | 8 casos Angular; regeneración idéntica | Implementación | Corregido en candidato |
| `PRRT_kwDOTfEf787DE5Kx` / [4893505431](https://github.com/Siname22/ValorantAICoach/pull/20#discussion_r4893505431) | Puerta no alcanzada | Sí / media | Store funcional, DB/clave/flag activados sintéticamente, servicio persistente, constructor y HTTP prohibidos | Nuevo test pasa con puerta cerrada; mutación en proceso de prueba produce fallo esperado | Implementación | Corregido en candidato |
| `PRRT_kwDOTfEf787DE5OR` / [4893505787](https://github.com/Siname22/ValorantAICoach/pull/20#discussion_r4893505787) | CVE-2026-54266 | Paquete afectado; ruta ausente / alta | Sin SSR ni HttpTransferCache | Arquitectura A debajo; aviso oficial | Implementación | No aplicable a SPA actual; paquete sin parche 19 |
| `PRRT_kwDOTfEf787DE5Pw` / [4893505936](https://github.com/Siname22/ValorantAICoach/pull/20#discussion_r4893505936) | CVE-2026-54268 | Paquete afectado; entrada ausente / alta | Único DatePipe usa literal fijo | Arquitectura B; aviso oficial | Implementación | No aplicable a uso actual; paquete sin parche 19 |
| `PRRT_kwDOTfEf787DE5Q-` / [4893506081](https://github.com/Siname22/ValorantAICoach/pull/20#discussion_r4893506081) | CVE-2026-68945 | Paquete afectado; ruta ausente / alta | Sin SSR ni HttpTransferCache | Arquitectura A; aviso oficial | Implementación | No aplicable a SPA actual; paquete sin parche 19 |
| `PRRT_kwDOTfEf787DE5SH` / [4893506228](https://github.com/Siname22/ValorantAICoach/pull/20#discussion_r4893506228) | CVE-2026-69151 core | Paquete afectado; pipeline ausente / alta | Sin atributos Angular i18n ni catálogo de traducción compilado | Arquitectura C; aviso oficial | Implementación | No aplicable al pipeline actual |
| `PRRT_kwDOTfEf787DE5Tb` / [4893506379](https://github.com/Siname22/ValorantAICoach/pull/20#discussion_r4893506379) | CVE-2026-54267 | Paquete afectado; hidratación ausente / alta | No provideClientHydration ni estado SSR | Arquitectura A; aviso oficial | Implementación | No aplicable a SPA actual; paquete sin parche 19 |
| `PRRT_kwDOTfEf787DE5Ud` / [4893506498](https://github.com/Siname22/ValorantAICoach/pull/20#discussion_r4893506498) | CVE-2026-69151 compiler | Mismo CVE, segundo paquete / alta | Misma evidencia que core | Arquitectura C; aviso oficial | Implementación | No aplicable al pipeline actual |
| `PRRT_kwDOTfEf787DE5Vk` / [4893506632](https://github.com/Siname22/ValorantAICoach/pull/20#discussion_r4893506632) | CVE-2026-101896 | Paquete afectado; SSR ausente / alta | Nginx sirve archivos; no worker SSR Node | Arquitectura A; aviso oficial | Implementación | No aplicable a SPA actual |
| `PRRT_kwDOTfEf787DE5W3` / [4893506761](https://github.com/Siname22/ValorantAICoach/pull/20#discussion_r4893506761) | CVE-2026-111752 | Paquete afectado; SSR ausente / alta | Sin reconocimiento de rutas en servidor Node | Arquitectura A; aviso oficial | Implementación | No aplicable a SPA actual |

## Dependencias: contraste y límites

No son ocho vulnerabilidades explotables demostradas: son ocho alertas correspondientes a siete CVE. Todas las versiones instaladas de los paquetes afectados son **19.2.25**, dentro del rango `<=19.2.25` de los avisos. No se ha encontrado parche 19.x en el registro npm ni en los avisos oficiales; no se ha inventado ni aplicado un salto mayor.

| CVE / paquete | Aviso oficial Angular (también en GitHub Advisory Database) | Primeras versiones corregidas publicadas |
| --- | --- | --- |
| 2026-54266 / common | [GHSA-39pv-4j6c-2g6v](https://github.com/angular/angular/security/advisories/GHSA-39pv-4j6c-2g6v) | 20.3.25 / 21.2.17 / 22.0.1 |
| 2026-54268 / common | [GHSA-48r7-hpm6-gfxm](https://github.com/angular/angular/security/advisories/GHSA-48r7-hpm6-gfxm) | 20.3.25 / 21.2.17 / 22.0.1 |
| 2026-68945 / common | [GHSA-jhpw-976m-542j](https://github.com/angular/angular/security/advisories/GHSA-jhpw-976m-542j) | 20.3.27 / 21.2.19 / 22.0.2 |
| 2026-69151 / core y compiler | [GHSA-jj27-h5hq-8x99](https://github.com/angular/angular/security/advisories/GHSA-jj27-h5hq-8x99) | 20.3.27 / 21.2.19 / 22.0.1 |
| 2026-54267 / core | [GHSA-rgjc-h3x7-9mwg](https://github.com/angular/angular/security/advisories/GHSA-rgjc-h3x7-9mwg) | 20.3.25 / 21.2.17 / 22.0.1 |
| 2026-101896 / router | [GHSA-ff3f-86qr-9cv3](https://github.com/angular/angular/security/advisories/GHSA-ff3f-86qr-9cv3) | 20.3.32 / 21.2.24 / 22.2.0 |
| 2026-111752 / router | [GHSA-62vg-58rm-qff7](https://github.com/angular/angular/security/advisories/GHSA-62vg-58rm-qff7) | 20.3.33 / 21.2.25 / 22.2.1 |

Los rangos de otras ramas están publicados en los avisos enlazados. La evaluación de este candidato usa únicamente el rango realmente instalado, 19.2.25. Los paquetes continúan afectados en abstracto; «no aplicable» solo describe las rutas actuales, y debe revisarse antes de introducir las capacidades que faltan.

- **A:** `frontend/web/angular.json` compila `src/main.ts` como aplicación de navegador, sin opciones server/ssr/prerender. `src/app/app.config.ts` registra router y HttpClient, sin hidratación, proveedor SSR o HttpTransferCache. `docker/frontend.Dockerfile` copia el build estático a Nginx; Node solo compila, no atiende tráfico público. No hay `@angular/ssr` ni `@angular/platform-server` entre las dependencias de la aplicación.
- **B:** `features/reports/reports.component.ts` usa `date:'dd/MM/yyyy HH:mm'`. El formato es literal de código; los datos solo aportan la fecha. La búsqueda en `src` no encuentra llamadas a `formatDate` ni otro formato DatePipe controlado por usuario.
- **C:** `core/i18n/es.ts` es un objeto TypeScript local, consumido por interpolación. No hay atributos `i18n-on*`, extracción/localización Angular ni archivos de traducción no confiables incorporados al compilador. El nombre del directorio i18n no implica uso del pipeline vulnerable.

Versiones anteriores → posteriores: framework/compiler/compiler-cli/platform-browser-dynamic **19.2.25 → 19.2.25**; CLI/build-angular **19.2.27 → 19.2.27**; CDK **19.2.19 → 19.2.19**. Se fijan versiones explícitas y coherentes con el lockfile existente; cambian sus metadatos raíz, no los paquetes resueltos ni sus integridades. No se elimina el lockfile, no se usa `npm audit fix --force` y no se cambia de major.

El `npm audit` solicitado devuelve **53 entradas de paquetes: 3 críticas, 15 altas, 33 moderadas y 2 bajas**. Incluye las ocho alertas tratadas, propagación por dependencias y otros avisos. No equivale a 53 CVE únicos ni a 53 rutas explotables. El informe completo se conserva como evidencia local y debe considerarse riesgo pendiente; esta misión no adjudica los avisos adicionales ni declara el árbol libre de vulnerabilidades.

## Validación y evidencia

- Backend local: **616 passed, 7 skipped** (los siete requieren PostgreSQL aislado). Ruff y Black correctos.
- Puerta HenrikDev: 16 pruebas focalizadas junto con rate limiting; caso nuevo con store funcional y recreación. La mutación solo en un proceso de prueba falla al intentar construir el proveedor; cero peticiones reales.
- Angular: instalación limpia con npm 10.9.2; 121 casos Karma correctos; generación desde exportación FastAPI repetida sin diferencias. ESLint, build y 26 casos Playwright/axe (escritorio y móvil) correctos. CI general del candidato funcional: seis controles correctos, incluidas Python 3.12/3.13, PostgreSQL 16, frontend E2E y ambos contenedores.
- Compose: validación estática local; el motor Docker no está disponible. PostgreSQL, proxy Nginx real y recorrido integrado pasaron en CI. No se afirma prueba local de contenedores.
- CI integrada ampliada solo a esta rama: usa imágenes construidas desde el candidato y pruebas sintéticas; conserva `proxy-hsts.txt`, `backup-alembic.txt`, tablas restauradas y evidencias del recorrido.
- HTTPS real y dominio definitivo no disponibles: se prueba la condición de cabecera en los saltos HTTP internos, no un certificado público. La guía exige validar el borde antes de abrir tráfico.
- La guía de producción contiene la cadena de confianza, condiciones del host, política HSTS obligatoria, mantenimiento, recuperación sin downgrade destructivo y revisión Alembic derivada del dump.

## Pendientes e integridad

No se ejecuta merge, despliegue ni cambio de infraestructura. HenrikDev sigue cerrado; Gemini real, RSO y permisos de Riot no se activan. T04 real y persistencia durable de cuota siguen pendientes. No se declara preparada la beta pública.

Se preservan la copia principal con sus cambios previos, DEMO-02, memoria académica, demás worktrees y volúmenes. La ejecución solo escribe en el worktree de esta misión; los recursos de CI son efímeros y sintéticos.

## Cierre verificado

- [PR #21](https://github.com/Siname22/ValorantAICoach/pull/21): abierta en borrador contra main, sin merge.
- [CI general 6/6](https://github.com/Siname22/ValorantAICoach/actions/runs/48881138993) y [CI integrada](https://github.com/Siname22/ValorantAICoach/actions/runs/48881139006): correctas para `4ddeb07ee7ead04e44ac9565a4fbf1b559ba466c`.
- [Artefacto integrado](https://github.com/Siname22/ValorantAICoach/actions/runs/48881139006/artifacts/16572422578): 18 archivos; SHA-256 del ZIP `85d047a5454fad7f74dc8efc29a272f55e2ae35f718250a86d34a16792056d23`. Retención 14 días. Incluye resultado proxy/HSTS, revisión del backup restaurado y recorrido completo correcto.
- Segunda instalación limpia con el lockfile final: correcta. Las versiones resueltas y hashes de integridad coinciden exactamente con la base; solo cambian las restricciones raíz a versiones explícitas.
- Verificación negativa: Compose rechaza la referencia si falta `VAC_HSTS_POLICY_FILE`.
- Todos los 14 hilos originales respondidos y resueltos; ocho por falta documentada de aplicabilidad actual y seis por corrección verificada en esta PR. La revisión original fallida permanece visible. No hay un resultado nuevo de Sourcery en la PR en borrador al registrar este cierre.
- Los HEAD de los otros cinco worktrees permanecen iguales a los observados al iniciar. Conservan sus cambios preexistentes; no se limpiaron, eliminaron ni sobrescribieron. Esta misión no atribuye a sus cambios ajenos una validación de integridad de contenido que no se haya hecho.
- Tiempo transcurrido hasta este cierre: aproximadamente 45 minutos, incluidos espera y pausa entre turnos; no equivale a tiempo de CPU. La comprobación de CI del commit documental final se informa en la entrega.

**T08 — HALLAZGOS DE REVISIÓN RESUELTOS Y CANDIDATO VERIFICADO**, limitado a los 14 hilos de #20 y a la arquitectura actual. Un CI técnico verde no elimina los 53 avisos de paquetes ni sustituye la validación del dominio/TLS final. La decisión sobre esos avisos adicionales y cualquier migración mayor requiere un alcance separado; no se declara preparada la beta pública.
