# Fase 38A — almacén individual de credenciales Garmin

## Alcance
Servicio interno, deshabilitado por defecto, sin rutas HTTP ni acceso desde
la interfaz, sin cambiar el sincronizador existente. No solicita ninguna
clave real en las pruebas. No altera el motor de entrenamiento.

- Cada cuenta activa no administrativa tiene una entrada cifrada AES-256-GCM;
  el identificador de cuenta se autentica como dato asociado y se comprueba
  además la fecha de creación de la cuenta. No se guarda la clave Garmin en
  modelos Django, serializadores, respuestas ni registros de aplicación.
- Configurar explícitamente un directorio privado absoluto ya existente
  (0700) y un fichero de clave aleatoria de 32 bytes (0600, fuera del
  directorio de credenciales). No se crea una clave automáticamente si falta.
  Variables: DJANGO_GARMIN_INDIVIDUAL_ENABLED, DJANGO_GARMIN_INDIVIDUAL_ROOT,
  DJANGO_GARMIN_INDIVIDUAL_KEY_FILE. DEBUG debe estar desactivado.
- Registro/reemplazo con confirmación expresa de titularidad y comprobación
  de autenticación usando el cliente PersonalAPI existente. Una clave
  rechazada o un fallo temporal no destruye una conexión anterior.
- El estado solo contiene metadatos de conexión: verified, verification_due,
  rejected, retry, not_connected. verified significa autenticación exitosa
  en las últimas 24 horas, no garantía futura. Tras 24 horas se ofrece
  reverificar, sin volver a pedir clave por defecto. Un rechazo 401/403
  del endpoint de autenticación permite volver a introducirla; error de
  red/429/5xx no implica clave inválida.
- Exclusión por cuenta y bloqueo global del registro para impedir que el
  mismo token exacto quede asociado a dos cuentas. No identifica dos tokens
  diferentes emitidos para una misma cuenta Garmin. La clave heredada del
  trabajador existente no está inventariada en este almacén.
- Desconectar exige confirmación y borra la entrada activa; no revoca la
  clave ante Garmin, no borra actividades ni garantiza borrado de copias.
  La BD por sí sola no contiene credenciales que pueda restaurar.
- Cifrado con clave externa en el mismo servidor: no protege frente al
  compromiso del proceso o de ambos almacenamientos. Copias de la bóveda,
  rotación, protección por identidad del proveedor, reconciliación de
  cuentas eliminadas, política de restauración y custodia deben revisarse
  antes de activar en producción. Una restauración conjunta puede reactivar
  una clave antigua; no se afirma protección frente a ese escenario.

## Prueba
Ejecutar únicamente en checkout de ensayo:
`DJANGO_DEBUG=1 python manage.py test training.test_garmin_credentials -v 2`.
Todas las autenticaciones del proveedor son simuladas y los ficheros son
temporales privados. Django usa una base de pruebas SQLite en memoria.
Incluye ciclo de 20 cuentas, sustitución fallida, cifrado, corrupción,
permisos, aislamiento, expiración y desconexión. No es una prueba de
capacidad de sincronización de 20 Garmin reales.

## Siguiente
Fase 38B: autorización HTTP del propietario, limitar intentos y desacoplar
comprobación/red de la petición, vincular la cola individual y evitar
cualquier fallback a la clave heredada para otro usuario. Probar migración
de la única clave existente sin mostrarla, distinguir identidad del
proveedor si está disponible y separar consentimientos de recuperación y
aprendizaje. Verificar borrado de cuentas, copias, revocación y TLS.
Fase 38C: ensayo integrado ARM con 20 usuarios simulados, carga de
sincronización y despliegue supervisado. Después, rediseño Android,
perfil (foto y apodo), Garmin (sin campo visible mientras verificada),
desafíos voluntarios del club y consulta de resultados compartidos.
Siguen pendientes las comprobaciones de calendario, sensores, calibración,
durabilidad, validación fisiológica y piloto prospectivo real de 37A-C.
