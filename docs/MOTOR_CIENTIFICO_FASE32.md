# Fase 32A — revisión del planificador científico
Rama de integración, motor v0.28.0, planificador nativo v0.8.0 sin modificaciones. No producción ni sustitución del servicio desplegado.

## Integrado
- POST /api/local-coach/ con cuerpo exacto {"action":"review_plan"}. Ejecuta plan_native con snapshot ORM del titular autenticado, disponibilidad declarada, descansos, competiciones con prioridad real, entrenamientos existentes de próxima semana y sensaciones del día. Se amplía la proyección ORM de competiciones con ID y prioridad. Sin cambios de BD.
- Devuelve 26 semanas conceptuales de enfoque y bloqueos traducidos. No infiere duración de competición, confirmación de días completos o descanso, estado de síntomas, calibración, identidad de sensor, estabilidad de carga ni revisión de esfuerzo. No admite attestaciones del cliente ni genera sesiones, objetivos, volúmenes o presupuestos. Error de datos bloquea sin exponer excepciones privadas. Una salida inesperada no bloqueada se rechaza.
- Entrenador Android: botón Revisar planificación y esquema desplegable. Se restaura presentación del perfil incompleto detectada por CI #65 (backend correcto, fallo en session_test.dart). Se actualiza manual. Sin guardado, exportación desde entrenador ni motor anterior alternativo.
- 111 pruebas Django superadas localmente, incluyendo aislamiento de competiciones, sesiones, sensaciones, bloqueo de flags del cliente y contexto inválido. CI Android pendiente para este cambio; no APK instalada.

## Pendientes conservados
Continúan todos los requisitos de MOTOR_CIENTIFICO_FASE31.md. En particular, fase 25 (calibración y temporización histórica), campos reales de sueño/VFC/FC reposo, consentimiento y vinculación Garmin, verificación diaria de historial/calendario y revisión humana; después conectar adaptación, recuperación, archivo, aprendizaje, evaluación prospectiva y preflight. El esquema conceptual NO equivale a un plan de entrenamiento ni autoriza prescripción. Revisar rutas históricas y compatibilidad antes del despliegue. Pruebas ARM y piloto supervisado, seguridad, copias, carga multiusuario y validación de APK permanecen pendientes.
