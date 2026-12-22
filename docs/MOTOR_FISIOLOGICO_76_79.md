# Fases 76–79 · versión 0.32.1

## Potencia crítica y W′ experimental

La curva de mejores potencias observadas no constituye una serie de pruebas
máximas. Se añade un ajuste experimental trabajo-tiempo: W(t) = CP × t + W′.
Solo se admiten tres a cinco esfuerzos revisados en días diferentes, de 120 a
900 segundos, con al menos 300 segundos de diferencia entre extremos, un mismo
candidato de potencia y modalidad y un protocolo comparable declarado por el
titular. Un intervalo de 30 días es un límite de ingeniería, no una garantía de
estabilidad fisiológica. La ventana se extrae de los FIT autenticados del
propietario, no de vatios introducidos manualmente. No se puentean pausas,
huecos ni límites de sesión. Se verifican la temporización, el candidato, la
unicidad de la fecha y los solapamientos archivados cercanos.

Se comprueban parámetros positivos, descenso de potencia con duración,
residuo relativo máximo (5%), sensibilidad al modelo inverso del tiempo
y a quitar una prueba (5% CP y 20% W′). Estos límites son controles
conservadores del prototipo, no umbrales universales de validez. El intervalo
de sensibilidad no es un intervalo de confianza. Ni CP ni W′ actualizan el FTP
o se utilizan para prescribir. La identificación por metadatos no certifica
el origen de las muestras y la revisión del titular no sustituye validación
fisiológica. No se solicitan esfuerzos nuevos automáticamente.

Referencia metodológica: Leo et al., Power profiling and the power-duration
relationship in cycling: a narrative review, Eur J Appl Physiol (2022),
https://doi.org/10.1007/s00421-021-04833-y.
Vanhatalo et al. y revisión Interaction of Factors Determining Critical Power,
https://doi.org/10.1007/s40279-022-01805-w.

## FTP y umbrales

El informe muestra registros fechados existentes y su antigüedad (180 días,
convención anterior de la aplicación). Son declaraciones del usuario, distintas
de FTP/FC máxima del fichero, CP y umbrales metabólicos o ventilatorios medidos.
No se infiere FTP ni VT1/VT2 de mejores esfuerzos casuales. No se altera
ningún registro.

## Desacoplamiento y durabilidad

La revisión de una ventana estable de potencia y pulso ya existente (fase 36C)
se conserva. El cálculo es descriptivo, exige muestras emparejadas y revisión
de condiciones; no identifica VT1 ni produce clasificación de fatiga.

Para durabilidad, las parejas de la fase 36D pueden revisarse por titular con
el nuevo comando. Solo se admiten ventanas de 300/1200 segundos previamente
detectadas dentro de un prefijo de trabajo observado completo (primera banda
0–500 kJ, segunda banda desde 1500 kJ; bandas de ingeniería, no umbrales).
Trabajo observado excluye pausas y límites, se detiene ante un dato ausente.
El porcentaje de pérdida se calcula como 100 × (1 − potencia tardía / temprana).
El resultado describe el par revisado; no mide capacidad máxima, no presupone
masa histórica y no produce predicciones o ajustes de entrenamiento.

## Uso privado del administrador

El comando audit_physiology_load muestra referencias y disponibilidad, reutilizando la
caché v2 sin recalcular el historial. En la aplicación, Entrenador → Analizar mi
historial → Carga observada en FIT, se muestran las referencias y curvas de
90 días por candidato.

Las revisiones experimentales se ejecutan localmente con el entorno del
servicio de producción, solo con consentimiento de cuenta propia. El comando
no guarda resultados y no exporta las muestras. El JSON por stdin admite:

- kind: critical_power; power_candidate: alias P-…; protocol_reviewed: true;
  tests: lista de 3–5 objetos date (AAAA-MM-DD), session_offset_s, duration_s,
  maximal_protocol_completed y sensor_and_conditions_reviewed (ambas true).
- kind: durability; date, power_candidate, early_offset_s, late_offset_s,
  duration_s, efforts_comparable_reviewed, early_condition_reviewed y
  sensor_and_conditions_reviewed (las tres confirmaciones true).

No se debe rellenar una confirmación si se desconoce la respuesta. Las
coordenadas temporales de la pareja pueden consultarse con el comando
audit_archived_durability y las de una ventana estable con
audit_archived_field_windows. El comando de revisión:
    manage.py review_physiological_tests --username NOMBRE --consent-own-account
Para desacoplamiento se conserva review_archived_field_window.
No se requiere nueva descarga de Garmin ni migración de BD.

## Pendientes de validación individual

La disponibilidad de un cálculo y las pruebas sintéticas no certifican el
rendimiento fisiológico. Quedan por revisar pruebas máximas comparables,
identidad y calibración de sensores, referencias fechadas, y pares de esfuerzo
equivalentes. Para la carga longitudinal siguen pendientes la cobertura completa
del calendario y los resultados prospectivos.
