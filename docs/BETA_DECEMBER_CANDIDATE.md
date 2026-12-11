# Candidato de diciembre de ValorantAICoach

Revisión VAC-CANDIDATE-INTEGRATION-001 realizada los días 10 y 11 de diciembre de 2026.

El candidato integra la cadena acumulada T04, T05, T07, T06-A y T06-B y las correcciones focalizadas de esta revisión. La aceptación funcional real de T04 y las autorizaciones externas siguen pendientes. El dictamen técnico queda condicionado a la CI del commit de entrega.

## Identidad y genealogía

| Referencia | SHA |
| --- | --- |
| main remoto al inicio | `0165c58799455d00127c1fdd85d8822d4616c301` |
| main remoto al cierre | `71025d89cb19843e1678b805bc969a3426ab1671` |
| T04, PR #15 | `bdec29ba78dae31d5ac47e9b4d81ec5408f61876` |
| T05, PR #16 | `fad53aa61dd02e479a5ae6e2c4aedfb6ae087d2c` |
| T07 | `8b665098ca53ae4b5fc88f46c15fd1762094a660` |
| T06-A, PR #17 | `cead4b73139fb47b4d16afbcd97c5c932a3b018c` |
| T06-B y candidato inicial | `97e7251d6b88d7eff968dcca665d350ccd3f1b21` |
| Código corregido y revisado | `af35c486b97579a8a3862138f4d1ec08bfe75ebf` |
| DEMO-01 congelada | `374d93d1c500391f967bb5da1158fff8563ef267` |

Las cinco comprobaciones consecutivas con `git merge-base --is-ancestor` devolvieron 0. DEMO-01 devolvió 1 al comprobar su ascendencia respecto al candidato inicial. La revisión de los archivos confirma la ausencia del servicio de API sintética, del índice demo y de su configuración Playwright en la aplicación normal.

La rama publicada es `codex/beta-december-candidate`. El worktree exclusivo está en `C:/Users/rayug/AppData/Local/Temp/vac-december-candidate-20261210/candidate`. Su almacén Git independiente está en el directorio hermano `candidate-store.git`. Se utilizó un bundle local para conservar la historia ante las restricciones de acceso del entorno al Git original y al transporte Git de red. Las publicaciones se hicieron mediante el conector del mismo repositorio y se verificó la coincidencia del hash de cada árbol local y remoto.

La referencia local main del repositorio original conserva el SHA anterior `6756f3a00dc426492b89393de0771f46010746af`. La referencia remota main inicial y la actual figuran por separado en la tabla.

El SHA de entrega es el commit que contiene este documento y la evidencia asociada. Se obtiene con `git rev-parse HEAD` en la rama candidata y con `head.sha` en la PR consolidada. El SHA de código anterior permite identificar los resultados registrados sin introducir una referencia circular al propio commit documental.

## Estado de las PR apiladas

| PR | Estado inicial | Estado actual y destino del merge |
| --- | --- | --- |
| #15 | Abierta, fuera de borrador, nueve conversaciones resueltas | Fusionada externamente en main a las 08:01:32 UTC del 11/12 |
| #16 | Abierta, borrador, sin conversaciones pendientes | Fusionada externamente en codex/t04-report-presentation a las 08:02:22 UTC |
| #17 | Abierta, borrador, sin conversaciones pendientes | Fusionada externamente en antigravity/t07-e2e-accessibility a las 08:02:47 UTC |
| #18 | Abierta, borrador, sin conversaciones pendientes | Fusionada externamente en antigravity/t06-security a las 08:03:15 UTC |
| T07 | La búsqueda por rama no devolvió PR propia | Descendiente de T05 |

Los cuatro merges aparecen atribuidos por GitHub a Siname22 y se observaron durante la comprobación de la PR candidata. Esta misión publicó únicamente su rama y su propia PR #19 en borrador. El cierre de las PR apiladas procede de esas operaciones externas.

Main contiene el merge de T04. Su árbol `c733563c3216426bc745c6092eadec9ae22c92bf` coincide exactamente con el árbol original `bdec29b`. Las PR #16, #17 y #18 se fusionaron en sus bases de tarea y sus cierres no acreditan que sus cambios estén en main. La comparación de main con el candidato muestra una divergencia de un commit de merge y conserva `bdec29b` como ancestro común. GitHub confirma que la PR #19 puede fusionarse sin conflictos. El diff de esa PR contiene el trabajo posterior a T04 y las correcciones del candidato.

