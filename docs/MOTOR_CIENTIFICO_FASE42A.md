# Fase 42A — Autorizaciones Garmin desde Android y preparación de instalación

Android v0.26.0+27. No añade migraciones ni modifica la lógica científica.
Integra en Mi cuenta → Conexión Garmin los permisos separados de fase 38D
(`garmin-preferences/`): sincronización automática y archivo FIT. Se consulta
el estado del servidor, no se presume autorización, cada cambio exige
confirmación y el error no se confunde con un permiso denegado. No se
habilitan nuevas autorizaciones si la conexión no está verificada; con
una credencial existente se permite retirar autorizaciones cuando no hay
operaciones pendientes. No se transmite la clave en estas solicitudes.
Manual actualizado y pruebas de interfaz de concesión/cancelación,
revocación, independencia y fallo de lectura.

- Ambas autorizaciones están desactivadas inicialmente y ligadas a una
  generación de conexión. Tras desconectar o renovar generación, revisar
  nuevamente las autorizaciones.
- La captura FIT es voluntaria, cifrada y afecta a nuevas descargas.
  La revocación no borra los archivos previos. No hay backfill automático.
  Los retos de potencia y pedaladas de fase 41 requieren un FIT archivado
  que cumpla las comprobaciones temporales y del canal correspondiente.
- La recuperación y el aprendizaje siguen requiriendo consentimientos
  separados y no activan decisiones automáticas.

## Instalación por etapas (no ejecutada)

1. Verificar CI Android y backend, y comprobar en Raspberry el checkout
   real, cambios locales, arquitectura, intérprete, espacio y estado de
   unidades. No confundir la copia de ensayo con la instalación activa.
   No mostrar variables de entorno, claves ni datos individuales.
2. Ensayo ARM en checkout separado, dependencias (incluido Pillow),
   migraciones en copia de BD y conjunto de pruebas. Confirmar recursos
   y compatibilidad de APK/firma; no desinstalar para resolver un conflicto.
3. Identificar las rutas privadas existentes y preparar una copia
   coherente, verificable, de la BD SQLite, medios y archivos privados.
   Custodia separada de claves FIT, recuperación, aprendizaje y bóveda:
   una copia de la BD por sí sola no recupera los archivos cifrados.
   Las restauraciones deben preservar anclas de consentimiento actuales
   y no reactivar autorizaciones revocadas. Conservar configuración y
   commit previos para recuperación ante fallo técnico, no como motor
   alternativo activo. Definir recuperación antes de modificar producción.
4. Detener disparadores anteriores Garmin y esperar fin de trabajos;
   detener API cuando proceda. Aplicar migraciones pendientes (0013–0017
   si aún no existen), instalar dependencias y comprobar Django. Revisar
   permisos y rutas de las unidades systemd antes de instalarlas.
5. Con el modo individual habilitado en configuración privada, preparar
   bóveda y claves mediante `prepare_garmin_individual --initialize`.
   No sustituir claves históricas ausentes. Migración supervisada del
   titular según fase 38D (`migrate_garmin_individual`), tras confirmar
   cuenta y verificar que el trabajador anterior está detenido. No
   activar recuperación, archivo, periodicidad ni aprendizaje por defecto.
   No ejecutar dos trabajadores Garmin simultáneamente.
6. Comprobar API, HTTPS, persistencia, servicio nuevo y copias, conexión
   titular y cuenta separada. Instalar APK compatible. Autorizar opciones
   voluntariamente y verificar una sincronización y un reto con actividad
   propia. Ampliar gradualmente al club solo tras validar aislamiento,
   operaciones simultáneas, custodia, restauración y límites Garmin.

## Pendientes conservados

- Fase 34: calendario diario verificado, calibración histórica,
  sensor exacto por actividad y comparación entre dispositivos; ventanas
  temporales excluidas no se reparan ni imputan.
- Fases 35–36: contexto de recuperación, repetición de protocolos
  comparables de potencia/pulso, durabilidad y calibración individual.
- Fase 37: consentimiento específico y observaciones prospectivas
  disponibles en la fecha de decisión, comparación con baselines,
  validación antes de cualquier aprendizaje real.
- Fase 38: migración real, sincronización multiusuario controlada,
  cuota y límites Garmin, restauración y gestión de cuentas eliminadas;
  backfill FIT separado y autorizado.
- Fases 39–41: validación funcional de Android y de retos reales
  tras instalar. No confundir registros ausentes con resultado cero.

La instalación no equivale a validación fisiológica. No se modifica la
Raspberry ni se inicia captura o aprendizaje desde esta fase.
