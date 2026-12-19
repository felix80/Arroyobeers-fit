# Entrenador autónomo v0.18.0 (piloto)

Motor determinista Python/Django, sin modelo generativo, sin servicio externo y sin suscripción. Aprovecha los datos de la cuenta autenticada y las fichas científicas existentes. No entrena una red neuronal ni aprende de decisiones anteriores automáticamente. Funciona con el servidor actual sin migraciones ni servicios adicionales.

## Generación

- Próximo lunes a domingo. Confirma la representatividad de dos semanas completas de historial y ausencia de síntomas que desaconsejen entrenar.
- Presupuesto: el menor volumen de dos ventanas móviles completas de siete días, limitado por las horas semanales y los bloques de temporada coincidentes. Sin incremento automático.
- Respeta los minutos disponibles por día, descansos y sesiones existentes. No programa días sin disponibilidad declarada. Máximo cinco días, sin superar el menor número de días activos de las ventanas; sesiones de 20 a 180 minutos, limitadas por la máxima duración registrada.
- Reserva el día anterior, de la competición y posterior. Competición próxima, bloque de recuperación/puesta a punto, percepción reciente baja o RPE reciente elevado: reducción al 60 % del presupuesto. En los dos últimos casos, máximo 45 min por sesión nueva.
- Solo rodajes suaves/recuperación, con un único bloque moderado corto en circunstancias restrictivas (experiencia, volumen reciente, disponibilidad y diario completo favorable); sin VO2max, sprints ni pruebas máximas.
- Potencia: FTP registrado en los últimos 180 días y sensor confirmado. Con pulso, umbral individual reciente y sensor confirmado: tramos suaves bajo VT1, FIT con objetivos libres; en ausencia de referencia, RPE sin inventar umbrales.
- Los números son políticas conservadoras experimentales, no valores universales validados científicamente. El historial puede estar incompleto o incluir otras modalidades. No garantiza recuperación o rendimiento; no detecta enfermedades.

## Científico

La propuesta muestra bibliografía del catálogo existente, incluida revisión de periodización de ciclistas entrenados (https://pubmed.ncbi.nlm.nih.gov/36640771/) y consenso de recuperación. Los límites concretos del motor no se atribuyen a esos artículos. La propuesta no utiliza CTL/ATL como diagnóstico ni predice la recuperación. El motor no calcula por ahora progresión multisemanal o una puesta a punto individualizada.

## API y seguridad

POST /api/local-coach/ con history_confirmed, ready, confirm (booleanos). La previsualización no guarda datos. Para confirmar, incluye el plan íntegro devuelto previamente; el servidor lo recalcula y comprueba coincidencia exacta y conflictos antes de insertar, sin sobrescribir sesiones. La propuesta caduca si cambia de forma relevante la información.

## Verificación

Configurar perfil, sincronizar Garmin, comprobar FTP/umbrales, diario y calendario. Generar vista previa, contrastar fechas, duración y objetivos y verificar que no hay cambios hasta confirmar. Exportar FIT desde Plan y revisar en el dispositivo. Probar también un usuario sin potenciómetro y uno sin historial suficiente. Valorar cada semana la utilidad de los rodajes antes de ampliar catálogo, progresión, adaptación automática y explicaciones avanzadas.

## v0.19.0: diagnóstico previo
GET /api/local-coach/ devuelve la disponibilidad guardada y los requisitos concretos. Al menos 20 minutos semanales y un día no marcado como descanso con 20 minutos o más. El texto libre no se interpreta ni se asignan horas a días sin autorización. FTP, edad, peso y umbrales no son requisitos para generar sesiones. Desde Entrenador se puede editar el perfil directamente o desde Mi cuenta. Los bloqueos de historial y calendario siguen siendo independientes.
