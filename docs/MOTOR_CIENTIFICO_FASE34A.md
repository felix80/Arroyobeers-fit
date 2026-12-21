# Fase 34A — recuperación de la auditoría histórica aplazada

El servidor v0.28.0 fase 33D está instalado; no se modifica producción con este cambio. Se incorpora el diagnóstico nativo fase 25 al entorno de ensayo para ejecutar el análisis de 90 fechas cerradas con la cuenta personal ya configurada. No es un motor alternativo.

- Paquetes nativos originales de auditoría, observación, validación de campo y longitudinal, sin modificaciones.
- Comando local `audit_garmin_calibration`: consentimiento explícito, entorno no DEBUG, usuario configurado activo no privilegiado, mismo cliente personal y lock que sincronización. No HTTP desde usuarios de la app; lee FIT en memoria, resultado agregado, fechas de configuraciones y datos privados sin exportar; no modifica BD ni planes, no consulta salud. Si la enumeración es incompleta, interpretar el resultado como parcial.
- Referencias introducidas por titular son hipótesis para comparación sobre idénticas muestras; no prueban calibración histórica ni umbrales fisiológicos. No reparar automáticamente temporización ni atribuir sensores a partir de candidatos.
- Pruebas de consentimiento, vinculación y enmascaramiento de excepciones. Validación CI pendiente en el momento de preparar el cambio; regresión anterior 155/155 en Raspberry. No se ha ejecutado consulta real en el entorno de desarrollo.

## Pendientes conservados
Auditoría real fase 25 y revisión de calibraciones, carga histórica, cobertura y comparabilidad; validación y autorización separada de sueño/VFC/FC reposo; anclajes y restauración en Raspberry, retención y borrado; benchmark ARM con FIT representativos y 20 perfiles; conexión segura multiusuario; piloto prospectivo preregistrado y evaluación de eficacia/aprendizaje; RAG/LLM local y prescripción numérica/nutricional no activados ni validados. El servidor actual sigue exclusivamente con el motor científico.
