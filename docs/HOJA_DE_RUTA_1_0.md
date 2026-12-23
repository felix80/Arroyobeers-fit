# Arroyobeers Fit 1.0

Referencia aprobada por el titular. Punto de partida: fase 62, 0.30.0.
Raspberry Pi, Android, motor local único y modelos individuales. Desarrollo por bloques;
solo pedir intervención para verificaciones reales, instalación o decisiones del titular.
La validación prospectiva debe empezar en paralelo cuando estén disponibles las evidencias.
Cada entrega actualiza el manual y conserva datos y funcionalidades.

| Bloque | Versión objetivo | Fases | Alcance |
|---|---|---|---|
| Calidad de datos | 0.31 | 63-69 | Auditoría, tiempo, sensores, anomalías, calibraciones, calendario, cálculo incremental |
| Fisiología | 0.32 | 70-79 | NP, IF, trabajo, TSS, TRIMP, sRPE, carga aguda/crónica, curva potencia-duración, CP/W′, FTP, umbrales, desacoplamiento, durabilidad |
| Recuperación | 0.33 | 80-87 | Sueño, VFC, FC reposo, sensaciones, recuperación, fatiga, interrupciones y retorno |
| Planificación | 0.34 | 88-99 | Límites individualizados, progresión, distribución de intensidad, periodización, descargas, competiciones y replanificación |
| Biblioteca | 0.35 | 100-111 | Recuperación, resistencia, tempo, sweet spot, umbral, VO₂max, anaeróbico, sprint, cadencia, durabilidad, simulaciones y pruebas |
| Modalidad | 0.36 | 112-118 | XCO, XCM, carretera, gran fondo, indoor, pulso, sensaciones |
| Aprendizaje | 0.37 | 119-130 | Cumplimiento real, intervalos, RPE, respuesta a carga, recuperación, eficacia, perfil, predicción, estancamiento, adaptación, incertidumbre y reversión |
| Competición | 0.38 | 131-138 | GPX, pendientes, segmentos, tiempo, ritmo, nutrición, simulación y evaluación |
| Garmin | 0.39 | 139-145 | Incremental, reintentos, enlaces, FIT, compatibilidad, sensores, envío si está autorizado |
| Validación | 0.40 | 146-155 | Evidencia, matemáticas, evaluación temporal, simulación, comparación, piloto individual/club, errores, seguridad, revisión externa |
| Interfaz | 0.50 | 156-165 | Identidad del club, organización clara, modo oscuro, perfiles, integración, retos, rendimiento y manual |
| Infraestructura | 0.60 | 166-175 | Rendimiento, colas, concurrencia, seguridad, almacenamiento, restauración, monitorización y hardware medido |
| Estable | 0.90–0.99 → 1.0 | 176-180 | Auditoría integral, correcciones de interfaz y uso del titular, candidata, documentación y publicación tras aceptación |

## Primer bloque

- 63: corregir riesgo de recreación de clave global FIT al iniciar otro usuario; probar alcance multiusuario.
- 64: revisar ventanas delimitadas por eventos explícitos incluso cuando el archivo global requiere revisión. Mantenerlas separadas de las ventanas calificadas.
- 65: contabilizar candidatos e identidades revisadas; atribuir muestras solo con evidencia suficiente.
- 66: separar ausencia de timestamp, ausencia de valor, valores inválidos y ceros válidos. No deducir causa física de una ausencia.
- 67: comparar FTP candidato registrado con último registro fechado del titular y contar disponibilidad de umbrales. Separar registro declarado de calibración por dispositivo.
- 68: registrar días con archivos calificados, solapamientos y fechas incoherentes; ausencia de actividad sigue siendo desconocida.
- 69: cachear los diagnósticos por serie, versión y contenido cifrado, con invalidación y borrado en cascada.

Estado 0.31: implementado el informe común y caché opcional; quedan el ensayo real, confirmación de procedencia por sensor, historial de peso/calibración por dispositivo, confirmación persistente del calendario y conexión de métricas calificadas con el motor fisiológico.

## Ensayo local de fase 63–69

