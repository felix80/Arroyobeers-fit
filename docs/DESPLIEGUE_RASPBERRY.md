# Despliegue por fases de Arroyobeers-fit (Raspberry Pi)

## Fase 1: comprobar el servidor privado

Esta fase no abre ningún puerto del router. Gunicorn escucha exclusivamente en
127.0.0.1:8000, usa un proceso síncrono (provisional para una Pi 3 B+) y no registra
las URL ni las credenciales de las peticiones normales. El servicio web público
solo acepta rutas de la API, exige host explícito y no proporciona /admin/,
estáticos ni la interfaz web experimental. El temporizador Garmin sigue separado.

Conservar server.env y garmin-personal.json originales, fuera de Git y con permiso
0600. Antes de cambiar de rama, parar el temporizador, comprobar que el servicio
de sincronización está inactivo, respaldar SQLite y comprobar que no haya otro
servidor escuchando en el puerto 8000. No volver a arrancar runserver sobre la red.

```bash
cd ~/arroyobeers-fit
install -m 600 deploy/raspberry/api.env.example ~/.config/arroyobeers-fit/api.env
sudo install -m 644 deploy/raspberry/arroyobeers-api.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now arroyobeers-api.service
systemctl is-active arroyobeers-api.service
ss -ltn | grep ':8000'
```

La instalación de api.env es para la primera configuración local; no sobreescribir
una configuración de dominio ya existente. Si el puerto está ocupado, identificar
el servicio antes de detenerlo. Debe verse únicamente 127.0.0.1:8000.

Comprobación de la **ruta interna**, no de un certificado ni conexión pública:

```bash
curl -i http://127.0.0.1:8000/api/health/
curl -i -H 'X-Forwarded-Proto: https' http://127.0.0.1:8000/api/health/
curl -i -H 'X-Forwarded-Proto: https' http://127.0.0.1:8000/api/dashboard/
curl -i -H 'X-Forwarded-Proto: https' http://127.0.0.1:8000/admin/
```

Resultados: 301 (redirige HTTP), 200 con {"status":"ok"}, 401 (sin credencial),
404 (administración no publicada). El segundo comando simula el proxy local de
confianza; no enviar credenciales por esta ruta. Health comprueba el proceso,
no el estado de Garmin ni una sesión de un ciclista.

Si hay fallos, parar la API: `sudo systemctl disable --now arroyobeers-api.service`.
Consultar `sudo journalctl -u arroyobeers-api.service -n 40 --no-pager` con cuidado
de no compartir secretos ni datos personales de posibles errores.

## Fase 2: pendiente de verificar IP pública y nombre

No abrir redirecciones hasta completar la fase 1, confirmar que la IP de la WAN
del router es pública y coincide con la IP de salida IPv4, y reservar la IP privada
de la Raspberry mediante DHCP. Una IP WAN privada implica NAT anterior; no sirve
redirigir solo el router local en ese caso. Solicitar a Pepephone salir de CGNAT.
Si sigue pendiente, mantener la API privada.

Elegir un nombre DNS (p. ej. subdominio gratuito de DuckDNS, si está disponible).
Si se usa DDNS, configurar la actualización por HTTPS y guardar el token fuera
del repositorio sin compartirlo por chat. Un nombre DNS no salta CGNAT.

### Preparar DuckDNS sin abrir puertos

Con el dominio creado, desde una terminal interactiva de la Raspberry:

```bash
cd ~/arroyobeers-fit
python3 deploy/raspberry/duckdns.py --configure
python3 deploy/raspberry/duckdns.py
sudo install -m 644 deploy/raspberry/arroyobeers-duckdns.service /etc/systemd/system/
sudo install -m 644 deploy/raspberry/arroyobeers-duckdns.timer /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now arroyobeers-duckdns.timer
systemctl list-timers arroyobeers-duckdns.timer --no-pager
```

