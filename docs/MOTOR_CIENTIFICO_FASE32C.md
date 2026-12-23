# Fase 32C — referencia prospectiva y adaptación semanal
Rama de integración. Motor v0.28.0 y módulo cycling_adaptive v0.5.0 copiado sin modificaciones. Sin generador previo ni fallback.

## Referencia privada del calendario
- Migración 0010: ScientificPlanBaseline, pertenencia al usuario, fecha de captura del servidor anterior a la semana, contenido mínimo (ID estable de sesión, fecha, título, minutos, disponibilidad semanal), huella y fecha de creación. Un único registro por cuenta y semana; no hay edición ni reconstrucción retrospectiva por API. Inalterable por la interfaz, no almacenamiento firmado externo ni protección contra administrador de BD. Cascada al eliminar cuenta. El calendario Workouts no cambia.
- Acciones autenticadas prepare_baseline/confirm_baseline: muestra las sesiones existentes de próxima semana, requiere confirmación explícita y ticket de 15 min asociado a cuenta, día e inputs actuales. Datos modificados, duplicado o semana iniciada invalidan el ticket. Sin creación, edición o exportación de entrenamientos. No se archivan como ejecutados los borradores todavía no aceptados.
- No se permite más de una referencia por semana; usar la primera revisión prospectiva como comparación. No se ofrece edición posterior ni una función de borrado individual del archivo; política de retención/exportación y borrado integral pendiente de revisión antes de producción.

## Adaptación
- prepare_adaptation/preview_adaptation funcionan solo con referencia de la última semana calendario cerrada capturada antes de su comienzo. No se reinterpretan sesiones editables como plan original; sin referencia, bloquea y recomienda revisión inicial.
- Ticket vinculado a contexto actual, archivo, calendario y actividades. El titular revisa días, sensaciones, cargas y decide resultados y enlaces de actividades propias explícitamente. Se permiten enlaces múltiples sin duplicar, no se presume cumplimiento a partir de fecha. Declaraciones no son datos independientemente verificados.
- replan_native devuelve comparación de duración y resultados, actividades sin enlace y techo de no progresión, incluso si hay bloqueos. Puede devolver borrador suave de próxima semana en modo mantener/reducir solo si cumple las guardas. No se reconducen sesiones omitidas mediante aumento de volumen; nada se guarda en el calendario ni se prescriben objetivos. Nunca muestra métricas de calibración histórica no verificadas, zonas, TSS, HRV ni predicción de rendimiento.
- Android: archivo de referencia y adaptación con resultados por sesión y diálogo de enlaces explícitos múltiples; cuatro controles de revisión adicionales; decisión mantener o reducir con límite explícito. No activar guardado automático, ni envío FIT.
- Este archivo es referencia local de fechas y minutos, no el archivo prospectivo completo de fases 26–30. Todavía no integra aceptación y publicación de borradores científicos a Workouts, historial de revisiones durante semana ni adaptación diaria.

## Validación
CI #68 de 32B correcto en backend y Android, incluida APK de depuración. Para esta fase, ejecutar tests backend, migración y CI Android de nuevo. No queda validación física en móvil/Raspberry.
Conservar toda la lista pendiente de fases 25, 30, 31, 32A y 32B: calibración y temporización histórica, Garmin sueño/VFC/FC reposo, consentimiento, archivo prospectivo íntegro, seguridad, retención, aprendizaje, piloto, ARM y autorización antes de producción.

- Resultado local de 32C: 126/126 pruebas Django correctas, check sin incidencias y makemigrations sin cambios adicionales; las nuevas pruebas Flutter quedan pendientes de CI.
