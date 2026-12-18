# Requisitos y criterios de aceptación
## Decisiones iniciales
20 socios, todos Garmin. Android Flutter. Raspberry Pi del propietario (modelo pendiente), Python/Django, PostgreSQL, código abierto previsto. Evitar suscripciones obligatorias. ChatGPT individual y no una API central de pago; verificar elegibilidad oficial de Free y Plus, sin usar credenciales de sesión de modo no autorizado.
## Fases
1. Validar autorización ChatGPT y Garmin usando cuentas de prueba y consentimiento; no capturar contraseñas de terceros. Validar revocación, expiración y ausencia de acceso cruzado.
2. Servidor y autenticación: perfiles separados, visibilidad mínima, TLS, backups con prueba de restauración y tokens con expiración antes de datos reales.
3. Actividades: descarga autorizada y FIT, deduplicación, historial trazable, unidades verificadas. No sustituir un dato ausente por una estimación silenciosa.
4. Análisis matemático: NP, IF, TSS, zonas, curvas, CTL/ATL/TSB y evolución, pruebas con vectores conocidos. Registrar el FTP histórico. Mostrar cobertura.
5. Conocimiento: fuentes abiertas/autorizadas, revisión humana, versión, DOI, extracción y búsqueda RAG. No transmitir documentos innecesarios. Evaluar recuperación de fuentes y veracidad.
6. Plan y entrenador: memoria privada, disponibilidad y objetivos individuales, supervisión del usuario, recomendaciones basadas en evidencias, restricciones seguras, nunca diagnóstico. Validar sesiones y permitir modificaciones antes de exportación. No publicar automáticamente sin consentimiento.
7. App y club: actividades, plan, chat y eventos; opt-in de asistencia, datos individuales privados; no publicar métricas de salud.
8. Piloto: probar 2 cuentas ficticias, después usuarios voluntarios con consentimiento y validación de entrenador cualificado. Probar rendimiento y recuperación ante fallos.
## Riesgos / límites
API personal Garmin orientada al uso propio; permiso multicliente no confirmado. Sign in with ChatGPT y consumo del plan dependen de elegibilidad; no está validado. Biblioteca inicial no revisada. No asumir que una Raspberry Pi puede procesar modelos de lenguaje; la inferencia sería externa si se autoriza. Aplicación experimental, no dispositivo médico.