Ejecutar los comandos con sudo uno a uno. El token se introduce sin eco y se
guarda en ~/.config/arroyobeers-fit/duckdns.json (0600), no en los argumentos
del proceso, el historial de comandos, Git ni el diario del servicio. El
actualizador HTTPS no sigue redirecciones y no registra excepciones de red
que puedan contener credenciales. DuckDNS detecta la IPv4 de salida. Si
responde OK, solo confirma la actualización de DNS: incluso bajo CGNAT
puede registrar la IP pública compartida, sin permitir conexiones entrantes.
No habilitar Caddy ni abrir puertos hasta confirmar la IP WAN pública.
El temporizador se puede detener con
`sudo systemctl disable --now arroyobeers-duckdns.timer`.
Para renovar el token, repetir --configure. No reenviar capturas de la
página de DuckDNS que enseñen el token.

Instalar Caddy desde el repositorio de Debian o las instrucciones oficiales,
comprobar la versión instalada y validar la configuración antes de activarla.
Usar Caddyfile.example como plantilla: reemplazar example.invalid por el nombre
real y establecer ese mismo nombre en DJANGO_ALLOWED_HOSTS (api.env, junto con
localhost y 127.0.0.1 para diagnóstico). No usar comodines. Nunca desplegar
example.invalid. Ejecutar `sudo caddy validate --config /etc/caddy/Caddyfile` y
reiniciar la API después del cambio de api.env. En esta arquitectura hay un solo
proxy, Caddy, que reemplaza los encabezados de protocolo e IP entrantes.
No ampliar forwarded_allow_ips ni configurar SECURE_PROXY_SSL_HEADER en Django.
El esquema HTTPS se determina en Gunicorn desde el proxy local; los clientes no
ven el puerto interno. No configurar otros proxies sin revisar NUM_PROXIES y
la confianza de encabezados.

Solo después de comprobar la configuración y firewall: redirigir TCP 80/443
al Caddy de la Raspberry para HTTPS automático y renovación. No publicar 22,
8000, bases de datos, interfaz del router ni administración Django. Desactivar
administración remota del router y UPnP si no se necesita. Mantener el sistema
actualizado y probar desde otra red (datos móviles, sin Wi-Fi). El servicio
debe presentar un certificado válido para el nombre DNS, redirigir HTTP,
mostrar 200 en /api/health/, 401 en /api/dashboard/ sin credenciales y 404
en /admin/. No introducir contraseña hasta confirmar TLS real y el nombre
del servidor. No aceptar certificados inválidos ni instalar CA particulares
en los móviles del club. Comprobar también acceso desde la red doméstica
(DNS dividido o NAT loopback, según el router).

Referencias oficiales:
- https://caddyserver.com/docs/automatic-https
- https://caddyserver.com/docs/caddyfile/directives/reverse_proxy
- https://docs.djangoproject.com/en/5.2/ref/settings/#secure-proxy-ssl-header
- https://www.django-rest-framework.org/api-guide/throttling/
- https://www.duckdns.org/spec.jsp
- https://www.pepephone.com/ayuda/que-es-cgnat

## Límites del piloto y pasos antes de invitar al club

Los tokens de sesión caducan a los 7 días; una nueva autenticación válida
renueva uno caducado. Cerrar sesión normalmente revoca el token compartido por
esa cuenta. El APK v0.11.0 no cambia: si aparece HTTP 401 por caducidad, cerrar
completamente y volver a abrir la app para iniciar sesión. No es un sistema
OAuth ni ofrece múltiples sesiones independientes por dispositivo.

El login se limita a ocho solicitudes por minuto por IP con un único proceso
y caché local. Es un límite básico, no una protección exhaustiva frente a
fuerza bruta distribuida/DoS; se reinicia al reiniciar el proceso y puede
afectar a personas tras una misma NAT. Para producción, revisar controles
de borde, alertas, backups cifrados fuera de la Pi, auditoría de permisos,
recuperación y rotación de credenciales, eliminación de datos, procedimientos
de alta individual y pruebas de capacidad. La sincronización Garmin Personal
sigue limitada al titular aprobado, no a los veinte socios. No recopilar
claves personales de terceros para sortear la aprobación de Garmin.

Antes de publicar una nueva versión de producción, comprobar con datos
ficticios primero y luego una sola cuenta voluntaria; medir la carga del
servidor con solicitudes simultáneas. SQLite y un proceso son provisionales
para la Raspberry actual. Todavía no se ha verificado Caddy ni la conexión
desde Internet en el equipo físico.
