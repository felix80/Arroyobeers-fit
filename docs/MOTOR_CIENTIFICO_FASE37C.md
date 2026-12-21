# Fase 37C — permiso revocable y captura persistente (aún desactivada)

Migración 0015: ScientificLearningConsent (titular, generación, ámbito
específico, fecha de concesión). Gateway interno training.learning_consent,
sin URL, vista, UI ni tarea automática. Deshabilitado por defecto incluso
en producción; solo un futuro backend autenticado puede invocar grant con
consentimiento separado. La autorización de Garmin o el acceso a la app
no conceden este permiso. Exclusión de demo, superusuarios y cuentas
inactivas. No registra consentimiento real en esta entrega.

Requiere dos rutas absolutas privadas, no anidadas, configuradas por
operador: DJANGO_SCIENTIFIC_LEARNING_ARCHIVE_ROOT y
DJANGO_SCIENTIFIC_LEARNING_ANCHOR_ROOT. Clave de generación aleatoria
y recibo de cabeza almacenados en fichero 0600 fuera de la BD cifrada;
carpetas 0700, bloqueo por titular. Comprobación estricta cuenta/fila/
generación/cabeza antes de cada operación. Si la escritura del recibo
falla tras el commit de archivo, el siguiente acceso queda bloqueado:
no se reconcilia ni se regenera la clave automáticamente. Raíces
separadas no equivalen a custodia independiente contra compromiso del
host; queda pendiente la política real de respaldo/anclaje externo.

Revocación explícita: retira de forma durable el fichero de autorización
y clave activa antes de borrar fila. Restaurar solo una copia de la BD
no reactiva el permiso. Reconsentir genera otra clave y archivo vacío.
El archivo cifrado revocado puede permanecer en disco y en backups, no
se afirma borrado físico ni criptográfico global (posibles copias de
clave, cachés y backups). Pendientes política de retención y borrado
integral, revocación por cuenta desactivada/eliminada, integración de
baja de usuario y gestión de custodia. No exponer gateway en producción
hasta resolverlos.

Captura duración únicamente con revisión explícita del calendario;
descanso no inferido. Recuperación requiere además snapshot autorizado
actual de Garmin; se guardan candidatos sin revisar, sin valores en el
informe, no habilitan un resultado de aprendizaje. Sin rutas de
predicción real ni publicación en entrenador. Nada de lo anterior
actualiza entrenamientos, umbrales o modelos reales.

`trial_learning_consent --synthetic-only` ejecuta migraciones únicamente
en SQLite temporal 0600, con configuración separada, crea dos usuarios
ficticios, registra y reabre captura, comprueba duplicados, separación
de permisos, revocación/clave, restauración de fila bloqueada y nueva
generación. Limpia directorio de ensayo. No accede a Garmin, ni concede
consentimiento al usuario real, ni modifica su base de datos. El comando
no debe ejecutarse como servicio.

Fase 37B confirmada experimentalmente en Raspberry con datos ficticios.
Siguiente: integración autenticada, vinculación individual Garmin y
pruebas multiusuario (incluida custodia, restauración y borrado), y
después rediseño visual. Validación prospectiva/eficacia sigue pendiente.