Tras migrar la base de datos de ensayo, ejecutar desde backend con el entorno privado
del servicio y su clave existente:

```bash
.venv/bin/python manage.py audit_activity_quality --username NOMBRE --consent-own-account --cache
```

Repítelo con las mismas fechas y compara cache_hits, computed, failed y los grupos.
El diagnóstico excluye el día en curso y las actividades demo. No descarga, repara
ni escribe actividades. La opción --cache solo escribe evidencia derivada cifrada.
Un cambio de contenido, metadatos de enlace o versión invalida la caché. Los grupos
de revisión nunca se convierten en carga verificada; los registros históricos sin
archivo se contabilizan. Los datos no prueban días de descanso, comparabilidad
fisiológica ni causa de pérdida de señal.

## Estado 0.32

Fases 70–75: ver MOTOR_FISIOLOGICO_70_75.md. Métricas observadas y escenarios de
referencia, caché v2 y curvas por candidato. No se declaran validados el FTP
histórico, la carga completa, los indicadores de fatiga ni capacidad máxima.

## Estado 0.32.1

Fases 76–79: ver MOTOR_FISIOLOGICO_76_79.md. Ajuste CP/W′ experimental
condicionado a pruebas revisadas, referencias fechadas diferenciadas de
calibración, revisión de desacoplamiento y durabilidad y visualización de curvas
por candidato. No hay estimaciones individuales confirmadas ni cambios de
referencia automática. Pendientes las pruebas individuales y la validación
prospectiva. Las fases 80–87 continúan con recuperación.

## Estado 0.33.0

Fases 80–87: ver MOTOR_RECUPERACION_80_87.md. Comparaciones descriptivas de
sueño, VFC, FC de reposo y sensaciones, prudencia ante cambios, pausa explícita
y vuelta supervisada de planificación. Pendientes validación fisiológica,
contexto y respuesta prospectiva; no existe diagnóstico, puntuación de
recuperación o autorización médica automatizada. Sigue planificación 88–99.

## Estado 0.34.0

Fases 88–99: ver MOTOR_PLANIFICACION_88_99.md. Presupuesto y reparto de
roles de entrenamiento, protección del calendario de carreras, descarga libre,
puntos de revisión de bloques, dosis de intervalos revisable y aumento suave
explícito únicamente dentro de la duración ya observada. No se confirma la
respuesta fisiológica, ni se impone una distribución universal ni se automatiza
la progresión. Continúa biblioteca de sesiones 100–111.

## Estado 0.35.0

Fases 100–111: biblioteca integrada de 12 familias y selección contextual supervisada.
Incluye segundos exactos FIT, dosis inicial reducida y límite por dosis prevista anterior,
filtro por sensor/experiencia, calendario y recuperación, y adaptación diaria compatible.
Las evaluaciones son submáximas y descriptivas; sprint se implementa como aceleración
controlada no máxima. No hay automatización de pruebas máximas, verificación fisiológica
ni aprendizaje del cumplimiento de intervalos. Véase MOTOR_BIBLIOTECA_100_111.md.
Siguiente bloque: modalidades 112–118, con especificidad y alternativas según equipo.

## Estado 0.36.0

Fases 112–118: modalidades de competición declaradas y preferencia habitual,
rodillo/exterior por día, selección y fragmentación de familias según prueba,
orientaciones de recorrido y controles de pulso/sensaciones. Migración aditiva
0021; las competiciones existentes conservan su modalidad. No se presupone el
entorno real, ni se recalibra un sensor ni se automatizan intervalos exigentes
por pulso o RPE. Ver MOTOR_MODALIDADES_112_118.md. Continúa aprendizaje 119–130:
cumplimiento efectivo de intervalos, RPE, respuesta individual y evaluación
prospectiva temporal con límites y reversión.

## Estado 0.37.0

