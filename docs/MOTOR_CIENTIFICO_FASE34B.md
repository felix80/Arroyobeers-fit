# Fase 34B — archivo privado de series observadas

La tabla ActivitySeries conserva por actividad Garmin el conjunto normalizado
nativo (potencia, pulso, cadencia, timestamps, pausas, evidencia de vueltas y
calidad temporal), con configuración registrada candidata y seudónimos de
sensores por propietario. No conserva GPS, FIT original, RR, números de serie
ni perfil de masa. No hay API ni cambio en el planificador. Los candidatos
no identifican necesariamente el sensor que produjo cada muestra.

- Migración aditiva 0013; no altera los resúmenes ni FTP de las actividades.
- SHA-256 del FIT debe coincidir con la actividad existente. Un archivo
  diferente no sustituye evidencia anterior. Una fila por actividad,
  propietario verificado, borrado en cascada. AES-256-GCM, compresión previa,
  autenticación ligada al propietario, actividad, versión y digest. La clave
  separada vive en el directorio privado local, no en la BD ni en Git.
- El archivo está desactivado por defecto. En entorno privado de ensayo,
  `backfill_activity_series --consent-own-account --init-key --limit 3`
  crea la clave si corresponde y procesa un lote. Repetir el mismo lote
  sin --init-key no descarga los ya archivados. `--offset N` recorre el
  historial en orden de ID interno, incluyendo los ya archivados para
  poder avanzar tras errores; reiniciar offset 0 tras borrados. No usar
  el número de actividades como medida de calidad fisiológica.
- `sync_garmin_personal --capture-series --consent-own-account` archiva
  FIT nuevos o descargados por enriquecimiento en la misma sincronización,
  sin otra descarga. El timer normal permanece sin cambios. Fallos de
  archivo se contabilizan aparte; la actividad normal no se pierde.
- Guardar la clave separada en copia privada segura antes de despliegue;
  no publicar la clave, muestras, identificadores ni volcados de base.
  La restauración y borrado en copias históricas requieren validación.
  Probar tamaño y tiempo en ARM con lotes pequeños, comprobar espacio.
- No se repara temporización, no se imputa sensor, no se confirma FTP
  histórico ni se activa aprendizaje ni decisiones automáticas.
- Pendientes de 34A conservados: calibración por fecha y dispositivo,
  comparabilidad, siete casos temporales, validación fisiológica real,
  recuperación Garmin y consentimiento, copias/restauración, carga ARM
  y multiusuario, piloto prospectivo. Incorporar lectura local al análisis
  histórico solo tras validación de integridad, tamaño y calidad.

Producción permanece intacta hasta revisión y ensayo.
