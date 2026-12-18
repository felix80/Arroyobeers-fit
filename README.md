# Ciclismo IA — v0.1.0, prototipo
Plataforma experimental para un club ciclista (aproximadamente 20 socios), con aplicación Android Flutter, backend Django y una base de conocimiento científica revisable.

**Estado:** demostración local, no producción. No se conecta a Garmin ni a ChatGPT todavía; no simula que estas integraciones estén activas. No usar con datos de socios hasta validar autorización, seguridad, privacidad y rendimiento. No se ha compilado el APK en el entorno de creación: Flutter/Android SDK no están disponibles allí. El workflow de CI prepara, analiza, prueba y compila el APK de depuración al subirlo a GitHub.

## Probar el backend en Windows
Con Python 3.12 y PowerShell:
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
$env:DJANGO_DEBUG = "1"
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py seed_demo
.\.venv\Scripts\python.exe manage.py runserver
```
El comando crea el usuario demo y muestra una contraseña aleatoria una sola vez. Abrir http://127.0.0.1:8000/ y acceder con esas credenciales. Son datos ficticios. El perfil y las actividades del ejemplo se guardan en SQLite; para crear otros usuarios o eventos, usar `manage.py createsuperuser` y la interfaz /admin/.

Para probar desde Android en una red privada de confianza, establecer DJANGO_ALLOWED_HOSTS con la IP del equipo (y localhost), ejecutar `manage.py runserver 0.0.0.0:8000` y usar http://IP_DEL_PC:8000/ en el navegador o el APK de depuración. Solo con datos ficticios. No abrir el puerto al exterior. No almacenar tokens ni contraseñas en Git. En producción es obligatorio HTTPS y DEBUG=0.

## Probar Android
Instalar Flutter estable y Android SDK. En `android_app`:
```
python prepare_android.py
flutter pub get
flutter analyze
flutter test
flutter run
flutter build apk --debug
```
El APK de depuración usa HTTP solo para pruebas; la compilación no debug requiere HTTPS. El emulador Android accede al localhost del PC por http://10.0.2.2:8000. Un móvil físico usa la IP del PC. No se persisten tokens en el cliente inicial. Cerrar sesión revoca el token de la cuenta en el servidor (incluidas otras sesiones que usen ese token).

## Raspberry Pi
Identificar antes de instalar: `cat /proc/device-tree/model`, `free -h`, `lsblk`, `cat /etc/os-release`. El backend es compatible en principio con Linux ARM; comprobar Python, memoria y almacenamiento del dispositivo real. PostgreSQL es opcional en pruebas, previsto para producción. Configurar POSTGRES_HOST, POSTGRES_DB, POSTGRES_USER, POSTGRES_PASSWORD y POSTGRES_PORT para utilizar PostgreSQL. Definir DJANGO_SECRET_KEY y DJANGO_ALLOWED_HOSTS. Despliegue público, proxy TLS, caducidad de tokens, backups cifrados, políticas de permisos y restauración están pendientes; runserver no es un servidor de producción.

## Estado de módulos
- Backend: perfiles privados, CRUD de actividades y entrenamientos, listado de eventos y asistencia, referencias revisadas, resumen de siete días, IF y TSS a partir de NP y FTP históricos conocidos, autenticación.
- Flutter: login, pantalla de rendimiento, edición de perfil, alta manual de actividades/sesiones, marcar sesión realizada, asistencia, preparar y copiar contexto. No compilado aún.
- Panel web: acceso y consulta de actividad, calendario, asistencia y contexto; no es una PWA ni reemplaza la app nativa.
- Biblioteca: registros bibliográficos y recuperación básica por términos; no hay búsqueda semántica ni biblioteca validada todavía. Los ejemplos no se publican hasta que un administrador los revise.
- Entrenador: genera contexto estructurado con instrucciones, perfil, actividad reciente y referencias aprobadas. El usuario puede copiarlo; no realiza inferencia.
- Próximo hito: prueba oficial de conexión con ChatGPT por cuenta individual (Free/Plus); acceso multiusuario a Garmin. Sin claves compartidas ni automatizaciones de sesión.
- Futuros: FIT, NP a partir de muestras, HRV, CTL/ATL/TSB, recomendaciones validadas, sincronización, competiciones personales, borrado/exportación de datos, despliegue seguro.

## Pruebas
```powershell
$env:DJANGO_DEBUG = "1"
python manage.py test
```
Ejecutar desde backend. Ver docs/REQUISITOS.md para los criterios de aceptación.

Nombre provisional: Ciclismo IA. Licencia del código pendiente de elegir con el titular antes de publicar como software libre. No incluye documentación de terceros ni credenciales.

## Piloto Android sin servidor — v0.1.1
En la pantalla de acceso, pulsa **Probar demostración sin conexión** para navegar por Inicio, Actividad, Plan, Entrenador y Club con datos ficticios. El modo demo no contacta con el servidor ni con Garmin/ChatGPT; las modificaciones están deshabilitadas. El contexto del entrenador es solo un ejemplo. Cierra sesión para volver al acceso normal. El APK de depuración se obtiene del artefacto `ciclismo-ia-debug-apk` de CI tras una ejecución correcta. Flutter se fija en 3.38.10 para mantener la compilación reproducible del prototipo.
