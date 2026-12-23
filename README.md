# Arroyobeers-fit — 0.90.0, candidata de auditoría técnica
Plataforma experimental para un club ciclista (aproximadamente 20 socios), con aplicación Android Flutter, backend Django y motor científico local supervisado.

**Estado actual:** piloto privado, no producción para el club. La integración Garmin individual y el motor local están desarrollados; la validación real, las autorizaciones de los demás socios y las pruebas de infraestructura permanecen pendientes. Esta candidata conserva los cálculos del motor y sus límites científicos, sin modificar consentimientos ni el calendario automáticamente. Añade consultas agrupadas, índices, monitorización local y ensayos sintéticos aislados; la capacidad de la Raspberry se ha medido en ensayos aislados, no en producción del club. La 0.90.0 inicia la revisión integral; 1.0 queda reservada hasta la aceptación de la interfaz corregida. Véase [auditoría 176–177](docs/AUDITORIA_176_177.md). Consulte la [hoja de ruta aprobada](docs/HOJA_DE_RUTA_1_0.md), los [criterios de interfaz y verificación física](docs/INTERFAZ_156_165.md) los [criterios de infraestructura](docs/INFRAESTRUCTURA_166_175.md) y el [protocolo de instalación](docs/INSTALACION_MOTOR_CIENTIFICO.md).
  
El contenido que sigue conserva el historial cronológico de versiones previas; sus estados y procedimientos antiguos no sustituyen las instrucciones de la candidata actual. No usar datos de otros socios hasta validar autorización, seguridad, privacidad y rendimiento.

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
El APK de depuración usa HTTP solo para pruebas; la compilación no debug requiere HTTPS. El emulador Android accede al localhost del PC por http://10.0.2.2:8000. Un móvil físico usa la IP del PC. Desde v0.14.0 Android puede guardar el token cifrado de una sesión HTTPS (no la contraseña). Cerrar sesión revoca el token de la cuenta en el servidor (incluidas otras sesiones que usen ese token).

## Raspberry Pi
Identificar antes de instalar: `cat /proc/device-tree/model`, `free -h`, `lsblk`, `cat /etc/os-release`. El backend es compatible en principio con Linux ARM; comprobar Python, memoria y almacenamiento del dispositivo real. PostgreSQL es opcional en pruebas, previsto para producción. Configurar POSTGRES_HOST, POSTGRES_DB, POSTGRES_USER, POSTGRES_PASSWORD y POSTGRES_PORT para utilizar PostgreSQL. Definir DJANGO_SECRET_KEY y DJANGO_ALLOWED_HOSTS. Despliegue público, proxy TLS, caducidad de tokens, backups cifrados, políticas de permisos y restauración están pendientes; runserver no es un servidor de producción.

## Estado de módulos
- Backend: perfiles privados, CRUD de actividades y entrenamientos, listado de eventos y asistencia, referencias revisadas, resumen de siete días, IF y TSS a partir de NP y FTP históricos conocidos, autenticación.
- Flutter: login, pantalla de rendimiento, edición de perfil, alta manual de actividades/sesiones, marcar sesión realizada, asistencia, preparar y copiar contexto.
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

## Importar actividades FIT — v0.2.0 (piloto)

1. Exporta una actividad de ciclismo de Garmin en formato original FIT, extrae el archivo si viene dentro de un ZIP.
2. Configura primero el servidor con HTTPS válido y crea una cuenta de prueba propia. No envíes datos personales por HTTP ni al servidor de demostración.
3. En Android, inicia sesión y abre Actividad → Importar FIT. Elige un archivo individual de hasta 10 MB. Si conoces el FTP de la fecha exacta, puedes indicarlo; no se sustituye por el FTP actual.
4. Si el mismo archivo se importa dos veces en la misma cuenta, se devuelve el registro existente. La protección utiliza SHA-256 del archivo, no detecta duplicados reexportados con bytes diferentes.

El backend comprueba CRC y tipo de archivo con fitdecode 0.11.0. Solo se admiten sesiones individuales de ciclismo con fecha, distancia y tiempo activo válidos. Guarda el resumen, no almacena el FIT ni las coordenadas del recorrido de forma permanente. Campos opcionales ausentes (NP, potencia media, FC, cadencia, desnivel) quedan sin valor. No se calcula NP a partir de muestras ni se genera TSS si no hay NP y FTP histórico. El TSS usa los segundos originales de la sesión cuando están disponibles. Los valores medidos importados quedan protegidos de cambios manuales; el título y el FTP histórico se pueden corregir por API.

**Pruebas del servidor:** casos sintéticos con CRC, potencia, pulso, duración y desnivel conocidos; archivos inválidos, multisesión, duplicados por cuenta y autorización. No se han utilizado FIT reales de socios.

### Despliegue de desarrollo en Raspberry Pi