La CI de push de los SHA finales originales de T04, T05, T07, T06-A y T06-B terminó correctamente. La ejecución inicial de T06-B fue `48516913511`, con seis trabajos superados. Su trabajo PostgreSQL ejecutaba 23 casos de integración y omitía las siete pruebas originales de T05 en la suite ordinaria.

Se comprobó el inventario de los 16 worktrees originales. Los estados de HEAD, listas de archivos modificados, no seguidos y staged coinciden con la instantánea inicial. El árbol principal conserva 22 entradas modificadas/eliminadas y 27 no seguidas en la enumeración usada. El worktree de integridad conserva 16 modificaciones y cuatro archivos no seguidos. El académico conserva tres modificaciones y 273 archivos no seguidos. T04, T05, T06-A, T06-B, T07 y DEMO-01 conservan limpios sus archivos versionados.

La comparación de inventarios acredita que los cambios de esta misión se realizaron en el worktree candidato. Los hashes de inventario describen rutas y HEAD, sin constituir un hash del contenido de todos los archivos ajenos.

## Revisión T04

Se leyeron el Plan Maestro local del 25 de noviembre, `T04_REPORT_PRESENTATION.md` y `T04_ACCEPTANCE_001.md`. El informe REVIEW-006 no pudo recuperarse en las ubicaciones focalizadas consultadas. Se aplicó la revisión de invariantes críticas prevista por el encargo.

El código y las pruebas verifican hasta dos prioridades fundamentadas, límite de cinco partidas, K/D agregado calculado con numeradores exactos, umbral estricto inferior a 0,90 y K/D indefinido con cero muertes. El caso 43/48 activa la prioridad aunque su presentación redondee a 0,90. Los casos 9/10 y 90/100 se abstienen de esa prioridad.

Se revisaron procedencia, identidad, región, propietario, compatibilidad v1/v2, lectura histórica, abstención sin datos y comparabilidad temporal. Las ventanas parcialmente superpuestas y las métricas históricas insuficientes tienen pruebas que impiden declarar resuelto un foco. La suite completa del candidato incluye estos casos.

Los fixtures y la integración offline acreditan el contrato técnico. El recorrido original con cuenta y fuente reales de los casos manuales de aceptación permanece pendiente. El registro de T04 recoge el caso A derivado de una instantánea histórica y los límites de los casos B y C. Esta revisión realizó cero consultas reales a proveedores.

## Revisión T05 y PostgreSQL

Se incorporó al trabajo PostgreSQL de CI la ejecución explícita de `tests/test_t05_postgres_integrity.py` en una base nueva `t05_test`, dentro del contenedor PostgreSQL 16 exclusivo de cada runner.

El control publica el puerto local 55455 para respetar la protección existente del fixture. Crea la base, aplica Alembic a head dos veces y ejecuta los siete casos con un informe JUnit que exige siete pruebas y cero omisiones. Después reinicia el contenedor y compara recuentos de usuarios, vínculos, informes e historiales. Las bases y credenciales son sintéticas y pertenecen al runner.

Los siete casos cubren borrado aislado y partidas compartidas, vinculación repetida, reapertura de FastAPI, informes v1 propios y registros sin propietario, acceso a detalles de partidas, generación con propietario obligatorio y adquisición de datos con vínculo activo. Las otras 23 pruebas PostgreSQL ejecutan por separado migraciones, almacenamiento y seguridad de T06 con dos usuarios.

En el SHA de código revisado pasaron las 23 pruebas de integración y las siete originales de T05. Los recuentos antes y después del reinicio fueron `10|5|8|2` en ambos casos.

## Hallazgos confirmados y correcciones

