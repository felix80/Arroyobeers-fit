# Seguimiento y aprendizaje individual (0.37.0)

El motor conserva los entrenamientos previstos antes de ejecutarlos y su cadena
de adaptaciones aceptadas. El seguimiento de los últimos 28 días cerrados
reconcilia esa referencia con Calendario, actividad enlazada y RPE declarado.
Una sesión borrada, modificada, cancelada mediante revisión, enlazada sin marcar
o marcada realizada sin enlace conserva su propio estado. Las referencias
manuales solo acreditan duración, no pasos. La actividad sin vínculo es
desconocida respecto al plan, no incumplimiento. La sRPE declarada se obtiene
de minutos reales declarados × RPE declarado, incluido cero, sin sustituir una
duración ausente. El temporizador de la actividad se presenta aparte.

La comparación de pasos exige una referencia con huella intacta, una sesión
realizada, una actividad propia enlazada, FIT autenticado y confirmación de
correspondencia de vueltas y contexto por su titular. Solo se admite una
vuelta exacta por paso, sesión continua sin pausas y suma de duraciones exacta.
Se comparan muestras interiores, excluyendo límites y sin interpolar huecos;
el denominador distingue cobertura de proporción de las muestras observadas.
Por pulso se usa el techo, por potencia el rango; un paso libre no tiene
objetivo numérico. La revisión no persiste evidencia, no demuestra atribución
del sensor y no incrementa dosis.

## Captura prospectiva

- Entrenador → Otras herramientas → Aprendizaje individual: estado, autorización
  independiente, revocación y duración de ayer tras confirmar la jornada. No se
  rellena el historial ni se registra descanso automáticamente.
- La habilitación del administrador requiere `DJANGO_SCIENTIFIC_LEARNING_ENABLED=1`
  y los directorios privados separados de archivo y ancla que exige
  `training.learning_consent`. No se habilita mediante la actualización.
- El comando `review_learning_pilot` permite al titular, con autorización
  específica y revisión del equipo/protocolo, capturar el resultado Garmin de
  ayer (requiere también autorización de recuperación y copia actual), registrar
  el piloto, congelar una predicción futura o puntuar resultados disponibles.
  Usar `--username NOMBRE --operation capture|register|freeze|score --channel
  sleep|hrv|daily --context ALIAS --owner-consent-and-context-reviewed`.
  El alias debe identificar un contexto estable y cambiar si cambia el equipo
  o protocolo. El comando score puntúa todos los contextos autorizados.
  No se permite rellenar retrospectivamente la fecha de disponibilidad ni
  exportar valores privados. La app muestra cobertura y estado del piloto.
- El ledger existente mantiene las abstenciones, los errores frente a
  persistencia/medianas, incertidumbre empírica y detección de aumento del
  error. El modelo no obtiene permiso de prescripción aunque supere criterios.
  Revocación retira la clave viva y bloquea uso posterior; no elimina copias
  antiguas automáticamente.

## Límites / siguientes validaciones

119–121: comparación descriptiva y revisión explícita de vueltas, RPE.
122–125: cobertura de respuesta y recuperación; captura real opcional, sin
estimación causal ni perfil fisiológico validado.
126–130: conexión con archivo y piloto existentes, incertidumbre y seguimiento
del error; sin identificar estancamiento ni ajustar estímulos automáticamente.
La falta de resultados comparables mantiene la prescripción basada en reglas
supervisadas previas. La regresión y el piloto no están validados en el club.
Faltan captura regular de desenlaces, revisión longitudinal y contraste de
mejoría con pruebas repetidas bajo condiciones comparables.

Auditoría en Raspberry (solo agregado, sin red ni datos privados):
```bash
.venv/bin/python manage.py audit_training_followup --username NOMBRE --consent-own-account
```
