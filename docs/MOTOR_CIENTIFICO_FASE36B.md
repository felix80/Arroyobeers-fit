# Fase 36B — selección de candidatos a revisión submáxima

`audit_archived_field_windows --as-of YYYY-MM-DD --consent-own-account`
busca ventanas de 1200 segundos con muestras completas de potencia y pulso
dentro de intervalos estrictos cualificados, sin cruzar pausas o faltas.
Requiere dos candidatos únicos, no identifica el origen de las muestras.

- Busca la primera ventana por actividad que satisface las tolerancias
  técnicas de estabilidad del módulo nativo (potencia positiva, muestras
  dentro del 10 % de su media y diferencia de medias de mitades no mayor
  al 5 %). Son criterios de selección de datos, no umbrales fisiológicos.
- Excluye discordancias, cruces de día y grupos de sobres superpuestos.
  Agrupación por candidatos a sensores y disciplina; ninguna mezcla.
- Con `--include-review-dates` ofrece hasta tres fechas recientes por grupo,
  solo cuando hay una actividad en la BD ese día, con desplazamiento relativo
  y duración para revisión por el titular. Sin esa opción no exporta fechas.
- No calcula aún el desacoplamiento, ni acredita carga submáxima, calentamiento,
  protocolo comparable, sensor originario, calendario completo o durabilidad.
  El titular debe confirmar estas condiciones para usar el cálculo nativo.
- Si no se localizan ventanas, no implica falta de resistencia: puede
  deberse a variación de potencia, cobertura o metadatos.

Sin red Garmin, cambios de BD, migraciones ni prescripción. Fase 36C
pendiente de revisión de fuente y condiciones de una sesión concreta;
no necesita exigir un test máximo. Fase 39 conserva requisitos acordados.