| Hallazgo | Gravedad e impacto | Reproducción y corrección |
| --- | --- | --- |
| Retry-After truncado | P1, solicitudes adelantadas respecto al enfriamiento del proveedor | Un 429 con 120 s permitía otra llamada al avanzar 61 s. Se conserva el intervalo completo, incluidas fechas HTTP futuras. Una operación devuelve el error sin esperar todo el enfriamiento. |
| Presupuesto total incompleto | P1, una espera de cuota o backoff podía superar el deadline | Un limitador o sleeper detenidos excedían el presupuesto de 0,1 s. Se añadió un timeout exterior para toda la operación. La prueba también verifica cancelación durante lectura del cuerpo HTTP y liberación de recursos. |
| Reinicio del coordinador por configuración | P1, instancias con parámetros distintos podían reemplazar el coordinador compartido | La creación con otra concurrencia descartaba el estado previo. Se rechazan configuraciones incompatibles dentro del proceso. Las instancias compatibles conservan limitador y semáforo comunes. |
| Cuota restante igual a cero | P1, el relleno de tokens permitía reabrir peticiones sin recuperar la ventana | El reloj avanzaba 3 s y el limitador admitía otra petición. Se aplica Retry-After válido o una ventana conservadora completa de 60 s. Reset permanece como dato de observación. |
| Respuestas de sesión anteriores | P1, una respuesta tardía podía repoblar datos o cerrar una sesión nueva | Dos pruebas Angular fallaron con el interceptor anterior. Cada transición de sesión cambia una revisión y el interceptor descarta respuestas y errores anteriores. Se prueba también un nuevo login con el mismo texto de token. El login limpia el estado previo de cuenta. |
| Expulsión de buckets activos | P1, la saturación del mapa podía restituir un presupuesto consumido | La reproducción controlada del límite de capacidad mostraba admisión tras expulsar un bucket sin recargar. Se conserva el presupuesto activo y se rechaza la nueva clave hasta poder retirar una entrada recargada. La prueba reduce la capacidad a uno para ejercitar la misma rama. Una explotación remota exigiría suficientes identidades o direcciones efectivas para saturar 10000 entradas. |
| Identificadores en plantillas parciales | P1, PUUID de terceros permanecía en payloads sin nombre o con plantilla incompleta | Una plantilla con PUUID sin Riot ID, coach y referencias de ronda dejaba datos identificables. Se seudonimizan las referencias de identidad y se conservan estadísticas, equipos, daños y relaciones. Se prueba idempotencia y ausencia de mutación del original. |
| Perfil histórico usado como consentimiento | P1, un perfil en caché conservaba identidad en nuevos detalles aunque careciera de vínculo | La prueba de perfil previo sin vínculo falló. La excepción de seudonimización se obtiene de vínculos activos. La lectura continúa filtrándose por el solicitante. El analizador reconoce el seudónimo por partida a partir del PUUID conocido para conservar la perspectiva histórica. |

Se mantuvo la política de cero reintentos automáticos ante 429. Todos los intentos HTTP reales siguen consumiendo cuota. Las pruebas existentes y nuevas cubren concurrencia, errores, cancelación de un suscriptor y de todos los suscriptores, finalización de la tarea subyacente y aislamiento respecto a Riot y Tracker.

Se corrigieron además dos incidencias detectadas al ejecutar las regresiones de esta revisión. La resta de relojes al construir la respuesta podía redondear 120 s a una cabecera 121. Se devuelve el intervalo solicitado exacto en la activación del enfriamiento. Una prueba PostgreSQL conservaba la expectativa de PUUID de tercero sin minimizar y ahora comprueba el contrato de privacidad conservando el resto de sus comprobaciones de almacenamiento.

Una edición inicial del workflow introdujo una alteración de codificación en el texto español del smoke test frontend. Se restauró el texto original y el contenedor volvió a superar la comprobación.

## T06-A, sesiones, privacidad y archivos

Las rutas de perfil, rango, partidas, resúmenes, recomendaciones personales, detalle e informes mantienen autenticación y controles de vínculo/propietario. Las operaciones administrativas comprueban privilegios. Los informes históricos sin propietario permanecen inaccesibles por las rutas personales. Las pruebas de dos usuarios ejercitan ID manipulado, región, vínculo eliminado, borrado y datos compartidos.

El borrado invalida las sesiones mediante la ausencia del usuario en la base. Angular cubre token expirado, logout, transición de usuario y respuestas tardías. La eliminación de cuenta con confirmación y sus estados de error se ejercita en navegador mediante API simulada.

La prueba de privacidad de Gemini ejecuta `GeminiChatGateway` con `google.genai.Client` simulado y examina la instrucción y el mensaje construidos. Se preservan rango y métricas de partidas y se omiten los identificadores añadidos por el contexto del jugador. Los textos libres aportados por el usuario siguen formando parte de su solicitud.

Los uploads tienen límites de bytes y validaciones estructurales para PNG, JPEG y WebP. Esas comprobaciones tienen un alcance parcial respecto a la decodificación completa, CRC y contenido comprimido. Se registra esta limitación P2 para el trabajo posterior de imágenes. La revisión no acredita una validación completa del formato ni una auditoría general de toda la aplicación.

## T06-B, salud, caché y reinicio

