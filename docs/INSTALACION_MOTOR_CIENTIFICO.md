# Primera instalación controlada del motor científico
Objetivo: sustituir el motor antiguo (no ejecutar dos motores en paralelo), con un piloto privado supervisado, sin activar recuperación Garmin ni prescripciones numéricas hasta validación. La copia de emergencia del estado anterior es temporal, no un motor alternativo estable.

## 1. Comprobación previa — solo lectura
En la Raspberry, usuario habitual, no root:
```bash
cd ~/arroyobeers-fit
git branch --show-current
git rev-parse --short HEAD
git status --short
uname -m
backend/.venv/bin/python --version
df -h .
for unit in arroyobeers-api.service arroyobeers-garmin.service arroyobeers-garmin.timer arroyobeers-garmin.path arroyobeers-backup.timer; do
  printf '%s: ' "$unit"; systemctl is-active "$unit" || true
done
```
No publicar server.env, api.env, clave Garmin, tokens, contenido de BD, IP o dominio privado. Si la ruta no coincide o hay archivos modificados, detenerse; conservar cambios locales. No ejecutar aún checkout ni migraciones.

## 2. Preparación (tras comprobar resultados y CI exacto)
- Verificar commit de integración y APK; no instalar artefactos de otra rama. Comprobar si el móvil tiene una compilación debug o release firmada con la clave persistente del club, para actualizar sin desinstalar. Si se requiere release, compilar con workflow manual firmado. No exponer secretos.
- Verificar dependencias en ARM y espacio, preparar un entorno virtual temporal independiente con requirements de la rama y comprobar migraciones sobre una BD de ensayo, no sobre la activa. Las migraciones nuevas 0010–0012 son aditivas si el servidor sigue en 0009. Confirmar las realmente pendientes, no marcar como aplicadas.
- Antes del corte, detener temporizadores y path de Garmin, temporizador de backup y API; confirmar ausencia de tareas Garmin/backup en curso (esperar a que terminen, no interrumpir una escritura). Conservar estado de activación original. No modificar Caddy, puertos, dominio ni credenciales.
- Crear copia SQLite verificada independiente del backup automático de retención 1, con permisos privados y fuera de Git. Conservar código/commit anterior y configuración local; no copiar anclajes de recuperación a un directorio con restauración automática. No restaurar claves/anclajes antiguos. Mantener recuperación desactivada (DJANGO_GARMIN_RECOVERY_ENABLED=0 o variable ausente). Si PostgreSQL está configurado, no aplicar el procedimiento SQLite.
- Instalar commit exacto y dependencias, comprobar Django con el entorno de producción sin imprimir secretos, aplicar migraciones sin fake, comprobar integridad, reiniciar API primero y probar salud, autenticación, historial y plan con cuenta de ensayo. Luego volver a activar solo los servicios que estaban activos; recuperación Garmin continúa deshabilitada.
- Instalar APK firmado compatible, comprobar login, navegación, sincronización habitual cuando proceda, Plan, descarga FIT, borrador suave supervisado y revisión diaria en una cuenta voluntaria. No aceptar entrenamientos ficticios en el calendario real; no activar piloto de bienestar sin consentimiento y verificaciones.
- Ante fallo mantener servicio detenido mientras se evalúa; restaurar solo con procedimiento verificado y previa confirmación, sin perder escrituras posteriores a la copia. Usar código anterior únicamente en emergencia; no operar dos motores. El respaldo previo se retira según la política de retención una vez validado el nuevo sistema.

El procedimiento de corte con comandos concretos depende de la salida de la comprobación previa. No publicar, fusionar ni desplegar automáticamente. Pendientes de despliegue físico: test ARM, revisión de backup/restore, APK firmada/compatible, piloto individual. Las comprobaciones científicas pendientes de las fases previas no se consideran resueltas por instalar.
