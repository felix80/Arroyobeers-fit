# Fase 37B — archivo prospectivo y evaluación del modelo (integración aislada)

Se incorpora el núcleo original de fase 30: ObservationArchive (0.24.0),
PredictionLedger y protocolo piloto (0.27.0), pronóstico puntual (0.25.0).
Conserva cifrado AES-GCM, cadena por titular, revisiones con fecha de
captura real, fecha conservadora de disponibilidad al día local siguiente,
predicción congelada antes del objetivo y puntuación posterior una sola vez.
Anclaje externo necesario para detectar truncación/restauración de colas.
No es suficiente conservar anclaje y BD juntos; el ensayo retiene el recibo
en memoria solamente. No constituye custodia de claves en producción.

Adaptador interno `training.learning_capture` (sin rutas HTTP ni scheduler):
carga diaria de duración solo mediante declaración explícita de calendario
completo o descanso; desconocido sigue nulo. No reconstruye descanso
desde ausencia de FIT. Recuperación únicamente por snapshot autorizado
actual del backend; conserva candidatos observados **sin revisión**,
excluidos del aprendizaje. Repeticiones idénticas se deduplican; una
medición corregida observable exige nueva revisión. Sin inferir
comparabilidad, contexto ni validación de esquema. El operador de futuro
debe proporcionar consentimiento específico de aprendizaje, revalidado
por sesión, y un bloqueo por titular. El argumento booleano del núcleo
no reemplaza el registro persistente revocable. Pendientes: enlace
autenticado de consentimiento, anclaje independiente, revisión de contexto y
esquema, revisión de carga, retención y revocación en aplicación.

`trial_prospective_learning --synthetic-only`: archivo temporal y claves
aleatorias, reloj simulado, semilla ficticia, preregistro, genuino modelo
ridge, congelación, reapertura, puntuación, anclaje, borrado. No accede a
BD de atleta, Garmin, permisos reales ni archivos de producción.
No requiere ni otorga consentimiento real. No se registra ningún piloto
real. El pronóstico de prueba es ficticio, no valor de salud del titular.
La autorización del modo sombra real sigue pendiente; no se activa ningún
automatismo ni planificación. La auditoría 37A en Raspberry confirmó ausencia
de datos puntuales en la copia de ensayo; el historial no prueba conocimiento
en el momento de una predicción. Se conserva la validación fisiológica
pendiente, sin aplazar el desarrollo de la aplicación.
