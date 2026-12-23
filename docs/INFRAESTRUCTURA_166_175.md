# Infraestructura 0.60.0 — fases 166–175

Objetivo aprobado: sostener el piloto privado y medir el hardware existente
antes de decidir cualquier ajuste para aproximadamente 20 socios.

| Alcance | Entrega técnica | Evidencia aún necesaria |
|---|---|---|
| Rendimiento | Carga anticipada del FTP fechado por listado; asistencia de eventos agregada; no cargar resúmenes grandes que no se devuelven | Latencia en ARM y red, volumen representativo |
| Consultas y almacenamiento | Índices compuestos usuario/fecha/ID de actividad y entrenamiento (0023, aditiva) | Migración comprobada con copia real y verificación de índices |
| Colas y concurrencia | Lectura agrupada de propietarios activos; se conservan bloqueo global, bloqueo por cuenta, prioridad de cancelación, lotes y reintentos | Ensayo sintético Garmin real en ARM; no confundir con autorización/proveedor |
| Seguridad | Autenticación y aislamiento en cada respuesta sintética; no-store también en rechazos de tamaño/longitud; sin nuevos endpoints públicos | Revisar TLS real y seguridad integral en fases 176–180 |
| Copias y restauración | Límite de tiempo para la copia SQLite; comprobación exacta de migraciones al restaurar; ensayo temporal no destructivo | Verificar copia de esquema actual en dispositivo; copia externa cifrada pendiente |
| Monitorización y hardware | Informe local agregado de RAM, temperatura, disco, unidades, cola, páginas e índices; ensayo HTTP concurrente aislado | Medir dispositivo y revisar cuellos de botella antes de cambiar procesos |

## Ensayo reproducible sin la base real

Desde backend del código de la candidata, con el intérprete de la aplicación:
```bash
DJANGO_DEBUG=1 .venv/bin/python manage.py trial_infrastructure --synthetic-only
DJANGO_DEBUG=1 .venv/bin/python manage.py trial_garmin_individual --synthetic-only
```

El primer ensayo inicia una base SQLite temporal con 20 cuentas, 400 resúmenes
de actividad por cuenta (8000 en total), perfiles y entrenamientos ficticios.
Ejecuta cuatro ráfagas de 20 clientes sobre un Gunicorn de un proceso con socket
Unix privado sin escuchar en red TCP. Comprueba autenticación y propietario, y
mide p50/p95/máximo, bytes de respuesta, RSS muestreado y espacio de la BD.
El segundo ensayo existente usa proveedor FIT simulado, 20 usuarios, lotes de 25
descargas, recuperación entre ejecuciones y deduplicación. No usar claves reales.
Cada ensayo elimina su directorio temporal en una terminación normal.
Ejecutarlos de uno en uno, con prioridad de CPU reducida si la Pi presta servicio.
Ninguno mide WAN, TLS, tráfico real Garmin, FIT cifrados de tamaño real ni todos
los informes científicos. Un éxito no certifica el uso de 20 socios en producción.

Primera prueba de ingeniería en GitHub x86_64 (run 51400934439, commit d2ea2efe):
80 de 80 peticiones correctas con aislamiento en las cuatro ráfagas; p95 de
rendimiento anual 1454 ms. No extrapolar a ARM. El SHA de la candidata debe
repetir el ensayo.

## Instalación y aceptación

- Mantener la Pi 3B+ y el único trabajador Gunicorn hasta medir la capacidad;
  no activar más trabajadores (la caché del límite de login es local al proceso),
  PostgreSQL, nuevos servicios, WAL, cambios de puertos o nuevos consentimientos.
- Antes de actualizar, verificar el commit exacto y CI; preparar copia SQLite
  verificada, parada ordenada de temporizadores y espera de trabajos activos.
  La nueva migración 0023 crea dos índices sin transformar datos. Aplicar sin
  fake y comprobar migraciones. Verificar versión/health, restaurar unidades
  originalmente activas y generar nueva automática para el esquema actual.
- Ejecutar en producción con su entorno privado:
  `manage.py audit_infrastructure --verify-restore`. Solo lee metadatos de
  la BD y archivos de cola; el estado no es una transacción global ni prueba
  de cobertura Garmin. El ensayo usa una copia nueva temporal (borra sesiones
  únicamente en esa copia) y comprueba todas las migraciones conocidas. No
  efectuar un reemplazo de la BD para hacer una prueba.
- Retención automática de un archivo. Quedan fuera del alcance de este
  ensayo la copia externa cifrada y custodia de configuraciones privadas
  y claves; requieren intervención del titular antes de uso real de club.
- Registrar resultados ARM, revisar las latencias extremas y recursos, y
  continuar con auditoría integral de la versión estable 176–180 solo cuando
  las mediciones y las comprobaciones físicas estén disponibles.
