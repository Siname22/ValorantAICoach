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

El orquestador actual utiliza únicamente la primera partida de las que
recupera. Los informes nuevos guardan `sample_matches=1` cuando existe una
partida analizada, o `0` si no la hay. Analizar varias partidas de forma real
queda pendiente; no se presenta el número de partidas recuperadas como muestra
del informe.

## Validación local del 28 y 29 de noviembre de 2026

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