Para identificar modelo y sistema: `cat /proc/device-tree/model; echo; free -h; cat /etc/os-release`. Se recomienda probar primero con la versión de Python del sistema en un entorno virtual. El acceso a datos personales exige HTTPS, sin exponer Django runserver a Internet. Antes de admitir socios faltan la configuración TLS, limitación del cuerpo HTTP a unos 11 MB en el proxy, cuentas, backups, verificación de privacidad y rendimiento. No se requiere contratar un servicio de IA para importar archivos FIT.

No hay aún sincronización automática Garmin ni respuestas generadas por ChatGPT. El modo demostración sigue siendo offline y de solo lectura.

## Piloto personal Garmin Connect — v0.3.0

Garmin documenta una API personal oficial de lectura para los datos del titular:
https://developer.garmin.com/gc-developer-program/personal/personal-api/
y su catálogo https://developer.garmin.com/gc-developer-program/personal/swagger-docs/.
El cliente usa la clave personal para obtener un token temporal y el catálogo de actividades para consultar y descargar automáticamente los archivos originales. Los FIT se procesan en memoria; no se conservan archivos ni rutas GPS. No se necesita un puerto entrante para esta operación.

**Alcance:** exclusivamente una cuenta personal del propietario por instalación piloto, no una colección de claves de socios ni la integración multiusuario definitiva. El club requiere solicitar el Garmin Connect Developer Program (Starter, recepción push), aceptar sus condiciones y validar permisos, capacidad, costes, OAuth y recepción segura. No se simula el acceso. Tampoco se utiliza una contraseña de Garmin ni una API privada de navegador.

En la Raspberry actual, salida SSH y pasos de puesta en marcha:

1. Detén cualquier `runserver` que haya quedado escuchando en la red (Ctrl+C en su terminal). No reabras el servidor de depuración una vez haya datos personales. No hace falta abrir puertos en el router.
2. Actualiza la rama: `cd ~/arroyobeers-fit && git fetch origin develop/v0.3.0 && git switch -c develop/v0.3.0 FETCH_HEAD`. Si ya existe la rama local, usa `git switch develop/v0.3.0 && git fetch origin develop/v0.3.0 && git merge --ff-only FETCH_HEAD`.
3. Crea el entorno privado **sin copiar ninguna clave al chat**:
   ```bash
   cd ~/arroyobeers-fit/backend
   source .venv/bin/activate
   umask 077
   mkdir -p ~/.config/arroyobeers-fit
   chmod 700 ~/.config/arroyobeers-fit
   if [ ! -e ~/.config/arroyobeers-fit/server.env ]; then
     python -c 'import secrets; print("DJANGO_DEBUG=0"); print("DJANGO_SECRET_KEY="+secrets.token_urlsafe(64))' > ~/.config/arroyobeers-fit/server.env
   fi
   chmod 600 ~/.config/arroyobeers-fit/server.env db.sqlite3
   set -a
   . ~/.config/arroyobeers-fit/server.env
   set +a
   python manage.py check
   python manage.py migrate
   ```
4. Genera una nueva clave desde https://connect.garmin.com/app/settings/personalApiToken. No uses una clave expuesta anteriormente. Ejecuta `python manage.py configure_garmin_personal felix` e introduce la contraseña de Arroyobeers-fit y la clave de Garmin cuando lo pida (sin eco de terminal; no pegues la clave como argumento). Confirma que solo son tus datos. La configuración privada se guarda fuera del repositorio con permisos 0600. Si ya hay otro titular configurado, el comando se niega a sustituirlo.
5. Prueba `python manage.py sync_garmin_personal --days 14`. Su resultado solo muestra cantidades, nunca credenciales, rutas GPS ni identificadores. Si funciona, una única vez puedes ampliar la ventana inicial (hasta 365 días). No se asume FTP histórico; puede seguir faltando TSS aunque haya potencia. La ventana habitual de 14 días evita perder actividades recientes cuando hay interrupciones, pero actividades antiguas recién cargadas pueden requerir una ampliación manual.
6. Tras verificar una sincronización real, instala el temporizador (plantillas para la Raspberry actual, usuario felix):
   ```bash
   cd ~/arroyobeers-fit
   sudo install -m 644 deploy/raspberry/arroyobeers-garmin.service /etc/systemd/system/
   sudo install -m 644 deploy/raspberry/arroyobeers-garmin.timer /etc/systemd/system/
   sudo systemctl daemon-reload
   sudo systemctl enable --now arroyobeers-garmin.timer
   systemctl list-timers arroyobeers-garmin.timer
   ```
   Consultar historial: `sudo journalctl -u arroyobeers-garmin.service -n 25 --no-pager`.
   Detener: `sudo systemctl disable --now arroyobeers-garmin.timer`.
7. Mantén cerrado el acceso web a los datos personales hasta configurar HTTPS y el servidor de producción. La app solo mostrará datos reales cuando vuelva a estar conectada mediante ese servidor seguro.

Dedupe por identificador Garmin dentro de la cuenta y por contenido FIT para enlazar importaciones previas idénticas. El piloto aún no sincroniza borrados ni cambios de actividades ya importadas y solo importa ciclismo de una sesión. Los FIT no compatibles se cuentan como omitidos. La integración con credenciales reales, límites del servicio y el temporizador en la Pi deben verificarse antes de activar la sincronización periódica.

