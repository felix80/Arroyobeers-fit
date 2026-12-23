# Biblioteca de sesiones — 0.35.0 (fases 100–111)

Una biblioteca local versionada de familias, integrada en la revisión semanal existente.
No es un catálogo de prescripciones, no crea entrenamientos por sí sola ni cambia una
sesión aceptada. Las decisiones requieren revisión y confirmación de los pasos.

| Fase | Familia | Alcance de esta entrega |
|---|---|---|
| 100 | Recuperación/descarga | Reduce minutos, conserva días, máximo 45 min en recuperación |
| 101 | Resistencia | Libre, potencia o techo de pulso según referencia disponible |
| 102 | Tempo | Intervalos temporizados con FTP histórico vigente |
| 103 | Sweet spot | Perfil de intensidad conservador próximo al FTP declarado |
| 104 | Umbral | Bloques próximos al FTP, sin inferir LT2 |
| 105 | VO₂max | Intervalos exigentes, sin afirmar VO₂max alcanzado |
| 106 | Anaeróbico | Intervalos cortos sobre FTP, solo experiencia avanzada |
| 107 | Sprint | Aceleraciones libres de 8 s, no máximas, experiencia avanzada |
| 108 | Cadencia | Variación moderada por indicación textual, sin objetivo FIT de rpm |
| 109 | Durabilidad | Fondo estable dentro de la duración ya prevista, sin estimar durabilidad |
| 110 | Simulación | Suave, específica del recorrido/material de una competición A/B próxima |
| 111 | Evaluación | Sesión submáxima de 40 min con tramo central estable de 20 min |

## Condiciones e invariantes

- El calendario, límites semanales/diarios, revisiones de sensaciones, fase de temporada,
  precedencia de recuperación y referencia semanal siguen siendo autoridad del servidor.
- Las sesiones específicas se ofrecen únicamente para revisión en una semana compatible
  sin sesiones existentes, con las cuatro sensaciones en 4–5 y sin deterioro subjetivo
  reciente según la regla existente. No se ofrecen en puesta a punto, competición,
  vuelta supervisada, descarga poscompetición ni adaptación semanal. Una plantilla no
  disponible para el contexto no debe seleccionarse mediante el cliente o API.
- Intervalos: una sesión como máximo, mínimo 50 min, sin vecindad de salida larga.
  Exigen FTP histórico vigente salvo las aceleraciones libres avanzadas. La selección
  inicial es reducida. Una dosis anterior solo limita/reutiliza duración y cantidad
  cuando existe una sesión con pasos válidos, enlazada y valorada, misma referencia
  objetivo cuando procede, dentro de 28 días. No equivale a cumplimiento real.
- Las familias específicas suaves no generan volumen extra; cadencia y evaluación
  requieren un hueco adecuado, fondo y simulación una salida de al menos 90 min.
  La evaluación reduce el hueco a exactamente 40 min, no reasigna el sobrante.
- Los pasos suman exactamente los segundos de duración, con calentamiento, vuelta a
  la calma y recuperaciones. El FIT soporta objetivos absolutos de W, ppm o libres.
- El análisis y la adaptación diaria reconocen las 12 familias. Acortar una sesión
  suave específica la convierte en rodaje suave no comparable como evaluación;
  sustituir intervalos solo permite recuperación libre más corta o cancelación
  bajo los controles existentes. La referencia original no se borra.
- Todo porcentaje FTP y mínimo de duración es una convención de la implementación,
  no un umbral biológico ni validación de seguridad individual. Aceleraciones no
  máximas; no hay test máximo automático, CP/W′, FTP, VT1/VT2, capacidad anaeróbica
  o deriva confirmados a partir de estas sesiones. El trabajo comparativo por
  protocolos y la validación prospectiva permanecen pendientes.

## Evidencia y alcance

- Rønnestad et al., estudio de intervalos cortos frente a largos en ciclistas de élite,
  DOI 10.1111/sms.13627: justifica estudiar diseños de intervalos; no extrapola dosis
  del ensayo a todos los usuarios.
- La periodización, la cadencia y la durabilidad se tratan como características
  dependientes del contexto y del atleta; las etiquetas no son medidas fisiológicas.
- Los rangos son reglas de producto revisables y no equivalencias entre sensores.
- Se conserva la separación entre las curvas observacionales, referencias declaradas,
  pruebas revisadas y estimaciones que requieren validación.

## Ensayo real privado

`python manage.py audit_training_library --username USUARIO --consent-own-account`
informa de familias y opciones por modalidad de intensidad sin exportar valores privados,
consultar Garmin o modificar entrenamientos. El comando requiere entorno no DEBUG.
