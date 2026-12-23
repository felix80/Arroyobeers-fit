# Fase 31 — sustitución incremental del entrenador local
Base de aplicación develop/v0.22.0, núcleo científico v0.28.0 (fase 30). Rama de integración, no despliegue. El motor local anterior deja de generar sesiones en /api/local-coach/. No hay fallback ni dos motores activos. Se conservan cuentas, actividades, planes, exportación manual FIT, integración Garmin actual y BD; no hay migración de esquema.

## Primera integración
Se copian sin modificaciones los paquetes cycling_engine, cycling_analysis y garmin_bridge de v0.28.0. El endpoint autenticado obtiene el historial del titular desde el ORM, no acepta ID de usuario ni snapshot del cliente. El nuevo informe muestra duración observada y recuentos de muestras de 7/30/90 días cerrados, fuera del día abierto; no confunde muestras con segundos, ausencias con descanso ni usa calibraciones pendientes como datos verificados. No se exponen TSS/zonas derivadas antes de revisar calibración. Los datos incompatibles bloquean el informe. El antiguo cliente puede solicitar análisis pero no guardar propuestas. La interfaz Entrenador reemplaza el flujo de generación/guardado con análisis solo lectura. Se conserva temporalmente la API histórica de contexto/importación manual y sus utilidades, que no son un motor de generación ni un fallback; revisar y retirar lo que no se use antes de producción. No se borra el historial ni se toca el servidor.

## Pendientes que no se han cancelado
- Auditoría real de fase 25: verificar FTP y FC históricos, sensores, temporización de actividades y cobertura de datos; conservar resultados en expediente privado.
- Integrar resto del núcleo (planificador, adaptación, recuperación, archivo, aprendizaje individual, protocolo prospectivo y preflight de modo sombra) tras adaptar los contratos y la revisión de calendario, sensores y contexto. La rama de fase 31 no los ejecuta; no presume que los resúmenes guardados contienen FIT completos.
- Recuperación Garmin real de sueño, VFC y FC reposo con fechas y comparabilidad; sincronización segura autenticada, vinculación de cuentas, consentimiento revocable y gestión de claves.
- Benchmark ARM y carga representativa, un worker con cuotas/reintentos, reloj y anclajes independientes, copias, recuperación, retención y borrado integral.
- Aprobar protocolo prospectivo, consentimiento por ciclista, evidencias firmadas y autorización de modo sombra; ejecutar piloto y evaluar su precisión antes de permitir automatismos.
- No implementados: RAG/LLM local, fine-tuning, nutrición prescriptiva, automatización de workouts FIT y entrenador autónomo.
- CI Android y verificación de APK, pruebas físicas en móvil y entorno aislado Raspberry; no desplegar en producción sin aprobación.

El desarrollo científico acumulado queda respaldado por la entrega v0.28.0; los resultados personales y los puntos específicos de calibración se mantienen en el expediente privado, no en este repositorio público.
