# Fase 37A — integración aislada del aprendizaje individual

Se recupera el modelo original de fase 21 (0.19.0), tal como se conservó
en fase 30, y sus controles sintéticos. Ridge de cuatro variables, con
28 días de carga anterior y último resultado comparable disponible.
No se importa el puente al entrenador en esta fase. El módulo permite
evaluación cronológica contra persistencia, mediana reciente y mediana
histórica, abstención ante datos desconocidos o fuera de rango y bloqueo
de estimaciones de historial reconstruido. No se altera el motor de
prescripción ni se registran predicciones reales.

`audit_individual_learning --as-of YYYY-MM-DD --consent-own-account`
comprueba, sin FIT ni red, cobertura de metadatos de los 365 días cerrados
y fecha real de captura local de los archivos. No usa la fecha de actividad
como fecha de disponibilidad ni equipara actividad registrada a calendario
completo. Se cuenta una cota de ventanas potenciales de 28 días de
actividad archivada; aún no representa carga verificada. Fecha conservadora
de disponibilidad: día local siguiente a la captura (y al día de la
actividad). Los días sin actividades no son descanso confirmado.

Si existe recuperación actual autorizada por su anclaje, cuenta solo
cobertura sin exportar valores. Snapshot rodante no es archivo histórico
puntual. Cuenta referencias semanales existentes sin acreditar resultados
ni integridad. Bloqueo explícito de aprendizaje real y ausencia de
consentimiento prospectivo específico. Cuatro controles ficticios y un
historial reconstruido verifican el estimador sin usar datos del ciclista.
Sin persistencia, sin migración, sin decisiones. Criterios de validación
operativos del prototipo, no clínicos ni fisiológicos.

La fase 36D real produjo un candidato de cinco minutos MTB con trabajo
previo superior a 1500 kJ; comparabilidad del esfuerzo, atribución,
calibración y masa histórica siguen pendientes. No se exportan fechas
personales al repositorio.

Siguiente: diseñar captura prospectiva de días completos de carga y
resultados de recuperación con consentimiento específico revocable,
disponibilidad real, comparabilidad/contexto y revisiones independientes.
No reconstruir ese archivo a partir de datos descargados hoy.
