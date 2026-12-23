# Fases 70–75: métricas de ventanas archivadas (0.32.0)

El diagnóstico actualiza la caché AES-GCM de las series a versión 2. La primera
ejecución vuelve a leer los FIT existentes, sin descargar datos. Las siguientes
reutilizan el derivado autenticado, vinculado al ciphertext, identidad, fecha y
versión. La vista del entrenador solo lee caché existente.

## Matemática y restricciones de interpretación

- Trabajo: suma de vatios observados por segundo / 1000, en kJ. Cero es una lectura válida.
- NP observado: raíz cuarta de la media de la cuarta potencia de las medias
  móviles de 30 muestras. Ventanas completas, sin puentear pausas ni ausencias.
  Se requiere al menos un tramo continuo de 600 s (convención de fiabilidad).
- Si la temporización es exacta y reconciliada, se emplean los intervalos activos
  explícitos; en otro caso solo el interior calificado. Los intervalos de
  revisión no producen métricas de carga. El NP puede describir muestras
  observadas con huecos; el TSS escenario solo usa selección con potencia
  completa. Nunca se escala una selección al tiempo total.
- IF = NP/FTP; TSS = 100 * horas de selección * IF². Se comparan el FTP
  candidato del FIT y el último registro fechado vigente (hasta 180 días,
  convención de la aplicación). Las sumas son escenarios descriptivos; no se
  confirma calibración ni fuente de cada muestra.
- TRIMP Edwards: minutos en bandas 50–60, 60–70, 70–80, 80–90, 90–100% de la FC
  máxima candidata, ponderados por 1–5. Menos del 50% no suma. Exige pulso
  completo de la selección y ninguna muestra superior a la referencia.
- sRPE: minutos reales declarados por valoración de sesión de 0 a 10;
  solo entrenamientos completados, enlazados con actividad propia de la misma
  fecha y con ambos campos explícitos.
- Las curvas de potencia son máximos de ventanas continuas observadas,
  agrupadas por candidato de dispositivo y modalidad. Ni máximos fisiológicos
  ni equivalencia entre dispositivos.
- Todas las sumas se mantienen separadas. El calendario completo y el
  diagnóstico de fatiga siguen sin verificarse; CTL/ATL/TSB quedan sin valor.

Referencias de método:
- Coggan, Normalized Power, Intensity Factor and Training Stress Score:
  https://www.trainingpeaks.com/learn/articles/normalized-power-intensity-factor-training-stress/
- TrainingPeaks, Normalized Power (consideraciones de ventanas cortas):
  https://help.trainingpeaks.com/hc/en-us/articles/204071804-Normalized-Power
- Foster et al. (2001), A new approach to monitoring exercise training,
  https://pubmed.ncbi.nlm.nih.gov/11708692/
- Convención Edwards y referencias existentes en cycling_engine/metrics.py.

## Verificación en Raspberry

Ejecutar en entorno de servicio privado con
`manage.py audit_physiology_load --username NOMBRE --consent-own-account --cache --all`.
El informe agregado incluye porcentajes de cobertura implícitos en segundos de
canal, actividad, calidad y número de escenarios computables. No exporta filas
individuales ni muestras. El horizonte --all tiene un máximo de 3660 días.

## Estado

70–73: implementación de métricas y escenarios auditables.
74: resúmenes separados 7/30/90/365; falta confirmar carga/calendario para CTL/ATL/TSB.
75: curva observada, pendiente de atribución de sensores y validación de esfuerzos.
76–79: se mantienen pendientes de CP/W′, FTP fisiológico, desacoplamiento y durabilidad.
