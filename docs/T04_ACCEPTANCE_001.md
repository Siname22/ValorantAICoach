# VAC-T04-ACCEPTANCE-001 — registro anonimizado

Fecha: 5 de diciembre de 2026. Base de implementación: `856ad84`; este
registro acompaña al parche de aceptación que corrige el umbral matemático.
Entorno: worktree T04, Docker Desktop 29.9.3, PostgreSQL 16 en una copia
aislada del volumen histórico, FastAPI y Angular con puertos locales. El
volumen original y sus cuatro informes v1 no se modificaron.

## Regla y verificación matemática

La prioridad `combat.low_kd` usa `deaths > 0 and kills * 10 < deaths * 9`.
Informe y progresión comparten esa regla; el redondeo a dos decimales solo
afecta a la presentación. Para 43/48, el valor exacto es 0,895833…: activa
la prioridad y se muestra 0,90 con el valor sin redondear. 9/10 y 90/100 no
la activan; 89/100 sí. Con cero muertes el K/D es indefinido. La resolución
de focos exige además que las sumas coincidan con la procedencia.

## Matriz de aceptación

| Caso | Datos y muestra | API y PostgreSQL | Pantalla | Estado |
| --- | --- | --- | --- | --- |
| A: prioridad | Instantánea histórica autorizada: 20 resúmenes guardados; los cinco primeros eran los más recientes y los cinco elegibles. Competitivo, cuatro agentes, 47 bajas / 63 muertes = 0,746032…; se muestra 0,75. Prioridad `combat.low_kd` con cinco procedencias. | Generación 200, informe v2 guardado, lectura por ID 200 y foco activo en progresión. Tras reiniciar backend y Docker, lectura 200. | Un fixture anonimizado derivado de esa ventana mostró prioridad, evidencia, agentes, alcance, recomendación, ejercicio y límites; se recuperó al recargar y abrir desde historial. | Integración offline y visual derivada superadas; falta recorrido con cuenta y proveedor reales. |
| B: segunda ventana | Otra instantánea histórica autorizada: cinco primeros resúmenes recientes, ninguno elegible por modo. Muestra 0, sin prioridad; abstención `no_eligible_matches`. | Generación 200 en la copia aislada. | No comprobada para esta ventana. | Caso manual original pendiente. |
| C: sin datos | Fixture controlado con historial vacío. Muestra 0, ninguna prioridad. | Generación y progresión 200; K/D y win rate nulos. | No comprobada. | Prueba controlada; falta caso manual original. |

La ventana A conserva la relación de cada partida con su agente, rol conocido,
modo, fecha, mapa y marcador. El informe no emite una prioridad económica sin
datos de rondas. La selección de los cinco resúmenes precedió al análisis de
sus resultados; no se alteraron criterios para obtener una prioridad.

## Aislamiento y límites

En la copia aislada, la lectura del informe A desde otra cuenta, una región
incorrecta o un jugador diferente devolvió 404. Las cuentas creadas para las
comprobaciones API y el fixture visual son sintéticos y permanecen solo en
la copia. Los tests del frontend cubren cambio de sesión y jugador y descarte
de respuestas tardías; no se repitió ese recorrido manual sobre datos reales.

Los tres servicios Compose alcanzaron estado saludable y el proxy Angular a
FastAPI respondió 200. Alembic estaba en `20261126_01` (head); repetir
`upgrade head` sobre la copia finalizó correctamente. Docker Desktop se
detuvo durante un reinicio controlado del backend y se relanzó; tras ello
los servicios recuperaron la salud y el informe persistido siguió accesible.

No se realizaron consultas a HenrikDev, Riot, Tracker ni Gemini. La
compilación local de imágenes sí descargó dependencias de desarrollo; su
coste de red no es observable aquí. La revisión manual con datos y cuenta
reales exigida por el Plan Maestro no se considera sustituida por estas
instantáneas, cuentas temporales o fixtures. El riesgo de autorización de
Riot ID para T06 permanece abierto.

## Controles del parche de aceptación

Pasaron 543 pruebas backend y 96 frontend, compilación Angular, ESLint,
Ruff, Black, contrato OpenAPI y `git diff --check`. La prueba de 43/48 falló
antes de la corrección y pasó después; las pruebas de resolución detectaron
ambas direcciones del error causado por redondear antes de comparar.