Fases 119–130 abordadas técnicamente: seguimiento prospectivo del plan y sus
amendments, revisión de pasos FIT estrictamente delimitados, RPE separado,
autorización independiente de captura diaria y conexión supervisada al ledger
de evaluación individual. No se atribuye efecto causal, estancamiento ni mejora
fisiológica; permanece pendiente un piloto real con observaciones comparables,
incertidumbre y rendimiento fuera de muestra. No hay adaptación automática
por modelo, ni se cambian entrenamientos desde el seguimiento. Ver
MOTOR_APRENDIZAJE_119_130.md. Siguiente bloque: competición 131–138.

## Estado 0.38.0

Fases 131–138 abordadas técnicamente: GPX privado con perfil derivado y cobertura
de pendientes, tramos, escenarios aritméticos de tiempo por velocidad declarada
(incluida diferenciación opcional por pendiente), logística autorrevisada,
contexto de simulación y comparación posterior del temporizador. Migración
aditiva 0022. No es un modelo de tiempo de carrera validado, no prescribe ritmos
ni nutrición, no estima el efecto de un entrenamiento y no altera el calendario.
Ver MOTOR_COMPETICION_131_138.md. Faltan ensayos de campo con recorridos reales;
siguiente bloque: Garmin 139–145.

## Estado 0.39.0

Fases 139–145 abordadas técnicamente: enumeración incremental con solapamiento
de 14 días ampliable desde la última enumeración completada (máximo 365,
no es calendario verificado); reintento diferido y acotado ante errores
transitorios; consultas por página de IDs existentes; revisión manual de
enlaces de calendario y candidatos de sensores desde evidencia cifrada ya
calculada; control de integridad del FIT exportado en Android. Sin migración.
La Training API se mantiene fuera del piloto hasta disponer de autorización
formal y contrato de envío; no se usan endpoints de escritura no documentados.
No se descargan series históricas faltantes automáticamente. Véase
MOTOR_GARMIN_139_145.md. Pendientes interoperabilidad física, reintento con Garmin
real, prueba individual de dispositivos y autorización de integración del club.
Siguiente bloque: validación 146–155.

## Estado 0.40.0

Fases 146–155 abordadas técnicamente: suite independiente de cálculos,
controles temporales y de seguridad, 16 escenarios sintéticos, comparación
por orígenes emparejados, guardia reciente de 28 días en el estimador
retrospectivo y auditoría de disponibilidad agregada de la cuenta. El
protocolo prospectivo vigente se preserva. Se documentan prerrequisitos
del piloto individual/club, criterios de error, abstenciones y revisión
externa. No equivalen a validación fisiológica, eficacia o decisión
automática. Ver MOTOR_VALIDACION_146_155.md. Siguientes fases 156–165:
experiencia de usuario; en paralelo permanecen pendientes los pilotos y
la validación externa en personas reales. Reproducción de la auditoría en
Raspberry con 0.50.0 confirmada el 23-12-2026: 236 controles y 16 escenarios
sintéticos, sin ajuste de modelo real ni escritura. Resultados privados de
la disponibilidad individual no publicados (ver MOTOR_VALIDACION_146_155.md).

## Estado 0.50.0 — candidata de interfaz

Fases 156–165 abordadas técnicamente en rama dedicada. Se conserva la estructura
Inicio, Entrenador, Actividad, Calendario y Club, el menú de cuenta, las funciones
existentes y la identidad visual provisional. Tema claro/oscuro del sistema,
contraste de controles y gráficos, perfil privado con foto validada en servidor,
integración Garmin y desafíos sin cambios en autorización ni privacidad, y manual
actualizado. Se prueban navegación offline en ambos temas y regresiones de perfil,
Garmin, retos y rendimiento. Sin migraciones ni requisitos nuevos. Ver
INTERFAZ_156_165.md. CI del commit de la candidata 91ec87b2 completado; instalación
en Raspberry confirmada por el titular el 23-12-2026 (copia, verificación Django,
versión y salud local; tres unidades activas). El titular confirma instalación y
prueba de Android; comprobación general, sin certificación visual por cada dispositivo.
Por decisión posterior del titular, las mejoras adicionales de interfaz/uso se
incorporarán antes de publicar 1.0, reservando versiones 0.9x.
Cierre de entrega 0.50.0. Siguiente bloque: infraestructura 166–175.

