# Auditoría integral — 0.90.0 (fases 176–177)

Candidata técnica intermedia, no publicación 1.0. Base de trabajo: 0.60.0
instalada y verificada en la Raspberry; Android 0.50.0 probado por el titular.
Se conserva un trabajador, el esquema 0023 y el motor científico existente.
Las correcciones visuales y de uso solicitadas por el titular quedan para
0.91–0.98. No hay migraciones ni requisitos adicionales para la Raspberry.

## Hallazgos y correcciones

| Control | Hallazgo y actuación |
|---|---|
| Superficie pública | La exclusión de la ruta antigua de notas solo comprobaba el prefijo con barra final. DRF también resuelve sufijos de formato. Se bloquea todo el segmento retirado, incluso sin barra o con sufijo, y se devuelve no-store. |
| Aislamiento HTTP | Nueva prueba transversal con tokens reales de cuentas ficticias: rutas privadas sin autenticación, acceso/edición/borrado de recursos ajenos, FIT y enlaces ajenos. Los retos mantienen su reparto explícito. |
| Entradas inválidas | La asistencia a eventos podía aplicar .get a un JSON no-objeto. Se rechaza con 400 sin modificar la participación. |
| Sesión Android | Una respuesta retrasada de otra combinación de servidor/token podía llegar después del cambio de cuenta. Se descarta antes de interpretar el estado o el contenido, también en la descarga FIT. No se modifican pantallas. |
| Garmin | El informe local distingue disabled, storage_unavailable, queue_read_failed y ready. No imprime claves, rutas, IDs, estados individuales ni valores deportivos. Solo lectura; no modifica configuración. |
| Archivos privados | Reglas de exclusión para configuraciones locales, diarios SQLite, vaults y contenedores de firma. La revisión de nombres del árbol actual no halló esos archivos; no equivale a escanear secretos de todo el historial. |
| CI | Comprobación de dependencias instaladas (pip check), Django check --deploy con configuración pública sintética, regresiones, migraciones y ensayos previos. Warnings no son aprobación de la configuración real; no se cambia HSTS para dominios externos. |

Se revisaron las rutas públicas/retiradas, consultas por propietario, caducidad
y revocación del token, configuración de Caddy/Gunicorn, almacenamiento Android
con Keystore, perfil de foto, alcance de los desafíos y controles científicos
existentes. Se conserva la configuración de despliegue. Esta revisión es una
auditoría de código y pruebas, no una prueba de penetración independiente.

## Puertas de aceptación antes de 1.0

- CI del SHA de la candidata, comparación de funciones existentes y prueba
  en Raspberry y Android reales; comprobar estado Garmin con el entorno
  efectivo del trabajador y del servidor API (sin mostrar secretos).
- Auditoría del HTTPS real y guardias de autenticación; comprobar unidades
  y últimas ejecuciones, no solo el estado de los temporizadores. Copia
  externa cifrada y recuperación de claves/configuración siguen pendientes
  para uso del club.
- Revisión de interfaz y usabilidad por el titular; correcciones y pruebas
  de regresión en 0.91–0.98. Después, candidata 0.99.x, documentación y
  aprobación explícita para publicar 1.0.
- Rendimiento de 20 cuentas concurrentes en ARM ya medido con datos sintéticos.
  Quedan la red real, carga mixta sostenida, FIT reales y totalidad de informes.
- Validación científica: conservar controles prospectivos y abstención,
  consentimientos independientes y protocolo piloto. El motor y los cálculos
  no cambian en esta entrega; no hay afirmación de eficacia fisiológica ni
  autorización de prescripciones automáticas ni de acceso de socios.

No se publicará una etiqueta 1.0 antes de cerrar las correcciones autorizadas
y obtener la aprobación del titular. El diagnóstico de la cola de la 0.60.0
indicó unavailable; comprobar su motivo antes de considerar aceptada esa
parte de infraestructura.

## Evidencia CI y verificación de configuración efectiva (23-12-2026)

Candidata técnica `db900b93904896c42c5080fb99a882722fa3ff92`, run
51406430312: backend y Android completados correctamente, 471 pruebas Django,
4 pruebas de despliegue, 80/80 peticiones sintéticas con aislamiento; análisis
Flutter, pruebas y APK debug completados. El check de despliegue con entorno
sintético informó W005 (HSTS de subdominios) y W021 (preload), sin errores:
no se activan automáticamente ni se equipara el check al TLS del equipo real.

El diagnóstico 0.60.0 ejecutado con una selección incompleta de EnvironmentFiles
indicó función deshabilitada. El titular comprobó que las unidades instaladas
poseen archivos de entorno adicionales (cuatro en API y tres en trabajador) y
configuraciones drop-in; por tanto, ese diagnóstico no demuestra que la función
esté deshabilitada en el proceso real. No se recrean claves ni se modifican
consentimientos. La comprobación previa a la 0.90.0 debe reproducir los
EnvironmentFiles de cada unidad instalada, exigir lectura del almacén y de la
cola, y abortar antes del corte si falla. La aceptación física del servidor se confirmó en el acta siguiente; la física de Android y el piloto real siguen pendientes.

## Acta de instalación privada 0.90.0 (23-12-2026)

El titular confirmó el SHA exacto db900b93 con Django check y migraciones
vigentes, API local sana, ambos índices presentes y tres unidades originales
activas al concluir. Reproduciendo todos los EnvironmentFiles instalados, API
y trabajador comprobaron la función individual habilitada y la cola legible
antes del corte. Tras la instalación, el informe devolvió diagnostic_state=ready,
sin registros inválidos, huérfanos o trabajos pendientes en el instante medido.
El falso unavailable anterior queda explicado por la comprobación incompleta
del entorno. No se modificaron credenciales, consentimientos ni unidades;
no se forzó sincronización real. La copia única vigente superó la restauración
temporal, esquema exacto y revocación de sesiones únicamente en la copia, en
1.549 s; se eliminó la copia temporal. Recursos puntuales: 585 MiB de RAM
disponibles, 53.7 °C y más de 10 GB libres. No se sustituyó la base activa.

La 0.90.0 sirve de base técnica para las observaciones de interfaz que debe
facilitar el titular. El APK de esta candidata se compiló y pasó pruebas
automatizadas, pero no se ha confirmado su instalación física; se puede
agrupar esa verificación con el próximo APK de revisión de interfaz. No se
publica 1.0, ni se afirma eficacia clínica/fisiológica, auditoría independiente
completa o autorización para producción del club.
