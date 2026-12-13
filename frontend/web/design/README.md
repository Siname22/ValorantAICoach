# SiNaMe AI Coach · Neon Tactical

Abre [catalog.html](catalog.html) directamente en Chrome. Los ejemplos usan datos ficticios. El diálogo y el formulario solo modifican la página local. Angular excluye este directorio de los paquetes. Los componentes reales viven en src/app y la demo tiene sus propias plantillas y rutas.

## Reglas de composición

- Los valores de src/styles/tokens.css y fonts.css son comunes a las dos ramas. Mantener las dos copias sincronizadas. Fuentes locales con avisos OFL en src/assets/fonts. Marca S y paisaje geométrico originales. Los iconos decorativos se ocultan a lectores de pantalla.
- Fondo tinta, superficie de lectura, panel elevado y diálogo sobre fondo oscurecido. Borde fino en paneles, contorno amarillo de 3 px en foco. Espaciado en múltiplos de 4 px. En el catálogo se usan radios de 8 px en controles y 16 px en paneles.
- Chakra Petch identifica sección y cifra principal. IBM Plex Sans para lectura. Una pregunta o tarea por tarjeta. Primero diagnóstico y siguiente acción, después evidencia, tamaño de muestra y límites. No deducir una tendencia sin comparación.
- Lima para llamada principal, violeta para contexto, cian para navegación y evidencia. El riesgo y el resultado incluyen etiquetas textuales. Reservar rojo para errores, pérdidas y acciones destructivas. Las barras tienen denominador y texto equivalente.
- El catálogo cambia de columna lateral a menú a 760 px. Las vistas Angular ajustan rejillas según su contenido. Validar 320, 360, 390, 768, 1024, 1366 y 1920 px. Tablas anchas con scroll local y acceso por teclado.
- Verificar Tab, Escape, flechas de pestañas y retorno de foco. Respetar movimiento reducido y contraste alto. Evitar animación decorativa continua. Diferenciar carga, vacío, desconexión y error. Los avisos dinámicos deben anunciarse sin capturar el foco.
