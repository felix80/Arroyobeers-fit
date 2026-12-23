# Infraestructura 0.60.0 — fases 166–175

Objetivo aprobado: sostener el piloto privado y medir el hardware existente
antes de decidir cualquier ajuste para aproximadamente 20 socios.

| Alcance | Entrega técnica | Evidencia aún necesaria |
|---|---|---|
| Rendimiento | Carga anticipada del FTP fechado por listado; asistencia de eventos agregada; no cargar resúmenes grandes que no se devuelven | Medido ensayo ARM aislado; pendiente red y carga real representativa |
| Consultas y almacenamiento | Índices compuestos usuario/fecha/ID de actividad y entrenamiento (0023, aditiva) | Instalación 0023 e índices verificados en la Pi |
| Colas y concurrencia | Lectura agrupada de propietarios activos; se conservan bloqueo global, bloqueo por cuenta, prioridad de cancelación, lotes y reintentos | Ensayo sintético ARM superado; proveedor y autorización reales pendientes |
| Seguridad | Autenticación y aislamiento en cada respuesta sintética; no-store también en rechazos de tamaño/longitud; sin nuevos endpoints públicos | Revisar TLS real y seguridad integral en fases 176–180 |
| Copias y restauración | Límite de tiempo para la copia SQLite; comprobación exacta de migraciones al restaurar; ensayo temporal no destructivo | Copia y ensayo de esquema actual verificados; copia externa cifrada pendiente |
| Monitorización y hardware | Informe local agregado de RAM, temperatura, disco, unidades, cola, páginas e índices; ensayo HTTP concurrente aislado | Medidas ARM e informe obtenidos; diagnóstico de cola real pendiente |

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
rendimiento anual 1454 ms. No extrapolar a ARM. El SHA de la candidata repitió el ensayo en CI y ARM (véase abajo).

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

## Evidencia del dispositivo (23-12-2026)

Candidata probada: `dd1ad2b88999718b024722ba1ff296648eb17c82`.
CI 51401978618: backend y Android correctos, 464 pruebas Django y 4 del
despliegue, análisis/pruebas Flutter y APK debug. Ensayo ARM aarch64 en
Raspberry Pi 3B+ del titular, con 0.50.0 y sus servicios activos; código
de prueba en worktree separado. Los resultados son exclusivamente
sintéticos y no identifican a ningún deportista real.

| Ráfaga de 20 clientes | Correctas | p50 ms | p95 ms | Máximo ms | Tiempo total s |
|---|---:|---:|---:|---:|---:|
| Panel | 20/20 | 839.9 | 1544.1 | 1621.0 | 1.641 |
| Actividad paginada | 20/20 | 446.0 | 836.6 | 879.1 | 0.899 |
| Calendario | 20/20 | 630.2 | 1204.0 | 1264.4 | 1.283 |
| Rendimiento 365 días | 20/20 | 5191.0 | 10037.4 | 10566.1 | 10.603 |

Un único trabajador; 8000 actividades ficticias; guardia sin autenticación
y aislamiento de propietario comprobados. RSS máximo muestreado conjunto
del servidor 104492 KiB; pico del proceso de ensayo 90024 KiB; SQLite
9187328 bytes. No se midió memoria total pico simultánea ni RAM mínima.
Al finalizar: 904 MiB totales, 655 MiB disponibles, tres unidades de
producción activas y HEAD de producción sin cambios.

Garmin simulado: 20 cuentas, 40 actividades por cuenta, 800 importadas
y 800 descargas simuladas; primera ronda justa (20 en cola, 28.596 s),
segunda ronda 20 completadas (19.945 s), reanudación tras reapertura de
BD, repetición sin duplicados (6.303 s), pico RSS 99736 KiB, aislamiento
correcto. Cada FIT simulado solo tiene 120 muestras. Ambos ensayos
retiraron su directorio temporal, no modificaron la BD activa, no llamaron
a Garmin real ni activaron aprendizaje o recuperación.

Decisión de ingeniería: continuar instalación privada sin aumentar los
trabajadores o cambiar hardware; el análisis anual es el cuello de botella
en ráfagas (20 respuestas en 10.603 s, 204496 B máximo por respuesta).
La latencia en Internet, el coste de los FIT reales, los informes científicos
y una carga mixta sostenida no están medidos. Registrar la latencia observada
en piloto y reevaluar antes de considerar un aumento de capacidad; no afirmar
un SLA ni capacidad de producción para 20 socios. Migración, informe real y ensayo de restauración completados según acta siguiente.

## Instalación controlada del 23-12-2026

El titular confirmó instalación del SHA dd1ad2b8, versión 0.60.0, salud
local, ambas comprobaciones de índices correctas y reactivación de API,
temporizador Garmin individual y temporizador de backup. La nueva copia
automática (única) superó integridad, esquema exacto y revocación de
sesiones en copia temporal; el ensayo duró 1.595 s y retiró la copia
temporal. La base activa no fue reemplazada. Recursos observados: 610 MiB
de RAM disponibles, 54.2 °C, más de 10 GB libres. Son medidas puntuales,
no garantía térmica o de carga sostenida.

Incidencia a aclarar: el informe local indicó `garmin_queue.available=false`.
Puede significar función deshabilitada, almacén no disponible o fallo de
lectura; no permite afirmar que la cola esté vacía ni que haya fallado la
sincronización. El temporizador activo tampoco lo demuestra. Diagnosticar
sin imprimir secretos, tocar el almacén, ejecutar sincronización forzada o
cambiar consentimientos. La validación prospectiva, TLS real, copia
externa cifrada y autorización de socios siguen pendientes. La revisión de
interfaz solicitada por el titular se realizará en 0.9x antes de 1.0.


Resolución en 0.90.0 (23-12-2026): la comprobación anterior no incorporaba
todos los archivos de entorno de las unidades instaladas. Al usar la
configuración efectiva, ambas unidades habilitan la función individual y
la cola está disponible. El nuevo informe devuelve ready; no se modificaron
credenciales ni se forzó ninguna sincronización. Cierre del diagnóstico de
infraestructura para el piloto privado. Persiste la necesidad de comprobar
el uso real del club, el TLS, la copia externa y la validación prospectiva.
