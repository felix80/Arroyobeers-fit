# Mantenimiento local de Arroyobeers-fit (v0.14.0)

No se publica una interfaz de administración en Internet. El administrador
opera por SSH/ConnectBot con su cuenta Linux. No hay migraciones nuevas. Los comandos de mantenimiento privado requieren
la configuración de producción original; conservar server.env y
garmin-personal.json fuera de Git y nunca compartir credenciales.

## Copias automáticas

```bash
cd ~/arroyobeers-fit/backend
source .venv/bin/activate
set -a
. ~/.config/arroyobeers-fit/server.env
set +a
python manage.py backup_database
python manage.py ops_report
```

Usa SQLite Online Backup (https://www.sqlite.org/backup.html), verifica integridad
y claves foráneas, y publica un único archivo privado de forma atómica.
Puede ejecutarse con la API y Garmin en marcha. Conserva únicamente la última copia automática verificada en ~/backups-arroyobeers/automatic (0700).
No borra archivos manuales, ni los de restauración de emergencia.
No es una copia de otros archivos de configuración: no incluye claves Garmin,
DuckDNS, Caddy ni la clave secreta de Django. Sí contiene los datos privados
de la base de datos (incluidas las credenciales de sesión vigentes).
No está cifrada y no protege ante daño de la microSD, robo o incendio.
Antes de invitar al club, guardar una copia cifrada en otro dispositivo,
proteger y respaldar las configuraciones secretas por separado y probar la
recuperación fuera de la Raspberry. No subir copias a GitHub.
Revisar el espacio de disco periódicamente; si una copia falla, no se purgan
las antiguas. La eliminación de copias automáticas anteriores ocurre solo
después de validar y publicar la nueva. Hace falta espacio temporal para dos
copias; un fallo de disco durante la purga puede dejar más de una. No se
borran copias manuales ni de emergencia, que requieren revisión separada.

Instalación del servicio del usuario felix (03:30 hora local con hasta cinco
minutos de retardo; si la Pi estuvo apagada, se recupera una ejecución omitida):

```bash
cd ~/arroyobeers-fit
sudo install -m 644 deploy/raspberry/arroyobeers-backup.service deploy/raspberry/arroyobeers-backup.timer /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now arroyobeers-backup.timer
systemctl list-timers arroyobeers-backup.timer --no-pager
```

Ejecuta los comandos sudo individualmente. Para una prueba del servicio:
`sudo systemctl start arroyobeers-backup.service`.
Consultar `sudo journalctl -u arroyobeers-backup.service -n 15 --no-pager`.
La copia se realiza con el usuario propietario, no como root.

## Restauración segura, en dos fases

Fase 1, comprobación no destructiva, con los servicios activos si se desea:

```bash
python manage.py prepare_restore /ruta/a/la/copia.sqlite3
```

El comando prepara una nueva copia en ~/backups-arroyobeers/restore, valida su
integridad y elimina los tokens de API y sesiones web de esa copia para evitar
reactivar sesiones antiguas. No cambia la base activa.
Para probar el sistema basta esta fase; NO aplicar una restauración real
solo para verificar que la versión funciona.

Fase 2, **solo si se desea recuperar esa fecha y perder los cambios posteriores**:
anotar la ruta de la copia preparada, comprobar que el esquema corresponde a la
versión actual del software, avisar a los usuarios, y detener API y temporizadores.

```bash
sudo systemctl stop arroyobeers-garmin.path arroyobeers-garmin.timer arroyobeers-backup.timer
systemctl is-active arroyobeers-garmin.service arroyobeers-backup.service
sudo systemctl stop arroyobeers-api.service
```

Esperar a que ambos servicios one-shot indiquen inactive.
No ejecutar con sincronizaciones manuales, otros procesos Django, ni sesiones
que tengan abierto SQLite. El comando requiere systemctl y fuser (paquete
psmisc, instalarlo desde Debian si falta), verifica seis unidades inactivas y
rechaza diarios WAL/SHM/journal pendientes o una base abierta. Si un servicio
está failed, revisar el error y confirmar que esté realmente detenido antes de
restablecer su estado. No borrar archivos WAL ni forzar comprobaciones.
Los controles ayudan a detectar usos habituales, pero no sustituyen mantener
parados todos los procesos que puedan acceder a SQLite.

```bash
python manage.py apply_restore /ruta/restore-ready-FECHA.sqlite3 --confirm
python manage.py check
python manage.py showmigrations
python manage.py performance_report felix
sudo systemctl start arroyobeers-api.service
sudo systemctl enable --now arroyobeers-garmin.path arroyobeers-garmin.timer
sudo systemctl enable --now arroyobeers-backup.timer
```

Sustituir la ruta por la que devuelve prepare_restore. No pegar el bloque
completo sin revisar cada resultado. Si falla cualquier paso, no reiniciar.
El comando comprueba migraciones finales aplicadas y genera una copia
pre-restore de emergencia antes del reemplazo atómico. Copias de otros esquemas
requieren una migración separada; no forzar. Restaurar una fecha no recupera
cambios posteriores y puede recuperar estados de cuentas anteriores; revisar
altas/bajas y obligar a los usuarios a iniciar sesión nuevamente. Si falta o
está dañada la base activa, conservar sus restos antes de recuperación manual.
No reutilizar tokens de la copia de emergencia.

## Diagnóstico local

```bash
python manage.py ops_report
sudo journalctl -u arroyobeers-garmin.service -n 25 --no-pager
```

Muestra temperatura de la zona térmica (si está disponible), RAM, espacio,
uptime, estado de servicios y últimas copias. Garmin conserva las últimas
20 anotaciones de inicio/resultado en un archivo 0600 fuera de Git; solo fecha
UTC, estado genérico y contadores permitidos. No registra claves, tokens de
Garmin, IDs ni rutas de las actividades. Si hay una terminación abrupta, puede
quedar el inicio sin resultado; consultar systemd. No es un sistema de alertas
remoto ni detección automática de sobrecalentamiento.

## Gestión local de socios

```bash
python manage.py club_members list
python manage.py club_members create nombre_socio
python manage.py club_members password nombre_socio
python manage.py club_members disable nombre_socio
python manage.py club_members enable nombre_socio
```

La interfaz de gestión es una consola local, no una pantalla del APK.
Los comandos de alta y contraseña piden dos veces una contraseña sin eco y
aplican los validadores de Django. El alta crea una cuenta normal sin privilegios
ni una conexión Garmin automática. La baja lógica conserva los datos y revoca
el token; el cambio de contraseña también revoca el token. No se pueden gestionar
por estos comandos cuentas de administración ni demo. El listado cuenta las
actividades ya importadas de Garmin; no afirma que exista autorización actual.
No crear cuentas reales ni recoger claves Garmin de terceros hasta aclarar
autorización multiusuario, privacidad, copias externas, seguridad y capacidad
de servicio. Las contraseñas se entregan por un canal seguro y separado; no
enviar por GitHub ni en capturas.

## v0.20.0: historial completo Garmin desde Android

Se mantiene la sincronización reciente horaria. Actividad → Actualizar crea una solicitud privada, sin claves, para el propietario de la configuración Garmin personal. La unidad path inicia el mismo servicio de sincronización; si hay una ejecución reciente en curso, la solicitud queda pendiente. El proceso recorre todas las páginas de ciclismo sin fechas, deduplica por ID/FIT, y notifica el progreso. No se descargan otros deportes. Se conservan las actividades previas; los FIT inválidos y errores del proveedor producen estado parcial. Se puede reintentar sin duplicar registros. El límite excepcional de seguridad de 5000 páginas produce estado parcial, no éxito. No hay migraciones ni servicios de IA nuevos.

Tras actualizar el código, instala las unidades con el usuario administrador, con el servicio detenido:

```bash
cd ~/arroyobeers-fit
sudo install -m 644 deploy/raspberry/arroyobeers-garmin.service deploy/raspberry/arroyobeers-garmin.path /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now arroyobeers-garmin.path arroyobeers-garmin.timer
```

El servicio tiene un tiempo máximo de ejecución de 12 horas; una interrupción conserva lo importado. Las unidades usan el usuario felix y el directorio privado ya existente. Si se restaura o actualiza la base, detener también la unidad path antes de esperar que termine la sincronización. No borrar archivos de bloqueo mientras haya un servicio activo.

## 0.60.0: diagnóstico y ensayo de recuperación

En el entorno privado de producción:

```bash
.venv/bin/python manage.py audit_infrastructure
.venv/bin/python manage.py audit_infrastructure --verify-restore
```

El segundo ensayo genera una copia temporal de la última automática, comprueba
integridad, claves foráneas, esquema exacto y ausencia de tokens/sesiones
tras revocarlos en la copia. Retira su directorio temporal al acabar.
No restaura la base activa ni modifica los consentimientos. Una copia de
0.50.0 no es una copia de esquema 0.60.0: crear una automática nueva tras
verificar la migración 0023. Aplicar una restauración sigue requiriendo
procedimiento offline y confirmación; también rechaza migraciones desconocidas.
La retención de una sola copia automática continúa. No es una copia cifrada
externa, no incluye claves/archivos privados ni garantiza restauración tras
pérdida de toda la microSD.

El nuevo diagnóstico no publica identificadores ni credenciales, y las colas
son estados observados, no garantía de que un trabajo marcado running esté
ejecutándose. No se cambia configuración de Caddy, Gunicorn ni del router.
Ensayos de carga aislados y límites en INFRAESTRUCTURA_166_175.md.