Los tests MockTransport acreditan dos llamadas en frío para cuenta e historial y cero adicionales con caché vigente. Las consultas de cuenta equivalentes concurrentes se agrupan en una llamada. La verificación de región permanece cerrada ante discrepancias y las cachés conservan identidad, región y límite.

Liveness y readiness producen cero llamadas a proveedores. El health general usa cliente limitado, caché y enfriamiento. El presupuesto total abarca semáforo, limitador, operación HTTP completa y reintentos. La lectura sucesiva del cuerpo se cancela al vencerlo.

Un reinicio del proceso sigue perdiendo ventana y enfriamiento porque el coordinador reside en memoria. La ráfaga inicial de seis tokens puede salir antes de un enfriamiento anterior. Esta reproducción ya existe en la suite de T06-B. Se clasifica como restricción operativa P2 mientras Henrik permanece deshabilitado por defecto.

Antes de habilitar Henrik en T08 deben fijarse un proceso y un worker por clave, evitar su uso simultáneo desde otros servicios y gestionar el enfriamiento fuera del proceso durante reinicios. Para un reinicio planificado se detiene el tráfico y se respeta el vencimiento conocido. Si se desconoce el enfriamiento anterior, el proveedor queda deshabilitado hasta verificar la recuperación de cuota. Una cabecera extrema que cierre el limitador indefinidamente requiere revisión operativa. La activación con reinicio automático sin preservar ese control queda pendiente de resolver en T08.

## Frontend, T07 y reproducibilidad

Los tests de navegador cubren registro, login, vinculación, selección, historial, generación, reapertura, progresión, desvinculación, borrado confirmado, 429, 503 y caducidad de sesión. Playwright ejecuta Desktop Chrome y Mobile Chrome con axe en las rutas autenticadas. Sus respuestas proceden de fixtures locales y se bloquean peticiones a proveedores.

La integración FastAPI/PostgreSQL se ejecuta en otro trabajo de CI. Las dos capas proporcionan evidencias distintas. El recorrido navegador con backend y PostgreSQL reales en una misma ejecución sigue sin acreditarse.

Python conserva `uv.lock` y la instalación `uv sync --locked` con Python 3.12 y 3.13. El frontend original carece de lockfile versionado y usa rangos en package.json e instalación npm. La comparación con main confirma que PR #18 conservaba ese mecanismo. La instalación frontend y los tags móviles de Docker constituyen una limitación P2 de reproducibilidad. Esta revisión conserva el mecanismo existente.

Se exportó OpenAPI con 31 rutas, se verificaron autenticación y DELETE de cuenta, y se ejecutó el generador Angular en un directorio temporal. Generó 49 modelos. Hay diferencias textuales con los archivos versionados, incluidas representaciones de tipos y formato. La compilación TypeScript y de plantillas de una copia temporal usando la salida regenerada superó las comprobaciones. La aplicación versionada también superó el compilador Angular. Se conserva registrado el desajuste P2 del generador y los archivos mantenidos.

## Resultado de pruebas y fallos intermedios