Herdr Core pudo iniciar un revisor Codex de solo lectura, pero las herramientas
de lectura de ese proceso fallaron antes de abrir archivos. No produjo una
revisión independiente ni hallazgos verificables. En PR #15, las nueve
conversaciones de revisión anteriores están resueltas. La CI de `9798b0c`
terminó en `success` en la ejecución
[#155](https://github.com/Siname22/ValorantAICoach/actions/runs/47554655580).
Sourcery `skipped` no constituye aprobación. Las correcciones FIX-005
requieren una comprobación separada de CI después de publicarse; el resultado
de `9798b0c` no se atribuye al commit siguiente.

## Verificación de las correcciones FIX-005

Las pruebas locales de la rama corregida pasaron: 565 backend, 101 frontend,
22 de integración PostgreSQL 16, compilación Angular, ESLint, Ruff, Black y
`git diff --check`. En la copia aislada de PostgreSQL, Alembic mantuvo
`20261126_01`; después de repetir `upgrade head` y reiniciar el backend, los
tres servicios recuperaron la salud. El número de informes guardados permaneció
en ocho, todos con propietario. Los servicios de esta misión se detuvieron sin
eliminar volúmenes.

La generación del cliente desde el OpenAPI vigente en un destino aislado
produjo las cinco firmas con región. Se reconciliaron los alias de modelos,
las firmas que usa la interfaz y la fecha opcional del informe; la compilación
Angular completa del cliente regenerado pasó. Los archivos generados no se
incorporaron indiscriminadamente: el generador y su prueba reproducible quedan
versionados, y el cliente actual también compila.

El intento de revisión con Herdr volvió a fallar antes de leer el diff por
indisponibilidad del proceso de ejecución del agente. No produjo hallazgos
verificables. No se repitieron los casos manuales con cuenta y proveedor reales.

## VAC-T04-FIX-006 — abstención y narrativa (6 de diciembre de 2026)

Antes de escribir, el propietario confirmó que la revisión independiente
VAC-T04-REVIEW-006 había terminado y que no existía otro escritor activo. No se
recibió aquí su informe; esta confirmación no se interpreta como aprobación.

Las pruebas nuevas reprodujeron el defecto: una respuesta correcta con cero
resúmenes y otra con cinco resúmenes no elegibles recibían el mismo motivo.
Ahora la primera usa `no_matches_available` y la segunda conserva
`no_eligible_matches`. La muestra analizada sin prioridad mantiene
`no_priority_threshold_met`; el K/D indefinido mantiene
`aggregate_kd_undefined`. Resumen ejecutivo, evidencia y pantalla reflejan la
distinción. Un informe v2 anterior con `no_eligible_matches` y
`fetched_matches=0` se presenta como ausencia de partidas sin cambiar la fila
guardada; sin recuento almacenado, la pantalla declara que no puede determinar
la causa. La narrativa de Progresión se presenta en español sin cambiar los
valores técnicos de tendencia ni sus cálculos.

En la base sintética aislada, B recuperó cinco partidas de modo no elegible:
API 200, informe v2, muestra cero, sin prioridades y motivo
`no_eligible_matches`. C recuperó cero: API 200, muestra cero, K/D y win rate
nulos, sin prioridades y motivo `no_matches_available`. Ambos motivos quedaron
también en las evidencias del informe y las lecturas por ID fueron 200. Un
tercer caso sin caché ni proveedor devolvió 503 y no generó un informe vacío.
Informes, Resumen y Progresión se comprobaron en navegador con datos locales;
se reabrió un informe C anterior sin reescribirlo. Tras cerrar sesión y entrar
con otra cuenta sintética, el jugador activo se limpió y el historial de B
quedó vacío. La base histórica mantuvo sus ocho informes; las nuevas filas se
guardaron solo en la base de pruebas separada.

No se llamó a HenrikDev, Riot, Tracker ni Gemini. El worktree carece de `.env`
y de claves de proveedor en sus variables de entorno; además, el override
aislado desactiva expresamente los proveedores. El Plan Maestro vigente de la
copia principal, `docs/plans/2026-11-25-beta-diciembre.md`, exige dos casos
revisados a mano y uno sin datos. Estos recorridos sintéticos no sustituyen los
casos reales pendientes ni acreditan la aceptación funcional final.
