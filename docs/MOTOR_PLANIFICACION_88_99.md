# Fases 88–99 · versión 0.34.0

Motor local supervisado, sin cambio de modelo de datos propio del bloque. No
altera las sesiones existentes, ni entrena modelos ni valida una dosis individual.

| Fase | Entrega |
|---|---|
| 88 | Presupuesto exacto que contabiliza sesiones existentes, carreras y margen sin asignar. |
| 89 | Conservación de disponibilidad diaria, máximo reciente individual y días de descanso, con recuperación de máximo 45 min tras competición o salida prevista de 90 min seguida de entrenamiento. |
| 90 | Aumento **explícito** del límite de volumen sobre el plan previo, solo dentro de lo ya observado y del presupuesto nativo; máximo 10% sobre plan previo como convención de ingeniería. |
| 91 | Desglose de segundos prescritos en roles (intervalos, recuperación y otros), y tiempo no clasificado de sesiones existentes/carreras. No son zonas fisiológicas ni cumplimiento real. |
| 92 | Puntos de revisión cada tres semanas continuas del mismo bloque ordinario; no se impone mesociclo ni descarga automática. |
| 93 | Horizonte A independiente de las B/C, y prioridad de la competición inmediata. |
| 94 | Colisión de dos competiciones en igual fecha bloqueada; reservas de fechas y presupuesto conservados. |
| 95 | Orientación de presupuesto previo/posterior a carrera desde el menor volumen observado y disponibilidad; 75% y 60% respectivamente como interfaz de revisión, no regla fisiológica. No se sugiere límite en semana con carrera sin duración revisada. |
| 96 | Descarga por sensaciones sin dispositivo y reducciones equivalentes en modo libre o numérico. |
| 97 | Una sola sesión de intervalos, separada de salidas largas; no ocupar la salida principal de 90 min o más. |
| 98 | Replanificación de semana cerrada con dos semanas verificadas, enlaces únicos, todas las sesiones realizadas y sin cambios de fecha, sin carrera próxima, ni registros sin enlace, ni disminución subjetiva relevante; la progresión solo compara con plan previo y nunca eleva la exposición observada. |
| 99 | Auditoría agregada privada, pruebas de invariantes y manual actualizado. |

La propuesta de intervalos comprueba que la última plantilla del mismo tipo
tenga pasos válidos, rangos concordantes con la referencia elegida, sesión
enlazada del dueño, duración registrada suficiente y valoración entre 1 y 7.
Una plantilla comparable limita los minutos de intervalo y duración individual
a los ya previstos. El cumplimiento de cada intervalo y la atribución de sensores
no se han demostrado. Si no existe plantilla comparable, se ofrece una plantilla
inicial reducida, siempre sujeta a revisión. No existe progresión automática de
intensidad. La recuperación de 45 min, los porcentajes de sugerencia y el
límite de 10% son controles de producto y no prescripciones validadas.

Bibliografía de contexto:
- Galán-Rioja et al., Training Periodization, Intensity Distribution, and Volume
  in Trained Cyclists: A Systematic Review (2023), doi:10.1123/ijspp.2022-0302.
- Bosquet et al., Effects of tapering on performance: a meta-analysis (2007),
  doi:10.1249/mss.0b013e31806010e0.
- Effects of tapering on performance in endurance athletes: A systematic
  review and meta-analysis (2023), https://pmc.ncbi.nlm.nih.gov/articles/PMC10171681/.

La bibliografía respalda revisar periodización, dosis y puesta a punto, no los
límites discretos del software ni una distribución universal para todos los usuarios.
Quedan pendientes la biblioteca de sesiones, modalidades específicas, aprendizaje,
competición y validación prospectiva de respuesta.

Auditoría en producción:

    python manage.py audit_planning_review --username NOMBRE --consent-own-account

Sin red, sin modificación del calendario o consentimientos, sin exportar fechas
o filas privadas. Los volúmenes observados no acreditan calendario completo.
