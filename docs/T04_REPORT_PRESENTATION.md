# T04: presentación de informes y planes

## Contrato y reglas de presentación

El historial `GET /players/{game_name}/{tag_line}/reports` y la lectura por ID
`GET /players/{game_name}/{tag_line}/reports/{report_id}` requieren sesión y
aceptan `region`. La vista envía la región activa en ambas llamadas. La API
devuelve `payload` y `evidence`; el servidor comprueba propietario, jugador y
región antes de entregar el informe por ID.

La pantalla abre el informe guardado por ID y muestra hasta dos entradas de
`grounded_priorities`. El servidor crea cada entrada con una conclusión,
evidencia concreta y un ejercicio propuesto de su agente de origen; no enlaza
conclusiones con métricas solo por pertenecer a la misma área. Los informes
anteriores sin este campo muestran sus observaciones, pero no convierten el
antiguo texto libre en un plan personalizado. Tampoco se muestra la síntesis
general si no puede verificarse el soporte de cada afirmación. Los informes
anteriores sin `sample_matches` indican que la muestra no está disponible; un
valor de cero se presenta expresamente. Resumen aplica las mismas prioridades
y limpia el plan al cambiar de sesión o jugador.

Tras generar un informe, la vista comprueba su lectura por ID antes de añadirlo
al historial. Si el almacenamiento no está disponible, conserva en pantalla
la respuesta auténtica de generación y advierte que no pudo confirmar el
guardado. La lectura por ID tiene un límite de 15 segundos y ofrece reintento.

En la versión validada en noviembre, el orquestador utilizaba únicamente la
primera partida recuperada. Ese comportamiento y sus informes guardados se
conservan como antecedentes; el contrato v2 descrito abajo amplía la muestra.

## Validación histórica del contrato v1 (28 y 29 de noviembre de 2026)

Entorno: Angular y FastAPI con Compose, PostgreSQL 16 y proveedor de datos real.
Alembic se aplicó hasta `20261126_01` en una base de pruebas aislada.

| Caso | Resultado |
| --- | --- |
| Primer informe real, recarga y reapertura | Guardado, visible por ID y recuperado tras recargar; muestra real de una partida |
| Cambio a otro jugador de la misma región | Historial anterior ausente |
| Segundo informe real | Generación HTTP 200, lectura por ID HTTP 200 y muestra real visible |
| Consulta del segundo informe con región incorrecta | HTTP 404 |
| Consulta del segundo informe desde otra cuenta | HTTP 404; historial de esa cuenta vacío |
| Sin informe para el jugador seleccionado | Estado vacío, sin datos de ejemplo |
| Resumen tras generar otro informe real | Plan vacío cuando el informe no aporta prioridades con evidencia suficiente |
| Nueva versión con asociaciones explícitas | Generación HTTP 200, `grounded_priorities` presente, guardado y reapertura tras recarga; cero prioridades observadas en ese caso |

Los cuatro informes reales observados devolvieron evidencias pero ninguna prioridad
en `critical_flaws`. La interfaz no creó prioridades ni ejercicios para ellos.
Una revisión agregada de la base conservada el 30 de noviembre confirmó que
tres informes preceden al contrato `grounded_priorities`; dos contienen una
métrica de combate bajo el umbral actual, pero carecen del vínculo explícito
entre conclusión y evidencia. El único informe con el contrato nuevo no
contiene una observación que cumpla ese umbral. Por ello, inferir prioridades
para los informes antiguos falsearía su procedencia. La consulta no exportó
identificadores ni respuestas individuales; el contenedor se detuvo y el
volumen se conservó.
Las pruebas de interfaz con respuestas API controladas cubren dos prioridades
con evidencia, datos parciales y ausencia de evidencia. Por tanto, falta
validar visualmente un plan real con prioridades cuando el proveedor devuelva
un caso que las produzca. No se registraron identificadores de jugadores,
credenciales, respuestas personales ni capturas. El consumo y coste del
proveedor no son observables desde la aplicación.

