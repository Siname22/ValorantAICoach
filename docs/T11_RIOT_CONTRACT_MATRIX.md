# T11 — Contrato oficial Riot

Revisión del 15 de diciembre de 2026. Solo documentación pública. Ninguna llamada a
`*.api.riotgames.com`, ninguna clave utilizada. Referencia v1, sin número de
revisión menor ni esquema JSON Schema con `required` publicado en las tablas
consultadas. Las copias locales de evidencia no son fixtures de producción.

| Fuente oficial | Evidencia y límites |
| --- | --- |
| https://developer.riotgames.com/apis#val-match-v1 | Referencia interactiva VAL-MATCH-V1. El extractor web solo devolvió navegación. |
| https://developer.riotgames.com/api-details/val-match-v1 | JSON con HTML que carga el propio portal. Descargado y leído directamente; contiene MatchDto, MatchInfoDto y MatchlistDto. |
| https://developer.riotgames.com/api-details/account-v1 | Referencia ACCOUNT-V1: identidad, `/accounts/me`, Active Shards y rutas continentales. |
| https://developer.riotgames.com/docs/portal | Omisión de valores vacíos, códigos HTTP y límites por aplicación, método y servicio. |
| https://developer.riotgames.com/docs/valorant | Opt-in obligatorio; RSO y acceso de producción sujeto a aprobación. |

## Esquemas y decisiones

| Elemento | Contrato observado | Decisión local |
| --- | --- | --- |
| MatchDto | matchInfo, players, coaches, teams, roundResults | Persistir exclusivamente el resumen del jugador autorizado; no roster ni eventos. |
| MatchInfoDto | matchId, mapId, gameVersion, gameLengthMillis, **region**, gameStartMillis, provisioningFlowId, isCompleted, customGameName, queueId, gameMode, isRanked, seasonId, premierMatchInfo | **region sí está documentado actualmente**, como string. Se conserva rechazo de región ausente o distinta. No se usa un issue histórico como contrato vigente. |
| MatchlistDto | puuid, history (MatchlistEntryDto[]) | Exigir coincidencia exacta del PUUID y lista válida. |
| MatchlistEntryDto | matchId, gameStartTimeMillis, queueId | Ordenar por timestamp descendente antes de deduplicar y limitar. No se encontró garantía de orden del array. |
| ACCOUNT-V1 AccountDto | PUUID cifrado de 78 caracteres; gameName y tagLine pueden omitirse | PUUID es identidad opaca; no normalizar mayúsculas. Resolver un Riot ID no demuestra propiedad. Las fixtures de servicio históricas usan identificadores cortos, no son respuestas completas de ACCOUNT-V1. |
| Active Shards | `/riot/account/v1/active-shards/by-game/{game}/by-puuid/{puuid}`, respuesta denominada ActiveShardDto | Exigir puuid exacto, game=val y activeShard permitido. La tabla de campos de ActiveShardDto no apareció en el HTML vigente descargado: esta parte sigue necesitando confirmación oficial antes de activar. |
| Región de cuenta | europe, americas, asia; cualquier cuenta consultable desde cualquiera de estos clústeres | No confundir clúster continental con shard VAL. |
| Shard VAL | AP, BR, ESPORTS, EU, KR, LATAM, NA en el selector oficial | Aplicación restringida a ap/br/eu/kr/latam/na; ESPORTS no soportado. |
| Historial | `/val/match/v1/matchlists/by-puuid/{puuid}` | No hay count/paginación documentados. 1–20 es límite de producto, no promesa de cantidad Riot. |
| Detalle | `/val/match/v1/matches/{matchId}` | Match ID solicitado = recibido, PUUID presente con estadísticas, región autorizada y partida completada. |

Las tablas de respuesta no marcan obligatoriedad campo a campo. El portal permite
omitir valores vacíos, incluidos ceros y listas vacías. Eso no autoriza a inventar
identidades o regiones: los campos necesarios para aislar datos fallan cerrados.
El candidato acepta ceros omitidos en estadísticas con roundsPlayed válido, y trata
partidas no completadas o sin estadísticas utilizables como parciales. La ausencia
de history se rechaza conservadoramente; no se interpreta como historial vacío.

