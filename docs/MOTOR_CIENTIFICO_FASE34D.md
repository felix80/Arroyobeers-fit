# Fase 34D — revisión temporal del archivo histórico

El comando local `audit_archived_timing --consent-own-account` lee las
series cifradas disponibles y recalcula los criterios nativos de calidad.
No consulta Garmin, modifica actividades, crea migraciones ni publica
filas individuales. No intenta recuperar actividades ausentes.

- Separa estado de rejilla, concordancia de vueltas, topología de eventos y
  calidad final: ventanas cualificadas, candidatos locales solo para revisión
  y ausencia de candidatos seguros.
- Reutiliza reconciliación conservadora y pares explícitos de inicio/parada.
  Cuenta solo segundos estrictamente interiores a cada intervalo y al sobre
  de sesión, sin cruzar pausas. Registra muestras ausentes, lagunas de registros
  (no implica pérdida del sensor), cobertura por canal y diferencias acotadas.
- Las ventanas de sesiones con discrepancias son candidatos descriptivos
  separados, no se incorporan a carga, NP, TSS, zonas ni decisiones.
  No se corrigen ni inventan tiempos; los ceros de potencia son observaciones;
  las muestras faltantes siguen faltantes. Rejilla recalculada diferente al
  archivo o fecha local discordante bloquea la cualificación.
- Marca sobres temporales superpuestos, inicios coincidentes y cambio de fecha
  local por separado: no es prueba de duplicidad ni de días completos.
  La futura fase 34E deberá resolver contexto del calendario antes de
  agregar carga diaria.
- Identidad de fuentes y calibración histórica siguen pendientes de
  confirmación; no compara dispositivos, no aplica factores de corrección.
- Validación real en Raspberry pendiente. Todo el trabajo queda en ensayo.

Fase 39 mantiene rediseño artístico inspirado en equipación del club, foto,
apodo, conexión Garmin por titular y desafíos consentidos con resultados.