## Revisión histórica del 30 de noviembre de 2026

La PR #15 estaba abierta contra `main`, sin conflictos ni conversaciones de
revisión pendientes. Pasaban sus seis controles: Python 3.12, Python 3.13,
contenedor backend, contenedor frontend, PostgreSQL 16 y Sourcery.

Se consultó la lista reciente de los dos jugadores ya autorizados, con
HenrikDev real y la región verificada por el servicio. Ambas
consultas devolvieron cinco partidas. La partida más reciente de ninguno de
los dos cumplía el criterio de combate (K/D observado inferior a 0,9) ni el
criterio económico (evento `force_buy_risk` con menos de 500 créditos
restantes). El orquestador analiza esa primera partida, por lo que generar
otro informe en este momento no aportaría un caso con prioridad; no se generó
ninguno.

Con Angular, FastAPI y PostgreSQL en Compose, se abrió desde el navegador el
informe guardado más reciente que usa `grounded_priorities`. La respuesta de
lectura por ID fue 200 y correspondía al informe seleccionado. La pantalla
mostró el jugador activo, la muestra y el estado «sin conclusiones vinculadas
a evidencias suficientes», sin prioridades ni error. Se utilizó una sesión
local del propietario ya existente; no se modificaron informes ni cuentas.
Los contenedores se detuvieron y se conservó el volumen.

**Criterio pendiente:** observar una partida real y autorizada que, al ser la
primera analizada por el orquestador, produzca una prioridad con evidencia
explícita. Entonces se generará un solo informe nuevo y se contrastarán en la
interfaz su ID, propietario, región, conclusión, evidencia y recomendación.
Hasta disponer de ese caso no se declara T04 aceptada por completo.

El criterio de la primera partida y la posible prioridad económica describen
el flujo de noviembre. En v2 se seleccionan hasta cinco resúmenes elegibles;
la economía no puede generar prioridades sin telemetría de rondas. Los dos
casos manuales y el caso sin datos del Plan Maestro siguen vigentes.

## Contrato v2 y ventana de análisis (diciembre de 2026)

La generación solicita una sola vez hasta cinco resúmenes recientes con la
identidad y región verificadas. Antes del análisis, el orquestador excluye
fechas desconocidas, modos distintos de competitivo, estadísticas ausentes o
inválidas, marcadores 0/0/0, partidas incompletas, remakes identificables,
agentes desconocidos e identificadores duplicados. Ordena las elegibles por
fecha y, en empate, identificador; toma hasta cinco. La selección no utiliza
victorias, derrotas ni K/D. `sample_metadata` registra los recuentos de
recuperadas, elegibles, analizadas y excluidas, sus motivos, modos, fechas y
procedencia por partida.

Una respuesta correcta sin partidas usa `no_matches_available`; si se
recuperaron partidas pero ninguna fue elegible, usa `no_eligible_matches`.
Una muestra válida sin prioridad usa `no_priority_threshold_met`, y una con
K/D indefinido usa `aggregate_kd_undefined`. Los errores del proveedor siguen
siendo errores de acceso. La vista interpreta un informe v2 anterior con
`no_eligible_matches` y cero recuperadas mediante el recuento guardado, sin
reescribirlo; cuando falta ese recuento, no atribuye una causa concreta.

El informe guarda `schema_version=2`, `sample_matches` igual a la cantidad
analizada y hasta dos `grounded_priorities` tipadas. Cada prioridad incluye
ID estable, categoría, conclusión, evidencia, recomendación, ejercicio,
limitaciones y alcance. Su evidencia conserva numerador, denominador y todas
las partidas contribuyentes, con identificador, agente, rol conocido, mapa,
modo, fecha, proveedor y marcador original. El K/D del jugador es
`sum(kills) / sum(deaths)`; con cero muertes es indefinido. No se promedian
ratios por partida ni se atribuye el agregado a un agente o rol. Las métricas
por agente en progresión agrupan solo sus propias partidas.