La validación de región combina Active Shards, configuración del proveedor y
matchInfo.region; no depende solo de una fixture. El override administrativo de
base_url sigue existiendo para transportes de prueba: antes de activación debe
validarse que el host efectivo corresponde al shard y que no puede redirigir claves.

## Cuotas y consentimiento

El portal distingue límites de aplicación (clave + región), método (clave + método
+ región) y servicio (compartido). Un 429 puede carecer de X-Rate-Limit-Type. Hay que
detener llamadas durante Retry-After; no convertir una cabecera desconocida en
permiso para enviar. Un 503 indica indisponibilidad, no concede cuota nueva.
Las cifras genéricas del portal no acreditan una asignación de cuota VALORANT.

### Contraste de cuotas del 15 de diciembre de 2026

**Confirmado** en el [portal oficial](https://developer.riotgames.com/docs/portal).
Se distinguen aplicación por clave y región, método por clave, región y endpoint,
y servicio por región. El 429 requiere detener llamadas durante los segundos de
Retry-After y puede llegar sin X-Rate-Limit-Type desde servicios internos.

**Decisiones locales conservadoras**. T11-C reconoce application, method y service
y amplía el cierre al dominio si el tipo no se identifica. En 503 con Retry-After
se aplaza el dominio. X-App-Rate-Limit, X-App-Rate-Limit-Count,
X-Method-Rate-Limit y X-Method-Rate-Limit-Count se ensayan como parejas de
cantidad y segundos. Solo restringen la política. Un 429 con duración ambigua
deja el ámbito cerrado hasta reconciliación.

**Sin confirmar para la aplicación**. Formato completo y sincronía de contadores,
semántica temporal exacta, agrupación por servicio y asignación efectiva.
No se interpretan ejemplos del portal como permisos. Las ventanas deslizantes
y la capacidad global son protecciones locales de las pruebas. No se observaron
cabeceras reales ni se realizó intercambio RSO. Ver [T11-C](T11_RIOT_DURABLE_QUOTA.md).

El futuro callback RSO deberá validar estado/nonce y el intercambio OAuth oficial,
obtener la identidad autenticada de ACCOUNT-V1 `/accounts/me`, resolver el shard,
vincular al usuario local autenticado y emitir un consentimiento nuevo e irrepetible
con PUUID, región, alcance y vencimiento. La sustitución debe borrar snapshots
anteriores y cancelar el lease en una transacción. No aceptar PUUID del navegador
como prueba. El callback no existe en este candidato.

## Alcance confirmado y condiciones de apertura

- **Confirmado** en [política VALORANT](https://developer.riotgames.com/docs/valorant).
  El análisis individual exige opt-in y verificación OAuth mediante RSO. Incluir
  el aviso de visibilidad al vincular y excluir datos de quienes no hayan optado
  por compartirlos. Se excluyen scouting previo, asistencia táctica inmediata,
  overlays que oculten el mapa y aplicaciones exclusivamente personales. El
  caso propuesto es aprendizaje retrospectivo. No hay soporte para claves personales.
- **Confirmado** en [portal](https://developer.riotgames.com/docs/portal).
  Un 429 obliga a detener envíos durante los segundos de Retry-After.
  [ACCOUNT-V1](https://developer.riotgames.com/api-details/account-v1) distingue
  rutas continentales y ActiveShardDto. [VAL-MATCH-V1](https://developer.riotgames.com/api-details/val-match-v1)
  documenta historial, detalle y region en MatchInfoDto.
- **Supuestos locales**. Orden por timestamp, límite 20, retención, TTL,
  tratamiento de fechas HTTP y cierre indefinido conservador ante ambigüedad.
- **Pendiente de confirmación**. Campos exactos de ActiveShardDto, obligatoriedad
  de valores omitidos, interpretación de ventanas y política de conservación
  aplicable al producto. Verificar hosts efectivos y cambios de shard.
- **Pendiente de autorización**. Registro y aprobación del producto, clave de
  producción, cliente RSO y cuotas asignadas. HenrikDev no acredita ninguno
  de estos permisos. La revisión documental no ejecutó solicitudes de juego.