## v0.4.0 — Rendimiento

Rama de desarrollo. Nueva pantalla **Inicio → Ver rendimiento** con períodos de 30/90 días, volumen acumulado de 7/30 días, CTL/ATL/TSB estimados, máximos de potencia por duración, distribución de muestras por zonas, historial explícito de FTP, gráficas de potencia/FC media y próximas sesiones y eventos inscritos. El contexto del entrenador incluye los agregados, sin llamar todavía a ChatGPT.

- IF y TSS se calculan con NP del FIT y FTP histórico: tiene prioridad el FTP específico de cada actividad; si no existe, el último valor confirmado vigente en esa fecha. El FTP del perfil no se usa como histórico automáticamente.
- Carga diaria: recurrencia exponencial con constantes de 42 y 7 días para CTL y ATL, TSB = CTL − ATL del día anterior. Inicialización cero, hasta 365 días de actividades disponibles, solo TSS conocidos; los días sin registros o TSS no son descanso confirmado. Sin ningún TSS conocido se muestra sin datos. Las estimaciones parciales no son una medida fisiológica directa ni un diagnóstico. Referencia: [Aspetar Sports Medicine Journal, Practical considerations for endurance training with power](https://journal.aspetar.com/en/journals/volume-5-targeted-topic-sports-medicine-in-cycling/practical-considerations-for-endurance-training-with-power).
- Curva: máximos de medias continuas en 5/15/30/60/300/600/1200/3600 s. Las ventanas se rompen ante huecos, pausas, muestras ausentes o timestamps inválidos; no se interpola el registro inteligente. Se conserva solo histograma de vatios, número de muestras y máximos, no coordenadas ni series crudas. Las zonas usan límites 55/75/90/105/120/150% del FTP, muestras válidas medidas, no duración total si hay huecos.
- Sincronización incremental como antes; para enriquecer actividades preexistentes con muestras de potencia, descarga automática explícita una sola vez: `python manage.py sync_garmin_personal --days 14 --backfill-power`. Solo se enriquece una actividad cuyo FIT tenga el mismo hash; nunca se sustituyen sus metadatos/FTP. Si Garmin cambió el archivo se cuenta como omitido. Las actividades sin registros de potencia siguen sin curva ni zonas.
- En la Raspberry, detén el temporizador y comprueba que no hay sincronización en curso antes de actualizar y migrar. Respaldar la base SQLite con permisos privados, conservar `server.env` y la clave existente. Tras migrar y probar el comando de enriquecimiento, reactivar el temporizador. No reabrir el servidor HTTP de pruebas con datos reales.
- Comprobación local sin exponer la red: `python manage.py performance_report felix`. Para registrar un FTP confirmado: `python manage.py record_ftp felix AAAA-MM-DD VATIOS` (sustituir por fecha de vigencia y valor reales). También se puede registrar desde Android una vez disponible HTTPS.

## v0.5.0 — Entrenador virtual con tu cuenta de ChatGPT

El piloto no automatiza ChatGPT, no utiliza una API de pago ni solicita contraseñas o claves de OpenAI. La suscripción de ChatGPT no es una suscripción a la API ([documentación oficial de facturación](https://help.openai.com/es-es/articles/9039756-managing-billing-for-chatgpt-and-the-api-platform)). El entrenador funciona mediante intercambio voluntario de texto:

1. Completa tu perfil y objetivos. En **Entrenador** elige análisis, planificación semanal, preparación de competiciones o consulta libre. Puedes añadir sensaciones y disponibilidad.
2. Pulsa **Preparar contexto** y revisa el informe antes de copiarlo. Incluye datos del propio usuario, cobertura, datos de las últimas dos semanas, carga diaria de 30 días, FTP histórico, próximas sesiones y eventos inscritos, y tres fichas bibliográficas. No exporta identificadores Garmin, nombres de usuario, títulos de actividades, coordenadas ni horarios exactos. Los textos libres del perfil o consulta pueden contener información identificable: revisarlos.
3. **Copiar informe** y **Abrir ChatGPT** (abre la URL oficial sin enviar datos); pega y envía el informe en tu propia conversación. Mantener una conversación dedicada permite continuar el seguimiento. El uso depende de los límites de la cuenta personal; no se garantiza la respuesta ni se simula una llamada al modelo.
4. Si solicitas una semana y ChatGPT devuelve el JSON de sesiones, pega solamente ese JSON en **Importar una semana propuesta**. El servidor valida fechas (próximos 14 días), una ventana semanal, duración, campos y conflictos. La vista previa no escribe en la base. Confirma solo después de comprobar el contenido. Repetir un plan idéntico no duplica sesiones ni modifica las existentes; cualquier conflicto bloquea toda la importación.
5. La respuesta de ChatGPT no constituye una prescripción médica, y el importador solo valida formato y conflictos, no la adecuación fisiológica del plan. No hay envío automático a Garmin ni generación FIT de entrenamientos en esta versión.

Las referencias E1–E3 son resúmenes propios de dos revisiones de ciclismo y un artículo de aplicación práctica. No se entrena un nuevo modelo ni se afirma acceso a textos completos; el informe aporta contexto revisado. La prueba en Raspberry puede hacerse sin exponer el servidor: `python manage.py coach_report felix --summary` o, si quieres revisar el informe completo localmente, `python manage.py coach_report felix --task week`. Los datos personales no se comparten por defecto. Para descargas antiguas largas se puede añadir `--progress` al comando de sincronización Garmin.

No hay migraciones nuevas. Mantén la cuenta personal protegida con HTTPS antes de conectarte desde Android, y conserva la configuración y el temporizador de v0.4.0.

## v0.6.0 — Biblioteca científica para entrenamiento por pulso

Cuatro fichas nuevas, E4–E7, sobre frecuencia cardíaca en ciclismo, deriva cardíaca y ambiente, prescripción individual de intensidad, diferencias entre pulso/potencia/RPE y métodos de carga interna (TRIMP). El informe especifica la cobertura de pulso y potencia en los últimos 30 días, sin inferir que el ciclista dispone actualmente de un sensor concreto.

El entrenador debe adaptar las sesiones a pulso, duración y RPE cuando se entrena sin potenciómetro. Las pulsaciones objetivo se basan en umbrales o zonas confirmados por el ciclista; sin estos datos se solicita aclaración y se usa esfuerzo cualitativo. El campo de sensaciones permite comunicar zonas, FC máxima o de umbral conocidas y qué sensores hay disponibles. Las referencias enlazan a artículos originales y contienen resúmenes propios de los abstracts.

Esta actualización no introduce cálculo de zonas de FC ni TRIMP: las actividades actuales solo contienen FC media, que no permite reconstruir la distribución temporal del pulso. No debe inferirse TSS ni CTL/ATL/TSB a partir de FC media. El cálculo de carga por pulso con muestras individuales y calibración histórica queda para una fase posterior, con unidades y coberturas separadas.

## v0.7.0 — FIT de entrenamientos y carga cardíaca

- Los FIT de actividad se procesan ahora también para conservar el histograma de muestras de FC válidas, sin coordenadas ni series crudas. Se cuentan segundos observados, no se imputan huecos o pausas. Para recuperar actividades anteriores: `python manage.py sync_garmin_personal --days 90 --backfill-hr --progress`; conserva identificador, FTP y métricas previas y solo enriquece archivos de hash idéntico. La tarea horaria sigue importando nuevas actividades.
- Rendimiento → Carga por frecuencia cardíaca muestra tres zonas y TRIMP muestreado en unidades arbitrarias (minutos observados ponderados por 1/2/3). El usuario confirma dos umbrales cardíacos de ciclismo con fecha de vigencia, sin estimarlos a partir de edad, FTP o FC media. Si no existen umbrales o muestras, no hay TRIMP. La cobertura se refiere a segundos clasificados frente al tiempo registrado y no se extrapola. Las escalas de TRIMP y TSS no son intercambiables. Referencia: [Rodríguez-Marroyo et al., 2009](https://pubmed.ncbi.nlm.nih.gov/18065442/). Consulta local: `python manage.py hr_report felix`; registro solo con umbrales reales: `python manage.py record_hr_thresholds felix AAAA-MM-DD VT1 VT2`.
- El calendario acepta pasos temporizados explícitos en el JSON del entrenador: `{"seconds":600,"target":"open","low":null,"high":null,"intensity":"warmup"}`. También objetivos absolutos `power` (W), `heart_rate` (ppm); intensidades `active/rest/warmup/cooldown/recovery/interval`. Máximo 50 pasos, duración total exactamente igual a la sesión. No convertir texto a números ni inventar zonas; las sesiones sin pasos no son exportables. El importador presenta los pasos antes de confirmar; se pueden editar posteriormente desde Plan.
- **Plan → Guardar FIT** descarga un FIT de entrenamiento autenticado mediante HTTPS, abre el selector de archivos de Android y permite guardarlo. Encoder basado en [Garmin FIT Workout Files](https://developer.garmin.com/fit/file-types/workout/) y [Custom Target Values](https://developer.garmin.com/fit/cookbook/encoding-workout-files/): type workout, sport cycling, índices consecutivos, CRC, objetivos absolutos con offsets de 1000 W y 100 ppm según protocolo, nombre/hash e identidad estable para cada sesión. Las pruebas decodifican con fitdecode y comprueban identidad, duración, objetivos, privacidad y CRC. No es sincronización directa con Garmin Connect y aún requiere comprobar un dispositivo físico compatible (por ejemplo fēnix 6 por USB, carpeta Garmin/NewFiles si la admite; no se garantiza soporte de cada modelo).
- Se compara volumen planificado y real en el intervalo seleccionado sin atribuir coincidencias automáticas. Los eventos y el calendario anterior se conservan.
- Requiere migración 0005; respalda SQLite y detén el temporizador antes de actualizar. Reactívalo tras comprobación y migración. No expongas el servidor de pruebas por HTTP.

## v0.8.0 — Perfil, competiciones y seguimiento

- Inicio → Editar perfil: edad (piloto adulto), peso opcional, experiencia, equipamiento, preferencia de intensidad, FC máxima y en reposo conocidas, disponibilidad semanal, días de descanso y límites diarios. Un dato desconocido se deja vacío; el FTP histórico confirmado y los umbrales permanecen separados. No se modifican los perfiles existentes.
- Plan → Mis competiciones: objetivos privados con fecha, distancia, desnivel, modalidad, prioridad A/B/C y notas. Se incluyen en Rendimiento (próximos 90 días) y en el contexto del entrenador (180 días, sin título ni nota de la competición). Las salidas Club siguen aparte.
- Plan → Sensaciones: minutos declarados, RPE de 0 a 10 y comentarios. No implica asociación a Garmin ni que el entrenamiento haya sido completado. El contexto incluye anotaciones recientes y parámetros personales; revisar antes de compartir con ChatGPT.
- Diez fichas científicas; se añaden [tapering](https://pubmed.ncbi.nlm.nih.gov/37163550/) y [perfil fisiológico XCO](https://doi.org/10.1186/s40798-026-00976-4). Son resúmenes con límites, no entrenamiento del modelo.
- Actualización: detener temporizador Garmin, comprobar que no haya sincronización activa, respaldar SQLite de forma privada, cambiar a la rama develop/v0.8.0, ejecutar pruebas y migración 0006, comprobar el informe y reactivar. No iniciar servidor HTTP con datos reales.

### Firma persistente para futuras instalaciones (pendiente de configurar por el propietario)

La compilación automática sigue creando un APK debug de prueba. Para distribuir al club, usar únicamente el artefacto release firmado de una ejecución manual con `signed_release=true`. No se reutiliza el certificado debug efímero. Preparar una clave PKCS12 exclusiva en un equipo de confianza, fuera del repositorio, con alias `arroyobeers-fit`, contraseña robusta y copia cifrada de seguridad. Por ejemplo, con Java keytool y GitHub CLI instalados y autenticados:

```bash
umask 077
mkdir -p ~/.config/arroyobeers-fit/signing
keytool -genkeypair -storetype PKCS12 -keystore ~/.config/arroyobeers-fit/signing/club.p12 -alias arroyobeers-fit -keyalg RSA -keysize 3072 -validity 10000
base64 -w 0 ~/.config/arroyobeers-fit/signing/club.p12 | gh secret set ANDROID_KEYSTORE_B64 -R felix80/Arroyobeers-fit
gh secret set ANDROID_KEYSTORE_PASSWORD -R felix80/Arroyobeers-fit
```

Introducir la contraseña del almacén solo en la solicitud interactiva de GitHub CLI; no enviarla por chat o terminales compartidos. No volver a generar la clave si ya existe. Revisar el workflow y restringir quién puede modificar o ejecutar código con acceso a los secretos. [Documentación de firma Android](https://developer.android.com/studio/publish/app-signing) y [secretos GitHub](https://docs.github.com/en/actions/how-tos/write-workflows/choose-what-workflows-do/use-secrets).

La primera instalación release requiere retirar el APK debug anterior (puede borrar datos locales, no los datos de la Raspberry). Conservar el certificado y el mismo applicationId para actualizar; nunca instalar un APK debug sobre el release. Release solo admite HTTPS para conexión. El camino de firma aún deberá verificarse con el secreto real y un dispositivo.

## v0.9.0 — Calendario y temporada

- **Plan → Calendario**: vistas semana y mes (rejilla de hasta 42 días), navegación, día seleccionado, descanso previsto, sesiones, actividades y competiciones. Solo consulta registros privados propios; resúmenes corresponden al periodo visible. Cumplimiento = sesiones marcadas como realizadas / sesiones previstas hasta hoy; no presupone que una sesión sin registro se omitió.
- Vincula explícitamente una actividad propia de la misma fecha a una sesión, o desvincúlala. Una actividad solo se puede asociar a una sesión. Los minutos registrados asociados tienen prioridad sobre la duración autodeclarada; no se suman dos veces. Vincular no marca automáticamente la sesión realizada ni verifica intervalos o intensidad.
- **Plan → Temporada**: bloques privados de base, desarrollo, especificidad, puesta a punto, recuperación u otro objetivo; fechas sin solapes, minutos semanales orientativos opcionales, notas y competiciones ordenadas. Los bloques no crean sesiones ni se alteran automáticamente.
- **Entrenador**: nuevas tareas de planificación de temporada y adaptación semanal. El contexto incluye bloques (sin títulos/notas), cumplimiento y duración vinculada, más dos fichas sobre [recuperación](https://pubmed.ncbi.nlm.nih.gov/29345524/) y [medidas subjetivas](https://pubmed.ncbi.nlm.nih.gov/26423706/). Revisa antes de copiar a ChatGPT; no se contacta con el modelo automáticamente.
- El importador de propuestas bloquea sesiones nuevas que contradigan descanso, límites diarios explícitos o ausencia de sensor requerido. No sustituye una sesión existente; el usuario puede decidir introducir una excepción manual después de revisarla.
- **Plan → Editar pasos**: editor visual con duración en segundos, orden, intensidad y objetivo libre, vatios o pulsaciones absolutas. Debe sumar exactamente los segundos previstos y tener máximo 50 pasos; el FIT sigue descargándose desde Guardar FIT. No se presupone que un dispositivo físico sea compatible ni se envía al Garmin automáticamente.
- Migración 0007: vínculo opcional y bloques. Mantener el temporizador detenido mientras se copia la base de datos y se migra; los datos previos se conservan. No se requiere reimportar FIT. Pruebas y compilaciones de desarrollo; la firma persistente sigue pendiente de configurar y el acceso personal requiere HTTPS.

## v0.10.0 — Rendimiento avanzado

- **Inicio → Ver rendimiento**: periodos de 30, 90 y 365 días, gráfica semanal interactiva de tiempo, distancia, desnivel, TSS conocido, TRIMP muestreado y cumplimiento declarado. Las semanas se agrupan de lunes a domingo y los extremos del periodo pueden ser parciales. Selecciona una barra o mueve el deslizador para ver cifras y cobertura de esa semana.
- Comparación con la ventana inmediatamente anterior de igual duración para 30/90 días, dentro de los 365 días analizados. No se afirma que se hayan importado todos los registros disponibles ni que un día sin registro sea descanso. Para 365 días no se inventa una ventana anterior.
- Curva de máximos continuos observados por duración, en escala logarítmica, comparada con el periodo anterior; no se calcula un FTP nuevo a partir de una marca aislada. FTP histórico en gráfica escalonada y potencia/FC media por fecha. Últimas 20 sesiones detalladas en el panel; historial completo en Actividad.
- TSS y TRIMP se muestran por separado, con cobertura por sesión y segundos clasificados respectivamente. Sin FTP o umbrales vigentes, los valores desconocidos no se imputan. Los minutos vinculados tienen prioridad sobre la duración autodeclarada; el cumplimiento es declaración del ciclista, no cumplimiento de la intensidad.
- El informe al entrenador añade agregados semanales y comparación de marcas de últimos 30 días, sin transmitir automáticamente datos a ChatGPT. Añade la ficha E13 sobre límites de las mediciones de potencia ([Passfield et al.](https://pubmed.ncbi.nlm.nih.gov/27686573/)).
- La demostración contiene datos completamente ficticios. El análisis no permite calcular desacople cardíaco, potencia crítica ni durabilidad a partir de los agregados históricos; requerirían registros y métodos adicionales.
- No hay migración de base de datos. Para comprobar en la Raspberry, `python manage.py performance_report felix --days 90` o `--days 365`. Mantén las precauciones de copia de seguridad y temporizador antes de cambiar de versión.

## v0.11.0 — Continuidad del entrenador personal

- **Entrenador → Historial y notas**: notas privadas por cuenta, con resumen escrito por el ciclista (máx. 2000 caracteres) y respuesta opcional pegada de ChatGPT (máx. 16000 caracteres). Se pueden crear, editar y eliminar. No se guarda automáticamente ninguna conversación.
- Marca hasta tres notas para incluir sus resúmenes en el informe siguiente; la selección permanece mientras estén marcadas durante la sesión. No se incluyen las respuestas completas, IDs ni notas de otros usuarios. Sin selección no se añade ninguna nota. Los resúmenes son declaraciones del usuario, no instrucciones de sistema ni recomendaciones verificadas.
- **Copiar y abrir ChatGPT** copia el informe y abre el enlace oficial; pégalo y envíalo tú en tu propia cuenta. No hay integración API, envío automático ni lectura de conversaciones de ChatGPT.
- **Importar una semana propuesta** admite JSON directo o la respuesta completa con un único bloque JSON delimitado. La revisión y confirmación siguen siendo obligatorias y la validación del servidor no cambia.
- Migración 0008 crea la tabla de notas privadas sin modificar los datos deportivos. Haz una copia de seguridad antes de migrar. La demostración solo usa una nota ficticia y no permite guardarla. El acceso personal sigue requiriendo HTTPS.

## v0.12.0 — Preparación del acceso remoto

- **Cambio solo del servidor:** el APK v0.11.0 sigue siendo compatible, sin migración nueva.
- Gunicorn privado en 127.0.0.1:8000, perfil API exclusivo, host válido, HTTPS exigido
  y acceso a administración/web/estáticos bloqueado. Caddyfile de ejemplo para
  un futuro dominio real, sin publicarlo todavía.
- Los tokens de acceso expiran a los siete días y se renuevan al iniciar sesión
  con credenciales válidas. Las respuestas API no deben cachearse. Se conserva
  la limitación básica de login y se acota el tamaño de las peticiones.
- Seguir [la guía de despliegue por fases](docs/DESPLIEGUE_RASPBERRY.md).
  No abrir puertos hasta confirmar salida de CGNAT, validar configuración TLS
  y preparar el firewall. Falta prueba en el equipo real y con HTTPS externo.

## v0.13.0 — Mantenimiento privado de la Raspberry

- Copia online SQLite diaria, comprobación de integridad, siete instantáneas privadas y temporizador.
- Restauración preparada por separado y aplicación explícita offline con copia de emergencia y revocación de sesiones.
- Diagnóstico de recursos y servicios, y últimos resultados de Garmin sin claves ni identificadores.
- Gestión de socios por consola local (alta, listado, cambio de contraseña, baja lógica/reactivación), sin conceder privilegios ni acceso Garmin automático.
- Sin cambios del APK ni nuevas migraciones. Ver [guía de mantenimiento](docs/MANTENIMIENTO_RASPBERRY.md). Las copias locales no están cifradas ni protegen del fallo de la microSD; todavía falta recuperación y respaldo externo en el equipo físico.


## v0.14.0 — Sesión recordada y una sola copia automática

- Dominio del club preconfigurado en Android; opción Mantener sesión iniciada
  marcada inicialmente, desactivable para dispositivos compartidos.
- Android Keystore (AES/GCM) y archivo privado fuera de las copias de Android
  guardan únicamente el servidor HTTPS, usuario y token. No la contraseña.
  La aplicación vuelve a validar el token al arrancar; no persiste datos
  deportivos ni sesiones demo/HTTP. Un fallo de red conserva la sesión para
  reintentar sin credenciales. Una respuesta 401 elimina la sesión.
- Se conserva la caducidad de siete días en el servidor; cerrar sesión
  borra el acceso local y solicita revocación en servidor. Si no hay red,
  la revocación remota puede fallar. Un cambio de contraseña o baja revoca
  el token. Usar el bloqueo de pantalla del móvil; una reinstalación puede
  requerir autenticación de nuevo.
- Una copia automática online: solo se purgan las anteriores al terminar
  una nueva copia íntegra. Las copias manuales y de emergencia se mantienen.
- No hay migraciones ni cambios en el router. Actualizar backend y APK.
- Pruebas físicas pendientes: arranque en frío, pérdida de red, cierre de
  sesión, revocación y sustitución de copias. Firma estable pendiente de
  configurar los secretos privados del club.

## v0.15.0 — Inicio, carga reciente y diario de sensaciones

- Inicio renovado: volumen de los últimos siete días, FTP del perfil y TSS
  conocido con cobertura. Gráfica interactiva de 14 días (tiempo, TSS,
  TRIMP muestreado), comparación de dos intervalos de siete días y selección
  de un día. Día actual parcial; un hueco no demuestra descanso. No combinar
  TSS y TRIMP ni comparar sin tener en cuenta la cobertura.
- **Mis sensaciones:** valoración privada y voluntaria de sueño, piernas,
  estrés y motivación, de 1 a 5 (5 más favorable). No contestar es válido,
  se requiere al menos una respuesta por registro. Una anotación por día
  del servidor (Europe/Madrid), editable hoy. Historial de 28 días, borrado
  individual o del diario completo con confirmación. Las copias anteriores
  y los informes ya compartidos no se modifican retroactivamente.
- La escala es un registro personal, no un instrumento clínico validado.
  No se calcula una puntuación de recuperación o aptitud para entrenar.
  La ficha E12 (Saw, Main y Gastin, 2016, PMID 26423706) respalda considerar
  las percepciones junto a otras medidas, no esta escala concreta.
- El entrenador recibe las dos ventanas comparativas y, solo si se marca
  expresamente Incluir diario de sensaciones, los últimos 14 días del
  diario. Se revisa y copia el informe de forma voluntaria; no se llama a
  ChatGPT ni se comparten datos con socios del club. El registro no se
  rellena con supuestos datos de Garmin, sueño o HRV.
- Nueva migración aditiva `training.0009_wellbeing`. En Raspberry, crear
  primero una copia automática verificada con la versión anterior; parar API
  y temporizadores de sincronización y backup y esperar a que sus servicios
  estén inactivos. Actualizar rama, ejecutar pruebas y migraciones, y volver
  a iniciar API y temporizadores. Mantener el dominio, claves y Caddy actuales.
  No invitar a otros socios hasta resolver autorización Garmin multiusuario,
  privacidad, pruebas de capacidad y firma de APK.

## v0.16.0 — Prioridades a corto plazo

- Inicio: próxima competición y próxima de prioridad A, cuenta atrás en días de calendario, semana actual y próxima de lunes a domingo, minutos previstos frente al objetivo del perfil, cumplimiento declarado hasta hoy y avisos por descanso/límite diario.
- Accesos directos al entrenador para revisar la semana, preparar el objetivo y preparar la siguiente semana con fechas exactas. El informe integra estos datos y mejores esfuerzos observados; no envía datos automáticamente ni modifica el calendario sin confirmación. Las sensaciones privadas siguen siendo opcionales.
- Rendimiento: tabla de mejores potencias medias continuas observadas en los últimos 30, 90 y 365 días, fechas y cobertura por ventana. No son récords de por vida ni estimaciones de FTP; sin muestras válidas, guion.
- Sin cambios en esquema de la base de datos. No requiere instalar dependencias nuevas. Actualizar servidor y APK; no exponer SSH ni modificar Caddy. La sincronización Garmin personal existente no cambia.
- Validar desde Android: registrar una competición futura en Plan, comprobar cuenta atrás y prioridad; revisar una semana con límites declarados, preparar el contexto y comprobar fechas; abrir Rendimiento y comprobar las marcas. Para importar una propuesta, usar la previsualización y confirmar explícitamente. No usar con nuevos socios hasta validar autorización Garmin, privacidad y rendimiento multiusuario.

## v0.16.1 — Manual integrado
El icono de ayuda de la barra superior abre un manual sin conexión, incluso antes de entrar. Incluye incorporación, perfil y sensores, Garmin, rendimiento, objetivos, ciclo de consulta con ChatGPT, importación de planes, FIT, sensaciones, privacidad y resolución de problemas. No se requiere cuenta ni se comparte información para abrirlo.

## v0.17.0 — Intercambio JSON con el entrenador
- La consulta completa exportada es un objeto JSON con protocolo, instrucciones, tarea, contexto y formato de respuesta. El entrenador debe responder con un único objeto JSON: `{"summary":"explicación en español","sessions":[]}`. Para planificar o adaptar una semana, puede incluir las sesiones estructuradas (hasta siete) si hay información suficiente. El análisis y las aclaraciones tienen sessions vacío.
- Android muestra el resumen incluso si no hay sesiones, y valida las sesiones mediante la API antes de permitir su aceptación. El formato anterior de sesiones con un único bloque JSON sigue siendo admisible si contiene sesiones. No se envían automáticamente datos a ChatGPT.
- Limpiar consulta y Limpiar respuesta son independientes; borrar la respuesta invalida la previsualización, no elimina entrenamientos guardados. Los errores de formato, red o validación aparecen junto a la revisión.
- Actualizar backend y APK; no hay migración ni nuevas dependencias. El formato solicitado a ChatGPT no garantiza que el modelo lo respete; la aplicación comprueba la respuesta.

### v0.18.0 — Entrenador autónomo

Genera y revisa una semana de entrenamiento mediante reglas locales, sin API de IA ni copiar JSON. Consulta [el diseño y los límites del piloto](docs/ENTRENADOR_LOCAL.md). Requiere actualizar servidor y APK. Sin migraciones nuevas.

### v0.19.0 — Cuenta y entrenador local
Menú Mi cuenta en todas las pestañas: perfil deportivo, cambio privado de contraseña y cierre de sesión. El entrenador es la pantalla directa de planificación autónoma, muestra los minutos semanales y por día guardados y dirige a la edición si falta disponibilidad. El flujo de consulta y respuesta externa se ha retirado de Android y de la interfaz web de desarrollo; sus rutas antiguas están bloqueadas en la API pública, sin borrar datos históricos ni sesiones. Cambiar contraseña revoca los tokens de esa cuenta y exige iniciar sesión nuevamente. Sin migraciones.

### v0.20.0 — Actualizar historial de ciclismo
Actividad dispone de un único botón Actualizar para solicitar el historial completo que la API personal de Garmin devuelve, sin fechas de corte. El trabajo se ejecuta en segundo plano mediante la unidad path del mismo servicio existente; no duplica datos y avisa ante sincronización parcial. La lista se lee en páginas de 50 para no saturar la Raspberry. Es necesario instalar la unidad path y actualizar el servicio (ver [mantenimiento](docs/MANTENIMIENTO_RASPBERRY.md)). Solo la cuenta personal configurada; no cambia el entrenador ni el resto de la aplicación.

### v0.21.0 — Historial agrupado y desplegable
Actividad muestra título y fecha de cada salida, agrupada por año y mes en orden descendente. Toca la actividad para ver u ocultar sus métricas. La paginación reúne las actividades de un mismo mes aunque estén en distintas páginas. Sin cambios en la API, la base de datos o la sincronización Garmin respecto a v0.20.0.

### v0.22.0 — Plan mensual simplificado
Mis competiciones está en Mi cuenta, debajo de Configurar usuario. Plan muestra únicamente un calendario mensual con marcas en los días de entrenamiento y la lista del mes, con edición (título, fecha, duración, descripción, pasos), borrado confirmado y descarga FIT. Las sesiones sin pasos permiten crear un paso libre con confirmación explícita. Se retiran los accesos anteriores a Añadir, Temporada, calendario semanal y seguimiento desde Plan; los datos existentes se conservan. Se reutilizan las rutas de la API de v0.20.0.
