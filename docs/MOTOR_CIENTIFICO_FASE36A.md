# Fase 36A — disponibilidad de evidencia fisiológica individual

`audit_archived_performance --as-of YYYY-MM-DD --consent-own-account`
analiza únicamente el archivo local en fechas cerradas. No descarga FIT.
La curva potencia-duración es un perfil de observaciones, no una prueba
de esfuerzo máximo ni una estimación de FTP, CP o umbrales.

- Reusa ventanas estrictamente interiores, excluye calidad temporal dudosa,
  fechas discordantes, cruces de día y grupos de sobres superpuestos.
  Las faltas de muestras cortan las ventanas; no se concatenan pausas.
- Separa curvas por candidato único a sensor y disciplina candidata.
  No atribuye automáticamente muestras ni mezcla fuentes. Las actividades
  con potencia sin candidato único se contabilizan aparte.
- Para 5, 15, 30, 60, 180, 300, 600, 1200, 1800 y 3600 segundos,
  cuenta actividades y ventanas completas. Con opción explícita
  `--include-power-values` muestra también máximos observados agregados,
  no datos de sesiones individuales, fechas ni identificadores completos.
- Cuenta actividades con ventanas continuas simultáneas de potencia/pulso
  de al menos 1200 s (ambos candidatos únicos), y potencia continua 3600 s.
  Solo demuestra disponibilidad técnica, no estabilidad de carga,
  desacoplamiento, durabilidad o esfuerzo comparable.
- No usa estos hallazgos para clasificar debilidades, inferir forma física,
  modificar carga o entrenar el motor. Requerirá identificación de fuente,
  condiciones, protocolo y esfuerzo explícitamente revisados.

Sin migraciones ni modificaciones de las series. La prueba real queda en
ensayo; la futura fase 36B deberá seleccionar evidencia de campo comparable
sin exigir esfuerzos máximos no supervisados. Fase 39 mantiene rediseño,
perfiles, conexión Garmin por titular y desafíos consentidos.
