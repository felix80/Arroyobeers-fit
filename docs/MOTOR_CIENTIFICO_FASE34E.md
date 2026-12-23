# Fase 34E — reconstrucción descriptiva de carga histórica

`audit_archived_load --consent-own-account --as-of YYYY-MM-DD
--ftp-reference W --hrmax-reference BPM` usa únicamente el archivo local.
Excluye el día en curso; ventanas de 7/30/90 fechas cerradas y todas las
fechas registradas cerradas. No divulga filas privadas ni modifica datos.

- Separa total de tiempo de sesión declarado (no verificado, puede incluir
  sesiones dudosas o solapadas) y segundos interiores de ventanas cualificadas.
- Excluye del análisis de muestras actividades temporalmente dudosas,
  discordancias de fecha o rejilla, cruces de día y todos los miembros de
  sobres temporales superpuestos entre archivos legibles.
- Cuenta observaciones de potencia y pulso sin imputar. Suma de vatios
  observados por segundo, en kJ, no es trabajo de sesión completo.
- Distribución de potencia y bandas de pulso según referencias explícitas,
  únicamente escenarios descriptivos; las bandas de %FCmax no son umbrales.
  Compara las mismas muestras con configuración registrada candidata
  cuando existe y no es conflictiva. Sin atribución ni calibración histórica.
- Cuenta días con actividad en BD y días sin registro; estos últimos
  no equivalen a descanso ni a carga cero. Actividades no archivadas quedan
  fuera de los cálculos de series. No confirma calendario.
- No reconstruye NP/TSS/TRIMP completos, CTL/ATL/TSB ni prescripción.
  El análisis de carga verificada requerirá contexto y calibración histórica,
  observaciones de recuperación y seguimiento prospectivo.

Sin nuevas migraciones, acceso Garmin ni activación en producción.
