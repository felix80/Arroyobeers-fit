# Fase 38B — API y trabajador de sincronización individual

La función continúa desactivada por defecto (DJANGO_GARMIN_INDIVIDUAL_ENABLED=0).
No hay cambio de esquemas ni de Android ni instalación de servicios en esta fase.

## Contrato de la API
Solo modo individual, DEBUG=0, HTTPS visto por Django y token de sesión
vigente. No acepta identificadores de otros propietarios ni parámetros en
URL. No se devuelven credenciales ni datos de solicitudes cifradas.
- GET /api/garmin-connection/: estado de conexión, campo visible o no,
  último chequeo y estado de la última operación individual.
- POST /api/garmin-connection/: JSON con operation=connect, api_key y
  own_account_confirmed=true; o únicamente operation=recheck.
  Devuelve 202 cuando la solicitud queda en cola, no cuando Garmin valida.
- DELETE /api/garmin-connection/: JSON confirm=true. Cancela solicitud
  pendiente y elimina la credencial activa. Una operación en curso devuelve
  409: el usuario debe reintentar al finalizar. No se afirma revocación
  inmediata, borrado de copias ni revocación en Garmin.
- GET/POST /api/garmin-history/: con modo individual usa exclusivamente
  su propia conexión y cola. POST vacío encola historial completo.
  Sin modo individual conserva la implementación anterior.

No se establece una identidad Garmin verificada independiente del token.
Es imprescindible confirmar titularidad y no asociar otro historial a una
cuenta local existente hasta revisar la identidad del proveedor.

## Worker
`python manage.py sync_garmin_individual --max-jobs 3` procesa solicitudes
pendientes en serie (1–20 por invocación). El candidato de conexión está
cifrado en disco únicamente mientras espera; se elimina de la entrada activa
antes de hacer la petición de autenticación. Si el proceso cae, no se reenvía
automáticamente; se marca parcial y se requiere reintento. El fichero de
trabajo está ligado a la cuenta y a la generación de credencial vigente.
Estado y contadores seguros, sin valores de salud. La cola excluye carreras
por usuario y por trabajador; el estado puede consultarse sin esperar la red.
Pendientes caducan a la hora en el trabajador, no por ejecución autónoma.
Throttle de API por cuenta y separación mínima de 30 segundos entre
solicitudes consecutivas de verificación; revisar límites globales y
multi-proceso al desplegar.

El historial reutiliza el importador y deduplicador existentes. El lote tiene
un límite cooperativo de 300 segundos, comprobado antes y después de llamadas
de red y durante el progreso; no es un timeout absoluto del proceso. Un lote
parcial conserva lo importado, y un reintento vuelve a enumerar (sin duplicar).
No hay checkpoints persistentes de paginación ni programación automática aún.
El límite de páginas de seguridad del importador sigue vigente.
No se descarga recuperación ni se archivan series FIT de manera automática
en este worker. Son ámbitos separados: deberán incorporarse con su
consentimiento y vinculación propia, no mediante la clave heredada.

El comando antiguo rechaza ejecución cuando el modo individual está activo;
la recuperación anterior también se bloquea en ese modo. Con el modo apagado
no se cambia la sincronización de producción. Para un despliegue eventual
hay que asegurar que todos los servicios usen la misma configuración,
detener los temporizadores antiguos antes del cambio, migrar la conexión
existente de forma supervisada y validar TLS, temporizador nuevo, aislamiento,
restauración y borrado. No se ha configurado nada en producción.

## Pruebas
`DJANGO_DEBUG=1 python manage.py test training.test_garmin_individual training.test_garmin_credentials -v 2`
usa únicamente BD de prueba y ficheros temporales, con autenticación y
transporte Garmin simulados. Ejercita el importador real con FIT sintético,
dos cuentas, IDs coincidentes, deduplicación, denegación de fallback,
reintentos, cancelación, expiración e invalidación por generación.
No hace solicitudes reales ni mide rendimiento Garmin real.

## Pendientes
38C: ensayo multiusuario y carga ARM; revisar equidad, reanudación, revocación
durante sincronización y custodia. Migración real e integración de recuperación
y archivo FIT con consentimiento separado antes de habilitar la función.
Fases 39–42: rediseño, foto/apodo, retos voluntarios e instalación.
No modifica decisiones de entrenamiento ni valida fisiología, calendario,
sensores, durabilidad o aprendizaje prospectivo.
