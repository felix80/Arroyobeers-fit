# Fase 36D — potencia observada según trabajo previo

`audit_archived_durability --as-of YYYY-MM-DD --consent-own-account` usa
series cifradas locales de fechas cerradas, mismo propietario. Excluye
envolventes superpuestas y sesiones no cualificadas o sin candidato único
de potencia. No confirma el origen de cada muestra ni la calibración.

Agrupa las mejores medias observadas de 5 y 20 min por trabajo mecánico
observado **antes** del comienzo de la ventana: 0–500, 500–1000,
1000–1500, 1500–2500 y >=2500 kJ (límite inferior incluido).
Son bandas descriptivas de ingeniería, no criterios de fatiga.
Únicamente suma el prefijo completo de segundos interiores cualificados
desde el primer intervalo; excluye los bordes de temporizador y las
pausas. Se detiene en la primera muestra de potencia ausente o inválida,
sin reanudar el acumulado después del hueco. Los ceros registrados son
válidos, pero una ventana con media cero queda fuera de las estadísticas
de esfuerzo positivo. El trabajo no es el trabajo total previo ni gasto
energético. La ventana nunca cruza pausas ni faltas. No usa masa
histórica no confirmada (no kJ/kg).

Separación por candidato y disciplina. Cuenta sesiones y ventanas, no
observaciones independientes. Cuenta sesiones con una ventana temprana
(antes de 500 kJ) y otra no superpuesta tras 1500 kJ, para futura revisión
del titular; no compara sus máximos ni calcula caída de rendimiento, pues
no hay prueba de esfuerzos comparables, máximos, o de condición fresca.
No se debe interpretar ausencia de oportunidades como escasa durabilidad.
Opciones explícitas para mostrar mejores vatios agregados y hasta tres
referencias recientes por duración/grupo, solo si hay una actividad ese día.

Solo lectura, sin Garmin, no se modifica entrenamiento, aprendizaje,
consentimiento, ni esquema. Fase 36C: ensayo real de ventana revisada
completado; el cociente se calculó correctamente, sin validación
fisiológica. Pendientes: contexto de esfuerzos equivalentes, atribución
de fuente, trabajo completo, masa histórica y validación prospectiva.
