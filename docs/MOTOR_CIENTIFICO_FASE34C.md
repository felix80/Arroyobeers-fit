# Fase 34C — candidatos a dispositivos y registro supervisado

Solo usa las series cifradas ya archivadas. No llama a Garmin ni cambia el
entrenamiento. El conjunto de análisis es el archivo disponible, no se exige
recuperar actividades ausentes.

- Comando local `audit_archived_devices --consent-own-account`: agregado
  por canal, candidato HMAC (alias corto con control de colisiones), presencia
  de muestras, calidad temporal y disciplina candidata. No divulga hashes
  completos, identificadores Garmin, series ni fechas de actividades.
- Las muestras en ventanas cualificadas excluyen pausas y extremo derecho
  del intervalo. Cero de potencia es válido; faltantes no se imputan.
  No se suman muestras de múltiples candidatos a una atribución individual.
- `--review-date YYYY-MM-DD` muestra únicamente la fecha seleccionada,
  disciplina, calidad temporal, candidatos y presencia del canal.
- Registro optativo con `--review-date YYYY-MM-DD --identify P-... --label
  "Potenciómetro A" --device-type power_meter --confirm-device-identity`.
  Requiere archivo íntegro, una sola actividad ese día, candidato único y
  muestras presentes. Tipos admitidos: power_meter, trainer, chest, optical,
  unknown (según canal). Confirmación explícita identifica el candidato,
  NO prueba que originó todas las muestras. No se sobrescriben conflictos.
  Migración aditiva 0014, aislamiento por usuario, sin API. Etiquetas no
  aparecen en el informe agregado.
- Los sensores sin identificador detectable siguen desconocidos. Un
  candidato de pulso externo no demuestra que todos los demás registros
  sean ópticos. No se limita el número de dispositivos.
- No se calculan correcciones entre potenciómetros a partir de medias de
  sesiones distintas. Para evaluar concordancia necesitaríamos mediciones
  simultáneas comparables de dos dispositivos y protocolo documentado.
  Cada dispositivo requerirá su propio historial de calibración; pendiente
  de validación individual y asociación de muestras por fuente.
- Después: fase 34D, revisión temporal sin reparación automática; 34E,
  reconstrucción de carga histórica; recuperación, validación fisiológica,
  seguimiento prospectivo y multiusuario. Fase 39, rediseño Android con
  identidad del club, foto/apodo, conexión Garmin por usuario y desafíos
  voluntarios con resultados a partir de registros y permisos de visibilidad.

Por defecto no se modifica producción. Solo ensayar sobre la copia local.
