# Garmin · 139–145 · 0.39.0

- Actualización manual sigue enumerando toda la historia, sin volver a bajar
  los IDs ya conocidos. Consultas por página, deduplicación por titular e ID/hash.
  Paginación repetida aborta; un FIT ilegible o un 404/410 de descarga se omite,
  sin impedir el resto de esa pasada. No se reescriben actividades.
- Importación periódica autorizada: marcador firmado, privado, ligado a titular
  y generación de credencial. Se actualiza solo al terminar sin omisiones ni
  problemas de archivo; el solapamiento es de 14 días más los días desde ese
  marcador, hasta 365. Un intervalo superior informa parcial, sin adelantar
  el marcador. Un historial manual completo lo restablece. La enumeración no
  certifica exhaustividad del proveedor. No se recuperan archivos históricos
  ausentes por defecto.
- Reintentos de sincronización ante errores de transporte y HTTP 408, 429,
  500, 502, 503, 504: hasta tres, 2/10/30 min como mínimos, respetando
  Retry-After (segundos/fecha) dentro del plazo de cola. Sin espera bloqueante
  ni contacto antes de la fecha. Autorización periódica, cancelación, titular
  y generación se revisan por turno; una clave rechazada no se reintenta.
  Estado privado cifrado. Importadas/vinculadas acumuladas por turno; existentes
  y omitidas de última pasada (pueden incluir IDs importados en turnos anteriores).
  No presupone éxito de red ni captura íntegra de series.
- Calendario: candidatos propios de misma fecha y no enlazados a otra sesión,
  hasta 50, ordenados por diferencia de duración; solo confirmación explícita,
  sin cambiar completado ni atribuir cumplimiento.
- Sensores: lector bajo demanda de una actividad Garmin, únicamente caché
  cifrada válida (no descarga, no análisis masivo en petición HTTP). Alias
  pseudónimos, etiqueta del titular y declaración explícita de un candidato
  único con muestras observadas, fecha cerrada y coherente. No atribuye
  muestras, no corrige mediciones ni estima equivalencia entre equipos.
- FIT: el encoder conserva forma y contrato ya probado con fitdecode (potencia,
  pulso, libre, pasos y nombre únicos); Android comprueba tamaño, encabezado,
  CRC y sesión antes de abrir selector. No equivale a homologación Garmin.
- Envío: no se ha verificado acceso autorizado de escritura mediante la API
  personal. La referencia pública de Garmin describe la Training API para
  publicación en su programa de desarrolladores con consentimiento.
  https://developer.garmin.com/gc-developer-program/enterprise/training-api/
  https://developer.garmin.com/gc-developer-program/personal/personal-faq/
  Mantener exportación manual. Antes de expandir a todos los socios, revisar
  condiciones vigentes de uso de claves individuales y programa adecuado.

Sin cambios de esquema ni dependencias. Los archivos de cola v1 previos se
leen; los nuevos campos opcionales exigen esta versión para leer trabajos
nuevos (no revertir un trabajador activo a versiones anteriores).