## Estado 0.60.0 — candidata de infraestructura

Fases 166–175 abordadas técnicamente en rama dedicada: reducir consultas por
actividad y evento, índices de usuario/fecha/ID (migración aditiva 0023),
búsqueda agrupada de propietarios de cola sin relajar los bloqueos, protección
de respuestas de rechazo, verificación de esquema exacto de restauración y
ensayo temporal de copia sin sustituir la base. Informe local de recursos,
almacenamiento y estados de cola. Ensayo sintético con 20 usuarios, 8000
actividades y cuatro ráfagas simultáneas vía un único Gunicorn y socket Unix
privado. No se cambian trabajadores, puertos, credenciales, consentimientos,
métodos científicos ni retención automática. Ver INFRAESTRUCTURA_166_175.md.
CI del SHA exacto dd1ad2b8 superado (backend y Android). Ensayos ARM del
23-12-2026: 80/80 peticiones, 800/800 actividades Garmin simuladas, sin
repeticiones ni acceso a datos reales; análisis anual p95 10.037 s en
ráfaga de veinte clientes. Mantener un trabajador y hardware actual en
piloto; no extrapolar a producción del club. Instalación privada del SHA dd1ad2b8 confirmada el 23-12-2026: 0.60.0,
salud local correcta, ambos índices presentes, copia única del esquema vigente
verificada y ensayo de restauración temporal con revocación de sesiones en la
copia, sin sustituir la BD activa. API y ambos temporizadores activos tras el
corte. El diagnóstico de la cola inicialmente devolvió available=false porque la
comprobación omitió archivos de entorno presentes en las unidades instaladas.
La causa se aclaró en 0.90.0 sin modificar credenciales ni consentimientos. La comprobación de
servicios activos no prueba sincronización real. Véase INFRAESTRUCTURA_166_175.md.

## Tramo final 176–180: numeración y aceptación de 1.0

Decisión del titular de 23-12-2026: 1.0 debe incluir su revisión de interfaz y
facilidad de uso. Se conservan las cinco fases y sus objetivos, con versiones
intermedias por debajo de 1.0:

- 0.90.x: auditoría integral y corrección de defectos técnicos (176–177).
- 0.91–0.98: incorporar y verificar las observaciones de interfaz y uso del
  titular, como parte de las correcciones de fase 177; usar solo las versiones
  que hagan falta, sin forzar entregas ni cambios de alcance.
- 0.99.x: candidata a 1.0, comprobaciones integrales y documentación (178–179).
- 1.0.0: publicación (180) únicamente tras aprobación del titular de la interfaz,
  pruebas de regresión, instalación controlada y aceptación de la candidata.

No se adelanta una etiqueta o publicación 1.0. La estabilidad técnica no
certifica el piloto prospectivo, eficacia fisiológica ni autorización del club;
esas condiciones mantienen sus requisitos independientes.

## Estado 0.90.0 — auditoría técnica intermedia

Fases 176–177 en revisión: cierre de variantes de rutas antiguas (sufijos de
formato), pruebas de acceso/no acceso entre cuentas, entrada de asistencia a
eventos, aislamiento de respuestas tardías de Android, diagnóstico Garmin por
estado y controles de CI. Sin cambios de cálculo, esquema, unidades ni interfaz
visual; ver AUDITORIA_176_177.md. CI del SHA db900b93 completado (471 pruebas Django, 4 despliegue, Android y
80/80 peticiones sintéticas). El titular confirma instalación del servidor
0.90.0 el 23-12-2026, ambas configuraciones Garmin activas y cola ready,
índices, copia y ensayo de restauración correctos, API y temporizadores
originales activos. Cierre técnico del diagnóstico de infraestructura.
Se inicia la revisión de interfaz 0.91–0.98 en espera de observaciones del
titular; se mantiene pendiente la prueba física Android de las nuevas
correcciones, junto a las puertas de aceptación restantes. No se publica
1.0.0 ni se cierra la fase 177 sin aceptación de las correcciones de interfaz.
