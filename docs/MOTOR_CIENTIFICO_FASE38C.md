# Fase 38C — reparto de carga, desconexión cooperativa y ensayo multiusuario

Modo individual sigue deshabilitado. No se toca el servidor ni se habilita
el temporizador. No hay migraciones ni modificación del motor científico.

## Reparto
El importador existente admite frecuencia configurable de progreso (por
defecto sigue siendo 5, sin cambiar llamadas antiguas). En modo individual
cada turno admite hasta 25 descargas y 300 segundos de trabajo cooperativo.
Si se alcanza un límite y hubo importaciones/enlaces sin descartes, se vuelve
a la cola al final. No se conservan offsets de páginas mutables: se vuelve a
enumerar, se consultan IDs existentes y no se descargan otra vez. Se tolera
así que el listado cambie entre turnos, aunque no hay snapshot consistente del
proveedor. Si no se avanza, hay un FIT descartado, un error o un proceso
interrumpido, se marca parcial y se requiere reintento; evita bucles sin
progreso. Los contadores del estado corresponden al último turno, no al
número acumulado único del historial. La base de datos conserva lo ya
importado. El plazo de la cola de historial es 24h; verificación 1h.

## Desconexión
DELETE puede responder 202 disconnect_pending incluso durante una operación.
Marca durable y privada ligada al propietario, no se acepta trabajo nuevo.
Antes/después de llamadas de listado/descarga y en el progreso, el trabajador
comprueba la marca; en el punto seguro elimina solicitud y credencial activa.
También se liquida una marca abandonada antes de iniciar otro trabajo; un
fallo antes del borrado mantiene la marca. Se distingue desconexión solicitada
de completada. No se interrumpe por la fuerza una petición en curso, no se
deshace una transacción ya iniciada y no se promete borrado de copias ni
revocación Garmin. Persisten pendientes de custodia, restauración conjunta
y limpieza de cuentas inactivas/eliminadas.

## Ensayo aislado
`python manage.py trial_garmin_individual --synthetic-only` usa un proceso
separado con SQLite temporal en disco, 20 cuentas, 40 FIT sintéticos por
cuenta, 120 registros por FIT, autenticación/listado/descarga simulados.
El primer turno de cada usuario importa 25, el segundo 15, luego se repite
el historial completo sin descargar otra vez. Prueba reapertura SQLite,
aislamiento, desconexión y elimina directorio temporal. Informa tiempos
reales del proceso local, arquitectura, RSS pico y tamaños. No mide la
latencia de Garmin, su cuota real, ni carga de Gunicorn/Android concurrente.
No se afirma capacidad productiva por un ensayo de 800 FIT pequeños.

## Temporizador
Se añaden unidades systemd para el futuro trabajador de cola: hasta 3
solicitudes por ejecución, siguiente activación tras 1 minuto de inactividad,
timeout de servicio de 20 minutos como último límite. Son plantillas sin
instalar ni arrancar. Debe mantenerse deshabilitado mientras se usa el
trabajador anterior. Antes de activar, revisar las variables comunes en
server.env, custodia, permisos, TLS y el apagado del temporizador/path
heredado. El temporizador no genera nuevas solicitudes de sincronización
periódica; solo ejecuta las ya encoladas.

## Pendientes antes de despliegue (38D)
Migración supervisada de la clave existente, identidad de proveedor y
separación de cuentas, programación periódica del reciente historial, FIT
cifrado y recuperación Garmin con consentimiento independiente por cuenta.
Evaluar Raspberry real con el ensayo de esta fase. Mantener registrados
los puntos científicos pendientes de 34–37. No se habilita el aprendizaje
prospectivo ni las decisiones automáticas. Rediseño 39 y siguientes después.