La CI completa del código es [48741600381](https://github.com/Siname22/ValorantAICoach/actions/runs/48741600381). El registro detallado está en [la evidencia del candidato](evidence/candidate/2026-12-11T0808-af35c48.md).

La evidencia fechada asociada recoge comandos y resultados del SHA de código. La CI de entrega debe evaluarse sobre el HEAD final de la rama y su PR.

| Control | Resultado en el código revisado |
| --- | --- |
| Suite backend Python 3.12 | 613 superadas, siete T05 omitidas por falta de su variable dedicada en ese trabajo |
| Suite backend Python 3.13 | 613 superadas, las mismas siete omisiones |
| T05 original PostgreSQL 16 | Siete superadas, cero omitidas |
| PostgreSQL almacenamiento y T06 | 23 superadas |
| Alembic y reinicio | Head aplicado dos veces, recuentos iguales tras reinicio |
| Ruff y Black | Correctos en CI |
| OpenAPI y generación Angular | Correctos en ejecución local aislada |
| ESLint, Karma y build | Correctos, 113 pruebas Angular superadas |
| Playwright y axe | 26 pruebas superadas en escritorio y móvil |
| Contenedores backend y frontend | Construcción y smoke correctos |
| git diff --check | Correcto |

El primer commit de pruebas rojas `c916d85` produjo cinco fallos backend y dos Angular. Los casos de lectura del cuerpo HTTP y cancelación de todos los suscriptores ya pasaban. Las pruebas locales adicionales reprodujeron la fuga de la plantilla parcial, el reemplazo del bucket activo y el perfil previo sin vínculo.

El commit `b43fda6` superó backend y frontend de aplicación, pero falló una expectativa de almacenamiento PostgreSQL y el smoke frontend por codificación. `d37aef2` superó PostgreSQL y detectó las dos regresiones de intervalo y perspectiva histórica. La evidencia posterior corresponde a sus correcciones.

Docker Desktop local no ofrecía el daemon. Los intentos locales de pruebas asíncronas se bloquearon al crear el socketpair del event loop dentro del sandbox y se interrumpieron. Karma local compiló pero Chrome no pudo arrancar. Se trasladó la acreditación completa a CI con el candidato exacto, tal como permitía el encargo. Los avisos de deprecación de Starlette/httpx se registran en las salidas.

## Herdr y coordinación

Se consultaron la ayuda documentada de hc y `hc server status`. El servidor devolvió `unavailable`. El proceso Antigravity no apareció en la consulta disponible y los worktrees de sus tareas permanecieron estables. El estado de una sesión interactiva externa de Antigravity no pudo acreditarse mediante Herdr.

Las revisiones se completaron directamente por Codex. Hubo cero revisores delegados y cero reparaciones de Herdr.

## Aceptación del Plan Maestro

| Tarea | Estado de esta revisión | Pendiente |
| --- | --- | --- |
| T01 | Base, genealogía, inventario y mecanismos de pruebas contrastados | Instalación frontend plenamente fijada |
| T02 | Bloqueo externo documentado | Riot, RSO, titularidad, clave/tier de Henrik, alojamiento y presupuesto |
| T03 | Contratos de identidad y región cubiertos por regresión | Validación externa autorizada |
| T04 | Revisión técnica focalizada y pruebas superadas | Casos manuales originales y aceptación real |
| T05 | Criterio técnico PostgreSQL comprobado en el candidato | Política de retención y registros históricos ambiguos |
| T06 | Revisión focalizada y correcciones confirmadas | Restricciones de despliegue, decisiones externas y jurídicas |
| T07 | Evidencia automatizada de UI simulada y API/PostgreSQL por separado | Recorrido integrado con servicios reales autorizados |
| T08 | Pendiente | HTTPS, secretos operativos, cuotas, restauración y reversión |
| T09 | Pendiente | Validación con cinco usuarios |
| T10 | Pendiente | Cierre de beta y documentación del entorno publicado |

El registro Riot Developer Portal, aprobación de Riot Games, RSO y acreditación de identidad, clave y tier efectivo de Henrik, retención, revisión jurídica, dominio, presupuesto, alojamiento, aceptación real T04 y cinco usuarios siguen pendientes de sus responsables.

## Estrategia de integración

La [PR #19](https://github.com/Siname22/ValorantAICoach/pull/19) en borrador contra main contiene el trabajo T05, T07, T06-A y T06-B y las correcciones de esta revisión. T04 permanece en la ascendencia y ya está integrado en main por el merge externo #15. La comparación de árboles confirma que ese avance de main aporta el mismo contenido T04 que el candidato ya contiene.

Se conserva la genealogía original del candidato. La PR presenta una vez los cambios posteriores a T04. El avance externo de main requiere registrar la diferencia de historia, y GitHub calcula el merge sin conflictos a partir del ancestro común. Las futuras decisiones de integración deben usar el estado actual de main y la CI final de #19.

Las PR #15–#18 ya figuran fusionadas por las operaciones externas descritas. La integración pendiente del candidato corresponde a #19. Un merge que conserve la historia mantiene la genealogía revisada. Si el propietario elige squash, debe usar esa PR como entrega del conjunto pendiente y reconciliar después las referencias de las ramas de tarea.

La acción siguiente recomendada es revisar el candidato técnicamente verificado y resolver T02 y la aceptación real de T04 antes de habilitar T08.

## Tiempo y dictamen

El presupuesto inicial del encargo era una estimación de 2–3 horas. Los registros de trabajo abarcan dos sesiones, iniciadas el 10/12 a las 22:25 UTC y retomadas el 11/12 por indicación del propietario. El intervalo entre sesiones incluye una interrupción y no constituye tiempo activo. El tiempo humano activo carece de cronometraje y queda sin medir.

Con CI final superada, el dictamen de esta revisión es **CANDIDATO DE DICIEMBRE VERIFICADO TÉCNICAMENTE — PENDIENTE DE AUTORIZACIÓN DE INTEGRACIÓN**, sujeto a las limitaciones y dependencias descritas.
