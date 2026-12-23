# Fase 38D — recuperación y archivo individual, periodicidad y migración supervisada

Continúa deshabilitado el modo individual en producción. No se ha modificado
la aplicación Android, base de datos real, servicios ni claves reales. No
hay nuevas migraciones.

## Autorizaciones
- GET/POST /api/garmin-preferences/ (HTTPS, token vigente). POST:
  {"scope":"periodic"|"series","enabled":true|false,"confirm":true}.
  Cada opción exige confirmación propia. Estado firmado HMAC, ligado a
  propietario y generación de conexión, independiente de las filas de BD.
  Por defecto ambas son false. Desconectar o cambiar la generación las
  desactiva; un nuevo registro requiere nueva autorización.
- GET/POST/DELETE /api/garmin-recovery/. POST:
  {"consent":true,"own_account":true}; DELETE: {"confirm":true}.
  Recuperación mantiene consentimiento, clave de cifrado y ancla externa
  existentes. La vinculación individual incluye generación; no se transfiere
  consentimiento anterior automáticamente. Se verifica antes de cada una
  de las tres peticiones y antes de persistir; revocar invalida copia y
  ancla. Los valores se devuelven únicamente al titular autenticado;
  conservan las limitaciones científicas 35A–C (no diagnóstico, no
  decisión automática, no comparación de contexto sin revisión).
- El worker autentica solo la clave individual de su propietario, sin
  consultar la configuración anterior. Con GARMIN_RECOVERY_ENABLED=1 y
  consentimiento válido, recoge los últimos 28 días cerrados de sueño,
  VFC nocturna y frecuencia cardiaca en reposo. Una captura corriente no
  vuelve a solicitarse durante ese día. Fallo de recuperación no impide
  importar actividades. Las fuentes fallidas quedan explícitas.
- Con autorización de series, archiva las nuevas descargas/actividades
  enlazadas mediante el cifrado FIT existente; no guarda GPS ni
  identificadores de dispositivos en claro. No vuelve a descargar
  automáticamente las actividades existentes sin series (backfill
  histórico separado pendiente). La revocación impide futuras capturas,
  no elimina archivos ya autorizados; durante una escritura puede ser
  necesario reintentar la revocación. Desconexión impide nuevas capturas.
- Las preferencias no reemplazan el consentimiento de aprendizaje 37C,
  ni activan adaptación automática. La recuperación invalidada sigue
  cifrada hasta revocación expresa. No se afirma borrado de copias.

## Periodicidad
La unidad de trabajador añade --enqueue-due: como máximo una solicitud
reciente (ventana de 14 días) por cuenta opt-in por hora desde su última
solicitud programada. Sin red en la fase de planificación. El worker
verifica de nuevo preferencia y credencial antes de cada petición y durante
el progreso. El mismo mecanismo de turnos, deduplicación, cancelación y
timeout cooperativo se aplica. Una solicitud parcial se puede reintentar;
un fallo de red no produce un bucle inmediato. El timer sigue sin instalar.
No se garantiza una actualización exacta a la hora ni cuota Garmin real.

## Preparación y migración (NO ejecutar en producción hasta fase de instalación)
- Variables comunes, modo individual, rutas absolutas privadas separadas
  (directorio de bóveda, fichero maestro externo), DEBUG=0.
- prepare_garmin_individual --initialize crea claves privadas ausentes y
  valida las ya existentes. No reemplaza una clave ausente si hay archivos
  o evidencias existentes asociados. No muestra claves, no da consentimiento.
- Con el trabajador y timer/path antiguos efectivamente detenidos y el
  titular local confirmado: migrate_garmin_individual USUARIO
  --consent-own-account --legacy-worker-stopped. La opción de detención es
  una afirmación del operador; el comando no inspecciona systemd. Lee
  únicamente la configuración antigua privada, exige coincidencia del
  nombre local, valida la clave contra Garmin antes de guardarla cifrada
  y no elimina el fichero antiguo. Repetir con la misma clave no cambia
  generación. Una conexión distinta existente bloquea la migración.
- Si una cuenta ya tiene historial Garmin y se intenta conectar una clave
  diferente (o tras desconectar), se exige same_account_confirmed=true
  además de own_account_confirmed=true. Es declaración expresa, NO prueba
  de identidad del proveedor. No deducimos identidad de un JWT no verificado
  ni garantizamos detectar tokens distintos para una misma cuenta real.
  El riesgo de mezclar historiales por una declaración incorrecta sigue
  pendiente para cuentas reales. El mismo token exacto no puede asociarse
  a dos cuentas individuales.
- La recuperación anterior no se migra automáticamente; revocar la
  autorización anterior y volver a conceder si el titular lo desea.
  Las series FIT ya archivadas permanecen legibles con su clave histórica.
  Tras comprobar la migración, decidir política de custodia y retirada del
  fichero antiguo; no dejar ambos trabajadores activos.

## Pruebas y límites
Pruebas simuladas: periodicidad y revocación, FIT cifrado solo con permiso,
tres fuentes de recuperación 28/28, revocación entre llamadas, vinculación
a generación, migración idempotente y preparación sin reemplazo de claves.
No hacen peticiones Garmin reales. Falta ensayo ARM 38C si no se ha
comunicado el resultado, y ensayo de migración/recuperación real, límites
de proveedor, custodia, restauración conjunta y limpieza de credenciales
de cuentas eliminadas antes de activar la función. También sigue pendiente
la validación científica histórica/prospectiva. Tras comprobación 38D se
puede avanzar al diseño Android sin activar la integración en producción.
