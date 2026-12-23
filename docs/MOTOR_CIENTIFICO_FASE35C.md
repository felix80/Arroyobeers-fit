# Fase 35C — consumo supervisado de recuperación por el entrenador

Extiende el ensayo temporal de 35B para probar el consumo del snapshot
autorizado mediante el lector real y la revisión diaria del entrenador.

- Por defecto, la cobertura se presenta sin comparación longitudinal:
  no se ha verificado el contexto del dispositivo ni el protocolo.
- Opción `--confirm-comparable-device-context` solo si el titular revisó que
  las mediciones de estos 28 días son comparables (mismo dispositivo y uso
  consistente, o contexto equivalente documentado). Es una confirmación
  puntual no persistente. No demuestra equivalencia fisiológica.
- Con cobertura suficiente, la revisión contextual permite medianas
  descriptivas de 7/21 días; el informe del ensayo solo exporta disponibilidad
  de comparaciones, nunca valores personales.
- Comprueba que la revisión diaria existente recibe el snapshot pero conserva
  los bloqueos de esquema/contexto/calendario y no ofrece candidato, guarda
  ni prescribe automáticamente. No se toca el endpoint de adaptación
  ni se activa Garmin como criterio automático.
- El ensayo reutiliza base, clave y anclaje descartables de fase 35B.
  Revocación y aislamiento siguen siendo comprobados.

Pendiente de validación individual y activación en entorno real con
consentimiento separado. La fase 39 conserva requisitos de marca, perfil,
Garmin individual y desafíos del club.
