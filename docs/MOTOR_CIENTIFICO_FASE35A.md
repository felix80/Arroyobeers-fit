# Fase 35A — auditoría de recuperación con datos reales

`audit_garmin_recovery --as-of YYYY-MM-DD --consent-own-account`
comprueba exactamente los 28 días cerrados que utiliza la integración
existente. Consulta solo sueño, VFC nocturna y resumen diario. No descarga
actividades, activa la función, escribe datos ni crea consentimiento persistente.

- Usa el adaptador y normalizador existentes, incluido heartRate.restingValue
  (no sustituye la FC reposo por mínima o media). El informe distingue
  filas parseadas de datos retenibles según las reglas de la copia mínima.
- Cuenta cobertura de cada fuente, solapamiento de tres canales, observaciones
  de los 7 días recientes y 21 previos, y confirmación de ventanas de sueño.
  No divulga valores personales, fechas individuales ni claves.
- Prueba cifrado y descifrado en memoria con clave descartable; no toca
  la clave ni el anclaje real ni persiste el resultado.
- No confunde VFC nocturna comunicada por Garmin con RMSSD calculado o
  validado independientemente. No evalúa fisiología ni prescribe ni activa
  aprendizaje automático.
- Siguiente 35B: ensayo privado del ciclo de consentimiento, anclaje
  externo y snapshot real aislado de producción; validación de contexto
  del dispositivo, retención y revocación antes de activación.

Fase 39: rediseño de marca, foto y apodo, Garmin individual y desafíos de club.
