# Fases 80–87 · versión 0.33.0

## Observaciones individuales
- 80: sueño comunicado por Garmin. Una noche con ventana sin confirmar puede
  aparecer como observación del proveedor, pero no entra en comparaciones.
- 81: VFC nocturna comunicada, sin convertirla en RMSSD calculado de forma
  independiente. Se conserva solo la indicación categórica reconocida del
  proveedor en la misma copia cifrada autorizada.
- 82: FC de reposo explícitamente comunicada; no se sustituye por mínima ni media.
- 83: cuatro sensaciones ordinales propias, sin suma ni puntuación universal.
- 84: dos ventanas disjuntas, 7 y 21 fechas cerradas. Para comparar, al menos 5/7
  y 14/21 muestras y última fecha disponible. Para Garmin se exige la revisión
  explícita de comparabilidad por el propietario; los datos continúan siendo de
  un esquema candidato. Mediana, MAD e intervalo central descriptivos en las
  magnitudes continuas; medianas separadas en el autoinforme ordinal.
- 85: contexto de revisión: cambios de sueño, FC, VFC y sensaciones, junto con
  duración registrada y sesiones de hoy. La dirección no demuestra fatiga,
  recuperación ni causalidad; ningún indicador eleva automáticamente la carga.
  Dos medianas ordinales que bajan al menos un punto orientan la sugerencia de
  descarga semanal (criterio prudencial del software, no umbral científicamente
  validado). La comparación no cambia ni guarda entrenamiento.

## Interrupción y vuelta supervisada
86–87: estado privado explícito por titular, sin almacenar motivos médicos ni
detalles de salud. La pausa bloquea nuevos borradores y adaptaciones del motor,
no modifica las sesiones existentes ni el calendario manual. El inicio de
vuelta exige límites explícitos revisados de minutos por semana y por sesión.
Solo se ofrecen borradores suaves que respeten esos límites y una semana sin
otras sesiones o competiciones previstas. No se propone progresión durante la
vuelta. Para finalizar la revisión debe constar al menos una actividad del
propietario en una fecha cerrada desde la vuelta, además de revisión explícita
de la respuesta y condiciones. Esto acredita exclusivamente la declaración del
titular y la presencia de una actividad, no una recuperación médica ni una
prueba de esfuerzo. No se presume descanso, enfermedad o lesión por ausencia
de FIT. Se puede volver a pausar. Los tickets de revisión y las ofertas se
vinculan a la revisión del estado; no se guardan automáticamente cambios.
La adaptación diaria queda en revisión manual de calendario durante pausa y
vuelta. Las revisiones completadas quedan en el historial privado de la cuenta.

No se prescriben plazos de recuperación tras una condición médica. El proceso
deportivo debe respetar las indicaciones profesionales y la evaluación de
síntomas y restricciones. No se solicita entrenamiento para completar un
registro ni se infiere autorización médica a partir de una actividad.

Referencias de método:
- Buchheit, Monitoring training status with HR measures (2014),
  https://doi.org/10.3389/fphys.2014.00073
- Saw, Main, Gastin, Monitoring the athlete training response: subjective
  self-reported measures (2016), https://pubmed.ncbi.nlm.nih.gov/26423706/
- IOC, Acute respiratory illness in athletes, part 1 (2022),
  https://bjsm.bmj.com/content/56/19/1067

Controles de cobertura y revisión son convenciones conservadoras de ingeniería,
no criterios diagnósticos ni sustituto de validación individual/prospectiva.

## Despliegue
Migración aditiva 0020_traininginterruption. No reescribe FIT, actividades,
consentimientos, caché ni sesiones. Copia de seguridad antes de migrar. 
En producción ejecutar manage.py audit_recovery_review --username NOMBRE
--consent-own-account en el entorno privado del servicio. Devuelve únicamente
disponibilidad, coberturas y garantías de no decisión; no consulta Garmin, no
cambia consentimiento y no exporta valores de salud. Que no exista copia
actual es un estado permitido. La vista de comparación usa la autorización
existente y una revisión contextual puntual, nunca los datos de otro usuario.