La única prioridad automática de este flujo es `combat.low_kd`, activada cuando
`sum(kills) * 10 < sum(deaths) * 9` y hay muertes registradas. La decisión usa
los enteros originales antes de redondear para mostrar dos decimales. Por
ejemplo, 43/48 = 0,8958 activa la prioridad aunque se muestre 0,90; el
informe y la vista indican la fracción exacta y una aproximación decimal en ese límite. Progresión
utiliza la misma comparación exacta para resolver focos. El umbral es una
heurística y el
marcador no demuestra causas como puntería, posicionamiento o coordinación.
La recomendación y el ejercicio son orientaciones generales para revisar
partidas. `critical_flaws` y `training_plan` se derivan de las prioridades,
sin filtrar evidencias válidas por frases de advertencia. La pantalla muestra
alcance, evidencia, procedencia, limitaciones y motivo de abstención.

Sin datos de rondas, la economía queda en `insufficient_data` y el rol en
`not_evaluable`: no se generan prioridades económicas ni una puntuación
agregada de rol. La generación no consulta detalles de partidas, historial
adicional, rango, estadísticas generales ni Gemini. Los agentes especializados
anteriores permanecen disponibles para pruebas aisladas y futuros flujos con
telemetría apropiada.

Los informes v1 se leen sin alterar su carga guardada. Pueden mostrar sus
observaciones originales, pero no reciben prioridades ni procedencia
inferidas. La progresión toma focos activos de `grounded_priorities`; solo
declara resuelto un foco K/D si los informes anterior y posterior contienen
métricas v2 comparables con procedencia completa. La mera ausencia de una
prioridad deja el foco no evaluable. Para resolver `combat.low_kd`, ambos
informes deben conservar K/D agregado del jugador con numeradores y
denominadores coherentes con toda su procedencia. Cada partida necesita ID,
fecha válida y modo competitivo; las ventanas no pueden compartir IDs y la
primera fecha de la nueva ventana debe ser posterior a la última de la
anterior. Las ventanas idénticas, invertidas, solapadas o sin cronología
verificable permanecen `not_evaluable`. La fecha de creación del informe no
sustituye a las fechas de las partidas. Los informes v1 con prioridades de
formato antiguo se clasifican una sola vez como `historical_unverifiable`, sin
añadir focos modernos ni alterar su carga guardada. Las métricas sin muestra son nulas y una
ventana menor de cuatro partidas no declara tendencia consolidada.

## Verificación y aceptación pendiente

Las pruebas sintéticas cubren 1–5 partidas, agentes diferentes, K/D agregado,
ceros, exclusiones, abstención, informe y progresión v2, lectura histórica,
aislamiento y ausencia de llamadas económicas. También comprueban que la
generación solicita una sola ventana de historial. Estas pruebas no equivalen
a un recorrido real con proveedor, PostgreSQL y navegador. Los dos casos
manuales y el caso sin datos del Plan Maestro siguen pendientes para el
contrato v2. No se generaron informes reales nuevos durante esta
implementación. El coste real del proveedor no es observable aquí.

Verificación local: 535 pruebas backend y 95 frontend; compilación Angular,
ESLint, Ruff, Black, contrato OpenAPI y `git diff --check` correctos. Las
migraciones SQLite se ejercitaron en las pruebas; Compose, PostgreSQL real y
healthchecks no se ejecutaron porque el motor Docker no estaba disponible.

La autorización de Riot ID para T06 sigue pendiente. La región verificada,
propietario y jugador activo deben conservarse en toda lectura; los fallos
regionales no se convierten en estados vacíos. La interfaz debe descartar
respuestas tardías al cambiar de sesión o jugador.

La validación de aceptación del contrato v2 del 5 de diciembre, separada de
las pruebas históricas de v1, se registra en [T04_ACCEPTANCE_001.md](T04_ACCEPTANCE_001.md).
