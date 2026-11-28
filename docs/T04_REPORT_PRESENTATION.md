# T04: presentación de informes y planes

## Contrato y reglas de presentación

El historial `GET /players/{game_name}/{tag_line}/reports` y la lectura por ID
`GET /players/{game_name}/{tag_line}/reports/{report_id}` requieren sesión y
aceptan `region`. La vista envía la región activa en ambas llamadas. La API
devuelve `payload` y `evidence`; el servidor comprueba propietario, jugador y
región antes de entregar el informe por ID.

La pantalla abre el informe guardado por ID y muestra hasta dos prioridades
del `critical_flaws` del servidor. Cada prioridad necesita una evidencia
cuantificable de la misma área; el ejercicio solo se muestra si `training_plan`
incluye uno para esa área. Si faltan evidencias, no presenta conclusiones ni
consejos personalizados. Los informes anteriores sin `sample_matches` indican
que el tamaño de la muestra no está disponible. El resumen evita presentar un
plan sin evidencias y conserva los estados vacíos y de error.

El orquestador actual utiliza únicamente la primera partida de las que
recupera. Los informes nuevos guardan `sample_matches=1` cuando existe una
partida analizada, o `0` si no la hay. Analizar varias partidas de forma real
queda pendiente; no se presenta el número de partidas recuperadas como muestra
del informe.

## Validación local del 28 de noviembre de 2026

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

Los tres informes reales devolvieron evidencias pero ninguna prioridad en
`critical_flaws`. La interfaz no creó prioridades ni ejercicios para ellos.
Las pruebas de interfaz con respuestas API controladas cubren dos prioridades
con evidencia, datos parciales y ausencia de evidencia. Por tanto, falta
validar visualmente un plan real con prioridades cuando el proveedor devuelva
un caso que las produzca. No se registraron identificadores de jugadores,
credenciales, respuestas personales ni capturas. El consumo y coste del
proveedor no son observables desde la aplicación.
