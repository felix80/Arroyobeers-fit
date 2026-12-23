# Modalidades de entrenamiento — 0.36.0 (fases 112–118)

## Implementación

- 112 (XCO): modalidad declarada, priorización revisable de VO₂max/intervalos
  cortos con evidencia de plantilla previa, fragmentación de bloques y técnica.
- 113 (XCM): modalidad declarada, preferencia revisable por sweet spot/tempo y
  bloques sostenidos en fase específica. Trabajo de desnivel y continuidad.
- 114 (carretera): sesiones sostenidas y elección de recorrido/pendiente; las
  preferencias de intensidad solo se aplican si superan los controles.
- 115 (gran fondo): modalidad de competición propia; el análisis nativo la
  representa como carretera, mientras la planificación conserva su código y
  prioriza tempo, fondo, posición y logística. No se calcula nutrición automática.
- 116 (rodillo): entorno declarado por día, prioridad como desempate de hueco
  compatible para trabajo específico, instrucciones sobre montaje y condiciones.
  Una simulación de competición exterior no se coloca en un día declarado indoor.
- 117 (pulso): límite superior según VT1 registrado y vigente en el tramo suave,
  instrucciones explícitas para no perseguir el techo, sin convertir intervalos
  cortos de potencia en objetivos de pulso.
- 118 (sensaciones): conversación cómoda y guía diferenciada de recuperación,
  resistencia y aceleración controlada cuando procede; pasos FIT libres.

La próxima competición A/B es la referencia de modalidad; en ausencia de
competición se utiliza la modalidad habitual del perfil si está declarada.
No se infiere XCO/XCM por distancia, por título ni por el tipo genérico de una
actividad Garmin. Las modalidades antiguas permanecen intactas. Dos campos
opcionales y anulables del perfil almacenan la modalidad y el entorno declarado.
La migración 0021 solo añade esos campos y amplía las opciones de competición.

No se confirma el entorno realmente usado, una equivalencia entre potenciómetros,
ni la respuesta fisiológica. Tampoco se habilitan intervalos por pulso/RPE como
sustitución automática: requieren evaluación posterior y protocolos propios.
Se preservan la limitación temporal, la separación de esfuerzos, la dosis
comparable previa, los estados de recuperación, las semanas de competición y
la aceptación explícita. Los cambios se aplican a borradores nuevos; no editan
las sesiones ya guardadas. Si se desconoce el emplazamiento, el plan lo indica.
Se registra la descripción de ejecución, no se introduce un falso objetivo FIT
de cadencia, posición o técnica.

## Fundamento y límites

- Revisión sistemática sobre XCO contemporáneo: DOI 10.1186/s40798-026-00976-4
  y PMID 33848975 (distribución aeróbica/anaeróbica XCO). Describe demandas
  específicas; no valida las dosis de esta aplicación.
- Revisión de exigencias en carretera: PMID 33271501; diferencia demandas por
  tipo de etapa. No permite trasladar perfiles profesionales a un usuario.
- Intensidad de una prueba MTB por etapas: PMID 18777040 (muestra pequeña).
  Contextualiza continuidad y desnivel; no representa todos los XCM.
- Talk test en ciclistas entrenados: PMID 23007491 y revisión PMID 25010379.
  Guía práctica de esfuerzo, no una medición individual de VT1 ni sustituto de
  un protocolo validado. La percepción y el pulso pueden variar con el contexto.

Los umbrales de duración y las prioridades de familias son reglas de producto
revisables. No son clasificaciones fisiológicas ni promesa de eficacia.
Sin nueva carga por modalidad, sin extrapolación de sensores o de datos perdidos.

Auditoría de solo lectura:
`python manage.py audit_modality_review --username USUARIO --consent-own-account`.
